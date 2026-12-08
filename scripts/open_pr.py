#!/usr/bin/env python3
"""Open a session PR whose body carries the three headings every PR carries.

The script places the headings; the session only edits the text under each
(docs/specs/pr-format.md).

  scripts/open_pr.py draft [--root WORKTREE]
      Write the body file for the current branch, holding `## What`,
      `## Check` and `## Left out` with nothing under them, and print its
      path: `_dev/explore/pr/<branch>.md`, each `/` of the branch replaced by
      `-`. A file already there is kept, so a session's edits are not lost.
  scripts/open_pr.py open [--root WORKTREE]
      Open a PR through the configured route, pushing the current branch
      first for hosted repositories. Use the branch name as the title and
      that file as the body. Print the PR number and URL, and for local Git
      the source head to review.
  scripts/open_pr.py merge NUMBER --head COMMIT [--root WORKTREE]
      Merge a local session PR after the owner reviews its source commit.
      Run the repository's common check on its recorded merge candidate.
      If main advanced, run open again from the source branch first.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import repo_policy  # noqa: E402
import records  # noqa: E402
from land_records import _integrate, git  # noqa: E402
from one_line_parser import OneLineParser  # noqa: E402

HEADINGS = ("What", "Check", "Left out")


def branch_of(root: Path) -> str:
    return git(root, "symbolic-ref", "-q", "--short", "HEAD")


def body_path(root: Path, branch: str) -> Path:
    return root / "_dev/explore/pr" / (branch.replace("/", "-") + ".md")


def skeleton() -> str:
    return "".join(f"## {h}\n\n" for h in HEADINGS)


def draft(root: Path) -> Path:
    path = body_path(root, branch_of(root))
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(skeleton())
    return path


def open_pr(root: Path) -> dict:
    config = repo_policy.settings(root, required=True)
    branch = branch_of(root)
    body = body_path(root, branch).read_text()
    head = git(root, "rev-parse", "HEAD")
    host = _integrate().hosting(root, config)
    if config['service'] == 'local':
        pr = host.open_pr(branch, branch, body, head=head)
        return dict(number=pr['number'], url=pr['url'], head=pr['source_commit'])
    # The scan reads what is pushed and the title and body sent to the host;
    # a hit stops the script before the push and before any host call.
    repo_policy.publication_scan(root, [head])
    repo_policy.scan_text(root, f"{branch}\n\n{body}")
    # The remote's `pushurl` is cleared for this one command: a plain push of
    # a repository `setup_repo.py` set up fails (docs/specs/git-hooks.md item 4).
    subprocess.run(["git", "-C", str(root), "-c", f"remote.{config['remote']}.pushurl=", "push", "-q",
                    config["remote"], f"{head}:refs/heads/{branch}"], check=True)
    prs = host.open_prs(branch)
    if prs:
        pr = prs[0]
        host.update_pr(pr["number"], branch, body)
    else:
        pr = host.open_pr(branch, branch, body)
    return dict(number=pr["number"], url=pr["url"])


def merge_pr(root: Path, number: int, head: str) -> dict:
    root = records.main_checkout(root)
    config = repo_policy.settings(root, required=True)
    if config["service"] != "local":
        raise ValueError("merge this PR on the configured hosting service")
    integrate = _integrate()
    host = integrate.hosting(root, config)
    pr = host.read_pr(number)
    if pr["source_branch"].startswith("lane/"):
        raise ValueError("the farm merges local lane PRs")
    if pr["state"] != "open" or pr["source_commit"] != head:
        raise ValueError(f"local PR #{number} is not open at reviewed head {head}")
    if pr["base_commit"] != integrate.fetch_main(root, config):
        raise ValueError(f"main moved after PR #{number} opened, so run open again on {pr['source_branch']}")
    candidate = pr["merge_commit"]
    integrate.check_merge_candidate(root, candidate)
    host.merge_pr(number, head, candidate=candidate)
    problems = integrate.follow_remote(root, config)
    return dict(merged=True, number=number, url=pr["url"], merge_commit=candidate,
                **({"main_not_followed": problems} if problems else {}))


def main(argv=None) -> int:
    parser = OneLineParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("draft", "open", "merge"))
    parser.add_argument("number", nargs="?", type=int)
    parser.add_argument("--head")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    if args.command == "merge" and (args.number is None or args.head is None):
        parser.error("merge requires NUMBER and --head COMMIT")
    if args.command != "merge" and (args.number is not None or args.head is not None):
        parser.error("NUMBER and --head are used with merge")
    root = Path(git(args.root.resolve(), "rev-parse", "--show-toplevel"))
    if args.command == "draft":
        print(draft(root))
        return 0
    if args.command == "merge":
        try:
            result = merge_pr(root, args.number, args.head)
        except (OSError, ValueError) as exc:
            print(f"open-pr: {exc}", file=sys.stderr)
            return 1
    else:
        result = open_pr(root)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    sys.exit(main())

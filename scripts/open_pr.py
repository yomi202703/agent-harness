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
      that file as the body. Prints one JSON
      object: {"number": N, "url": ...}.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import repo_policy  # noqa: E402
from land_records import _integrate, git  # noqa: E402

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
        return dict(number=pr['number'], url=pr['url'])
    # The pre-push hook runs the leak scan on what is pushed.
    subprocess.run(["git", "-C", str(root), "push", "-q", config["remote"], f"{head}:refs/heads/{branch}"],
                   check=True)
    prs = host.open_prs(branch)
    if prs:
        pr = prs[0]
        host.update_pr(pr["number"], branch, body)
    else:
        pr = host.open_pr(branch, branch, body)
    return dict(number=pr["number"], url=pr["url"])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("draft", "open"))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    root = Path(git(args.root.resolve(), "rev-parse", "--show-toplevel"))
    if args.command == "draft":
        print(draft(root))
    else:
        print(json.dumps(open_pr(root), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

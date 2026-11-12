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
      Push the current branch to the configured remote and open its PR, with
      the branch name as the title and that file as the body. Prints one JSON
      object: {"number": N, "url": ...}.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import repo_policy  # noqa: E402

HEADINGS = ("What", "Check", "Left out")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def _integrate():
    spec = importlib.util.spec_from_file_location("integrate", HERE.parent / "harness/farm/integrate.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("integrate", module)
    spec.loader.exec_module(module)
    return sys.modules["integrate"]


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
    # The pre-push hook runs the leak scan on what is pushed.
    subprocess.run(["git", "-C", str(root), "push", "-q", config["remote"], f"{head}:refs/heads/{branch}"],
                   check=True)
    integrate = _integrate()
    repository = config["repository"]
    owner = repository.split("/")[0]
    prs = integrate.gh_read(root, "api", "--method", "GET", f"repos/{repository}/pulls", "-f", "state=open",
                            "-f", f"head={owner}:{branch}", "-f", f"base={config['main_branch']}")
    if prs:
        pr = integrate.gh_json(root, "api", "--method", "PATCH", f"repos/{repository}/pulls/{prs[0]['number']}",
                               "-f", f"title={branch}", "-f", f"body={body}")
    else:
        pr = integrate.gh_json(root, "api", f"repos/{repository}/pulls", "-f", f"title={branch}",
                               "-f", f"head={branch}", "-f", f"base={config['main_branch']}", "-f", f"body={body}")
    return dict(number=pr["number"], url=pr["html_url"])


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

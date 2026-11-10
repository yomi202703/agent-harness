#!/usr/bin/env python3
"""Make a small agent-harness fix on its own branch and open a PR for it.

start NAME   record the owner's words as an idea row, then cut fix/NAME
             from GitHub's main in a sibling worktree
publish      run the common check in that worktree and, only if it passes,
             push the branch and open the PR
clean NAME   after the PR is merged, mark the idea row done by that PR and
             remove the worktree and the local branch; GitHub deletes the
             merged branch itself (delete_branch_on_merge). The owner runs
             this, since it deletes refs

The fix itself is committed by the session in the worktree between start and
publish. Landing stays the owner's: they merge the PR on GitHub.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[3]
ATTRIBUTION = "\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)"


def run(*argv, cwd=REPO, capture=False):
    result = subprocess.run(argv, cwd=cwd, text=True, capture_output=capture)
    if result.returncode:
        sys.exit(f"fix-pr: {' '.join(map(str, argv))} exited {result.returncode}"
                 + (f": {result.stderr.strip()}" if capture else ""))
    return result.stdout.strip() if capture else ""


def worktree(name):
    return REPO.parent / f"fix-{name}"


def todo(*argv):
    """One todo_v3.py command's printed row."""
    return json.loads(run(sys.executable, "scripts/todo_v3.py", *argv, capture=True).splitlines()[-1])


def start(args):
    run("git", "fetch", "-q", "origin")
    row = todo("idea", "--transcript", str(args.transcript), "--owner-words", args.owner_words)
    if row["status"] != "idea":
        sys.exit(f"fix-pr: {row['id']} is {row['status']}, not an idea row")
    path = worktree(args.name)
    run("git", "worktree", "add", "-q", "-b", f"fix/{args.name}", str(path), "origin/main")
    # The branch's own config, removed with the branch.
    run("git", "config", f"branch.fix/{args.name}.idea-row", row["id"])
    print(f"{path}\nidea row {row['id']}")


def publish(args):
    here = Path.cwd()
    branch = run("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=here, capture=True)
    if not branch.startswith("fix/"):
        sys.exit("fix-pr: run publish inside a fix/NAME worktree")
    if run("git", "status", "--porcelain", cwd=here, capture=True):
        sys.exit("fix-pr: commit the fix first; the worktree is not clean")
    if subprocess.run([sys.executable, "scripts/check.py"], cwd=here).returncode:
        sys.exit("fix-pr: the check failed; no PR was opened")
    run("git", "push", "-q", "-u", "origin", branch, cwd=here)
    print(run("gh", "pr", "create", "--head", branch, "--title", args.title,
              "--body", args.body + ATTRIBUTION, cwd=here, capture=True))


def clean(args):
    branch = f"fix/{args.name}"
    pr = json.loads(run("gh", "pr", "view", branch, "--json", "state,url", capture=True))
    if pr["state"] != "MERGED":
        sys.exit(f"fix-pr: the PR for {branch} is {pr['state']}, not merged")
    row = run("git", "config", f"branch.{branch}.idea-row", capture=True)
    todo("land", "--row", row, "--pr", pr["url"])
    run("git", "worktree", "remove", str(worktree(args.name)))
    run("git", "branch", "-D", branch)
    print(f"removed {branch}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode, handler in (("start", start), ("clean", clean)):
        child = sub.add_parser(mode)
        child.add_argument("name")
        child.set_defaults(handler=handler)
        if mode == "start":
            child.add_argument("--owner-words", required=True)
            child.add_argument("--transcript", type=Path, required=True)
    child = sub.add_parser("publish")
    child.add_argument("--title", required=True)
    child.add_argument("--body", required=True)
    child.set_defaults(handler=publish)
    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()

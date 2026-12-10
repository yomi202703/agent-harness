#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C
import _worktree as W
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser

VERB = "worktrees"


def resolve(repo: str, into: str | None) -> tuple[Path, str]:
    top = W.repo_root(repo)
    if top is None:
        C.emit_error(VERB, "not_git", f"{repo} is not inside a git work tree", exit_code=2)
    root = W.main_root(top)
    if into:
        return root, into
    branch = W.branch_of(root)
    if branch is None:
        C.emit_error(VERB, "no_into", f"{root} has a detached HEAD; pass --into", exit_code=2)
    return root, branch


def describe(root: Path, branch: str, into: str, paths: dict[str, str]) -> dict:
    path = paths.get(branch)
    row = {
        "branch": branch,
        "worktree": path,
        "merged": W.is_merged(root, branch, into),
        "ahead": int(W.git(root, "rev-list", "--count", f"{into}..{branch}").stdout.strip()),
    }
    if path and Path(path).is_dir():
        row["uncommitted"] = W.porcelain(path)
    return row


def main(argv: list[str] | None = None) -> None:
    parser = OneLineParser(prog="worktrees.py", add_help=False)
    sub = parser.add_subparsers(dest="verb", required=True)
    p_list = sub.add_parser("list", add_help=False)
    p_list.add_argument("--repo", default=".")
    p_list.add_argument("--into", default=None)
    p_close = sub.add_parser("close", add_help=False)
    p_close.add_argument("--repo", default=".")
    p_close.add_argument("--into", default=None)
    p_close.add_argument("--branch", required=True)
    p_close.add_argument("--discard", action="store_true")
    args = parser.parse_args(argv)

    try:
        root, into = resolve(args.repo, args.into)
        paths = W.worktree_paths(root)
        if args.verb == "list":
            rows = [describe(root, b, into, paths) for b in W.deleg_branches(root)]
            C.emit_result(VERB, {"repo": str(root), "into": into, "worktrees": rows})

        branch = args.branch
        if not branch.startswith(W.BRANCH_PREFIX):
            C.emit_error(VERB, "not_deleg", f"{branch} is not a {W.BRANCH_PREFIX}* branch; farm lanes close with "
                         "~/harness/agent-harness/harness/farm/close_lane.py",
                         exit_code=2)
        if branch not in W.deleg_branches(root):
            C.emit_error(VERB, "no_branch", f"{branch} does not exist in {root}")
        row = describe(root, branch, into, paths)
        if row.get("uncommitted"):
            C.emit_error(VERB, "dirty", f"{row['worktree']} has uncommitted changes: {row['uncommitted']}")
        if not row["merged"] and not args.discard:
            C.emit_error(VERB, "unmerged",
                         f"{branch} is {row['ahead']} commit(s) ahead of {into}; merge it, or pass --discard if the owner dropped it")
        if row["worktree"]:
            W.git(root, "worktree", "remove", row["worktree"])
        W.git(root, "branch", "-D", branch)
        C.emit_result(VERB, {"closed": branch, "worktree_removed": row["worktree"], "discarded": args.discard,
                             "merged": row["merged"]})
    except W.WorktreeError as exc:
        C.emit_error(VERB, exc.code, str(exc))


if __name__ == "__main__":
    main()

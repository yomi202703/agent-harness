#!/usr/bin/env python3
"""Close a lane: record that it is finished, and remove its worktree and branch.

A closed lane leaving its ref behind carries the same ambiguity the close
exists to remove, so its branch goes too when its commits are in the target.

Opening a lane was scripted from the first day; closing one never was. So every
lane ever opened read as open, and a worktree sitting next to the repository
after its commits had landed was indistinguishable from one still being written
in. The only way to tell was to walk into it and run `git log <target>..HEAD`,
which is what nobody does when they are reading the registry (d-ah-20261001-225937).

What this refuses, and why each refusal is the point rather than caution:

- A lane already closed. The second close would overwrite the first timestamp,
  which is the only record of when the worktree stopped being live.
- A worktree holding commits the target does not have. Removing it destroys
  them, and `git worktree remove` would not warn: the branch is still there, so
  nothing is reported lost until somebody looks for it.
- A worktree holding uncommitted changes to tracked files. Same loss, less
  recoverable. Receipts are the one exception, exactly as `integrate.py` treats
  them: they are written untracked under `_dev/farm/receipts/<lane>/` by design
  and are consumed by the integration they certify.

What it does not check is whether the lane's work was integrated *through the
farm* rather than landing some other way. The registry cannot see that, and the
commits being present in the target is the observation that matters here.
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECEIPT_ROOT = "_dev/farm/"


def _load(name: str):
    path = HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"farm_{name}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"close-lane: cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    # Registered before exec, for the same reason integrate.py does it: a
    # dataclass with lazy annotations resolves them through sys.modules.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(("git", "-C", str(repo)) + args,
                          capture_output=True, text=True)


def _is_receipt_path(status_line: str) -> bool:
    path = status_line[3:].strip().strip('"')
    return path.startswith(RECEIPT_ROOT) or path == RECEIPT_ROOT.rstrip("/")


def has_receipts(worktree: Path) -> bool:
    """Whether anything untracked is sitting in the receipt tree."""
    status = _git(worktree, "status", "--porcelain", "--untracked-files=all")
    return any(_is_receipt_path(line) for line in status.stdout.splitlines()
               if line.strip())


def worktree_issues(worktree: Path, target: str) -> list[str]:
    """Why this worktree cannot be removed, or an empty list."""
    issues: list[str] = []
    unmerged = _git(worktree, "rev-list", "--count", f"{target}..HEAD")
    if unmerged.returncode != 0:
        return [f"cannot compare against {target}: {unmerged.stderr.strip()}"]
    count = unmerged.stdout.strip()
    if count != "0":
        log = _git(worktree, "log", "--oneline", f"{target}..HEAD").stdout
        issues.append(
            f"{count} commit(s) are not in {target}; removing the worktree "
            f"abandons them:\n" + "\n".join(f"    {l}" for l in log.splitlines()))
    # --untracked-files=all for integrate.py's reason: collapsed to `?? _dev/`,
    # the receipt tree cannot be told from a stray file sitting beside it.
    status = _git(worktree, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0:
        return issues + [f"cannot read status: {status.stderr.strip()}"]
    dirty = [line for line in status.stdout.splitlines()
             if line.strip() and not _is_receipt_path(line)]
    if dirty:
        issues.append("uncommitted changes outside the receipt tree:\n"
                      + "\n".join(f"    {line}" for line in dirty))
    return issues


def delete_lane_branch(repo: Path, branch: str, target: str) -> str:
    """Recheck the lane ref against the target, then attempt only safe deletion."""
    ref = f"refs/heads/{branch}"
    exists = _git(repo, "show-ref", "--verify", "--quiet", ref)
    if exists.returncode != 0:
        return f"branch kept: {branch} (branch does not exist or cannot be read)"
    unmerged = _git(repo, "rev-list", "--count", f"{target}..{ref}")
    if unmerged.returncode != 0 or unmerged.stdout.strip() != "0":
        reason = ("commits are not in " + target if unmerged.returncode == 0
                  else "cannot compare against " + target)
        return f"branch kept: {branch} ({reason})"
    deleted = _git(repo, "branch", "-d", "--", branch)
    if deleted.returncode != 0:
        reason = " ".join(deleted.stderr.split()) or "git branch -d refused"
        return f"branch kept: {branch} ({reason})"
    return f"branch deleted: {branch}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Close a lane: record that it is finished, and take its "
                    "worktree away.")
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--registry", help="default: <repo>/harness/farm/lanes.jsonl")
    parser.add_argument("--target", default="main",
                        help="the branch the lane's commits must already be in")
    parser.add_argument("--now", help="ISO8601, for tests")
    parser.add_argument("--keep-worktree", action="store_true",
                        help="record the close without removing the worktree")
    parser.add_argument("--check-only", action="store_true",
                        help="report what would stop the close and write nothing")
    args = parser.parse_args(argv)

    registry_mod = _load("registry")
    repo = Path(args.repo).resolve()
    registry = Path(args.registry) if args.registry else repo / "harness/farm/lanes.jsonl"

    try:
        entry = registry_mod.find(registry, args.lane)
    except registry_mod.RegistryError as exc:
        print(f"close-lane: {exc}", file=sys.stderr)
        return 2
    if entry.closed_at:
        print(f"close-lane: lane {args.lane!r} was already closed at "
              f"{entry.closed_at}", file=sys.stderr)
        return 2

    worktree = registry_mod.worktree_path(entry)
    present = worktree.is_dir()
    if present:
        issues = worktree_issues(worktree, args.target)
        if issues:
            print(f"close-lane: refusing {args.lane} ── {len(issues)} reason(s):",
                  file=sys.stderr)
            for issue in issues:
                print(f"  {issue}", file=sys.stderr)
            return 1
    else:
        print(f"close-lane: no worktree at {worktree}; recording the close only")

    if args.check_only:
        print(f"CLOSE-LANE-OK {args.lane} (check-only, nothing written)")
        return 0

    when = args.now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    branch_status = ""
    if present and not args.keep_worktree:
        # open_lane.py creates exactly this ref. Do not delete a different
        # branch if someone has switched the worktree since opening the lane.
        branch = f"lane/{args.lane}"
        checked_out = _git(worktree, "symbolic-ref", "--quiet", "HEAD")
        lane_checked_out = (checked_out.returncode == 0
                            and checked_out.stdout.strip() == f"refs/heads/{branch}")
        # `git worktree remove` refuses any untracked file, and the receipt tree
        # is untracked by design -- integrate.py writes it there and reads it
        # back. git cannot tell a receipt from a stray source file, which is
        # what `worktree_issues` above just did, so --force is passed only for
        # the state that check certified: receipts present and nothing else
        # uncommitted. With no receipts, git's own refusal stays the guard.
        force = ["--force"] if has_receipts(worktree) else []
        removed = _git(repo, "worktree", "remove", *force, str(worktree))
        if removed.returncode != 0:
            print(f"close-lane: git worktree remove failed, and the registry is "
                  f"left open so the lane and the worktree stay in step: "
                  f"{removed.stderr.strip()}", file=sys.stderr)
            return 1
    registry_mod.close(registry, args.lane, when)
    if present and not args.keep_worktree:
        branch_status = (delete_lane_branch(repo, branch, args.target)
                         if lane_checked_out else
                         f"branch kept: {branch} (lane branch was not checked out)")
    print(f"CLOSE-LANE-OK {args.lane} closed_at={when}"
          + ("" if args.keep_worktree or not present else f" worktree removed: {worktree}")
          + (f" {branch_status}" if branch_status else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

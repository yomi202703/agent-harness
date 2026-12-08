#!/usr/bin/env python3
"""Open an owner-operated Claude session, or save, merge and close it.

The repository is located from this file, never from the caller's cwd. Session
names map to stable sibling worktrees and session/* branches, so close still
finds the worktree if its HEAD has been detached or switched to another branch.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser  # noqa: E402
try:
    from harness.supervisor.supervisor import rpc
except ImportError:  # A copy of this script alone has no Supervisor to record the opener with.
    rpc = None


class SessionError(Exception):
    pass


def git_env() -> dict[str, str]:
    # Hooks and callers may supply these for their own repository/index. They
    # must not override the checkout selected by this script's location.
    local = {
        "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
        "GIT_IMPLICIT_WORK_TREE",
    }
    return {key: value for key, value in os.environ.items() if key not in local}


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["git", "-C", str(root), *args], env=git_env(),
        capture_output=True, text=True,
    )
    if check and result.returncode:
        raise SessionError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result


def herdr(root: Path, *args: str) -> dict:
    result = subprocess.run(
        [os.environ.get("HERDR_BIN_PATH") or "herdr", *args], cwd=root,
        capture_output=True, text=True,
    )
    try:
        response = json.loads(result.stdout)
    except ValueError as exc:
        raise SessionError(f"herdr {' '.join(args[:2])}: {result.stderr.strip() or result.stdout.strip()}") from exc
    if result.returncode or not isinstance(response, dict) or response.get("error"):
        raise SessionError(f"herdr {' '.join(args[:2])}: {response}")
    return response.get("result") or {}


def main_checkout() -> Path:
    here = Path(__file__).resolve().parent
    # -z avoids quoting or splitting worktree names containing whitespace.
    listing = git(here, "worktree", "list", "--porcelain", "-z").stdout
    first = listing.split("\0", 1)[0]
    if not first.startswith("worktree "):
        raise SessionError("Cannot find the repository's main checkout")
    return Path(first[len("worktree "):]).resolve()


def session_paths(root: Path, name: str) -> tuple[str, Path]:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-")[:48] or "session"
    key = f"{slug}-{hashlib.sha256(name.encode()).hexdigest()[:16]}"
    return f"session/{key}", root.parent / f"{root.name}-session-{key}"


def branch_of(root: Path) -> str:
    return git(root, "symbolic-ref", "--quiet", "HEAD", check=False).stdout.strip()


def dirty(root: Path, *, tracked_only: bool = False) -> bool:
    return bool(git(root, "status", "--porcelain", "-z",
                    "--untracked-files=no" if tracked_only else "--untracked-files=all").stdout)


def operation_in_progress(root: Path) -> bool:
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"):
        path = Path(git(root, "rev-parse", "--git-path", name).stdout.strip())
        if not path.is_absolute():
            path = root / path
        if path.exists():
            return True
    return False


def in_main(root: Path, branch: str) -> bool:
    result = git(root, "merge-base", "--is-ancestor", f"refs/heads/{branch}",
                 "refs/heads/main", check=False)
    if result.returncode not in (0, 1):
        raise SessionError(result.stderr.strip())
    return result.returncode == 0


def open_session(root: Path, name: str, role: str) -> dict:
    branch, worktree = session_paths(root, name)
    result = {"name": name, "role": role, "branch": branch, "worktree": str(worktree)}
    if branch_of(root) != "refs/heads/main":
        raise SessionError("The main checkout must be on main before opening a session")
    if worktree.exists() or worktree.is_symlink():
        raise SessionError(f"Session worktree already exists: {worktree}")
    base = git(root, "rev-parse", "--verify", "refs/heads/main^{commit}").stdout.strip()
    launch = None
    if rpc is not None:
        try:
            launch = rpc(dict(op="launch", record=dict(name=name, repository=str(worktree))))
        except (OSError, ValueError) as error:
            # Opening does not depend on the Supervisor: the new session still
            # registers itself on SessionStart, with no opener recorded.
            result["opener_unrecorded"] = str(error)
    git(root, "worktree", "add", "-b", branch, str(worktree), base)
    try:
        created = herdr(root, "tab", "create", "--cwd", str(worktree),
                        "--label", name, "--no-focus")
        result["tab"] = created.get("tab", {}).get("tab_id")
        pane = created.get("root_pane", {}).get("pane_id")
        if not result["tab"] or not pane:
            raise SessionError("herdr tab create returned no tab or pane ID")
        if launch:
            try:
                rpc(dict(op="launch_target", token=launch['token'], target=dict(tab=result["tab"], pane=pane)))
            except (OSError, ValueError) as error:
                # As above: the launch stays incomplete and no token is passed.
                result["opener_unrecorded"] = str(error)
                launch = None
        if launch:
            # Only a generated token enters the shell, before the runtime starts.
            # The SessionStart hook reports it; the Supervisor owns the join.
            herdr(root, "pane", "run", pane,
                  "export AGENT_SUPERVISOR_LAUNCH_TOKEN=" + launch['token'])
        herdr(root, "agent", "start", name, "--kind", "claude", "--pane", pane,
              "--", "--name", name)
    except (OSError, ValueError, SessionError) as exc:
        # Allocation/start failures do not authorize another herdr call or
        # discarding work. Return the allocated resources for the caller.
        result["reason"] = str(exc)
        result["opened"] = False
        return result
    result.update(opened=True, base_commit=base)
    return result


def save_work(worktree: Path, name: str) -> None:
    try:
        git(worktree, "add", "-A")
        git(worktree, "commit", "-m", f"Save uncommitted work of session {name} at close")
    except SessionError as exc:
        # A mixed reset changes only the index, retaining edits and new files.
        # If an existing index lock prevented add, leave that lock alone too.
        undo = git(worktree, "reset", "--mixed", "HEAD", check=False)
        detail = f"; could not unstage: {undo.stderr.strip()}" if undo.returncode else ""
        raise SessionError(f"Autosave failed with the work kept: {exc}{detail}") from exc


def remove_ignored(worktree: Path) -> None:
    # worktree remove refuses ignored files too. Remove only Git's ignored
    # paths explicitly, then let ordinary worktree remove enforce cleanliness.
    ignored = git(worktree, "ls-files", "--others", "--ignored", "--exclude-standard",
                  "--directory", "-z").stdout
    for relative in ignored.split("\0"):
        if not relative:
            continue
        path = worktree / relative
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)


def finish_work(root: Path, worktree: Path, branch: str, name: str, result: dict) -> str:
    if not worktree.is_dir() or worktree.is_symlink():
        return "Session worktree is missing or is a symlink; nothing removed"
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    other_common = git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    if Path(common).resolve() != Path(other_common).resolve():
        return "Session worktree belongs to another repository; nothing changed"
    if branch_of(worktree) != f"refs/heads/{branch}":
        return "Session worktree is not on its session branch; nothing saved, merged or removed"
    if operation_in_progress(worktree):
        return "Session has an unfinished Git operation; nothing saved, merged or removed"
    if dirty(worktree):
        save_work(worktree, name)
        result["saved"] = True
    if branch_of(root) != "refs/heads/main" or dirty(root, tracked_only=True):
        return "Main checkout is not on main or has uncommitted tracked changes; nothing merged or removed"
    if operation_in_progress(root):
        return "Main has an unfinished Git operation; nothing merged or removed"
    if not in_main(root, branch):
        merge = git(root, "merge", "--no-edit", branch, check=False)
        if merge.returncode:
            abort = git(root, "merge", "--abort", check=False)
            detail = ""
            if operation_in_progress(root):
                detail = f"; merge abort failed: {abort.stderr.strip()}"
            return f"Merge failed; work kept: {merge.stderr.strip() or merge.stdout.strip()}{detail}"
        result["merged"] = True
    if not in_main(root, branch) or dirty(worktree):
        return "Session is not fully in main or its worktree is no longer clean; nothing removed"
    remove_ignored(worktree)
    git(root, "worktree", "remove", str(worktree))
    git(root, "branch", "-d", branch)
    result["kept"] = False
    return "Session work is in main; removed its worktree and branch"


def close_session(root: Path, name: str, tab: str) -> int:
    branch, worktree = session_paths(root, name)
    result = {"name": name, "tab": tab, "branch": branch, "worktree": str(worktree),
              "saved": False, "merged": False, "kept": True}
    try:
        result["reason"] = finish_work(root, worktree, branch, name, result)
    except (OSError, SessionError) as exc:
        result["reason"] = str(exc)
    # Closing our own tab can terminate this process. Publish the whereabouts
    # of kept work before making that final call; no more Git work follows it.
    print(json.dumps(result, ensure_ascii=False), flush=True)
    herdr(root, "tab", "close", tab)
    return 0


def nonempty(value: str) -> str:
    if not value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise argparse.ArgumentTypeError("must be nonempty and contain no control characters")
    return value


def main() -> int:
    parser = OneLineParser(description=__doc__)
    verbs = parser.add_subparsers(dest="verb", required=True)
    opening = verbs.add_parser("open", help="open a session on the owner's request")
    opening.add_argument("--name", required=True, type=nonempty)
    opening.add_argument("--role", type=nonempty, help="role given by the owner; ask the owner if missing")
    closing = verbs.add_parser("close", help="save, merge and close on the owner's word")
    closing.add_argument("--name", required=True, type=nonempty)
    closing.add_argument("--tab", required=True, type=nonempty)
    args = parser.parse_args()
    if args.verb == "open" and args.role is None:
        parser.error("--role is required: ask the owner for the session's role")
    try:
        root = main_checkout()
        if args.verb == "close":
            return close_session(root, args.name, args.tab)
        result = open_session(root, args.name, args.role)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0 if result["opened"] else 1
    except (OSError, SessionError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())

"""Git plumbing for writing workers. Not a CLI; spawn.py, worktrees.py and
cleanup.py import it.

A writing worker gets a worktree of its own on a `deleg/*` branch, cut from
the main tree's HEAD (d-ah-20261003-084905, d-ah-20261003-085908). In a
repository that holds `harness/farm/`, the worktree is a farm lane the caller
opened with `open_lane.py` and passes in; this module never cuts one there.

What git does not carry is linked in from the main tree: each name in LINKED
that the main tree's git ignores. A directory is not linked as a whole. The
worktree gets a real directory and each child is a symlink, because a symlink
named `data` does not match an ignore pattern written `data/` and shows as
untracked, where a worker's `git add -A` would commit it (measured 2026-10-03;
a per-worktree `info/exclude` is not read either). `git worktree remove`
unlinks those symlinks and leaves their targets alone (measured the same day).

The registry of delegation worktrees is the ref store, `refs/heads/deleg/`,
never a file: a work-tree file is rewound by `git reset --hard`
(d-ah-20260805-008).
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import subprocess
from pathlib import Path

BRANCH_PREFIX = "deleg/"
# The data directory holds inputs only (d-ah-20261003-090732), so a worker may
# read it through a link. Dependencies are linked too (d-ah-20261003-091530):
# an install in the worker lands in the main tree's environment, which is the
# accepted cost.
LINKED = ("data", ".env", ".venv", "node_modules")


class WorktreeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def git(cwd: str | Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)
    if check and proc.returncode != 0:
        raise WorktreeError("git_failed", f"git {' '.join(args)} in {cwd}: {proc.stderr.strip()}")
    return proc


def repo_root(cwd: str | Path) -> Path | None:
    proc = git(cwd, "rev-parse", "--show-toplevel", check=False)
    if proc.returncode != 0:
        return None
    return Path(proc.stdout.strip()).resolve()


def common_dir(cwd: str | Path) -> Path:
    out = git(cwd, "rev-parse", "--git-common-dir").stdout.strip()
    path = Path(out)
    if not path.is_absolute():
        path = Path(cwd) / path
    return path.resolve()


def main_root(cwd: str | Path) -> Path:
    """The main worktree of the repository `cwd` is in, even from a linked one."""
    out = git(cwd, "worktree", "list", "--porcelain").stdout
    for line in out.splitlines():
        if line.startswith("worktree "):
            return Path(line[len("worktree "):]).resolve()
    raise WorktreeError("git_failed", f"git worktree list printed no worktree in {cwd}")


def is_farm(root: Path) -> bool:
    return (root / "harness" / "farm").is_dir()


# Inside the main tree, where Claude Code puts its own worktrees. A claude
# worker started in a worktree under ~/.local/state stopped at the folder-trust
# dialog every time, because each worktree is a new git root; one under a
# trusted repository's `.claude/worktrees/` started with no dialog and no trust
# entry written, so the repository's trust carried over (measured 2026-10-03,
# Claude Code 2.1.288, d-ah-20261003-093821).
IN_REPO = Path(".claude") / "worktrees"
EXCLUDE_LINE = "**/.claude/worktrees/"


def worktree_dir(root: Path) -> Path:
    env = os.environ.get("HERDR_OPS_WORKTREE_ROOT")
    if env:
        tag = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:8]
        return Path(env).expanduser().resolve() / f"{root.name}-{tag}"
    return root / IN_REPO


def ensure_excluded(root: Path) -> bool:
    """Keep `.claude/worktrees/` out of the main tree's status.

    Appends EXCLUDE_LINE to the repository's own `info/exclude` (local, never
    committed) only when nothing ignores the directory already. Returns True
    when it wrote.
    """
    if _ignored(root, f"{IN_REPO.as_posix()}/probe"):
        return False
    exclude = common_dir(root) / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    exclude.write_text(text + EXCLUDE_LINE + "\n", encoding="utf-8")
    return True


def porcelain(cwd: str | Path) -> list[str]:
    out = git(cwd, "status", "--porcelain", "--untracked-files=all").stdout
    return [line for line in out.splitlines() if line.strip()]


def head_commit(cwd: str | Path) -> str:
    return git(cwd, "rev-parse", "HEAD").stdout.strip()


def branch_of(worktree: Path) -> str | None:
    proc = git(worktree, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def _ignored(root: Path, rel: str) -> bool:
    return git(root, "check-ignore", "-q", "--", rel, check=False).returncode == 0


def link_untracked(root: Path, worktree: Path) -> dict:
    """Link each LINKED name the main tree ignores into `worktree`.

    Returns {"linked": [...], "skipped": [{"path", "reason"}]}. Every link is
    checked against the worktree's own status afterwards; one that would show
    as untracked is removed again and reported, never left for a commit.
    """
    linked: list[str] = []
    skipped: list[dict] = []
    for name in LINKED:
        src = root / name
        if not src.exists() and not src.is_symlink():
            continue
        dst = worktree / name
        if src.is_dir() and not src.is_symlink():
            # Judged per child: a directory holding one tracked file (the
            # README.md marker a client data directory may carry) is not
            # ignored as a whole, though everything else in it is.
            for child in sorted(p.name for p in src.iterdir()):
                rel = f"{name}/{child}"
                target = dst / child
                if target.exists() or target.is_symlink():
                    continue  # tracked, so the checkout already has it
                if not _ignored(root, rel + ("/" if (src / child).is_dir() else "")):
                    skipped.append({"path": rel, "reason": "not ignored in the main tree"})
                    continue
                dst.mkdir(exist_ok=True)
                os.symlink(src / child, target)
                linked.append(rel)
        else:
            if not _ignored(root, name):
                skipped.append({"path": name, "reason": "not ignored in the main tree"})
                continue
            if dst.exists() or dst.is_symlink():
                skipped.append({"path": name, "reason": "already present in the worktree"})
                continue
            os.symlink(src, dst)
            linked.append(name)
    shown = {line[3:].rstrip("/") for line in porcelain(worktree)}
    for rel in list(linked):
        if any(s == rel or s.startswith(rel + "/") or rel.startswith(s + "/") for s in shown):
            os.unlink(worktree / rel)
            linked.remove(rel)
            skipped.append({"path": rel, "reason": "would show as untracked"})
    return {"linked": linked, "skipped": skipped}


def cut(root: Path, name: str, now: _dt.datetime | None = None) -> dict:
    """Cut a `deleg/<name>-<stamp>` worktree from HEAD of the main tree."""
    stamp = (now or _dt.datetime.now()).strftime("%Y%m%d%H%M%S")
    branch = f"{BRANCH_PREFIX}{name}-{stamp}"
    path = worktree_dir(root) / f"{name}-{stamp}"
    if path.exists():
        raise WorktreeError("worktree_exists", f"{path} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    excluded = ensure_excluded(root) if path.is_relative_to(root) else False
    base = head_commit(root)
    git(root, "worktree", "add", "-b", branch, str(path), base)
    return {"worktree": str(path), "branch": branch, "base_commit": base, "cut_by_spawn": True,
            "wrote_exclude": excluded}


def adopt(root: Path, given: str) -> dict:
    """Validate a worktree the caller cut (a farm lane) and describe it."""
    path = Path(given).expanduser().resolve()
    top = repo_root(path) if path.is_dir() else None
    if top is None or top != path:
        raise WorktreeError("bad_worktree", f"{path} is not the top of a git work tree")
    if common_dir(path) != common_dir(root):
        raise WorktreeError("bad_worktree", f"{path} belongs to another repository than {root}")
    if path == main_root(root):
        raise WorktreeError("bad_worktree", f"{path} is the main tree, not a worktree of its own")
    branch = branch_of(path)
    if branch is None:
        raise WorktreeError("bad_worktree", f"{path} has a detached HEAD")
    base = git(root, "merge-base", "HEAD", branch).stdout.strip()
    return {"worktree": str(path), "branch": branch, "base_commit": base, "cut_by_spawn": False}


def prepare_writer(cwd: str, name: str, given: str | None) -> dict:
    """Everything spawn.py needs for `--write`, or a WorktreeError."""
    root = repo_root(cwd)
    if root is None:
        raise WorktreeError("not_git", f"{cwd} is not inside a git work tree; a writer needs one")
    root = main_root(root)
    if given:
        info = adopt(root, given)
    elif is_farm(root):
        raise WorktreeError(
            "farm_lane_required",
            f"{root} holds harness/farm; open a lane with open_lane.py and pass its path as --worktree",
        )
    else:
        info = cut(root, name)
    info["repo"] = str(root)
    info["main_dirty"] = porcelain(root)
    info.update(link_untracked(root, Path(info["worktree"])))
    return info


def deleg_branches(root: Path) -> list[str]:
    out = git(root, "for-each-ref", "--format=%(refname:short)", f"refs/heads/{BRANCH_PREFIX}").stdout
    return [line for line in out.splitlines() if line]


def worktree_paths(root: Path) -> dict[str, str]:
    """branch -> worktree path, for every worktree with a branch checked out."""
    out = git(root, "worktree", "list", "--porcelain").stdout
    mapping: dict[str, str] = {}
    path = None
    for line in out.splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree "):]
        elif line.startswith("branch refs/heads/") and path:
            mapping[line[len("branch refs/heads/"):]] = path
    return mapping


def is_merged(root: Path, branch: str, into: str) -> bool:
    return git(root, "merge-base", "--is-ancestor", branch, into, check=False).returncode == 0

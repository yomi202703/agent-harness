"""Git plumbing for writing workers. Not a CLI; spawn.py, worktrees.py and
cleanup.py import it.

A writing worker gets a worktree of its own on a `deleg/*` branch, cut from
the main tree's HEAD (d-ah-20261003-084905, d-ah-20261003-085908). In a
farm repository, one holding the lane records `docs/lanes/opened/`, the
worktree is a farm lane the caller opened with
`~/harness/agent-harness/harness/farm/open_lane.py --repo <repository>` and
passes in; this module never cuts one there (d-ah-20261015-132529).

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
import json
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
    try:
        proc = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)
    except OSError as exc:
        raise WorktreeError("git_failed", f"git {' '.join(args)} in {cwd}: {exc}") from exc
    if check and proc.returncode != 0:
        raise WorktreeError("git_failed", f"git {' '.join(args)} in {cwd}: {proc.stderr.strip()}")
    return proc


def workflow_runtime(cwd: str | Path) -> str:
    """The repository's runtime choice, shared by its linked worktrees."""
    key = "agent-harness.workflowRuntime"
    result = git(cwd, "config", "--local", "--get", key, check=False)
    if result.returncode == 1 and not result.stderr:
        return "auto"
    if result.returncode:
        raise ValueError(f"git config {key}: {result.stderr.strip()}")
    runtime = result.stdout.strip()
    if runtime not in ("auto", "codex"):
        raise ValueError(f"{key} must be auto or codex, got {runtime!r}")
    return runtime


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


FARM_REGISTRY = Path("docs") / "lanes" / "opened"
FARM_CLOSED = Path("docs") / "lanes" / "closed"
# Where a configured repository's main checkout keeps the lane records the
# controller writes, uncommitted and ignored by git, at their repository paths
# below it (agent-harness scripts/records.py STORE; controller-no-main item 4).
FARM_STORE = Path("_dev") / "farm" / "records"


def _places(root: Path, directory: Path) -> list[Path]:
    root = Path(root)
    return [root / directory, *([root / FARM_STORE / directory] if (root / ".git").is_dir() else [])]


def is_farm(root: Path) -> bool:
    return any(place.is_dir() for place in _places(root, FARM_REGISTRY))


def _lane_records(root: Path, directory: Path) -> list[dict]:
    """The records of `directory` at `root`; at a main checkout, the committed
    ones and those kept under FARM_STORE, a name in both read once, committed."""
    found: dict[str, Path] = {}
    for place in _places(root, directory):
        for path in place.glob("*.json") if place.is_dir() else []:
            found.setdefault(path.name, path)
    out = []
    for path in (found[name] for name in sorted(found)):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict):
            out.append(record)
    return out


def lane_rows(root: Path) -> list[dict]:
    """Every lane's open record of the main tree, with its close record's fields when closed."""
    closed = {}
    for record in _lane_records(root, FARM_CLOSED):
        closed.setdefault(record.get("lane"), record)
    return [{**row, **{k: v for k, v in closed.get(row.get("lane"), {}).items() if k != "lane"}}
            for row in _lane_records(root, FARM_REGISTRY)]


def farm_lane(path: str | Path) -> dict | None:
    """The open farm lane whose worktree holds `path`, or None.

    A lane is an open record of the main tree, with no close record, whose worktree is the top of
    the work tree `path` lies in; spawn.py records it so closing the lane can
    find the run (d-ah-20261013-205244), and deliver.py pins quotation sources
    to its registered base commit.
    """
    top = repo_root(path) if Path(path).is_dir() else None
    if top is None:
        return None
    root = main_root(top)
    if not is_farm(root):
        return None
    for row in lane_rows(root):
        if row.get("lane") and not row.get("closed_at") and \
                Path(os.path.expanduser(str(row.get("worktree")))).resolve() == top:
            return {"name": row["lane"], "repo": str(root), "base_commit": row.get("base_commit")}
    return None


def worktree_base() -> Path:
    # Outside every repository. Where the worktree sits does not decide whether
    # a claude writer meets the folder-trust dialog: Claude Code resolves a
    # linked worktree to its primary checkout and checks that checkout's trust,
    # so a worktree of a trusted repository starts clean even under an
    # untrusted directory (measured 2026-10-03, Claude Code 2.1.288; the
    # mechanism is the one firstmate's bin/fm-claude-trust.sh describes).
    env = os.environ.get("HERDR_OPS_WORKTREE_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    return Path.home() / ".local" / "state" / "herdr-ops" / "worktrees"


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
    tag = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:8]
    path = worktree_base() / f"{root.name}-{tag}" / f"{name}-{stamp}"
    if path.exists():
        raise WorktreeError("worktree_exists", f"{path} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    base = head_commit(root)
    git(root, "worktree", "add", "-b", branch, str(path), base)
    return {"worktree": str(path), "branch": branch, "base_commit": base, "cut_by_spawn": True}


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
    info = adopt(root, given) if given else cut(root, name)
    info["repo"] = str(root)
    try:
        info["main_dirty"] = porcelain(root)
        info.update(link_untracked(root, Path(info["worktree"])))
    except WorktreeError as exc:
        exc.writer = info
        raise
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

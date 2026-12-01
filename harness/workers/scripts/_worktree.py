"""Git plumbing for writing workers and for the worktrees agents work in. Not a
CLI; spawn.py, worktrees.py, cleanup.py and scripts/investigate.py import it.

A writing worker gets a worktree of its own on a `deleg/*` branch, cut from
the main tree's HEAD (d-ah-20261003-084905, d-ah-20261003-085908). In a
farm repository, one holding the lane records `docs/lanes/opened/`, the
worktree is a farm lane the caller opened with
`~/harness/agent-harness/harness/farm/open_lane.py --repo <repository>` and
passes in; this module never cuts one there (d-ah-20261015-132529).

What git does not carry is linked in from the main tree: each path the main
tree's git ignores and its `.worktree-links`, or DEFAULT_LINKS without one,
matches (d-ah-20261201-140445). A directory is not linked as a whole. The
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
import sys
import tempfile
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
import repo_policy  # noqa: E402

BRANCH_PREFIX = "deleg/"
# A repository's committed declaration of the paths its worktrees get linked,
# in `.gitignore` syntax, and the list one without it gets. Linked names are
# inputs people place and agents only read (d-ah-20261201-140445).
# Dependencies are linked too (d-ah-20261003-091530): an install in a worktree
# lands in the main tree's environment, which is the accepted cost.
DECLARATION = ".worktree-links"
DEFAULT_LINKS = "/data/\n/.env\n/.env.*\n/.secrets\n.venv/\nnode_modules/\n"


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


def declared_links(root: Path) -> list[str]:
    """The paths of the main tree at `root` to link, a directory with a trailing `/`.

    The candidates are what git ignores there, a wholly ignored directory named
    once. git also names a directory no pattern matches whose contents are all
    ignored, and then those contents too; such a directory is left out, so no
    candidate lies inside another. A candidate is kept when the repository's
    DECLARATION, or DEFAULT_LINKS without one, matches it.
    """
    listed = git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z")
    paths = [path for path in listed.stdout.split("\0") if path]
    parents = {path[:end + 1] for path in paths for end, char in enumerate(path[:-1]) if char == "/"}
    candidates = [os.fsencode(path) for path in paths if path not in parents]
    try:
        with tempfile.TemporaryDirectory(prefix="worktree-links-") as scratch:
            declaration = root / DECLARATION
            if not os.path.lexists(declaration):
                declaration = Path(scratch) / DECLARATION
                declaration.write_text(DEFAULT_LINKS, encoding="utf-8")
            matched = repo_policy.matched_paths(declaration, candidates)
    except (OSError, repo_policy.PolicyError) as exc:
        raise WorktreeError("link_failed", str(exc)) from exc
    return sorted(os.fsdecode(path) for path in matched)


def _make_parents(worktree: Path, rel: str) -> str | None:
    """Make the missing parent directories of `rel` as real directories.

    Returns why the link cannot be made when a parent is something else: a link
    made below a symlink would be written wherever it points.
    """
    path = worktree
    for part in Path(rel).parts[:-1]:
        path = path / part
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            return f"{path.relative_to(worktree)} is not a directory in the worktree"
        path.mkdir(exist_ok=True)
    return None


def link_untracked(root: Path, worktree: Path) -> dict:
    """Link each declared path the main tree ignores into `worktree`.

    Returns {"linked": [...], "skipped": [{"path", "reason"}]}. A matched
    directory becomes a real directory whose children are symlinks, a file or a
    symlink a symlink; nothing already present is replaced. A link that cannot
    be made is reported. Every link is checked against the worktree's own status
    afterwards; one that would show as untracked is removed again and reported,
    never left for a commit.
    """
    linked: list[str] = []
    skipped: list[dict] = []

    def link(rel: str) -> None:
        try:
            reason = _make_parents(worktree, rel)
            if reason is None:
                os.symlink(root / rel, worktree / rel)
                linked.append(rel)
                return
        except OSError as exc:
            reason = str(exc)
        skipped.append({"path": rel, "reason": reason})

    for path in declared_links(root):
        name = path.rstrip("/")
        dst = worktree / name
        present = dst.exists() or dst.is_symlink()
        if not path.endswith("/"):
            if present:
                skipped.append({"path": name, "reason": "already present in the worktree"})
            else:
                link(name)
            continue
        if present and (dst.is_symlink() or not dst.is_dir()):
            skipped.append({"path": name, "reason": "already present in the worktree"})
            continue
        try:
            children = sorted(os.listdir(root / name))
        except OSError as exc:
            skipped.append({"path": name, "reason": str(exc)})
            continue
        for child in children:
            target = dst / child
            if not (target.exists() or target.is_symlink()):  # else the checkout or an earlier spawn has it
                link(f"{name}/{child}")
    # NUL-separated: the line format quotes a name with a space or a non-ASCII character.
    status = git(worktree, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").stdout
    shown = {entry[3:].rstrip("/") for entry in status.split("\0") if entry}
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

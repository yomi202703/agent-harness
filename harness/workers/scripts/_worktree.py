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
import repo_policy

BRANCH_PREFIX = "deleg/"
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
    out = git(cwd, "worktree", "list", "--porcelain").stdout
    for line in out.splitlines():
        if line.startswith("worktree "):
            return Path(line[len("worktree "):]).resolve()
    raise WorktreeError("git_failed", f"git worktree list printed no worktree in {cwd}")


FARM_REGISTRY = Path("docs") / "lanes" / "opened"
FARM_CLOSED = Path("docs") / "lanes" / "closed"
FARM_STORE = Path("_dev") / "farm" / "records"


def _places(root: Path, directory: Path) -> list[Path]:
    root = Path(root)
    return [root / directory, *([root / FARM_STORE / directory] if (root / ".git").is_dir() else [])]


def is_farm(root: Path) -> bool:
    return any(place.is_dir() for place in _places(root, FARM_REGISTRY))


def _lane_records(root: Path, directory: Path) -> list[dict]:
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
    closed = {}
    for record in _lane_records(root, FARM_CLOSED):
        closed.setdefault(record.get("lane"), record)
    return [{**row, **{k: v for k, v in closed.get(row.get("lane"), {}).items() if k != "lane"}}
            for row in _lane_records(root, FARM_REGISTRY)]


def farm_lane(path: str | Path) -> dict | None:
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
    path = worktree
    for part in Path(rel).parts[:-1]:
        path = path / part
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            return f"{path.relative_to(worktree)} is not a directory in the worktree"
        path.mkdir(exist_ok=True)
    return None


def link_untracked(root: Path, worktree: Path) -> dict:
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
            if not (target.exists() or target.is_symlink()):
                link(f"{name}/{child}")
    status = git(worktree, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").stdout
    shown = {entry[3:].rstrip("/") for entry in status.split("\0") if entry}
    for rel in list(linked):
        if any(s == rel or s.startswith(rel + "/") or rel.startswith(s + "/") for s in shown):
            os.unlink(worktree / rel)
            linked.remove(rel)
            skipped.append({"path": rel, "reason": "would show as untracked"})
    return {"linked": linked, "skipped": skipped}


def cut(root: Path, name: str, now: _dt.datetime | None = None) -> dict:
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

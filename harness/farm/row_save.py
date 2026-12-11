"""What of a row's work its removal would lose, and the saving of it
(docs/specs/main-skill.md item 8).

A row's work is, for each worktree of its lanes and of its investigation, the
uncommitted changes, the untracked files and the commits not on main; and each
investigation's whole `_dev/explore/NAME/` directory, with a Spec the removal
would take from the checkout. It is saved into `outputs/removed/ROW/` of the
main checkout:

    worktrees/lane-LANE/ or worktrees/investigate-NAME/
        uncommitted.patch   the worktree against its HEAD, binary files included
        staged.patch        the index against HEAD, where it holds something else
        untracked/PATH      each untracked file, at its path in the worktree
        commits.bundle      the commits not on main, for `git fetch`
    _dev/explore/NAME/      the investigation's directory
    docs/specs/NAME.md      its untracked Spec in the main checkout, if any

`held_lines` names what is there now, for `scripts/main drop`; `save` copies
it. A later save of the same row replaces the earlier one. While a removal is
not complete, a run again adds to its save instead, so that what an earlier run
saved and removed stays; a file it would write differently is kept beside the
new one as NAME.earlier.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import fcntl
import filecmp
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parents[1] / "scripts"))
import records  # noqa: E402

REMOVED = Path("outputs/removed")
EXPLORE = Path("_dev/explore")
# Marks the save of a removal that has not ended.
INCOMPLETE = ".incomplete"
FAILURES = (OSError, ValueError, shutil.Error, subprocess.SubprocessError)


class SaveFailed(RuntimeError):
    pass


def destination(main: Path, row: str) -> Path:
    return Path(main) / REMOVED / row


def git(cwd: Path, *args: str) -> bytes:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    done = subprocess.run(("git", "-C", str(cwd), *args), capture_output=True, env=env,
                          stdin=subprocess.DEVNULL)
    if done.returncode:
        raise SaveFailed(f"git {' '.join(args)} in {cwd} exited {done.returncode}: "
                         f"{done.stderr.decode(errors='replace').strip()[-300:]}")
    return done.stdout


def has_ref(cwd: Path, ref: str) -> bool:
    try:
        git(cwd, "rev-parse", "--verify", "--quiet", ref)
    except SaveFailed:
        return False
    return True


def main_branch(main: Path) -> str:
    import repo_policy
    try:
        return repo_policy.main_ref(main)
    except (OSError, ValueError, RuntimeError, KeyError):
        return "refs/heads/main"


def names(raw: bytes) -> list[str]:
    return [os.fsdecode(each) for each in raw.split(b"\0") if each]


# --------------------------------------------------------------- what is held


@dataclass
class Tree:
    """A worktree of the row, or a branch of it whose worktree is gone."""
    key: str                      # its directory under worktrees/
    worktree: Path | None
    branch: str | None
    lane: str | None = None
    investigation: Path | None = None
    changed: list[str] = field(default_factory=list)
    untracked: list[str] = field(default_factory=list)
    commits: list[str] = field(default_factory=list)    # `SHA subject`
    refs: list[str] = field(default_factory=list)       # the refs that reach them
    problem: str | None = None    # why it could not be read

    @property
    def label(self) -> str:
        return str(self.worktree) if self.worktree else f"branch {self.branch}"

    @property
    def empty(self) -> bool:
        return not (self.changed or self.untracked or self.commits or self.problem)


def read_tree(main: Path, tree: Tree, base: str) -> Tree:
    """Fill TREE with what it holds that main does not."""
    try:
        where = tree.worktree or main
        refs = []
        if tree.worktree:
            top = Path(os.fsdecode(git(where, "rev-parse", "--show-toplevel").rstrip(b"\n")))
            if top.resolve() != tree.worktree.resolve():
                raise SaveFailed(f"{tree.worktree} is not a git worktree")
            if has_ref(where, "HEAD"):
                refs.append("HEAD")
                changed = names(git(where, "diff", "--name-only", "-z", "--no-renames", "HEAD", "--"))
                changed += names(git(where, "diff", "--name-only", "-z", "--no-renames", "--cached", "HEAD", "--"))
                tree.changed = list(dict.fromkeys(changed))
            tree.untracked = names(git(where, "ls-files", "-z", "--others", "--exclude-standard"))
        if tree.branch:
            refs.append(f"refs/heads/{tree.branch}")
        exclude = ["--not", base] if has_ref(main, base) else []
        found: dict[str, str] = {}
        for ref in refs:
            listed = git(where, "log", "--format=%H %s", ref, *exclude, "--").decode(errors="replace")
            ahead = listed.splitlines()
            if ahead:
                tree.refs.append(ref)
            for line in ahead:
                found.setdefault(line.split(" ", 1)[0], line)
        tree.commits = list(found.values())
    except FAILURES + (SaveFailed,) as exc:
        tree.problem = str(exc)
    return tree


def read_status(directory: Path) -> dict:
    try:
        status = json.loads((directory / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return status if isinstance(status, dict) else {}


def worktrees_of(main: Path) -> set[Path] | None:
    """The worktrees git lists for the repository, or None when it cannot say."""
    try:
        listed = git(main, "worktree", "list", "--porcelain", "-z")
    except FAILURES + (SaveFailed,):
        return None
    return {Path(each.removeprefix("worktree ")).resolve() for each in names(listed)
            if each.startswith("worktree ")}


def trees(main: Path, lanes: list[dict], all_lanes: list[dict], directories: list[Path]) -> list[Tree]:
    """The worktrees and branches that the removal of LANES and of the
    investigations in DIRECTORIES takes. A worktree an investigation's adoption
    made its lane's, one that ALL_LANES records, is its lane's."""
    main = Path(main).resolve()
    base = main_branch(main)
    registered = worktrees_of(main)

    def path_of(text):
        path = Path(os.path.expanduser(text)) if isinstance(text, str) and text else None
        if not path or not path.is_dir() or path.resolve() == main:
            return None
        # A directory git does not list as a worktree of the repository is one
        # the removal cannot take (`git worktree remove` refuses it).
        return path if registered is None or path.resolve() in registered else None

    def branch_of(name):
        return name if name and has_ref(main, f"refs/heads/{name}") else None

    found = []
    for entry in lanes:
        lane = entry["lane"]
        tree = Tree(f"lane-{lane}", path_of(entry.get("worktree")), branch_of(f"lane/{lane}"), lane=lane)
        if tree.worktree or tree.branch:
            found.append(tree)
    of_lanes = {os.path.realpath(os.path.expanduser(e["worktree"])) for e in all_lanes if e.get("worktree")}
    for directory in directories:
        status = read_status(directory)
        recorded = status.get("worktree")
        if not isinstance(recorded, str) or os.path.realpath(os.path.expanduser(recorded)) in of_lanes:
            continue
        branch = status.get("branch")
        if not isinstance(branch, str) or not branch.startswith("investigate/"):
            branch = None
        tree = Tree(f"investigate-{directory.name}", path_of(recorded), branch_of(branch),
                    investigation=directory)
        if tree.worktree or tree.branch:
            found.append(tree)
    return [read_tree(main, tree, base) for tree in found]


def untracked_spec(main: Path, directory: Path) -> str | None:
    """The Spec in the main checkout that removing the investigation takes: an
    untracked one at docs/specs/, of an investigation with no draft."""
    status = read_status(directory)
    spec = None if status.get("draft") else status.get("spec")
    if not isinstance(spec, str) or not spec.startswith("docs/specs/") or not (main / spec).is_file():
        return None
    try:
        git(main, "ls-files", "--error-unmatch", "--", spec)
    except SaveFailed:
        return spec
    return None


def row_investigations(main: Path, row: str) -> list[Path]:
    return [status.parent for status in sorted((main / EXPLORE).glob("*/status.json"))
            if read_status(status.parent).get("idea_row") == row]


def held_lines(main: Path, row: str) -> list[str]:
    """What the row holds now that its removal would save, one line each."""
    main = Path(main).resolve()
    every = [e for e in records.lanes(main) if e.get("row_id") == row and isinstance(e.get("lane"), str)]
    directories = row_investigations(main, row)
    lines = []
    for tree in trees(main, every, every, directories):
        if tree.problem:
            lines.append(f"{tree.label} could not be read: {tree.problem}")
        root = tree.worktree
        lines += [f"uncommitted change: {root / name}" for name in tree.changed]
        lines += [f"untracked file: {root / name}" for name in tree.untracked]
        lines += [f"commit not on main: {commit} ({tree.label})" for commit in tree.commits]
    for directory in directories:
        status = read_status(directory)
        spec = status.get("draft") or status.get("spec")
        found = main / spec if isinstance(spec, str) else None
        what = ("draft Spec" if status.get("draft") else "Spec")
        lines.append(f"investigation directory: {directory}/"
                     + (f", with its {what} {found}" if found and found.is_file() else ""))
    return lines


# --------------------------------------------------------------- the save


def copy_entry(source: Path, target: Path):
    """A file, link or directory tree copied as it is. A socket or FIFO holds
    nothing to keep and is left out."""
    mode = source.lstat().st_mode
    target.parent.mkdir(parents=True, exist_ok=True)
    if stat.S_ISLNK(mode):
        os.symlink(os.readlink(source), target)
    elif stat.S_ISDIR(mode):
        target.mkdir(exist_ok=True)
        for child in sorted(os.listdir(source)):
            copy_entry(source / child, target / child)
    elif stat.S_ISREG(mode):
        shutil.copy2(source, target, follow_symlinks=False)


def save_tree(main: Path, tree: Tree, out: Path) -> list[str]:
    if tree.problem:
        raise SaveFailed(tree.problem)
    out.mkdir(parents=True)
    saved = []
    if tree.changed:
        plain = ("--binary", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames",
                 "--src-prefix=a/", "--dst-prefix=b/")
        whole = git(tree.worktree, "diff", *plain, "HEAD", "--")
        staged = git(tree.worktree, "diff", *plain, "--cached", "HEAD", "--")
        (out / "uncommitted.patch").write_bytes(whole)
        saved.append(f"uncommitted.patch: the uncommitted changes of {tree.worktree} "
                     f"({', '.join(tree.changed)})")
        if staged and staged != whole:
            (out / "staged.patch").write_bytes(staged)
            saved.append(f"staged.patch: what the index of {tree.worktree} holds")
    for name in tree.untracked:
        relative = name.rstrip("/")
        copy_entry(tree.worktree / relative, out / "untracked" / relative)
        saved.append(f"untracked/{name}: untracked in {tree.worktree}")
    if tree.commits:
        bundle = out / "commits.bundle"
        base = main_branch(main)
        git(tree.worktree or main, "bundle", "create", str(bundle), *tree.refs,
            *(["--not", base] if has_ref(main, base) else []), "--")
        git(main, "bundle", "verify", "--quiet", str(bundle))
        saved.append(f"commits.bundle: {len(tree.commits)} commit(s) of {tree.label} not on main ("
                     + ", ".join(each.split(" ", 1)[0][:12] for each in tree.commits) + ")")
    return [f"worktrees/{tree.key}/{line}" for line in saved]


@contextmanager
def locked(main: Path, row: str):
    """One save of a row at a time, and none while its mark is cleared."""
    path = Path(main) / "_dev/farm/controller/save-locks" / f"{row}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def merge_into(source: Path, target: Path):
    """Move what SOURCE holds into TARGET, setting aside a file that differs."""
    if source.is_dir() and not source.is_symlink() and target.is_dir() and not target.is_symlink():
        for child in sorted(os.listdir(source)):
            merge_into(source / child, target / child)
        return
    if os.path.lexists(target):
        if (source.is_file() and target.is_file() and not source.is_symlink() and not target.is_symlink()
                and filecmp.cmp(source, target, shallow=False)):
            return
        aside, number = target.with_name(target.name + ".earlier"), 1
        while os.path.lexists(aside):
            number += 1
            aside = target.with_name(f"{target.name}.earlier{number}")
        os.rename(target, aside)
    target.parent.mkdir(parents=True, exist_ok=True)
    os.rename(source, target)


def discard(path: Path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def publish(staging: Path, target: Path):
    (staging / INCOMPLETE).touch()
    if (target / INCOMPLETE).is_file():
        merge_into(staging, target)
        return
    old = target.with_name(f".{target.name}.replaced-{os.getpid()}")
    discard(old)
    if os.path.lexists(target):
        os.rename(target, old)
    os.rename(staging, target)
    discard(old)


def save(main: Path, row: str, lanes: list[dict], all_lanes: list[dict], directories: list[Path]):
    """Save the work of LANES and DIRECTORIES into `outputs/removed/ROW/`.

    Returns (saved, failed): a line for each thing saved, and a
    (Tree or directory, reason) for each that could not be."""
    main = Path(main).resolve()
    target = destination(main, row)
    saved: list[str] = []
    failed: list[tuple[object, str]] = []
    with locked(main, row):
        sources = [tree for tree in trees(main, lanes, all_lanes, directories) if not tree.empty]
        if not sources and not directories:
            return saved, failed
        staging = target.with_name(f".{row}.saving-{os.getpid()}")
        done = []
        try:
            discard(staging)
            staging.mkdir(parents=True)
        except OSError as exc:
            return saved, [(source, f"not saved, as {target} cannot be written: {exc}")
                           for source in [*sources, *directories]]
        for tree in sources:
            out = staging / "worktrees" / tree.key
            try:
                saved += save_tree(main, tree, out)
                done.append(tree)
            except FAILURES + (SaveFailed,) as exc:
                discard(out)
                failed.append((tree, f"not saved: {exc}"))
        for directory in directories:
            relative = EXPLORE / directory.name
            spec = untracked_spec(main, directory)
            try:
                copy_entry(directory, staging / relative)
                if spec:
                    copy_entry(main / spec, staging / spec)
                saved.append(f"{relative}/: the directory of investigation {directory.name}")
                if spec:
                    saved.append(f"{spec}: its untracked Spec")
                done.append(directory)
            except FAILURES as exc:
                discard(staging / relative)
                failed.append((directory, f"not saved: {exc}"))
        try:
            if done:
                publish(staging, target)
        except OSError as exc:
            failed += [(source, f"not saved, as {target} cannot be written: {exc}") for source in done]
            saved = []
        finally:
            discard(staging)
    return saved, failed


def complete(main: Path, row: str):
    """The removal ended with nothing kept: a later save replaces this one."""
    mark = destination(Path(main).resolve(), row) / INCOMPLETE
    if mark.is_file():
        with locked(main, row):
            mark.unlink(missing_ok=True)

#!/usr/bin/env python3
"""The one route by which lane work enters main.

Six checks, in order, and every failing one is printed rather than the first:
a report that stops at the first problem makes the caller run the gate once per
defect, which is how a gate becomes something people work around.

  a  the lane worktree is clean          nothing uncommitted is being claimed
  b  the contract still hashes to the    the anchor is the registry, written
     value recorded when the lane opened when the lane opened, not the file
  c  the diff sits inside owned_paths    and touches no forbidden path
  d  a receipt exists per acceptance     exit 0, argv matching, naming the
     entry                               tree it certifies, and fresh and
                                         --live for a live entry
  e  the integration target is a commit  branch names move; commit ids do not
     object id
  f  every fix commit carries a test     the reproduction ships with the fix

Passing all six makes a lane ready against the main it was cut from, and only
that main. Before reporting ready or stale-ready, --check-only trial-merges
current main and runs earlier overlapping rows' acceptance on the candidate.
A conflict or a failing earlier entry sends the lane back to its worker to
merge main and fix the combined result (d-ah-20261021-154854).
A lane whose head main already carries has nothing left to land: both modes
say so and exit 0, as the plain merge this replaced did ("Already up to
date"), rather than minting a token nothing will spend and landing an empty
merge.

Landing never merges the lane tree on trust. Under an integration lock (one
landing at a time) it builds the merge of current main and the lane head as a
candidate commit, adds a temporary worktree for it (never the main one) with
--no-checkout, so no post-checkout hook runs, and writes the candidate's files
there from the object database: every blob's bytes, mode and symlink target,
with no checkout filter and no eol conversion. A tree entry it cannot write
exactly, such as a submodule, refuses the candidate. It re-runs the contract's
acceptance there, followed by the acceptance of rows landed after the lane's
base_commit that changed the same files, and writes a candidate receipt naming
main, the lane head and the candidate tree. The checkout is compared with the candidate tree on raw
bytes after it is written and after every acceptance entry, so acceptance
itself cannot make a run count for files that will not land. The worktree is
then removed, even when locked, and `git worktree list` must show it gone; a
removal that cannot be shown is a failure. Only a green candidate gets the
attestation the reference-transaction hook consumes, and main is then moved to
that exact commit, so the tree that lands is the tree that passed. The lane's
own commits are never rebased or rewritten.

Threat model (d-ah-20261011-105135): landing trusts its own code, the local
git executable and object database, and the account it runs as; an attacker
who can already run code as that account, by planting a hook for example, is
out of scope. The checks before and after each entry do not prove that
acceptance never saw a transient change to a tracked file while it ran.

Exit codes:
  0  ready (--check-only), or landed
  1  refused by the six checks, or the landing could not be verified
  3  stale-ready (--check-only): ready against an older main
  4  another landing holds the integration lock
  5  --check-only: conflict or failing earlier-row acceptance only;
     landing: the candidate conflicts, holds an entry landing cannot materialise, fails
     acceptance, its checkout is not exactly the candidate tree, or that
     checkout cannot be shown removed; main is unchanged
  6  landed, but closing the lane (close_lane.py, which a landing runs
     itself) did not finish
  7  landed, but the controller's reconciliation was not recorded; rerun with
     the same owner input before closing the lane, with another outcome if
     the recorded one cannot hold
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str):
    path = HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"farm_{name}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"integrate: cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    # Registered before exec: on 3.14 a dataclass whose annotations are lazy
    # (`from __future__ import annotations`) resolves them through sys.modules,
    # and a module loaded by path alone is not there yet.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _trigger_controller(repo: Path):
    # The caller's work is done; an install without a loadable controller
    # must not change its exit status.
    try:
        controller = _load("controller")
    except (Exception, SystemExit) as exc:
        print(f"integrate: controller run not triggered: {exc}", file=sys.stderr)
        return
    controller.trigger(repo)


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(("git", "-C", str(repo)) + args,
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(
            f"integrate: git {' '.join(args)} failed in {repo}: "
            f"{result.stderr.strip()}")
    return result.stdout


RECEIPT_ROOT = "_dev/farm/"


def _is_receipt_path(status_line: str) -> bool:
    """A `git status --porcelain` line pointing inside the receipt tree."""
    path = status_line[3:].strip().strip('"')
    return path.startswith(RECEIPT_ROOT) or path == RECEIPT_ROOT.rstrip("/")


def commits_with_paths(repo: Path, base: str, head: str
                       ) -> list[tuple[str, str, list[str]]]:
    """(sha, subject, changed paths) for each commit in base..head."""
    out = []
    revs = git(repo, "rev-list", "--no-merges", f"{base}..{head}").split()
    for sha in revs:
        subject = git(repo, "log", "-1", "--format=%s", sha).strip()
        changed = git(repo, "show", "--name-only", "--format=", sha).split("\n")
        out.append((sha, subject, [p for p in changed if p]))
    return out


def gather_issues(repo: Path, lane: str) -> tuple[list[str], str | None]:
    """Return (issues, head commit). Head is None when it could not be resolved."""
    contract_mod = _load("contract")
    registry_mod = _load("registry")
    scope_mod = _load("scope")
    receipts_mod = _load("receipts")
    fixgate_mod = _load("fixgate")

    issues: list[str] = []
    registry_path = registry_mod.registry_path(repo)
    try:
        entry = registry_mod.find(registry_path, lane)
    except registry_mod.RegistryError as exc:
        return [f"registry: {exc}"], None

    # A closed lane is finished, and saying so first is the point. Check (b)
    # anchors the contract hash taken when the lane opened, and a closed lane's
    # contract may legitimately be edited afterwards -- d-ah-20261001-230202
    # did exactly that to doc-script-gate-1 while closing it. So without this,
    # an integration attempt against a closed lane is refused by the hash check
    # with the wrong reason: it reports a rewritten contract when the real
    # answer is that there is nothing left to integrate (d-ah-20261002-002654).
    if not entry.is_open:
        return [f"lane {lane} was closed at {entry.closed_at}; a closed lane "
                "has already landed and its contract may have been edited "
                "since, so there is nothing here to integrate"], None

    worktree = registry_mod.worktree_path(entry)
    if not (worktree / ".git").exists():
        return [f"worktree: {worktree} is not a git worktree"], None

    # (a) clean tree. Untracked files count: a file the lane never added is
    # work it is claiming without committing. The one exception is the receipt
    # directory this gate reads from ── it is written by running the acceptance
    # commands, so counting it would make the gate refuse its own evidence in
    # any repository that does not happen to ignore that path.
    # --untracked-files=all so an untracked directory is listed as its files:
    # collapsed to `?? _dev/`, the receipt tree cannot be told from a stray
    # source file sitting beside it.
    dirty = git(worktree, "status", "--porcelain", "--untracked-files=all").strip()
    for line in dirty.splitlines():
        if line.strip() and not _is_receipt_path(line):
            issues.append(f"(a) uncommitted: {line.strip()}")

    # (b) the contract still hashes to the anchored value
    contract_path = repo / entry.contract
    try:
        actual = contract_mod.sha256_of(contract_path)
        contract = contract_mod.load(contract_path)
    except contract_mod.ContractError as exc:
        return issues + [f"(b) contract: {exc}"], None
    if actual != entry.contract_sha256:
        issues.append(
            f"(b) contract {entry.contract} hashes to {actual[:12]} but the "
            f"registry anchored {entry.contract_sha256[:12]} when the lane opened")

    # (e) the target is a commit object id, resolved once and used everywhere
    head = git(worktree, "rev-parse", "HEAD").strip()
    if len(head) != 40:
        return issues + [f"(e) head {head!r} is not a commit object id"], None

    # Main merged into the lane is main's change, not the lane's: judge (c)
    # and (f) from where the lane last joined main, when that is at or after
    # the anchored base.
    base = entry.base_commit
    joined = subprocess.run(("git", "-C", str(repo), "merge-base", head, "refs/heads/main"),
                            capture_output=True, text=True)
    if joined.returncode == 0 and _is_ancestor(repo, base, joined.stdout.strip()):
        base = joined.stdout.strip()

    # (c) the diff sits inside the contract
    changed = [p for p in git(repo, "diff", "--name-only",
                              f"{base}..{head}").split("\n") if p]
    issues.extend(f"(c) {line}" for line in scope_mod.check_scope(
        changed, contract.owned_paths, contract.forbidden_paths))
    try:
        _load("spec").check_lane(repo, lane, contract, entry)
    except (ValueError, OSError) as exc:
        issues.append(f"(c) Spec binding/scope: {exc}")

    # (d) receipts, bound to this tree
    tree = git(repo, "rev-parse", f"{head}^{{tree}}").strip()
    receipt_dir = worktree / "_dev" / "farm" / "receipts" / lane
    expected = [(a.name, a.command) for a in contract.acceptance]
    issues.extend(f"(d) {line}" for line in receipts_mod.check_receipts(
        receipt_dir, expected, tree,
        live_names=[a.name for a in contract.acceptance if a.live]))

    # (f) every fix commit carries a test change
    issues.extend(f"(f) {line}" for line in fixgate_mod.check_fix_commits(
        commits_with_paths(repo, base, head), contract.test_paths))

    return issues, head


EXIT_READY = 0
EXIT_REFUSED = 1
EXIT_STALE = 3
EXIT_BUSY = 4
EXIT_CANDIDATE = 5
EXIT_UNCLOSED = 6

LOCK_NAME = "farm-integrate.lock"


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def main_head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def _is_ancestor(repo: Path, older: str, newer: str) -> bool:
    return subprocess.run(
        ("git", "-C", str(repo), "merge-base", "--is-ancestor", older, newer),
        capture_output=True, text=True).returncode == 0


def is_landed(repo: Path, main: str, head: str) -> bool:
    """Does main already carry the lane head?"""
    return _is_ancestor(repo, head, main)


def is_stale(repo: Path, main: str, head: str) -> bool:
    """Is the lane's ready taken against a main older than `main`?

    The lane receipts certify the lane tree. That tree is the tree that would
    land exactly when main is already in the lane's history; otherwise the
    merge brings in commits the receipts never saw.
    """
    return not _is_ancestor(repo, main, head)


@contextlib.contextmanager
def integration_lock(repo: Path):
    """Hold the one integration lock, or yield None when another landing has it.

    Kept in the common git dir so every worktree of the repository shares it,
    and released by the kernel if this process dies, so a crash cannot wedge
    the next landing.
    """
    common = Path(git(repo, "rev-parse", "--git-common-dir").strip())
    if not common.is_absolute():
        common = (repo / common).resolve()
    with open(common / LOCK_NAME, "a+", encoding="utf-8") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fh.seek(0)
            yield fh.read().strip() or "unknown"
            return
        fh.seek(0)
        fh.truncate()
        fh.write(f"pid {os.getpid()} since {_now()}\n")
        fh.flush()
        try:
            yield None
        finally:
            fh.seek(0)
            fh.truncate()
            fcntl.flock(fh, fcntl.LOCK_UN)


def build_candidate(repo: Path, lane: str, main: str, head: str
                    ) -> tuple[str, str] | str:
    """(tree, commit) for the merge of main and the lane head, or why not.

    `git merge-tree --write-tree` merges in the object store alone: no index
    and no worktree is touched, so a conflict leaves nothing to clean up.
    """
    result = subprocess.run(
        ("git", "-C", str(repo), "merge-tree", "--write-tree", "--no-messages",
         main, head), capture_output=True, text=True)
    if result.returncode not in (0, 1):
        raise ValueError(f"merge-tree could not run: {result.stderr.strip()}")
    if result.returncode != 0:
        lines = result.stdout.strip().splitlines()
        detail = "; ".join(lines[1:]) or result.stderr.strip()
        return f"main {main[:12]} and {head[:12]} do not merge cleanly: {detail}"
    tree = result.stdout.split()[0]
    commit = git(repo, "commit-tree", tree, "-p", main, "-p", head,
                 "-m", f"Merge lane {lane}").strip()
    return tree, commit


def changed_paths(repo: Path, older: str, newer: str | None = None) -> set[str]:
    """Both sides of renames, with path boundaries preserved."""
    return set(filter(None, git(repo, "diff", "--no-renames", "--name-only",
                                "-z", older, *([newer] if newer else [])).split("\0")))


def earlier_acceptance(repo: Path, lane: str, main: str, changed) -> list:
    """Entries from overlapping farm landings after lane's original base.

    Integration passes candidate-vs-main paths; rejoin rounds pass the lane's
    three-dot diff when a conflicting candidate cannot yet be built. Main
    merged into a lane never moves its registry base or this history bound.
    """
    if not changed:
        return []
    registry = _load("registry")
    entries = {e.lane: e for e in registry.read(registry.registry_path(repo))}
    base = entries[lane].base_commit
    contract = _load("contract")
    history = git(repo, "log", "--first-parent", "--merges", "--reverse",
                  "--format=%H %s", f"{base}..{main}")
    selected, seen = [], set()
    for line in history.splitlines():
        commit, subject = line.split(" ", 1)
        if not subject.startswith("Merge lane "):
            continue
        name = subject.removeprefix("Merge lane ")
        if name == lane or name not in entries or name in seen:
            continue
        if not changed_paths(repo, f"{commit}^1", commit).intersection(changed):
            continue
        seen.add(name)
        landed = contract.load(repo / entries[name].contract)
        selected.extend(contract.Acceptance(f"{name}/{a.name}", list(a.command),
                                            a.red_at_base, a.live)
                        for a in landed.acceptance)
    return selected


def combine_refused(repo: Path, lane: str, detail: str, *, landing=False) -> int:
    print(f"integrate: {lane} cannot combine with main: {detail}; main is unchanged. "
          "The lane's worker merges current main into the lane, resolves the "
          "conflict and makes the named earlier acceptance entries pass, then "
          "runs the usual checks before another landing request.", file=sys.stderr)
    if landing:
        _trigger_controller(repo)
    return EXIT_CANDIDATE


# Git calls on the candidate checkout consult nothing git could have cached
# about its files.
_FRESH = ("-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
          "-c", "core.splitIndex=false")

MODE_FILE = "100644"
MODE_EXEC = "100755"
MODE_LINK = "120000"
MODE_GITLINK = "160000"


class Entry:
    """One blob of the candidate tree: path, mode and object id."""
    __slots__ = ("mode", "oid", "path")

    def __init__(self, mode: str, oid: str, path: str):
        self.mode, self.oid, self.path = mode, oid, path


def tree_entries(repo: Path, tree: str) -> list[Entry]:
    """Every non-tree entry of `tree`, recursively, from ls-tree."""
    result = subprocess.run(("git", "-C", str(repo), "ls-tree", "-r", "-z",
                             "--full-tree", tree), capture_output=True)
    if result.returncode != 0:
        raise SystemExit(f"integrate: git ls-tree {tree} failed in {repo}: "
                         f"{result.stderr.decode(errors='replace').strip()}")
    entries = []
    for record in result.stdout.split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            mode, _, oid = meta.decode().split()
            entries.append(Entry(mode, oid, os.fsdecode(path)))
    return entries


def unsupported_entries(entries: list[Entry]) -> list[str]:
    """Why each entry the materialiser cannot reproduce exactly is refused."""
    problems = []
    for e in entries:
        if e.mode == MODE_GITLINK:
            problems.append(f"the candidate holds a submodule at {e.path}, "
                            "which landing does not materialise")
        elif e.mode not in (MODE_FILE, MODE_EXEC, MODE_LINK):
            problems.append(f"the candidate holds {e.path} with mode {e.mode}, "
                            "which landing does not materialise")
        elif any(part in ("", ".", "..") or part.lower() == ".git"
                 for part in e.path.split("/")):
            problems.append(f"the candidate holds a path landing will not "
                            f"write: {e.path!r}")
    return problems


def read_blobs(repo: Path, oids: list[str]):
    """Yield the raw bytes of each blob in `oids`, in order: cat-file --batch,
    which applies no filter and no eol conversion."""
    proc = subprocess.Popen(("git", "-C", str(repo), "cat-file", "--batch"),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    assert proc.stdin and proc.stdout
    try:
        for oid in oids:
            proc.stdin.write(oid.encode() + b"\n")
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise SystemExit(f"integrate: cat-file {oid}: "
                                 f"{b' '.join(header).decode(errors='replace')}")
            size = int(header[2])
            data = proc.stdout.read(size)
            proc.stdout.read(1)
            yield data
    finally:
        proc.stdin.close()
        proc.stdout.close()
        proc.wait()


def materialise(repo: Path, tree_dir: Path, entries: list[Entry]) -> list[str]:
    """Write every entry into `tree_dir` from the object database.

    Regular and executable files get their blob bytes (created through the
    umask, as git does); a symlink gets its blob as the target. No checkout
    filter, eol conversion or hook is involved. A file is never written
    through a symlink or over an existing path, so two entries that collide
    on a case-insensitive filesystem are a problem rather than a silent
    overwrite.
    """
    problems = []
    for e, data in zip(entries, read_blobs(repo, [e.oid for e in entries])):
        path = tree_dir / e.path
        try:
            parent = tree_dir
            for part in e.path.split("/")[:-1]:
                parent = parent / part
                if parent.is_symlink():
                    raise OSError(f"{parent.relative_to(tree_dir)} is a "
                                  "symlink")
                parent.mkdir(exist_ok=True)
            if e.mode == MODE_LINK:
                os.symlink(os.fsdecode(data), path)
                continue
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                         | os.O_NOFOLLOW,
                         0o777 if e.mode == MODE_EXEC else 0o666)
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
        except OSError as exc:
            problems.append(f"{e.path} could not be written: {exc}")
    return problems


def _blob_id(algo: str, data: bytes) -> str:
    h = hashlib.new(algo)
    h.update(b"blob %d\0" % len(data))
    h.update(data)
    return h.hexdigest()


def disk_paths(tree_dir: Path) -> dict[str, os.stat_result]:
    """Every non-directory path under `tree_dir` (except its top-level .git
    file) with its lstat; a symlink is listed, never followed."""
    found = {}
    for dirpath, dirnames, filenames in os.walk(tree_dir):
        rel = Path(dirpath).relative_to(tree_dir)
        for name in list(dirnames):
            full = Path(dirpath) / name
            if full.is_symlink():
                dirnames.remove(name)
                filenames.append(name)
        for name in filenames:
            if rel == Path(".") and name == ".git":
                continue
            key = (rel / name).as_posix()
            found[key] = os.lstat(Path(dirpath) / name)
    return found


def checkout_problems(tree_dir: Path, commit: str, entries: list[Entry],
                      algo: str, *, untracked: bool) -> list[str]:
    """How the checkout at `tree_dir` differs from `commit`, whose tree
    holds `entries`.

    Compared on raw bytes with no filter: the path set, the file type, the
    mode (executable or not), the content and the symlink target, each
    against the candidate tree. HEAD and the checkout's own index are checked
    too. With `untracked`, any path the tree does not hold, ignored or not, is
    a difference as well: right after materialising there should be none.
    """
    def run(*args: str):
        return subprocess.run(("git", "-C", str(tree_dir)) + _FRESH + args,
                              capture_output=True, text=True)

    problems: list[str] = []
    head = run("rev-parse", "--verify", "HEAD")
    if head.returncode != 0:
        return [f"the checkout has no HEAD: {head.stderr.strip()}"]
    if head.stdout.strip() != commit:
        problems.append(f"the checkout's HEAD is {head.stdout.strip()[:12]}, "
                        f"not the candidate {commit[:12]}")
    staged = run("diff-index", "--cached", "--no-renames", "--name-status",
                 commit)
    if staged.returncode != 0:
        problems.append(f"the checkout's index cannot be read: "
                        f"{staged.stderr.strip()}")
    else:
        problems.extend(f"the checkout's index differs from the candidate: "
                        f"{line}" for line in staged.stdout.splitlines())

    on_disk = disk_paths(tree_dir)
    for e in entries:
        st = on_disk.pop(e.path, None)
        where = f"the checkout's {e.path}"
        if st is None:
            problems.append(f"{where} is missing")
            continue
        if e.mode == MODE_LINK:
            if not stat.S_ISLNK(st.st_mode):
                problems.append(f"{where} is not a symlink")
            elif _blob_id(algo, os.fsencode(os.readlink(tree_dir / e.path))
                          ) != e.oid:
                problems.append(f"{where} links somewhere other than the "
                                "candidate's target")
            continue
        if not stat.S_ISREG(st.st_mode):
            problems.append(f"{where} is not a regular file")
            continue
        mode = MODE_EXEC if st.st_mode & stat.S_IXUSR else MODE_FILE
        if mode != e.mode:
            problems.append(f"{where} has mode {mode}, not {e.mode}")
        with open(tree_dir / e.path, "rb") as fh:
            if _blob_id(algo, fh.read()) != e.oid:
                problems.append(f"{where} differs from the candidate's bytes")
    if untracked:
        problems.extend(f"the checkout holds a file the candidate does not: "
                        f"{path}" for path in sorted(on_disk))
    return problems


def _realpath(path: Path | str) -> str:
    return os.path.realpath(path)


def registered_worktrees(repo: Path) -> set[str] | None:
    """The real paths `git worktree list --porcelain` names, or None when it
    cannot be read."""
    result = subprocess.run(("git", "-C", str(repo), "worktree", "list",
                             "--porcelain", "-z"), capture_output=True)
    if result.returncode != 0:
        return None
    return {_realpath(os.fsdecode(field[len(b"worktree "):]))
            for field in result.stdout.split(b"\0")
            if field.startswith(b"worktree ")}


def _still_registered(repo: Path, path: str) -> bool | None:
    paths = registered_worktrees(repo)
    return None if paths is None else path in paths


def _admin_dir(repo: Path, tree_dir: Path) -> Path | None:
    """The checkout's own registration directory, read from its .git file,
    and only when it sits where `git worktree add` puts one."""
    dotgit = tree_dir / ".git"
    if not dotgit.is_file() or dotgit.is_symlink():
        return None
    text = dotgit.read_text(encoding="utf-8", errors="replace").strip()
    if not text.startswith("gitdir: "):
        return None
    admin = Path(_realpath(text[len("gitdir: "):]))
    common = git(repo, "rev-parse", "--git-common-dir").strip()
    worktrees = Path(_realpath(repo / common)) / "worktrees"
    return admin if admin.parent == worktrees else None


def remove_checkout(repo: Path, scratch: Path, tree_dir: Path) -> list[str]:
    """Remove the one worktree this landing created and its scratch directory,
    and show from `git worktree list --porcelain` that it is gone.

    `worktree remove` with force given twice removes it even when locked, and
    names only this path. If its registration is left anyway, that
    registration's own directory is deleted; no global `worktree prune` runs,
    so no other registration is touched. Every way this cannot be shown
    complete is returned as a problem.
    """
    real = _realpath(tree_dir)
    admin = _admin_dir(repo, tree_dir)
    removed = subprocess.run(("git", "-C", str(repo), "worktree", "remove",
                              "--force", "--force", str(tree_dir)),
                             capture_output=True, text=True)
    if admin is not None and _still_registered(repo, real) is not False:
        shutil.rmtree(admin, ignore_errors=True)
    shutil.rmtree(scratch, ignore_errors=True)
    problems = []
    if scratch.exists():
        problems.append(f"cleanup: the scratch directory {scratch} could not "
                        "be deleted")
    registered = _still_registered(repo, real)
    if registered is None:
        problems.append(f"cleanup: `git worktree list` could not be read, so "
                        f"the removal of {real} cannot be shown")
    elif registered:
        why = removed.stderr.strip() or f"remove exit {removed.returncode}"
        problems.append(f"cleanup: the temporary worktree {real} is still "
                        f"registered ({why})")
    return problems


def run_acceptance(repo: Path, commit: str, acceptance
                   ) -> tuple[list[dict], list[str]]:
    """Run every acceptance entry on `commit` in a temporary worktree.

    The worktree is added with --no-checkout, so no post-checkout hook runs;
    its files are materialised from the object database and its index is set
    to the candidate tree. Returns the runs and every way the checkout was
    not exactly the candidate: checked once it exists and again after each
    entry, so a run is only reported on files that are the candidate's from
    before it starts until after it ends. An acceptance command that rewrites
    a tracked file is refused as well: what it went on to check, and what any
    later entry checks, is not the tree that would land. On the first
    difference no further entry runs. Removing the worktree is part of the
    result: a removal that cannot be shown complete is a problem too.
    """
    scratch = Path(tempfile.mkdtemp(prefix="farm-candidate-"))
    tree_dir = scratch / "candidate"
    results: list[dict] = []
    try:
        problems = _accept(repo, commit, acceptance, tree_dir, results)
    except BaseException:
        for line in remove_checkout(repo, scratch, tree_dir):
            print(f"integrate: {line}", file=sys.stderr)
        raise
    return results, problems + remove_checkout(repo, scratch, tree_dir)


def ignored_shape_entries(tree_dir: Path) -> list[str]:
    """Create the drawn shape entries git ignores, empty, as a lane worktree has them.

    A fresh checkout holds no ignored entry, so check_repo_shape.py, which
    requires them on disk (d-ah-20261014-121625), failed on every candidate
    while it passed in the lane (f-ah-20261020-145435). Only ignored, absent
    entries are made; nothing tracked is touched.
    """
    spec = importlib.util.spec_from_file_location("farm_repo_shape", HERE.parents[1] / "scripts/check_repo_shape.py")
    shape = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = shape  # its dataclasses look themselves up there
    spec.loader.exec_module(shape)
    made = []
    for entry in shape.REQUIRED:
        relative = entry.rstrip("/")
        path = tree_dir / relative
        # A trailing slash lets a directory-only pattern such as `data/` match.
        if path.exists() or path.is_symlink() or not shape.is_ignored(tree_dir, entry):
            continue
        if entry.endswith("/"):
            path.mkdir(parents=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        made.append(entry)
    return made


def _accept(repo: Path, commit: str, acceptance, tree_dir: Path,
            results: list[dict]) -> list[str]:
    tree = git(repo, "rev-parse", f"{commit}^{{tree}}").strip()
    algo = git(repo, "rev-parse", "--show-object-format").strip()
    entries = tree_entries(repo, tree)
    problems = unsupported_entries(entries)
    if problems:
        return problems
    added = subprocess.run(
        ("git", "-C", str(repo), "worktree", "add", "--quiet", "--detach",
         "--no-checkout", str(tree_dir), commit), capture_output=True, text=True)
    if added.returncode != 0:
        return [f"the candidate could not be checked out: "
                f"{added.stderr.strip() or f'exit {added.returncode}'}"]
    problems = materialise(repo, tree_dir, entries)
    if problems:
        return [f"materialising: {p}" for p in problems]
    indexed = subprocess.run(("git", "-C", str(tree_dir)) + _FRESH
                             + ("read-tree", tree), capture_output=True,
                             text=True)
    if indexed.returncode != 0:
        return [f"the checkout's index could not be set to the candidate: "
                f"{indexed.stderr.strip()}"]
    problems = checkout_problems(tree_dir, commit, entries, algo,
                                 untracked=True)
    if problems:
        return [f"after checkout: {p}" for p in problems]
    ignored_shape_entries(tree_dir)
    for entry in acceptance:
        print(f"integrate: acceptance {entry.name} on the candidate: "
              f"{' '.join(entry.command)}", flush=True)
        started = _now()
        try:
            # A receipt from the lane must never replace execution on the
            # materialised merge, including in a nested harness/verify/run.sh.
            code = subprocess.run(entry.command, cwd=str(tree_dir), env={
                **os.environ, "HARNESS_VERIFY_FORCE": str(tree_dir.resolve())}).returncode
        except OSError as exc:
            print(f"integrate: acceptance {entry.name} could not start: {exc}",
                  file=sys.stderr)
            code = 127
        results.append({"name": entry.name, "argv": list(entry.command),
                        "exit": code, "started_at": started,
                        "finished_at": _now(), "cwd": str(tree_dir)})
        print(f"integrate: acceptance {entry.name} exit {code}", flush=True)
        problems = checkout_problems(tree_dir, commit, entries, algo,
                                     untracked=False)
        if problems:
            return [f"after acceptance {entry.name}: {p}" for p in problems]
    return []


def candidate_receipt_path(repo: Path, lane: str) -> Path:
    return repo / "_dev" / "farm" / "candidates" / f"{lane}.json"


def report_stale(repo: Path, landed: str, main: str) -> None:
    """Name every other open lane whose ready this landing has made stale.

    Only a lane that is ready, by the same six checks, can be stale-ready: a
    lane still failing them is not ready against any main, and a lane main
    already carries has nothing to land.
    """
    registry_mod = _load("registry")
    try:
        entries = registry_mod.open_lanes(registry_mod.registry_path(repo))
    except registry_mod.RegistryError:
        return
    for entry in entries:
        if entry.lane == landed:
            continue
        worktree = registry_mod.worktree_path(entry)
        result = subprocess.run(("git", "-C", str(worktree), "rev-parse", "HEAD"),
                                capture_output=True, text=True)
        if result.returncode != 0:
            continue
        head = result.stdout.strip()
        if is_landed(repo, main, head) or not is_stale(repo, main, head):
            continue
        issues, _ = gather_issues(repo, entry.lane)
        if not issues:
            print(f"integrate: {entry.lane} is now stale-ready against "
                  f"{main[:12]}; its landing will revalidate it")


def refuse(lane: str, issues: list[str]) -> int:
    print(f"integrate: refusing {lane} ── {len(issues)} check(s) failed:",
          file=sys.stderr)
    for line in issues:
        print(f"  {line}", file=sys.stderr)
    return EXIT_REFUSED


def already_landed(lane: str, head: str, main: str) -> int:
    print(f"integrate: {lane} passes every check at {head[:12]}, which main "
          f"{main[:12]} already carries; nothing to land")
    return EXIT_READY


def farm_landed(repo: Path, lane: str, head: str) -> bool:
    """Whether main carries this farm's own candidate for head, so a retry
    after an interrupted close still closes; a plain merge has nothing to land."""
    path = candidate_receipt_path(repo, lane)
    try:
        receipt = json.loads(path.read_text())
    except (OSError, ValueError):
        return False
    return (receipt.get("lane_head") == head and isinstance(receipt.get("commit"), str)
            and is_landed(repo, main_head(repo), receipt["commit"]))


def finish_landing(repo, lane, head, args, commit=None):
    registry = _load("registry")
    entry = registry.find(registry.registry_path(repo), lane)
    contract = _load("contract").load(repo / entry.contract)
    spec = _load("spec")
    if spec.enabled(repo):
        try:
            bound = spec.preflight(repo, contract, entry, head, args)
            if bound is None:
                if commit is None and not farm_landed(repo, lane, head):
                    return already_landed(lane, head, main_head(repo))
            else:
                if commit is None:
                    receipt = json.loads(candidate_receipt_path(repo, lane).read_text())
                    if receipt["lane_head"] != head:
                        raise ValueError("candidate receipt is for a different lane head")
                    commit = receipt["commit"]
                spec.finish(repo, contract, entry, commit, args)
        except (ValueError, OSError, KeyError) as exc:
            print(f"integrate: {lane} landed, but reconciliation is incomplete: {exc}; "
                  "rerun integration with the same owner input; change --outcome and --note "
                  "if the failure is the outcome's own (for example DONE's acceptance on main)", file=sys.stderr)
            return 7
    return close_landed(repo, lane)


MAIN_MOVES = 3


def land(repo: Path, lane: str, args=None) -> int:
    with integration_lock(repo) as holder:
        if holder is not None:
            print(f"integrate: another landing holds the integration lock "
                  f"({holder}); {lane} was not landed", file=sys.stderr)
            return EXIT_BUSY
        # Controller and queue commits do not take this lock, so main may move
        # while the candidate's acceptance runs (f-ah-20261024-193840).
        for _ in range(MAIN_MOVES):
            result = land_once(repo, lane, args)
            if result is not MAIN_MOVED:
                return result
            print(f"integrate: main moved while {lane}'s candidate was checked; "
                  f"rebuilding it on the new main", flush=True)
        return refuse(lane, [f"main moved {MAIN_MOVES} times during the landing"])


MAIN_MOVED = object()


def land_once(repo: Path, lane: str, args):
    issues, head = gather_issues(repo, lane)
    if issues:
        return refuse(lane, issues)
    assert head is not None
    registry_mod = _load("registry")
    entry = registry_mod.find(registry_mod.registry_path(repo), lane)
    contract = _load("contract").load(repo / entry.contract)
    try:
        spec = _load("spec")
        if args is not None and spec.binding(repo, contract, entry) is not None:
            if args.outcome is None:
                args.outcome = "DONE"
            if args.note is None:
                args.note = f"Landed {lane} at {head}"
        spec.preflight(repo, contract, entry, head, args)
    except (ValueError, OSError) as exc:
        return refuse(lane, [f"(h) {exc}"])
    main = main_head(repo)
    if is_landed(repo, main, head):
        if _load("spec").enabled(repo):
            return finish_landing(repo, lane, head, args)
        return already_landed(lane, head, main)
    stale = is_stale(repo, main, head)
    print(f"integrate: {lane} passes every check at {head[:12]}"
          + (f"; ready against an older main, revalidating on {main[:12]}"
             if stale else ""))

    try:
        built = build_candidate(repo, lane, main, head)
    except ValueError as exc:
        return refuse(lane, [str(exc)])
    if isinstance(built, str):
        return combine_refused(repo, lane, built, landing=True)
    tree, commit = built
    print(f"integrate: candidate {commit[:12]} (tree {tree[:12]}) = main "
          f"{main[:12]} + {lane} {head[:12]}", flush=True)

    registry_mod = _load("registry")
    contract = _load("contract").load(
        repo / registry_mod.find(registry_mod.registry_path(repo), lane).contract)
    receipts_mod = _load("receipts")
    try:
        earlier = earlier_acceptance(repo, lane, main, changed_paths(repo, main, commit))
    except (ValueError, OSError, KeyError) as exc:
        return refuse(lane, [f"earlier acceptance: {exc}"])
    acceptance = [*contract.acceptance, *earlier]
    results, integrity = run_acceptance(repo, commit, acceptance)
    path = candidate_receipt_path(repo, lane)
    receipts_mod.write_candidate(path, receipts_mod.candidate_receipt(
        lane, main, head, tree, commit, results, integrity))
    if integrity:
        print(f"integrate: candidate refused ── acceptance cannot be shown "
              f"to have run on exactly the candidate tree {tree[:12]} in a "
              f"checkout that is now gone:", file=sys.stderr)
        for line in integrity:
            print(f"  {line}", file=sys.stderr)
        print(f"integrate: main is unchanged at {main[:12]}; receipt "
              f"{path}", file=sys.stderr)
        return EXIT_CANDIDATE
    failed = [r["name"] for r in results if r["exit"] != 0]
    if failed:
        earlier_names = {a.name for a in earlier}
        earlier_failed = [name for name in failed if name in earlier_names]
        if earlier_failed:
            return combine_refused(repo, lane, "earlier acceptance failed: "
                                   + ", ".join(earlier_failed) + f"; receipt {path}", landing=True)
        print(f"integrate: candidate refused ── acceptance failed on the "
              f"merge of main and {lane}: {', '.join(failed)}; main is "
              f"unchanged at {main[:12]}; receipt {path}", file=sys.stderr)
        return EXIT_CANDIDATE

    # Re-read what was written and compare it with what is about to land,
    # so the attestation is minted from the receipt and not from memory.
    expected = [(a.name, a.command) for a in acceptance]
    problems = receipts_mod.check_candidate(
        path, expected, main_head(repo), head,
        git(repo, "rev-parse", f"{commit}^{{tree}}").strip())
    if problems:
        if main_head(repo) != main:
            return MAIN_MOVED
        return refuse(lane, [f"(g) {p}" for p in problems])

    attest = _load("attest")
    attest.mint(repo / "_dev" / "farm" / "attest", head, now=time.time())
    # --ff-only onto the candidate commit: main becomes exactly the commit
    # whose tree passed, and if main moved under us git refuses instead of
    # merging something nobody ran.
    result = subprocess.run(
        ("git", "-C", str(repo), "merge", "--ff-only", commit))
    if result.returncode != 0:
        return MAIN_MOVED if main_head(repo) != main else result.returncode
    landed = git(repo, "rev-parse", "HEAD^{tree}").strip()
    if landed != tree:
        print(f"integrate: main's tree {landed[:12]} is not the candidate "
              f"tree {tree[:12]} that passed", file=sys.stderr)
        return EXIT_REFUSED
    new_main = main_head(repo)
    print(f"integrate: landed {lane} as {new_main[:12]} (tree {tree[:12]})")
    finished = after_merge(repo, lane, head, args, new_main)
    report_stale(repo, lane, main_head(repo))
    return finished


def after_merge(repo: Path, lane: str, head: str, args, new_main: str) -> int:
    """Run the post-merge steps in a fresh process, from the merged files.

    The merge may have changed the farm's own modules, already loaded here
    (f-ah-20261020-145429). The caller keeps the integration lock.
    """
    sys.stdout.flush()
    return subprocess.run([sys.executable, str(HERE / "integrate.py"), *finish_argv(repo, lane, args),
                           "--finish-landed", f"{head}:{new_main}"]).returncode


def finish_argv(repo: Path, lane: str, args) -> list[str]:
    """The landing's own arguments, for its post-merge process."""
    argv = [lane, "--repo", str(repo)]
    for flag in ("owner_input", "outcome", "note", "target", "remainder_spec"):
        value = getattr(args, flag, None)
        if value is not None:
            argv += ["--" + flag.replace("_", "-"), value]
    if getattr(args, "owner_approved", False):
        argv.append("--owner-approved")
    return argv


def close_landed(repo: Path, lane: str) -> int:
    """A landed lane is closed here, not by whoever remembers to (d-ah-20261013-205244)."""
    target = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").strip()
    argv = [sys.executable, str(HERE / "close_lane.py"), lane, "--repo", str(repo),
            "--target", target]
    sys.stdout.flush()
    if subprocess.run(argv).returncode != 0:
        print(f"integrate: {lane} landed, but closing it did not finish; after "
              f"fixing the cause named above, run: {shlex.join(argv)}", file=sys.stderr)
        return EXIT_UNCLOSED
    return EXIT_READY


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--check-only", action="store_true",
                        help="report and stop; do not mint or merge")
    parser.add_argument("--owner-approved", action="store_true",
                        help="controller attests that the owner approved this landing")
    parser.add_argument("--owner-input", help="answered LANDING item in the Human Input Queue")
    parser.add_argument("--outcome", choices=("DONE", "REMAINDER", "CONSOLIDATE", "CONTINUE"))
    parser.add_argument("--note", help="controller's post-landing reconciliation evidence")
    parser.add_argument("--target", help="surviving row for CONSOLIDATE")
    parser.add_argument("--remainder-spec", help="derived Spec for REMAINDER or CONSOLIDATE")
    # Internal: land() runs the post-merge steps here, under its own lock.
    parser.add_argument("--finish-landed", metavar="LANE_HEAD:COMMIT", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    if args.finish_landed:
        head, commit = args.finish_landed.split(":", 1)
        return finish_landing(repo, args.lane, head, args, commit)

    if not args.check_only:
        result = land(repo, args.lane, args)
        if result == EXIT_READY:
            _trigger_controller(repo)
        return result

    issues, head = gather_issues(repo, args.lane)
    if issues:
        return refuse(args.lane, issues)
    assert head is not None
    main = main_head(repo)
    if is_landed(repo, main, head):
        return already_landed(args.lane, head, main)
    try:
        built = build_candidate(repo, args.lane, main, head)
    except ValueError as exc:
        return refuse(args.lane, [str(exc)])
    if isinstance(built, str):
        return combine_refused(repo, args.lane, built)
    _, commit = built
    try:
        earlier = earlier_acceptance(repo, args.lane, main, changed_paths(repo, main, commit))
        if earlier:
            results, integrity = run_acceptance(repo, commit, earlier)
            if integrity:
                return refuse(args.lane, integrity)
            failed = [r["name"] for r in results if r["exit"] != 0]
            if failed:
                return combine_refused(repo, args.lane, "earlier acceptance failed: " + ", ".join(failed))
    except (ValueError, OSError, KeyError) as exc:
        return refuse(args.lane, [f"earlier acceptance: {exc}"])
    if is_stale(repo, main, head):
        base = subprocess.run(("git", "-C", str(repo), "merge-base", main, head),
                              capture_output=True, text=True).stdout.strip()
        print(f"integrate: {args.lane} is stale-ready at {head[:12]}: its "
              f"receipts were taken against main {base[:12] or '?'}, and main is "
              f"now {main[:12]}; landing will re-run acceptance on the merge")
        return EXIT_STALE
    print(f"integrate: {args.lane} passes every check at {head[:12]}")
    return EXIT_READY


if __name__ == "__main__":
    sys.exit(main())

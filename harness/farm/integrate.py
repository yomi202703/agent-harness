#!/usr/bin/env python3
"""The one route by which lane work enters main.

Five checks, in order, and every failing one is printed rather than the first:
a report that stops at the first problem makes the caller run the gate once per
defect, which is how a gate becomes something people work around.

  a  the lane worktree is clean          nothing uncommitted is being claimed
  b  the contract still hashes to the    the anchor is the registry, written
     value recorded when the lane opened when the lane opened, not the file
  c  the diff touches no forbidden path
  e  the integration target is a commit  branch names move; commit ids do not
     object id
  f  every fix commit carries a test     the reproduction ships with the fix

Passing all five makes a lane ready against the main it was cut from, and only
that main. Before reporting ready or stale-ready, --check-only trial-merges
current main. A conflict sends the lane back to its worker to merge main and
resolve it.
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
exactly, such as a submodule, refuses the candidate. It runs the contract's
acceptance there, once, and writes a candidate receipt naming main, the lane
head and the candidate tree. The checkout is compared with the candidate tree on raw
bytes after it is written and after every acceptance entry, so acceptance
itself cannot make a run count for files that will not land. The worktree is
then removed, even when locked, and `git worktree list` must show it gone; a
removal that cannot be shown is a failure. Only a green candidate lands, and
main is then moved to that exact commit, so the tree that lands is the tree
that passed. The lane's
own commits are never rebased or rewritten.

Threat model (d-ah-20261011-105135): landing trusts its own code, the local
git executable and object database, and the account it runs as; an attacker
who can already run code as that account, by planting a hook for example, is
out of scope. The checks before and after each entry do not prove that
acceptance never saw a transient change to a tracked file while it ran.

Exit codes:
  0  ready (--check-only), or landed
  1  refused by the five checks, or the landing could not be verified
  3  stale-ready (--check-only): ready against an older main
  4  another landing holds the integration lock
  5  --check-only: the lane conflicts with main;
     landing: the candidate conflicts, holds an entry landing cannot materialise, fails
     acceptance, its checkout is not exactly the candidate tree, or that
     checkout cannot be shown removed; main is unchanged
  6  landed, but closing the lane (close_lane.py, which a landing runs
     itself) did not finish
  7  landed, but the controller's reconciliation was not recorded; rerun with
     the same owner input before closing the lane, with another outcome if
     the recorded one cannot hold
  8  --check-only: the configured remote's main could not be fetched or read;
     no verdict was reached and nothing changed
  9  with a configured remote main: the lane's PR is not merged yet

With a configured remote main, landing is the owner's merge of the lane's PR
on the configured service (GitHub or Bitbucket). The row's reconciliation
and the lane's close record are already in that PR: `publish_ready` builds them, at each push, into a record commit
whose only parent is the judged head (docs/specs/local-main-pr-only.md item
4). Run without --check-only, this script then finishes the lane: it
fast-forwards local main to the remote's main and removes the lane's worktree and
branch, committing nothing (item 6); when local main cannot fast-forward it
stops (exit 6) and changes nothing.

In a repository configured by `.agent-harness.json`, every judgement against
main uses the configured remote's main as fetched for that judgement
(docs/specs/main-sync.md); a failed fetch stops it, and nothing falls back to
the local branch. Without that setting, main is the local checkout's HEAD.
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
import re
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


def lane_own_files(repo: Path, lane: str, entry) -> list[str]:
    """The lane's contract and open record file, as repository paths."""
    records = _records()
    home = records.main_checkout(repo)
    own = [entry.contract]
    found = records.lane_open_record(home, lane)
    if found is not None:
        own.append(records.repo_path(home, found))
    return own


def own_file_issues(repo: Path, entry, head: str, own: list[str]) -> tuple[list[str], list[str]]:
    """(files left out of (c) and (f), issues): the lane's own files when the
    open commit on the lane branch added them, each one that differs at head
    from that commit an issue; nothing left out when no open commit exists."""
    added = git(repo, "log", "--format=%H", "--diff-filter=A",
                f"{entry.base_commit}..{head}", "--", own[-1]).split()
    if len(own) < 2 or not added:
        return [], []  # a lane opened before its files were committed on its branch
    opened = added[-1]
    issues = []
    for path in own:
        then = subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q", f"{opened}:{path}"),
                              capture_output=True, text=True).stdout.strip()
        now = subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q", f"{head}:{path}"),
                             capture_output=True, text=True).stdout.strip()
        if then != now:
            issues.append(f"{path}: the lane's own file differs at {head[:12]} from what its open "
                          f"commit {opened[:12]} wrote")
    return own, issues


def admission_file_issues(repo: Path, entry, contract, head: str) -> tuple[list[str], list[str]]:
    """(files left out of (c) and (f), issues) for a branch lane: the row
    state record and decision unit its admission commit added are the
    admission's, judged as the open record is against that commit; its Spec
    is the Spec check's (docs/specs/branch-lanes.md item 4)."""
    admitted = getattr(entry, "admitted", "")
    if not admitted:
        return [], []
    _records()
    import todo_v3
    files = [p for p in todo_v3.admission_files(repo, admitted) if p != contract.spec]
    issues = []
    for path in files:
        then = subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q", f"{admitted}:{path}"),
                              capture_output=True, text=True).stdout.strip()
        now = subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q", f"{head}:{path}"),
                             capture_output=True, text=True).stdout.strip()
        # A `.md` unit `migrate` turned into its `.json` file is unchanged
        # (docs/specs/decisions-json.md item 3).
        if then != now and not now and migrated_unit(repo, admitted, head, path):
            continue
        if then != now:
            issues.append(f"{path}: the admission's file differs at {head[:12]} from what its admission "
                          f"commit {admitted[:12]} wrote")
    return files, issues


def migrated_unit(repo: Path, admitted: str, head: str, path: str) -> bool:
    """Whether `path`, a `.md` decision unit the admission commit added, is
    held at `head` by the `.json` file of the same id that
    `new_decision.py migrate` makes of it (docs/specs/decisions-json.md
    item 3)."""
    pure = Path(path)
    if pure.suffix != ".md" or pure.parent.name != "units":
        return False
    def read(commit: str, name: str) -> str | None:
        done = subprocess.run(("git", "-C", str(repo), "show", f"{commit}:{name}"),
                              capture_output=True)
        return done.stdout.decode("utf-8") if not done.returncode else None
    then = read(admitted, path)
    now = read(head, pure.with_suffix(".json").as_posix())
    if then is None or now is None:
        return False
    _records()
    import new_decision
    return now == new_decision.markdown_to_json_text(then, pure.stem)


def _records():
    scripts = str(HERE.parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import records
    return records


def gather_issues(repo: Path, lane: str, main: str | None = None
                  ) -> tuple[list[str], str | None]:
    """Return (issues, head commit). Head is None when it could not be resolved.

    `main` is the main commit the caller judges against; when it is omitted in
    a configured repository, the remote's main is fetched here.
    """
    contract_mod = _load("contract")
    registry_mod = _load("registry")
    scope_mod = _load("scope")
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
    contract_path = _records().locate(repo, entry.contract)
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
    if main is None:
        config = repo_policy().settings(repo)
        main = fetch_main(repo, config) if config else 'refs/heads/main'
    joined = subprocess.run(("git", "-C", str(repo), "merge-base", head, main),
                            capture_output=True, text=True)
    if joined.returncode == 0 and _is_ancestor(repo, base, joined.stdout.strip()):
        base = joined.stdout.strip()

    # (c) the diff sits inside the contract. The lane's own contract and open
    # record, which open_lane.py committed on the lane branch, are the farm's,
    # not the worker's change: they are judged against the open commit
    # instead (local-main-pr-only item 4).
    own, own_issues = own_file_issues(repo, entry, head, lane_own_files(repo, lane, entry))
    admitted, admitted_issues = admission_file_issues(repo, entry, contract, head)
    own = [*own, *admitted]
    own_issues = [*own_issues, *admitted_issues]
    changed = [p for p in git(repo, "diff", "--name-only",
                              f"{base}..{head}").split("\n") if p and p not in own]
    issues.extend(f"(c) {line}" for line in own_issues)
    issues.extend(f"(c) {line}" for line in scope_mod.check_scope(
        changed, contract.forbidden_paths))
    try:
        _load("spec").check_lane(repo, lane, contract, entry)
    except (ValueError, OSError) as exc:
        issues.append(f"(c) Spec binding/scope: {exc}")

    # (f) every fix commit carries a test change
    issues.extend(f"(f) {line}" for line in fixgate_mod.check_fix_commits(
        [(sha, subject, [p for p in paths if p not in own])
         for sha, subject, paths in commits_with_paths(repo, base, head)], contract.test_paths))

    return issues, head


EXIT_READY = 0
EXIT_REFUSED = 1
EXIT_STALE = 3
EXIT_BUSY = 4
EXIT_CANDIDATE = 5
EXIT_UNCLOSED = 6
EXIT_FETCH = 8
EXIT_UNMERGED = 9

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

    The lane tree is the tree that would land exactly when main is already in
    the lane's history; otherwise the merge brings in commits the lane never ran.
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


def combine_refused(repo: Path, lane: str, detail: str, *, landing=False) -> int:
    print(f"integrate: {lane} cannot combine with main: {detail}; main is unchanged. "
          "The lane's worker merges current main into the lane, resolves the "
          "conflict, then runs the usual checks before another landing request.", file=sys.stderr)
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
    before = main_head(repo)
    os.environ[DEFER_ROW_MATERIAL] = "1"
    try:
        result = finish_landing_records(repo, lane, head, args, commit)
    finally:
        os.environ.pop(DEFER_ROW_MATERIAL, None)
    if result != 7:
        # The landed lane closes ordinarily first; then every row the
        # reconciliation ended on main leaves with its material
        # (docs/specs/work-placement.md item 3).
        material = _load("row_material")
        material.remove_rows(repo, material.ended_between(repo, before, main_head(repo)))
    return result


# While set, scripts/todo_v3.py `publish` leaves the removal of the rows it
# ends to the landing, which closes its own lane before removing them.
DEFER_ROW_MATERIAL = "AGENT_HARNESS_DEFER_ROW_MATERIAL"


def finish_landing_records(repo, lane, head, args, commit=None):
    registry = _load("registry")
    entry = registry.find(registry.registry_path(repo), lane)
    contract = _load("contract").load(_records().locate(repo, entry.contract))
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
    contract = _load("contract").load(_records().locate(repo, entry.contract))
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
    contract = _load("contract").load(_records().locate(
        repo, registry_mod.find(registry_mod.registry_path(repo), lane).contract))
    receipts_mod = _load("receipts")
    acceptance = contract.acceptance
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
        print(f"integrate: candidate refused ── acceptance failed on the "
              f"merge of main and {lane}: {', '.join(failed)}; main is "
              f"unchanged at {main[:12]}; receipt {path}", file=sys.stderr)
        return EXIT_CANDIDATE

    # Re-read what was written and compare it with what is about to land,
    # so what lands is checked from the receipt and not from memory.
    expected = [(a.name, a.command) for a in acceptance]
    problems = receipts_mod.check_candidate(
        path, expected, main_head(repo), head,
        git(repo, "rev-parse", f"{commit}^{{tree}}").strip())
    if problems:
        if main_head(repo) != main:
            return MAIN_MOVED
        return refuse(lane, [f"(g) {p}" for p in problems])

    # --ff-only onto the candidate commit: main becomes exactly the commit
    # whose tree passed, and if main moved under us git refuses instead of
    # merging something nobody ran.
    # The lane's contract and open record, which open_lane.py left untracked
    # in the main checkout and committed on the lane branch, come in with the
    # candidate; the equal untracked copies give way to them.
    problems, kept = clear_added_untracked(repo, main, commit)
    if problems:
        return refuse(lane, problems)
    result = subprocess.run(
        ("git", "-C", str(repo), "merge", "--ff-only", commit))
    if result.returncode != 0:
        restore_untracked(repo, kept)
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
    for flag in ("outcome", "note"):
        value = getattr(args, flag, None)
        if value is not None:
            argv += ["--" + flag.replace("_", "-"), value]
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


# PR landing uses the same candidate materialisation and acceptance runner as
# local integration. The service freezes only the head; post-merge verification is
# what detects the remaining base race. Never report that race as safely landed.
def repo_policy():
    scripts = str(HERE.parents[1] / 'scripts')
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import repo_policy as policy
    return policy


class GhError(ValueError):
    def __init__(self, message, stderr):
        super().__init__(message)
        self.stderr = stderr


def gh_json(repo, *argv):
    result = subprocess.run(['gh', *argv], cwd=repo, capture_output=True, text=True,
                            timeout=60)
    if result.returncode:
        raise GhError(f"gh {' '.join(argv)}: {result.stderr.strip()}", result.stderr)
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise ValueError('gh returned invalid JSON') from exc


GH_READ_DELAYS = (2, 5)


def gh_read(repo, *argv):
    # Only for read-only GET requests: a transient server error (5xx) is retried
    # a bounded number of times. A 4xx, any other failure and every write
    # (which goes through gh_json directly) fail at once.
    for delay in (*GH_READ_DELAYS, None):
        try:
            return gh_json(repo, *argv)
        except GhError as exc:
            if delay is None or not re.search(r'\bHTTP 5\d\d\b', exc.stderr):
                raise
        time.sleep(delay)


# One hosting interface, two services (docs/specs/bitbucket-landing.md item 2).
# Every pull request operation of the farm and scripts/land_records.py goes
# through `hosting(repo, config)`, and every PR comes back in one form
# (item 4): number, url, title, body, source/destination repository and
# branch, source commit, and state 'open', 'merged' or 'closed'.

def head_matches(pr, head):
    """Whether the PR's source commit is `head`; Bitbucket abbreviates it."""
    commit = pr.get('source_commit') or ''
    return bool(commit) and bool(head) and head.startswith(commit)


class GitHub:
    service = 'github'

    def __init__(self, repo, config):
        self.repo, self.config = repo, config
        self.repository = config['repository']

    @staticmethod
    def form(pr):
        return dict(number=pr['number'], url=pr['html_url'], title=pr.get('title'), body=pr.get('body'),
                    source_repository=pr['head']['repo']['full_name'], source_branch=pr['head']['ref'],
                    source_commit=pr['head']['sha'],
                    destination_repository=pr['base']['repo']['full_name'],
                    destination_branch=pr['base']['ref'],
                    state='merged' if pr.get('merged') else 'open' if pr['state'] == 'open' else 'closed')

    def open_prs(self, branch):
        prs = gh_read(self.repo, 'api', '--method', 'GET', f"repos/{self.repository}/pulls",
                      '-f', 'state=open', '-f', f"head={self.repository.split('/')[0]}:{branch}",
                      '-f', f"base={self.config['main_branch']}")
        return [self.form(pr) for pr in prs]

    def open_pr(self, branch, title, body):
        return self.form(gh_json(self.repo, 'api', f"repos/{self.repository}/pulls", '-f', f'title={title}',
                                 '-f', f'head={branch}', '-f', f"base={self.config['main_branch']}",
                                 '-f', f'body={body}'))

    def update_pr(self, number, title, body):
        gh_json(self.repo, 'api', '--method', 'PATCH', f"repos/{self.repository}/pulls/{number}",
                '-f', f'title={title}', '-f', f'body={body}')

    def read_pr(self, number):
        return self.form(gh_read(self.repo, 'api', f"repos/{self.repository}/pulls/{number}"))

    def merge_pr(self, number, head):
        # GitHub's own head guard: the merge is refused unless the head is `head`.
        gh_json(self.repo, 'api', '--method', 'PUT', f"repos/{self.repository}/pulls/{number}/merge",
                '-f', 'merge_method=merge', '-f', f'sha={head}')

    def close_pr(self, number):
        gh_json(self.repo, 'api', '--method', 'PATCH', f"repos/{self.repository}/pulls/{number}",
                '-f', 'state=closed')

    def attach_status(self, commit, branch, description):
        gh_json(self.repo, 'api', f"repos/{self.repository}/statuses/{commit}", '-f', 'state=success',
                '-f', 'context=farm/acceptance', '-f', f'description={description}')


class BitbucketError(GhError):
    """A failed Bitbucket Cloud REST API request; `stderr` carries `HTTP NNN`."""


BITBUCKET_API = 'https://api.bitbucket.org/2.0'
BITBUCKET_KEYCHAIN = 'agent-harness-bitbucket'


def bitbucket_credential():
    """The Atlassian account email and API token of the login Keychain item
    `agent-harness-bitbucket` (item 3); the token never leaves this process."""
    found = subprocess.run(['security', 'find-generic-password', '-s', BITBUCKET_KEYCHAIN],
                           capture_output=True, text=True, timeout=30)
    account = re.search(r'"acct"<blob>="([^"]*)"', found.stdout)
    token = subprocess.run(['security', 'find-generic-password', '-s', BITBUCKET_KEYCHAIN, '-w'],
                           capture_output=True, text=True, timeout=30)
    if found.returncode or token.returncode or not account or not token.stdout.strip():
        raise ValueError(f'the Keychain item {BITBUCKET_KEYCHAIN} (account: Atlassian email, '
                         'password: API token) could not be read')
    return account.group(1), token.stdout.strip()


class Bitbucket:
    service = 'bitbucket'

    def __init__(self, repo, config):
        self.repo, self.config = repo, config
        self.repository = config['repository']
        self._credential = None

    def request(self, method, path, body=None, query=None):
        import base64
        import urllib.error
        import urllib.parse
        import urllib.request
        if self._credential is None:
            self._credential = bitbucket_credential()
        url = path if path.startswith('https://') else (
            f"{BITBUCKET_API}/repositories/{self.repository}/{path}"
            + (('?' + urllib.parse.urlencode(query)) if query else ''))
        auth = base64.b64encode(':'.join(self._credential).encode()).decode()
        request = urllib.request.Request(
            url, method=method, data=None if body is None else json.dumps(body).encode(),
            headers={'Authorization': 'Basic ' + auth, 'Accept': 'application/json',
                     **({'Content-Type': 'application/json'} if body is not None else {})})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors='replace')[:400]
            message = f'HTTP {exc.code}: {detail}'
            raise BitbucketError(f'bitbucket {method} {url.split("?")[0]}: {message}', message) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise BitbucketError(f'bitbucket {method} {url.split("?")[0]}: {exc}', str(exc)) from exc
        try:
            return json.loads(raw) if raw.strip() else {}
        except ValueError as exc:
            raise ValueError('Bitbucket returned invalid JSON') from exc

    def read(self, path, query=None):
        # A read is retried on a server error (5xx) as gh_read retries; a 4xx,
        # any other failure and every write fail at once.
        for delay in (*GH_READ_DELAYS, None):
            try:
                return self.request('GET', path, query=query)
            except BitbucketError as exc:
                if delay is None or not re.search(r'\bHTTP 5\d\d\b', exc.stderr):
                    raise
            time.sleep(delay)

    @staticmethod
    def form(pr):
        source, destination = pr['source'], pr['destination']
        return dict(number=pr['id'], url=pr['links']['html']['href'], title=pr.get('title'),
                    body=pr.get('description'),
                    source_repository=source['repository']['full_name'],
                    source_branch=source['branch']['name'], source_commit=source['commit']['hash'],
                    destination_repository=destination['repository']['full_name'],
                    destination_branch=destination['branch']['name'],
                    state={'OPEN': 'open', 'MERGED': 'merged'}.get(pr['state'], 'closed'))

    def open_prs(self, branch):
        page = self.read('pullrequests', query={'state': 'OPEN', 'q': f'source.branch.name="{branch}"'})
        prs = list(page.get('values', []))
        while page.get('next'):
            page = self.read(page['next'])
            prs += page.get('values', [])
        return [pr for pr in map(self.form, prs)
                if pr['source_branch'] == branch and pr['destination_branch'] == self.config['main_branch']]

    def open_pr(self, branch, title, body):
        return self.form(self.request('POST', 'pullrequests', body=dict(
            title=title, description=body, source=dict(branch=dict(name=branch)),
            destination=dict(branch=dict(name=self.config['main_branch'])))))

    def update_pr(self, number, title, body):
        self.request('PUT', f'pullrequests/{number}', body=dict(title=title, description=body))

    def read_pr(self, number):
        return self.form(self.read(f'pullrequests/{number}'))

    def merge_pr(self, number, head):
        # Bitbucket's merge takes no expected head: read the PR and merge only
        # when its source commit is the head that was pushed (item 5).
        if not head_matches(self.read_pr(number), head):
            raise ValueError(f'PR #{number} source commit is not the published head {head[:12]}; not merged')
        self.request('POST', f'pullrequests/{number}/merge', body=dict(merge_strategy='merge_commit'))

    def close_pr(self, number):
        self.request('POST', f'pullrequests/{number}/decline')

    def attach_status(self, commit, branch, description):
        # The refname, the PR's source branch, links the status to the PR.
        workspace, slug = self.repository.split('/')
        self.request('POST', f'commit/{commit}/statuses/build', body=dict(
            state='SUCCESSFUL', key='farm-acceptance', name='farm/acceptance', refname=branch,
            description=description, url=f'https://bitbucket.org/{workspace}/{slug}/branch/{branch}'))


def hosting(repo, config):
    """The hosting interface of the configured `service`."""
    return {'github': GitHub, 'bitbucket': Bitbucket}[config['service']](repo, config)


def pr_read(repo, config, number):
    return hosting(repo, config).read_pr(number)


def pr_identity(pr, config, lane, head, number):
    try:
        if (pr['number'] != int(number) or pr['destination_repository'] != config['repository']
                or pr['destination_branch'] != config['main_branch']
                or pr['source_repository'] != config['repository']
                or pr['source_branch'] != f'lane/{lane}' or not head_matches(pr, head)):
            raise ValueError('PR repository, lane, base or approved head differs')
        if pr['state'] == 'closed':
            raise ValueError('PR is closed without merge; not landed')
    except (KeyError, TypeError) as exc:
        raise ValueError('PR identity cannot be established') from exc


class FetchFailed(SystemExit):
    """The configured remote's main could not be fetched or read."""


def fetch_main(repo, config):
    # A SystemExit subclass, so every caller that stops on a failed git call
    # stops here too; --check-only tells it apart by type (EXIT_FETCH).
    try:
        return _fetch_main(repo, config)
    except SystemExit as exc:
        raise FetchFailed(f"integrate: cannot fetch {config['remote']}'s "
                          f"{config['main_branch']}: {exc}") from exc


def _fetch_main(repo, config):
    git(repo, 'fetch', '--no-tags', config['remote'],
        f"+refs/heads/{config['main_branch']}:refs/remotes/{config['remote']}/{config['main_branch']}")
    return git(repo, 'rev-parse', f"refs/remotes/{config['remote']}/{config['main_branch']}").strip()


def remote_main(repo, config):
    output = git(repo, 'ls-remote', '--exit-code', config['remote'],
                 'refs/heads/' + config['main_branch']).split()
    if len(output) != 2:
        raise ValueError('remote main could not be read')
    return output[0]


def pr_journal(repo, lane):
    if not re_lane(lane):
        raise ValueError('invalid lane name')
    return repo_policy().common_dir(repo) / 'agent-harness-pr' / (lane + '.json')


def re_lane(lane):
    return re.fullmatch(r'[a-z0-9]+(?:[-.][a-z0-9]+)*', lane)


def save_pr_journal(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    os.replace(temporary, path)


def clear_added_untracked(repo, current, target):
    """Remove each untracked file of the main checkout that `current..target`
    adds with the same content, so a fast-forward can put the committed file
    in its place (local-main-pr-only item 6). Returns (problems, kept): on any
    differing file nothing is removed; `kept` lets a failed merge restore them.
    """
    added = [p for p in git(repo, "diff", "--name-only", "-z", "--diff-filter=A",
                            current, target).split("\0") if p]
    present = [p for p in added if (repo / p).is_file() and not (repo / p).is_symlink()]
    equal, differing = [], []
    if present:
        local = subprocess.run(("git", "-C", str(repo), "hash-object", "--no-filters", "--stdin-paths"),
                               input="".join(f"{p}\n" for p in present), capture_output=True,
                               text=True, check=True).stdout.split()
        listed = {}
        for entry in git(repo, "ls-tree", "-z", target, "--", *present).split("\0"):
            if entry:
                meta, name = entry.split("\t", 1)
                listed[name] = meta.split()[2]
        for path, blob in zip(present, local):
            (equal if listed.get(path) == blob else differing).append(path)
    if differing:
        return [f"{path}: untracked in the main checkout and different from the file "
                f"{target[:12]} adds; nothing was changed" for path in differing], {}
    kept = {path: (repo / path).read_bytes() for path in equal}
    for path in equal:
        (repo / path).unlink()
    return [], kept


def restore_untracked(repo, kept):
    for path, data in kept.items():
        if not (repo / path).exists():
            (repo / path).write_bytes(data)


def fast_forward_remote(repo, remote):
    """Fast-forward local main to `remote` (local-main-pr-only item 6).

    A record file the fast-forward adds may already be in the main checkout,
    untracked, because it was written there; one with the same content is
    removed first so the committed file takes its place. Returns the
    problems; on any, nothing is changed.
    """
    branch = subprocess.run(("git", "-C", str(repo), "symbolic-ref", "-q", "HEAD"),
                            capture_output=True, text=True).stdout.strip()
    if branch != repo_policy().main_ref(repo):
        return [f"{repo} is not on main ({branch or 'detached'}); local main was not fast-forwarded"]
    current = main_head(repo)
    if current == remote:
        return []
    if not _is_ancestor(repo, current, remote):
        return [f"local main {current[:12]} cannot fast-forward to {remote[:12]}: it holds "
                "commits the configured remote's main lacks; nothing was changed"]
    problems, kept = clear_added_untracked(repo, current, remote)
    if problems:
        return problems
    result = subprocess.run(("git", "-C", str(repo), "merge", "--ff-only", "-q", remote),
                            capture_output=True, text=True)
    if result.returncode:
        restore_untracked(repo, kept)
        return [f"git merge --ff-only {remote[:12]}: {(result.stderr or result.stdout).strip()}"]
    return []


def closed_by(repo, old, new):
    """Lanes whose close record the commits old..new brought in."""
    records = _records()
    lanes = []
    for path in git(repo, "diff", "--name-only", "-z", "--diff-filter=A", old, new,
                    "--", records.LANES_CLOSED).split("\0"):
        if path:
            lane = json.loads(git(repo, "show", f"{new}:{path}")).get("lane")
            if isinstance(lane, str) and lane not in lanes:
                lanes.append(lane)
    return lanes


def remove_closed(repo, lanes):
    """Remove the worktree and branch of each closed lane still holding them,
    committing nothing (`close_lane.py --after-merge`); returns the failures."""
    registry = _load("registry")
    tree = registry.registry_path(repo)
    failed = []
    for lane in lanes:
        try:
            entry = registry.find(tree, lane)
        except registry.RegistryError:
            continue
        branch = subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q",
                                 f"refs/heads/lane/{lane}"), capture_output=True).returncode == 0
        if not entry.closed_at or not (branch or registry.worktree_path(entry).exists()):
            continue
        argv = [sys.executable, str(HERE / "close_lane.py"), lane, "--repo", str(repo), "--after-merge",
                "--target", repo_policy().main_ref(repo).removeprefix("refs/heads/")]
        sys.stdout.flush()
        if subprocess.run(argv).returncode:
            failed.append(f"{lane}: {shlex.join(argv)}")
    return failed


def follow_remote(repo, config, also=()):
    """Fetch the configured remote's main, fast-forward local main to it and remove the lanes
    it closed; returns the problems (local-main-pr-only item 6).

    What arrived is read from the commit this last brought local main to
    (`MAIN_FOLLOWED`), not from local main's head before this fast-forward, so
    commits a hand-run `git pull` brought in are handled here too
    (docs/specs/row-end.md item 3)."""
    remote = fetch_main(repo, config)
    old = followed_base(repo) or main_head(repo)
    problems = fast_forward_remote(repo, remote)
    if problems:
        return problems
    lanes = closed_by(repo, old, remote)
    # A removal that failed on an earlier pass is retried: a lane whose branch
    # main already holds and whose close record main carries is left with
    # nothing to keep. A close record still untracked in the main checkout
    # waits for the fast-forward that brings it in.
    merged = set(git(repo, 'for-each-ref', '--merged', remote, '--format=%(refname:lstrip=3)',
                     'refs/heads/lane/').split())
    retry = [lane for lane in committed_closed(repo, remote) if lane in merged]
    problems = remove_closed(repo, list(dict.fromkeys([*lanes, *also, *retry])))
    # Every row whose ending state record this fast-forward brought in leaves
    # with its material (docs/specs/work-placement.md item 3); what is kept is
    # reported and retried by the controller, not a problem of the follow.
    material = _load("row_material")
    material.remove_rows(repo, material.ended_between(repo, old, remote))
    record_followed(repo, remote)
    return problems


MAIN_FOLLOWED = Path("_dev/farm/controller/main-followed")


def followed_base(repo):
    """The commit `follow_remote` last brought local main to, or "" when none is
    recorded (docs/specs/row-end.md item 3).

    Commits that reached local main another way since (a hand-run `git pull`,
    `scripts/open_session.py close`) are handled from it, as if this call had
    made their fast-forward.
    """
    try:
        named = (Path(repo) / MAIN_FOLLOWED).read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    found = subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q",
                            f"{named}^{{commit}}"), capture_output=True, text=True)
    return found.stdout.strip() if named and not found.returncode else ""


def record_followed(repo, commit):
    path = Path(repo) / MAIN_FOLLOWED
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(commit + "\n", encoding="utf-8")
    os.replace(temporary, path)


def committed_closed(repo, rev):
    """Lanes whose close record is committed at rev."""
    out = []
    for path in git(repo, "ls-tree", "-r", "-z", "--name-only", rev, "--",
                    _records().LANES_CLOSED).split("\0"):
        if not path:
            continue
        try:
            lane = json.loads((Path(repo) / path).read_text(encoding="utf-8")).get("lane")
        except (OSError, ValueError):
            lane = json.loads(git(repo, "show", f"{rev}:{path}")).get("lane")
        if isinstance(lane, str):
            out.append(lane)
    return out


def yolo_row(repo, lane):
    """True when the lane's row is a yolo row on main, or on its branch lane's branch."""
    registry = _load('registry')
    row_id = getattr(registry.find(registry.registry_path(repo), lane), 'row_id', '')
    # A branch lane's row is its branch's until it lands (docs/specs/branch-lanes.md item 5).
    return bool(row_id) and any(r['id'] == row_id and r.get('yolo') is True
                                for r in _records().current_rows(_row_tree(repo, row_id)))


def _row_tree(repo, row_id):
    """The tree a lane's row is read from: todo_v3 `row_tree`."""
    _records()
    import todo_v3
    return todo_v3.row_tree(Path(repo), row_id)


def finish_merged(repo, lane, args):
    """Finish a lane whose PR the owner merged on the configured service:
    fast-forward local main to the configured remote's main and remove the
    lane, committing nothing."""
    try:
        config = repo_policy().settings(repo, required=True)
        host = hosting(repo, config)
        journal = json.loads(pr_journal(repo, lane).read_text())
        number = journal['number']
        pushed = journal.get('pr_head', journal.get('head'))
        pr = host.read_pr(number)
        # The PR head must be the record commit this farm pushed.
        pr_identity(pr, config, lane, pushed, number)
        if pr['state'] != 'merged' and yolo_row(repo, lane):
            # A yolo row's lane needs no owner merge (todo_v3 YOLO_WORD): the
            # farm merges the PR at the head it published and judged.
            host.merge_pr(number, pushed)
            pr = host.read_pr(number)
        if pr['state'] != 'merged':
            print(f"integrate: PR #{number} for {lane} is not merged; the owner merges it on "
                  f"{config['service']}", file=sys.stderr)
            return EXIT_UNMERGED
        problems = follow_remote(repo, config, also=[lane])
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, SystemExit) as exc:
        print(f'integrate: {lane} was not finished: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    if problems:
        print(f'integrate: {lane} was not finished:', file=sys.stderr)
        for line in problems:
            print(f'  {line}', file=sys.stderr)
        return EXIT_UNCLOSED
    print(f"integrate: {lane} PR #{number} merged; local main is at {config['remote']}'s "
          f"{config['main_branch']} and the lane is removed")
    return EXIT_READY




def choose_outcome(repo, lane, args):
    """Reconcile an unmerged lane's PR with the controller's outcome.

    The reconciliation is in the record commit, built at the push
    (local-main-pr-only item 4), so the given outcome is kept in the PR
    journal and the record commit is rebuilt and pushed with it.
    """
    try:
        config = repo_policy().settings(repo, required=True)
        path = pr_journal(repo, lane)
        journal = json.loads(path.read_text())
        pr = pr_read(repo, config, journal['number'])
        if pr['state'] != 'open':
            print(f"integrate: PR #{journal['number']} for {lane} is no longer open; its record "
                  f"commit already holds its reconciliation", file=sys.stderr)
            return EXIT_REFUSED
        record = json.loads(Path(journal['record']).read_text())
        chosen = {flag: getattr(args, flag) for flag in ('outcome', 'note')
                  if getattr(args, flag, None) is not None}
        save_pr_journal(path, {**journal, 'outcome': chosen})
        publish_ready(repo, lane, record)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f'integrate: {lane}: the outcome was not published: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    print(f"integrate: {lane} PR #{journal['number']} now reconciles {chosen.get('outcome', 'DONE')}")
    return EXIT_READY


def publication_ready(repo, config, head):
    # The exceptional initial publish is the owner's operation. Its proof is
    # Git metadata, not a second policy file and not a standing force exception.
    # The lane's own reachable history is scanned before its push, so a lane
    # branched before the confirmed tip needs no ancestry here.
    policy = repo_policy()
    baseline = policy.git(repo, 'config', '--local', '--get',
                          'agent-harness.publicationBase', check=False).stdout.decode().strip()
    if not baseline or policy.git(repo, 'cat-file', '-e', baseline + '^{commit}', check=False).returncode:
        raise ValueError('Phase 0 is not confirmed; owner must rewrite/scan/publish history, '
                         'then run repo_policy.py confirm-publication with all published refs')


def _shared_pr_record(value):
    if isinstance(value, dict):
        return {k: _shared_pr_record(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_shared_pr_record(v) for v in value]
    if isinstance(value, str):
        return value.replace(str(Path.home()) + '/', '~/')
    return value


def pr_title(lane, contract):
    """A lane PR's title: the Spec's file stem and the lane id (pr-format)."""
    return f'{Path(contract.spec).stem} ({lane})' if contract.spec else lane


def pr_body(repo, lane, entry, contract, record, head, config):
    """A lane PR's body under the three headings every PR carries (pr-format):
    What, Check, Left out; the hosting service itself shows the changed files."""
    def section(title, lines):
        return f'## {title}\n\n' + '\n'.join(lines)
    findings = [f.get('finding', '') if isinstance(f, dict) else str(f) for f in record.get('findings', [])]
    parts = [
        section('What', [f'Row `{contract.row_id}`; Spec `{contract.spec}`.']),
        section('Check', [
            f'Reviewer verdict: {record["verdict"]} (review summary: {record.get("review_verdict")}).',
            f'Acceptance at `{head}`: '
            f'{json.dumps(_shared_pr_record(record["acceptance"]), ensure_ascii=False)}',
            # The reviewer's own diffstat counts every round, reverted work
            # included (lane 171848-1); the checks are stated as recorded.
            f'Checks: {json.dumps(_shared_pr_record(record.get("checks", [])), ensure_ascii=False)}']),
        # The source is the round's findings alone; an empty list says that,
        # not that no record anywhere states a limitation.
        section('Left out', [f'- {f}' for f in findings]
                or ["The round's record holds no finding left unfixed."]),
    ]
    return _shared_pr_record('\n\n'.join(parts))


def publish_ready(repo, lane, record):
    """L1-L3: publish the checked head as a PR.

    A failed git or hosting call is a ValueError too: the lane stays unpublished
    and the caller's retry resumes here.
    """
    try:
        return _publish_ready(repo, lane, record)
    except (SystemExit, subprocess.SubprocessError) as exc:
        raise ValueError(f'PR readiness stopped: {exc}') from exc


def lane_input_files(home, lane):
    """The lane's escalations and their answers and withdrawals in the main
    checkout, as repository paths; they go into the lane's PR (item 4)."""
    records = _records()
    items = {r.get("id") for _, r in records.listing(home, records.INPUT_ITEMS) if r.get("lane") == lane}
    found = []
    for directory, field in ((records.INPUT_ITEMS, "id"), (records.INPUT_ANSWERS, "input"),
                             (records.INPUT_WITHDRAWALS, "input")):
        found += [f"{directory}/{identity}.json" for identity, r in records.listing(home, directory)
                  if r.get(field) in items]
    return found


def record_commit(repo, lane, entry, contract, head, remote, outcome):
    """Build the lane's record commit, whose only parent is the judged head
    (local-main-pr-only item 4); returns its id.

    It is built in a temporary detached checkout of the judged head, which is
    removed afterwards, so neither the main checkout nor the lane's worktree
    changes. The records and Specs the remote's main added or modified, where the
    judged head left them as they were at its base, are put there for
    `preflight` to judge the outcome against, and left out of the commit
    unless `finish` edits them there.
    The repository's common check runs at the record commit, with those
    records and Specs of the remote's main beside it as the merge has them; when it fails,
    a ValueError names it and nothing is pushed.
    """
    records = _records()
    spec = _load("spec")
    registry = _load("registry")
    home = records.main_checkout(repo)
    scratch = Path(tempfile.mkdtemp(prefix=f"farm-records-{lane}-"))
    tree = scratch / "tree"
    git(repo, "worktree", "add", "--detach", "-q", str(tree), head)
    try:
        # What the remote's main added or modified since the lane's base, where
        # the lane left the path as it was; restored after the judgement.
        base = git(repo, "merge-base", head, remote).strip()
        def changed(tip):
            return {p for p in git(repo, "diff", "--name-only", "-z", "--diff-filter=AM", base, tip,
                                   "--", *records.ALL_DIRS, "docs/specs").split("\0") if p}
        overlay = {}
        for path in sorted(changed(remote) - changed(head)):
            shown = subprocess.run(("git", "-C", str(repo), "show", f"{remote}:{path}"),
                                   capture_output=True, check=True).stdout
            overlay[path] = ((tree / path).read_bytes() if (tree / path).exists() else None, shown)
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_bytes(shown)
        for path in lane_input_files(home, lane):
            if not (tree / path).exists():
                (tree / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(records.locate(home, path), tree / path)
        if spec.binding(tree, contract, entry) is not None:
            spec.preflight(tree, contract, entry, head, outcome, judged=head)
            spec.finish(tree, contract, entry, head, outcome, lane=lane)
        registry.close(tree, lane, _now())
        # A path `finish` edited keeps its edit: that edit is the record
        # commit's tree (item 4); one it left as the remote's main has it goes back.
        kept_out = {}
        for path, (original, shown) in overlay.items():
            if (tree / path).exists() and (tree / path).read_bytes() != shown:
                continue
            kept_out[path] = shown
            if original is None:
                (tree / path).unlink(missing_ok=True)
            else:
                (tree / path).write_bytes(original)
        # Only records and Spec edits: acceptance run there leaves other files.
        git(tree, "add", "-A", "--", *[d for d in records.ALL_DIRS if (tree / d).exists()], "docs/specs")
        written = git(tree, "write-tree").strip()
        commit = git(repo, "commit-tree", written, "-p", head,
                     "-m", f"farm: records of lane {lane} at {head}").strip()
        git(tree, "checkout", "-q", "--detach", commit)
        # The check sees the record commit beside what the remote's main added, as
        # the merge does: a state record `finish` wrote for a row only the remote's
        # main has (a relinked dependant) stands with that row's records and
        # Spec, which the commit itself does not carry.
        for path, shown in kept_out.items():
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_bytes(shown)
        # The tree's own check: its `.agent-harness-check`, else the common
        # check (docs/specs/farm-any-repo.md item 5).
        _records()
        import todo_v3
        command = todo_v3.check_command(tree)
        checked = subprocess.run(command, shell=True, cwd=tree, capture_output=True, text=True)
        if checked.returncode:
            tail = "\n".join((checked.stdout + checked.stderr).strip().splitlines()[-20:])
            raise ValueError(f"the check `{command}` fails at the record commit {commit[:12]}; "
                             f"nothing is pushed:\n{tail}")
        return commit
    finally:
        subprocess.run(("git", "-C", str(repo), "worktree", "remove", "--force", str(tree)),
                       capture_output=True)
        shutil.rmtree(scratch, ignore_errors=True)


def _publish_ready(repo, lane, record):
    policy = repo_policy()
    config = policy.settings(repo, required=True)
    head = record['judged_commit']
    if (record.get('verdict') != 'ok' or record.get('review_verdict') != 'ok' or not record.get('done')
            or not record.get('acceptance', {}).get('passed')
            or record['acceptance'].get('commit') != head):
        raise ValueError('PR readiness requires reviewer ok and passing acceptance at the judged head')
    issues, actual = gather_issues(repo, lane)
    if issues or actual != head:
        raise ValueError(f'lane is not ready at the checked head: {issues}')
    checked = main([lane, '--repo', str(repo), '--check-only'])
    if checked == EXIT_CANDIDATE:
        # No PR: the round completes and the controller's own check-only
        # sends the lane back to rejoin main (docs/specs/controller.md item 3).
        return None
    if checked == EXIT_FETCH:
        raise ValueError(f"{config['remote']}'s {config['main_branch']} could not be fetched; "
                         'no PR is published')
    if checked != 0:
        raise ValueError('integrate --check-only must succeed against current main')
    publication_ready(repo, config, head)
    branch = f'lane/{lane}'
    if git(repo, 'rev-parse', 'refs/heads/' + branch).strip() != head:
        raise ValueError('lane branch moved after readiness checks')
    registry = _load('registry')
    entry = registry.find(registry.registry_path(repo), lane)
    contract = _load('contract').load(_records().locate(repo, entry.contract))
    path = pr_journal(repo, lane)
    old = json.loads(path.read_text()) if path.exists() else {}
    if old.get('lane') != lane:
        old = {}
    # The outcome the record commit reconciles: the controller's when given
    # (`integrate.sh LANE --outcome ...`, kept in the PR journal), otherwise
    # DONE with a note naming the lane and the judged head.
    chosen = old.get('outcome') or {}
    outcome = argparse.Namespace(
        outcome=chosen.get('outcome') or 'DONE',
        note=chosen.get('note') or f'Landed lane {lane} at judged head {head}')
    remote = fetch_main(repo, config)
    pr_head = record_commit(repo, lane, entry, contract, head, remote, outcome)
    combined = build_candidate(repo, lane, remote, pr_head)
    if isinstance(combined, str):
        # Nothing is pushed, but the controller's check-only and every
        # recheck trial-merge this record commit, not the bare judged head,
        # so the conflict sends the lane back (item 4). `pr_head` stays the
        # lease of the last push.
        save_pr_journal(path, {**old, 'lane': lane, 'trial': dict(judged=head, commit=pr_head)})
        combine_refused(repo, lane, combined)
        return None
    body = pr_body(repo, lane, entry, contract, record, head, config)
    title = pr_title(lane, contract)
    host = hosting(repo, config)
    prs = host.open_prs(branch)
    if len(prs) > 1:
        raise ValueError('multiple open PRs for the ready lane')
    pr = prs[0] if prs else None
    # The lease is the PR head this farm last pushed; a branch never pushed
    # must not exist on the configured remote yet.
    lease = old.get('pr_head', old.get('head', ''))
    policy.publication_scan(repo, [pr_head])
    git(repo, 'push', f'--force-with-lease=refs/heads/{branch}:{lease}', config['remote'],
        f'{pr_head}:refs/heads/{branch}')
    old.pop('trial', None)
    save_pr_journal(path, {**old, 'lane': lane, 'pr_head': pr_head, 'judged': head,
                           'record': record.get('paths', {}).get('record')})
    # Recheck the remote branch before attaching a result or opening the PR.
    if git(repo, 'ls-remote', '--exit-code', config['remote'], 'refs/heads/' + branch).split()[0] != pr_head:
        raise ValueError('pushed head differs from the record commit')
    host.attach_status(pr_head, branch, f'Farm review and acceptance passed at judged head {head[:12]}')
    if pr is None:
        pr = host.open_pr(branch, title, body)
    else:
        if pr.get('body') != body or pr.get('title') != title:
            host.update_pr(pr['number'], title, body)
        # Each publish pushes a new record commit, and the PR was read before
        # the push: read it back until the service shows the pushed head.
        for delay in (*GH_READ_DELAYS, None):
            pr = host.read_pr(pr['number'])
            if head_matches(pr, pr_head) or delay is None:
                break
            time.sleep(delay)
    pr_identity(pr, config, lane, pr_head, pr['number'])
    result = dict(lane=lane, repository=config['repository'], number=pr['number'],
                  head=pr_head, pr_head=pr_head, judged=head, url=pr['url'], stage='ready',
                  record=record.get('paths', {}).get('record'),
                  **({'outcome': chosen} if chosen else {}))
    # Retain the merge-attempt journal on an idempotent readiness retry.
    if old.get('head') == pr_head and old.get('number') == result['number']:
        result = {**old, **result}
    save_pr_journal(path, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--check-only", action="store_true",
                        help="report and stop; do not merge")
    parser.add_argument("--outcome", choices=("DONE", "CONTINUE"))
    parser.add_argument("--note", help="controller's post-landing reconciliation evidence")
    # Internal: land() runs the post-merge steps here, under its own lock.
    parser.add_argument("--finish-landed", metavar="LANE_HEAD:COMMIT", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    if args.finish_landed:
        head, commit = args.finish_landed.split(":", 1)
        return finish_landing(repo, args.lane, head, args, commit)

    try:
        policy = repo_policy()
        config = policy.settings(repo)
    except ValueError as exc:
        return refuse(args.lane, [str(exc)])
    if not args.check_only:
        if config:
            with integration_lock(repo) as holder:
                if holder is not None:
                    return EXIT_BUSY
                given = any(getattr(args, f) is not None
                            for f in ('outcome', 'note'))
                result = (choose_outcome if given else finish_merged)(repo, args.lane, args)
        else:
            result = land(repo, args.lane, args)
        if result == EXIT_READY:
            _trigger_controller(repo)
        return result

    try:
        # Fetched once, before any verdict, and used for every judgement below.
        main = fetch_main(repo, config) if config else main_head(repo)
    except FetchFailed as exc:
        print(f"{exc}; no verdict for {args.lane}", file=sys.stderr)
        return EXIT_FETCH
    issues, head = gather_issues(repo, args.lane, main=main if config else None)
    if issues:
        return refuse(args.lane, issues)
    assert head is not None
    if is_landed(repo, main, head):
        return already_landed(args.lane, head, main)
    # The PR head is the lane's record commit on the judged head, so the
    # trial merge is of that commit once it is pushed (item 4).
    target = head
    if config:
        try:
            journal = json.loads(pr_journal(repo, args.lane).read_text())
        except (OSError, ValueError):
            journal = {}
        trial = journal.get('trial') or {}
        if trial.get('judged') == head and trial.get('commit'):
            # The record commit last built at this head did not combine.
            target = trial['commit']
        elif journal.get('judged') == head and journal.get('pr_head'):
            target = journal['pr_head']
    try:
        built = build_candidate(repo, args.lane, main, target)
    except ValueError as exc:
        return refuse(args.lane, [str(exc)])
    if isinstance(built, str):
        return combine_refused(repo, args.lane, built)
    if config:
        print(f'integrate: {args.lane} {head} passes candidate checks against current main {main}')
        return EXIT_READY
    if is_stale(repo, main, head):
        base = subprocess.run(("git", "-C", str(repo), "merge-base", main, head),
                              capture_output=True, text=True).stdout.strip()
        print(f"integrate: {args.lane} is stale-ready at {head[:12]}: its "
              f"lane joined main at {base[:12] or '?'}, and main is "
              f"now {main[:12]}; landing will re-run acceptance on the merge")
        return EXIT_STALE
    print(f"integrate: {args.lane} passes every check at {head[:12]}")
    return EXIT_READY


if __name__ == "__main__":
    sys.exit(main())

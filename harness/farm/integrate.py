#!/usr/bin/env python3
"""The one route by which lane work enters main.

Six checks, in order, and every failing one is printed rather than the first:
a report that stops at the first problem makes the caller run the gate once per
defect, which is how a gate becomes something people work around.

  a  the lane worktree is clean          nothing uncommitted is being claimed
  b  the contract still hashes to the    the anchor is the registry, written
     value recorded when the lane opened when the lane opened, not the file
  c  the diff touches no forbidden path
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
  8  --check-only: the configured remote's main could not be fetched or read;
     no verdict was reached and nothing changed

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


def gather_issues(repo: Path, lane: str, main: str | None = None
                  ) -> tuple[list[str], str | None]:
    """Return (issues, head commit). Head is None when it could not be resolved.

    `main` is the main commit the caller judges against; when it is omitted in
    a configured repository, the remote's main is fetched here.
    """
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
    if main is None:
        config = repo_policy().settings(repo)
        main = fetch_main(repo, config) if config else 'refs/heads/main'
    joined = subprocess.run(("git", "-C", str(repo), "merge-base", head, main),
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
EXIT_FETCH = 8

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


def landed_lane(subject: str) -> str | None:
    """Lane named by a local integration or a GitHub PR merge subject."""
    if subject.startswith("Merge lane "):
        return subject.removeprefix("Merge lane ")
    # GitHub's default merge subject, or the PR title publish_ready() sets
    # when the repository uses titles for merge commits.
    match = (re.fullmatch(r"Merge pull request #\d+ from [^/\s]+/lane/(\S+)", subject)
             or re.fullmatch(r"Land lane (\S+) \(#\d+\)", subject))
    return match.group(1) if match else None


def earlier_acceptance(repo: Path, lane: str, main: str, changed) -> list:
    """Entries from overlapping farm landings after lane's original base.

    Integration passes candidate-vs-main paths; rejoin rounds pass the lane's
    three-dot diff when a conflicting candidate cannot yet be built. Main
    merged into a lane never moves its registry base or this history bound.
    """
    if not changed:
        return []
    registry = _load("registry")
    contract = _load("contract")

    def held(path: str) -> bool:
        return subprocess.run(("git", "-C", str(repo), "cat-file", "-t", f"{main}:{path}"),
                              capture_output=True, text=True).stdout.strip() == "blob"

    # A fetched remote main may hold registrations and contracts the local
    # checkout has not seen yet; read them from the judged main itself.
    with tempfile.TemporaryDirectory(prefix="earlier-acceptance-") as scratch:
        def at_main(path: str) -> Path:
            if not held(path):
                return repo / path
            copy = Path(scratch) / path
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_text(git(repo, "show", f"{main}:{path}"), encoding="utf-8")
            return copy

        entries = {e.lane: e for e in registry.read(registry.registry_path(repo))}
        relative = registry.registry_path(Path()).as_posix()
        if held(relative):
            entries.update({e.lane: e for e in registry.read(at_main(relative))})
        base = entries[lane].base_commit
        history = git(repo, "log", "--first-parent", "--merges", "--reverse",
                      "--format=%H %s", f"{base}..{main}")
        selected, seen = [], set()
        for line in history.splitlines():
            commit, subject = line.split(" ", 1)
            name = landed_lane(subject)
            if name is None or name == lane or name not in entries or name in seen:
                continue
            if not changed_paths(repo, f"{commit}^1", commit).intersection(changed):
                continue
            seen.add(name)
            landed = contract.load(at_main(entries[name].contract))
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
    try:
        policy = repo_policy()
        config = policy.settings(repo)
        if config:
            policy.evaluate(repo, main, commit, config)
    except ValueError as exc:
        return refuse(lane, [str(exc)])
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


# PR landing uses the same candidate materialisation and acceptance runner as
# local integration. GitHub freezes only the head; post-merge verification is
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


def pr_read(repo, config, number):
    return gh_read(repo, 'api', f"repos/{config['repository']}/pulls/{number}")


def pr_identity(pr, config, lane, head, number):
    try:
        if (pr['number'] != int(number) or pr['base']['repo']['full_name'] != config['repository']
                or pr['base']['ref'] != config['main_branch']
                or pr['head']['repo']['full_name'] != config['repository']
                or pr['head']['ref'] != f'lane/{lane}' or pr['head']['sha'] != head):
            raise ValueError('PR repository, lane, base or approved head differs')
        if not pr.get('merged') and pr['state'] != 'open':
            raise ValueError('PR is closed without merge; not landed')
    except (KeyError, TypeError) as exc:
        raise ValueError('PR identity cannot be established') from exc


def pr_status(repo, config, head):
    # Request the SHA-specific statuses, never the combined status. The API
    # lists newest first; an older success must not mask a newer failure.
    statuses = gh_read(repo, 'api', '--paginate', '--slurp',
                       f"repos/{config['repository']}/commits/{head}/statuses?per_page=100")
    if not isinstance(statuses, list):
        raise ValueError('invalid commit status response')
    flat = [s for page in statuses for s in (page if isinstance(page, list) else [page])]
    context = next((s for s in flat if s.get('context') == 'farm/acceptance'), None)
    if context and context.get('url') and not context['url'].endswith('/statuses/' + head):
        raise ValueError('commit status URL does not name approved head')
    if not context or context.get('state') != 'success' or context.get('sha', head) != head:
        raise ValueError(f'farm/acceptance is not success at approved head {head}')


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


def committed_landing(repo, args, lane, head, number, row):
    policy = repo_policy()
    items = policy.records(policy.blob(repo, 'HEAD', policy.HUMAN), policy.HUMAN)
    item = next((i for i in items if i['id'] == args.owner_input), None)
    if (not item or item['type'] != 'LANDING' or item['recipient'] != 'owner'
            or item['status'] != 'answered' or item.get('withdrawn')
            or row not in item['rows'] or head not in item['evidence']
            or not re.search(rf'\bPR #{number}(?![0-9])', item['decision'])
            or not _load('spec').approves(item.get('answer', ''), lane)):
        raise ValueError('committed owner input must affirm this LANDING PR and exact head')
    # Find the commit whose proposed file actually contains this answer, not
    # merely HEAD (which a retry may already have fast-forwarded).
    for commit in git(repo, 'rev-list', 'HEAD', '--', policy.HUMAN).splitlines():
        records = policy.records(policy.blob(repo, commit, policy.HUMAN), policy.HUMAN)
        if any(i == item for i in records):
            answer_commit = commit
        else:
            break
    return item, answer_commit


def fast_forward_remote(repo, remote):
    # The tip comes from the configured remote's tracking ref, which hookcheck
    # does not treat as a local integration.
    git(repo, 'merge', '--ff-only', remote)


def publish_answer(repo, config, answer_commit, merged=False):
    """Publish the answer; on merged recovery, local main stays behind until verified."""
    policy = repo_policy()
    branch = git(repo, 'symbolic-ref', '--quiet', '--short', 'HEAD').strip()
    # Untracked drafts touch neither the fast-forward push nor the record.
    if branch != config['main_branch'] or git(repo, 'status', '--porcelain', '--untracked-files=no').strip():
        raise ValueError('publish-answer: configured local main must be clean')
    local = main_head(repo)
    remote = fetch_main(repo, config)
    if _is_ancestor(repo, remote, local):
        # Re-evaluate bypassed commits too; an ordinary push still runs both
        # the policy hook and the leak scan.
        updates = f"refs/heads/{branch} {local} refs/heads/{branch} {remote}\n"
        policy.push_updates(repo, config, updates, config['remote'])
        if local != remote:
            # The installed pre-push hook scans the pushed history itself; scan
            # here only when that hook cannot be confirmed, so the publication
            # scan runs once per push either way (d-ah-20261108-052025 narrows it).
            try:
                policy.wiring(repo)
            except policy.PolicyError:
                policy.publication_scan(repo, [local])
            git(repo, 'push', config['remote'], f'{local}:refs/heads/{branch}')
    elif _is_ancestor(repo, local, remote) and (answer_commit is None or _is_ancestor(repo, answer_commit, remote)):
        if merged:
            return remote
        fast_forward_remote(repo, remote)
    else:
        raise ValueError(f'publish-answer: local {local} and remote {remote} diverged; '
                         'preserve the answer and reconcile explicitly')
    remote = fetch_main(repo, config)
    if (answer_commit is not None and not _is_ancestor(repo, answer_commit, remote)) or main_head(repo) != remote:
        raise ValueError(f'publish-answer: race or answer not published; local {main_head(repo)}, remote {remote}')
    return remote


class SendBack(ValueError):
    """A conflict or failing earlier acceptance: the lane rejoins main."""


def pr_candidate(repo, lane, base, head, contract):
    policy = repo_policy()
    built = build_candidate(repo, lane, base, head)
    if isinstance(built, str):
        raise SendBack(built)
    tree, commit = built
    config = policy.settings(repo, required=True)
    policy.evaluate(repo, base, commit, config)
    earlier = earlier_acceptance(repo, lane, base, changed_paths(repo, base, commit))
    acceptance = [*contract.acceptance, *earlier]
    runs, problems = run_acceptance(repo, commit, acceptance)
    earlier_failed = [r['name'] for r in runs if r['exit'] != 0 and r['name'] in {a.name for a in earlier}]
    if not problems and earlier_failed:
        raise SendBack('earlier acceptance failed: ' + ', '.join(earlier_failed))
    if problems or len(runs) != len(acceptance) or any(r['exit'] != 0 for r in runs):
        raise ValueError(f'candidate {commit} failed acceptance/integrity: {problems}')
    return dict(base=base, head=head, tree=tree, candidate=commit, runs=runs)


def verify_pr_merge(repo, config, pr, checked):
    merged = pr.get('merge_commit_sha')
    if not pr.get('merged') or not merged:
        raise ValueError('PR is not merged')
    git(repo, 'fetch', '--no-tags', config['remote'], merged)
    parents = git(repo, 'rev-list', '--parents', '-n', '1', merged).split()[1:]
    tree = git(repo, 'rev-parse', merged + '^{tree}').strip()
    if parents != [checked['base'], checked['head']] or tree != checked['tree']:
        raise ValueError(f"merged but not verified: merge {merged}; observed parents {parents}, tree {tree}; "
                         f"tested base {checked['base']}, head {checked['head']}, tree {checked['tree']}")
    return merged


def pr_land(repo, lane, args):
    policy = repo_policy()
    stage = 'authorize'
    try:
        config = policy.settings(repo, required=True)
        path = pr_journal(repo, lane)
        journal = json.loads(path.read_text())
        number, head = journal['number'], journal['head']
        if (journal.get('repository') != config['repository'] or journal.get('lane') != lane
                or (args.pr is not None and int(args.pr) != number)):
            raise ValueError('ready PR identity differs from requested repository/lane/PR')
        registry = _load('registry')
        entry = registry.find(registry.registry_path(repo), lane)
        contract = _load('contract').load(repo / entry.contract)
        if not contract.row_id:
            raise ValueError('PR landing requires an existing row-bound ready lane')
        spec = _load('spec')
        # A CONTINUE forced by a late next step lands without the owner's
        # answer (docs/specs/followup-todo.md item 6); every other one needs it.
        late_continue = (args.outcome == 'CONTINUE' and not args.owner_input
                         and spec.V3.late_next_steps(repo, contract.row_id, contract.owned_paths))
        answer_commit = None if late_continue else committed_landing(
            repo, args, lane, head, number, contract.row_id)[1]
        pr = pr_read(repo, config, number)
        pr_identity(pr, config, lane, head, number)
        pr_status(repo, config, head)
        # Preserve existing row reconciliation checks. PR owner_input is the
        # recorded authority; no additional owner_approved credential exists.
        args.owner_approved = not late_continue
        args.outcome = args.outcome or 'DONE'
        args.note = args.note or f'Landed PR #{number} for {lane} at {head}'
        spec.preflight(repo, contract, entry, head, args)
        stage = 'publish-answer'
        base = publish_answer(repo, config, answer_commit, merged=bool(pr.get('merged')))
        if not pr.get('merged'):
            issues, current_head = gather_issues(repo, lane, main=base)
            if issues or current_head != head:
                raise ValueError(f'ready lane no longer matches approved head: {issues}')
            stage = 'candidate'
            checked = None
            for _ in range(MAIN_MOVES):
                base = fetch_main(repo, config)
                pr = pr_read(repo, config, number)
                pr_identity(pr, config, lane, head, number)
                if pr.get('merged'):
                    # A concurrent merge must have an earlier durable tested
                    # candidate; never manufacture its evidence after landing.
                    break
                pr_status(repo, config, head)
                if _is_ancestor(repo, main_head(repo), base):
                    # Keep local main at the fetched base: rejoin and
                    # --check-only fetch it themselves, but the controller's
                    # registry and contract reads stay on local main
                    # (docs/specs/main-sync.md item 5).
                    fast_forward_remote(repo, base)
                checked = pr_candidate(repo, lane, base, head, contract)
                journal['checked'] = checked
                journal['stage'] = 'tested'
                save_pr_journal(path, journal)
                if remote_main(repo, config) == base:
                    break
                checked = None
            if checked is None and not pr.get('merged'):
                raise ValueError('remote base kept moving; candidate is stale')
            pr = pr_read(repo, config, number)
            pr_identity(pr, config, lane, head, number)
            pr_status(repo, config, head)
            if not pr.get('merged'):
                if remote_main(repo, config) != checked['base']:
                    raise ValueError('remote main changed immediately before merge; candidate invalidated')
                # Persist before issuing the request. A retry after an earlier
                # request reaches here only once the readback above showed the
                # PR still open and unmerged on the unchanged tested base.
                journal.update(stage='merge-requested', merge_requested=True)
                save_pr_journal(path, journal)
                stage = 'merge-requested'
                try:
                    result = subprocess.run(['gh', 'pr', 'merge', str(number), '--repo', config['repository'],
                        '--merge', '--match-head-commit', head], cwd=repo,
                        capture_output=True, text=True, timeout=60)
                    journal['merge_response'] = dict(exit=result.returncode, stderr=result.stderr)
                except subprocess.TimeoutExpired:
                    journal['merge_response'] = {'timeout': True}
                save_pr_journal(path, journal)
                # No resends. Readback determines whether the request landed.
                pr = pr_read(repo, config, number)
                fetch_main(repo, config)
                pr_identity(pr, config, lane, head, number)
                if not pr.get('merged'):
                    raise ValueError('merge request did not yield a verified merge; answer preserved; ' +
                                     json.dumps(journal['merge_response']))
        stage = 'verify-merged'
        if 'checked' not in journal:
            raise ValueError('merged but not verified: no durable accepted candidate')
        pr_identity(pr, config, lane, head, number)
        pr_status(repo, config, head)
        merged = verify_pr_merge(repo, config, pr, journal['checked'])
        stage = 'fast-forward'
        remote = fetch_main(repo, config)
        if not _is_ancestor(repo, merged, remote) or not _is_ancestor(repo, main_head(repo), remote):
            raise ValueError(f'merged but local main cannot fast-forward: local {main_head(repo)}, remote {remote}')
        fast_forward_remote(repo, remote)
        journal.update(stage='verified', merged=merged)
        save_pr_journal(path, journal)
        print(f'integrate: verified PR #{number} as {merged}; local main {main_head(repo)}')
        if not getattr(entry, 'is_open', True):
            return EXIT_READY
        return after_merge(repo, lane, head, args, merged)
    except SendBack as exc:
        print(f'integrate: PR landing stopped at {stage}; answer record retained', file=sys.stderr)
        return combine_refused(repo, lane, str(exc), landing=True)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, SystemExit) as exc:
        print(f'integrate: PR landing stopped at {stage}: {exc}; answer record retained', file=sys.stderr)
        return EXIT_REFUSED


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


def pr_body(repo, lane, entry, contract, record, head, config):
    """L2 body from existing records; a section without a source says so."""
    def section(title, lines, empty='No record supplies this section.'):
        return f'## {title}\n\n' + ('\n'.join(lines) if lines else empty)
    # The lane's own Spec: its Execution notes exist only at the head.
    shown = subprocess.run(['git', '-C', str(repo), 'show', f'{head}:{contract.spec}'],
                           capture_output=True, text=True) if contract.spec else None
    spec_text = shown.stdout if shown and shown.returncode == 0 else ''
    decisions = sorted(set(re.findall(r'd-[a-z]+-\d{8}-\d{3,6}', spec_text)))
    base = git(repo, 'merge-base', fetch_main(repo, config), head).strip()
    diffstat = git(repo, 'diff', '--stat', base, head).rstrip()
    findings = [f.get('finding', '') if isinstance(f, dict) else str(f) for f in record.get('findings', [])]
    try:
        rows = {r.get('id'): r for r in map(json.loads, (repo / 'docs/TODO.jsonl').read_text().splitlines())}
    except (OSError, ValueError, AttributeError):
        rows = {}
    row = rows.get(contract.row_id)
    if row is None or not isinstance(row.get('depends_on'), list):
        depends = []
    else:
        depends = ([f'- `{d}` ({rows.get(d, {}).get("status", "not in the queue")})' for d in row['depends_on']]
                   or [f'Row `{contract.row_id}` depends on no other row.'])
    parts = [
        section('Why', [f'Row `{contract.row_id}`; Spec `{contract.spec}`.']
                # Named, not claimed as support: the Spec may say this work
                # supersedes some of them (lane 163346-1).
                + ([f'Decisions the Spec names, as it describes them: {", ".join(f"`{d}`" for d in decisions)}.']
                   if decisions else [])
                # Owner words are cited by place, not lifted: a lifted quote was cut
                # at a nested 「」 and lost which words later answers replaced, so
                # the body check refused it (lanes 223933-1, 202951-1).
                + ([f'Owner words: verbatim in `{contract.spec}`, which also says which later answers replace them.']
                   if '「' in spec_text else [])),
        section('Change', [f'Lane `{lane}`; contract `{entry.contract}`; head `{head}`; base `{base}`.',
                           '', '```', diffstat, '```']),
        section('Verification', [
            f'Reviewer verdict: {record["verdict"]} (review summary: {record.get("review_verdict")}).',
            f'Acceptance at `{head}`: '
            f'{json.dumps(_shared_pr_record(record["acceptance"]), ensure_ascii=False)}',
            # The reviewer's own diffstat counts every round, reverted work
            # included, and contradicted the Change diffstat (lane 171848-1).
            f'Checks: {json.dumps(_shared_pr_record(record.get("checks", [])), ensure_ascii=False)}']),
        # The source is the round's findings alone; an empty list says that,
        # not that no record anywhere states a limitation.
        section('Limitations', [f'- {f}' for f in findings],
                "The round's record holds no finding left unfixed. Other limits, if any, are in the Spec's "
                "Execution notes."),
        section('Depends on', depends),
    ]
    return _shared_pr_record('\n\n'.join(parts))


def publish_ready(repo, lane, record, check_body=None):
    """L1-L3: publish the checked head as a PR whose body the read-only reviewer checked.

    check_body(body) raises ValueError when the reviewer finds the body
    unsupported by the diff and records; nothing is pushed before it passes.
    A failed git or gh call is a ValueError too: the lane stays unpublished
    and the caller's retry resumes here.
    """
    try:
        return _publish_ready(repo, lane, record, check_body)
    except (SystemExit, subprocess.SubprocessError) as exc:
        raise ValueError(f'PR readiness stopped: {exc}') from exc


def _publish_ready(repo, lane, record, check_body):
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
    contract = _load('contract').load(repo / entry.contract)
    body = pr_body(repo, lane, entry, contract, record, head, config)
    prs = gh_read(repo, 'api', '--method', 'GET', f"repos/{config['repository']}/pulls",
                  '-f', 'state=open', '-f', f"head={config['repository'].split('/')[0]}:{branch}",
                  '-f', f"base={config['main_branch']}")
    if len(prs) > 1:
        raise ValueError('multiple open PRs for the ready lane')
    pr = prs[0] if prs else None
    # An open PR from an earlier head carries that head's body; only an
    # identical body (an idempotent retry) skips the reviewer's check.
    if pr is None or pr.get('body') != body:
        if check_body is None:
            raise ValueError('the PR body needs the read-only reviewer check before readiness')
        check_body(body)
    policy.publication_scan(repo, [head])
    git(repo, 'push', config['remote'], f'{head}:refs/heads/{branch}')
    # Recheck the remote branch before attaching a result or opening the PR.
    if git(repo, 'ls-remote', '--exit-code', config['remote'], 'refs/heads/' + branch).split()[0] != head:
        raise ValueError('pushed head differs from checked head')
    gh_json(repo, 'api', f"repos/{config['repository']}/statuses/{head}", '-f', 'state=success',
            '-f', 'context=farm/acceptance', '-f', 'description=Farm review and acceptance passed')
    if pr is None:
        pr = gh_json(repo, 'api', f"repos/{config['repository']}/pulls", '-f',
                     f'title=Land lane {lane}', '-f', f'head={branch}', '-f',
                     f"base={config['main_branch']}", '-f', f'body={body}')
    elif pr.get('body') != body:
        pr = gh_json(repo, 'api', '--method', 'PATCH',
                     f"repos/{config['repository']}/pulls/{pr['number']}", '-f', f'body={body}')
    pr_identity(pr, config, lane, head, pr['number'])
    result = dict(lane=lane, repository=config['repository'], number=pr['number'],
                  head=head, url=pr['html_url'], stage='ready')
    path = pr_journal(repo, lane)
    # Retain the merge-attempt journal on an idempotent readiness retry.
    if path.exists():
        old = json.loads(path.read_text())
        if old['head'] == head and old['number'] == result['number']:
            result = {**old, **result}
    save_pr_journal(path, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--check-only", action="store_true",
                        help="report and stop; do not mint or merge")
    parser.add_argument("--pr", type=int, help="exact ready PR number for owner-authorized landing")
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
                result = pr_land(repo, args.lane, args)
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
    try:
        built = build_candidate(repo, args.lane, main, head)
    except ValueError as exc:
        return refuse(args.lane, [str(exc)])
    if isinstance(built, str):
        return combine_refused(repo, args.lane, built)
    _, commit = built
    try:
        if config:
            policy.evaluate(repo, main, commit, config)
        # Earlier rows' acceptance only (docs/specs/controller.md landing
        # preparation): the lane's own acceptance on the merge is rerun when
        # it lands, against the base it then lands on.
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
    if config:
        print(f'integrate: {args.lane} {head} passes candidate checks against current main {main}')
        return EXIT_READY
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

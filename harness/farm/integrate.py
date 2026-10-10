#!/usr/bin/env python3
"""The one route by which lane work enters main.

Six checks, in order, and every failing one is printed rather than the first:
a report that stops at the first problem makes the caller run the gate once per
defect, which is how a gate becomes something people work around.

  a  the lane worktree is clean          nothing uncommitted is being claimed
  b  the contract still hashes to the    the anchor is the registry, written
     value recorded when the lane opened when the lane opened, not the file
  c  the diff sits inside owned_paths    and touches no forbidden path
  d  a receipt exists per acceptance     exit 0, argv matching, and naming the
     entry                               tree it certifies
  e  the integration target is a commit  branch names move; commit ids do not
     object id
  f  every fix commit carries a test     the reproduction ships with the fix

Passing all six makes a lane ready against the main it was cut from, and only
that main (d-ah-20261006-162028). Once main has moved, the lane tree is no
longer what would land, so --check-only reports stale-ready instead of ready.
A lane whose head main already carries has nothing left to land: both modes
say so and exit 0, as the plain merge this replaced did ("Already up to
date"), rather than minting a token nothing will spend and landing an empty
merge.

Landing never merges the lane tree on trust. Under an integration lock (one
landing at a time) it builds the merge of current main and the lane head as a
candidate commit, checks it out in a temporary worktree (never the main one),
re-runs the contract's acceptance there, and writes a candidate receipt naming
main, the lane head and the candidate tree. The checkout is compared with the
candidate tree by content after checkout and after every acceptance entry, so
neither a checkout hook nor acceptance itself can make a run count for files
that will not land. Only a green candidate gets the
attestation the reference-transaction hook consumes, and main is then moved to
that exact commit, so the tree that lands is the tree that passed. The lane's
own commits are never rebased or rewritten.

Exit codes:
  0  ready (--check-only), or landed
  1  refused by the six checks, or the landing could not be verified
  3  stale-ready (--check-only): ready against an older main
  4  another landing holds the integration lock
  5  the candidate conflicts, fails acceptance, or its checkout is not exactly
     the candidate tree; main is unchanged
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import importlib.util
import os
import shutil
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
    registry_path = repo / "harness" / "farm" / "lanes.jsonl"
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

    # (c) the diff sits inside the contract
    changed = [p for p in git(repo, "diff", "--name-only",
                              f"{entry.base_commit}..{head}").split("\n") if p]
    issues.extend(f"(c) {line}" for line in scope_mod.check_scope(
        changed, contract.owned_paths, contract.forbidden_paths))

    # (d) receipts, bound to this tree
    tree = git(repo, "rev-parse", f"{head}^{{tree}}").strip()
    receipt_dir = worktree / "_dev" / "farm" / "receipts" / lane
    expected = [(a.name, a.command) for a in contract.acceptance]
    issues.extend(f"(d) {line}" for line in receipts_mod.check_receipts(
        receipt_dir, expected, tree))

    # (f) every fix commit carries a test change
    issues.extend(f"(f) {line}" for line in fixgate_mod.check_fix_commits(
        commits_with_paths(repo, entry.base_commit, head), contract.test_paths))

    return issues, head


EXIT_READY = 0
EXIT_REFUSED = 1
EXIT_STALE = 3
EXIT_BUSY = 4
EXIT_CANDIDATE = 5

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
    if result.returncode != 0:
        lines = result.stdout.strip().splitlines()
        detail = "; ".join(lines[1:]) or result.stderr.strip()
        return f"main {main[:12]} and {head[:12]} do not merge cleanly: {detail}"
    tree = result.stdout.split()[0]
    commit = git(repo, "commit-tree", tree, "-p", main, "-p", head,
                 "-m", f"Merge lane {lane}").strip()
    return tree, commit


# Checks on the candidate checkout must see the files as they are, so nothing
# git could have cached about them, or been told to skip, is consulted.
_FRESH = ("-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
          "-c", "core.splitIndex=false")


def checkout_problems(tree_dir: Path, commit: str, tree: str, index: Path,
                      *, untracked: bool) -> list[str]:
    """How the checkout at `tree_dir` differs from `commit` and its `tree`.

    A post-checkout hook runs inside `git worktree add` and can rewrite,
    delete or add files, or hide a rewrite from `git status` with
    assume-unchanged; acceptance itself can do the same. So the working
    files are rehashed into a fresh index of our own (`index`, outside the
    checkout) read from the candidate tree, and that is compared with the
    tree. The checkout's own index and HEAD are checked too. With
    `untracked`, any file the tree does not hold, ignored or not, is a
    difference as well: right after checkout there should be none.
    """
    def run(*args: str, env: dict | None = None):
        return subprocess.run(("git", "-C", str(tree_dir)) + _FRESH + args,
                              capture_output=True, text=True, env=env)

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

    index.unlink(missing_ok=True)
    env = dict(os.environ, GIT_INDEX_FILE=str(index))
    for args in (("read-tree", tree), ("add", "--update", "--", ".")):
        step = run(*args, env=env)
        if step.returncode != 0:
            return problems + [f"the checkout's files cannot be compared with "
                               f"the candidate: git {args[0]}: "
                               f"{step.stderr.strip()}"]
    changed = run("diff-index", "--cached", "--no-renames", "--name-status",
                  tree, env=env)
    if changed.returncode != 0:
        problems.append(f"the checkout's files cannot be compared with the "
                        f"candidate: {changed.stderr.strip()}")
    else:
        problems.extend(f"the checkout's files differ from the candidate: "
                        f"{line}" for line in changed.stdout.splitlines())
    if untracked:
        others = run("ls-files", "--others", env=env)
        if others.returncode != 0:
            problems.append(f"the checkout's files cannot be listed: "
                            f"{others.stderr.strip()}")
        else:
            problems.extend(f"the checkout holds a file the candidate does "
                            f"not: {line}" for line in others.stdout.splitlines())
    return problems


def run_acceptance(repo: Path, commit: str, acceptance
                   ) -> tuple[list[dict], list[str]]:
    """Run every acceptance entry on `commit` in a temporary worktree.

    Returns the runs and every way the checkout was not exactly the
    candidate: checked once the checkout exists and again after each entry,
    so a run is only reported on files that are the candidate's from before
    it starts until after it ends. An acceptance command that rewrites a
    tracked file is refused as well: what it went on to check, and what any
    later entry checks, is not the tree that would land. On the first
    difference no further entry runs.
    """
    scratch = Path(tempfile.mkdtemp(prefix="farm-candidate-"))
    tree_dir = scratch / "candidate"
    index = scratch / "verify.index"
    results: list[dict] = []
    try:
        tree = git(repo, "rev-parse", f"{commit}^{{tree}}").strip()
        added = subprocess.run(
            ("git", "-C", str(repo), "worktree", "add", "--quiet", "--detach",
             str(tree_dir), commit), capture_output=True, text=True)
        if added.returncode != 0:
            return results, [f"the candidate could not be checked out: "
                             f"{added.stderr.strip() or f'exit {added.returncode}'}"]
        problems = checkout_problems(tree_dir, commit, tree, index,
                                     untracked=True)
        if problems:
            return results, [f"after checkout: {p}" for p in problems]
        for entry in acceptance:
            print(f"integrate: acceptance {entry.name} on the candidate: "
                  f"{' '.join(entry.command)}", flush=True)
            started = _now()
            try:
                code = subprocess.run(entry.command, cwd=str(tree_dir)).returncode
            except OSError as exc:
                print(f"integrate: acceptance {entry.name} could not start: {exc}",
                      file=sys.stderr)
                code = 127
            results.append({"name": entry.name, "argv": list(entry.command),
                            "exit": code, "started_at": started,
                            "finished_at": _now(), "cwd": str(tree_dir)})
            print(f"integrate: acceptance {entry.name} exit {code}", flush=True)
            problems = checkout_problems(tree_dir, commit, tree, index,
                                         untracked=False)
            if problems:
                return results, [f"after acceptance {entry.name}: {p}"
                                 for p in problems]
        return results, []
    finally:
        # Every path after the directory is reserved ends here, including a
        # `worktree add` that failed after registering the checkout (a failing
        # post-checkout hook does exactly that).
        subprocess.run(("git", "-C", str(repo), "worktree", "remove", "--force",
                        str(tree_dir)), capture_output=True, text=True)
        shutil.rmtree(scratch, ignore_errors=True)
        subprocess.run(("git", "-C", str(repo), "worktree", "prune"),
                       capture_output=True, text=True)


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
        entries = registry_mod.open_lanes(repo / "harness" / "farm" / "lanes.jsonl")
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


def land(repo: Path, lane: str) -> int:
    with integration_lock(repo) as holder:
        if holder is not None:
            print(f"integrate: another landing holds the integration lock "
                  f"({holder}); {lane} was not landed", file=sys.stderr)
            return EXIT_BUSY
        issues, head = gather_issues(repo, lane)
        if issues:
            return refuse(lane, issues)
        assert head is not None
        main = main_head(repo)
        if is_landed(repo, main, head):
            return already_landed(lane, head, main)
        stale = is_stale(repo, main, head)
        print(f"integrate: {lane} passes every check at {head[:12]}"
              + (f"; ready against an older main, revalidating on {main[:12]}"
                 if stale else ""))

        built = build_candidate(repo, lane, main, head)
        if isinstance(built, str):
            print(f"integrate: candidate refused ── {built}; main is unchanged "
                  f"at {main[:12]}", file=sys.stderr)
            return EXIT_CANDIDATE
        tree, commit = built
        print(f"integrate: candidate {commit[:12]} (tree {tree[:12]}) = main "
              f"{main[:12]} + {lane} {head[:12]}", flush=True)

        contract = _load("contract").load(
            repo / _load("registry").find(
                repo / "harness" / "farm" / "lanes.jsonl", lane).contract)
        receipts_mod = _load("receipts")
        results, integrity = run_acceptance(repo, commit, contract.acceptance)
        path = candidate_receipt_path(repo, lane)
        receipts_mod.write_candidate(path, receipts_mod.candidate_receipt(
            lane, main, head, tree, commit, results, integrity))
        if integrity:
            print(f"integrate: candidate refused ── acceptance did not run on "
                  f"exactly the candidate tree {tree[:12]}:", file=sys.stderr)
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
        # so the attestation is minted from the receipt and not from memory.
        expected = [(a.name, a.command) for a in contract.acceptance]
        problems = receipts_mod.check_candidate(
            path, expected, main_head(repo), head,
            git(repo, "rev-parse", f"{commit}^{{tree}}").strip())
        if problems:
            return refuse(lane, [f"(g) {p}" for p in problems])

        attest = _load("attest")
        attest.mint(repo / "_dev" / "farm" / "attest", head, now=time.time())
        # --ff-only onto the candidate commit: main becomes exactly the commit
        # whose tree passed, and if main moved under us git refuses instead of
        # merging something nobody ran.
        result = subprocess.run(
            ("git", "-C", str(repo), "merge", "--ff-only", commit))
        if result.returncode != 0:
            return result.returncode
        landed = git(repo, "rev-parse", "HEAD^{tree}").strip()
        if landed != tree:
            print(f"integrate: main's tree {landed[:12]} is not the candidate "
                  f"tree {tree[:12]} that passed", file=sys.stderr)
            return EXIT_REFUSED
        new_main = main_head(repo)
        print(f"integrate: landed {lane} as {new_main[:12]} (tree {tree[:12]})")
        report_stale(repo, lane, new_main)
        return EXIT_READY


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--check-only", action="store_true",
                        help="report and stop; do not mint or merge")
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()

    if not args.check_only:
        return land(repo, args.lane)

    issues, head = gather_issues(repo, args.lane)
    if issues:
        return refuse(args.lane, issues)
    assert head is not None
    main = main_head(repo)
    if is_landed(repo, main, head):
        return already_landed(args.lane, head, main)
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

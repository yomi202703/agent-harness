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

Only after all six does it mint the attestation the reference-transaction hook
consumes, and only then does it merge.
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--check-only", action="store_true",
                        help="report and stop; do not mint or merge")
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()

    issues, head = gather_issues(repo, args.lane)
    if issues:
        print(f"integrate: refusing {args.lane} ── {len(issues)} check(s) failed:",
              file=sys.stderr)
        for line in issues:
            print(f"  {line}", file=sys.stderr)
        return 1
    assert head is not None
    print(f"integrate: {args.lane} passes every check at {head[:12]}")
    if args.check_only:
        return 0

    attest = _load("attest")
    attest.mint(repo / "_dev" / "farm" / "attest", head, now=time.time())
    result = subprocess.run(
        ("git", "-C", str(repo), "merge", "--no-ff", head,
         "-m", f"Merge lane {args.lane}"))
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())

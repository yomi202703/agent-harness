#!/usr/bin/env python3
"""Called by the reference-transaction hook. Exits 0 to allow, 1 to refuse.

Kept out of the shell hook so the decision is testable and so a syntax error
in a judgement lands in one place. In scope this fails closed: a lane head we
recognise with no valid attestation is refused. Out of scope it allows, since
a merge whose second parent sits on no lane branch is not a lane integration.

What counts as a lane is read from the ref store, not from the registry file:
see lane_refs.

The farm's code is installed once and acts on every repository, so this file
loads registry.py and attest.py from its own directory and judges the
repository it is handed: one that holds `contracts/lanes.jsonl` is a farm
repository, and one without it is not judged (d-ah-20261015-132529).
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LANE_REF_PREFIX = "refs/heads/lane/"
_SHA = re.compile(r"\A[0-9a-f]{40}\Z")


def _load(path: Path, name: str):
    # Python 3.14 dataclasses need the module registered before exec_module.
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(("git", "-C", str(root)) + args, capture_output=True,
                          text=True)


def lane_refs(root: Path) -> list[str]:
    """Every live branch in the lane namespace, read from the ref store.

    Deliberately not read from `contracts/lanes.jsonl`. The registry is a
    file in the work tree, so `git reset --hard`, `git checkout` and `git stash`
    all revert it, and open-lane commits the entry it appends on main ── which
    means a reset of main past the commit that registered the lane leaves a
    registry without it and the gate reads "this repository has no lanes" and
    allows the merge. That is exactly how a consumed attestation could be replayed: reset
    main, merge the same lane head again, pass. The ref store is not work-tree
    state and no ordinary reset touches it, so the question "is this a lane
    head" is asked of git rather than of a file the replay has already undone.

    The set this returns is a superset of the registry's: every registered lane
    lives at refs/heads/lane/<lane>, and an unregistered branch in the same
    namespace is farm work too, so gating it fails closed in the right
    direction.
    """
    result = _git(root, "for-each-ref", "--format=%(refname)", LANE_REF_PREFIX)
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _is_lane_work(root: Path, commit: str) -> bool:
    """Is this commit lane work that has not already reached main?

    Both halves matter. Without the first, opening one lane would make every
    merge into main ── release branches, other people's features ── wait on an
    attestation that only the farm ever mints, and the gate would be turned off
    within a day. Without the second, a commit main already carries would be
    treated as lane work, because a lane branches from main and therefore
    contains main's history.
    """
    if _git(root, "merge-base", "--is-ancestor", commit, "HEAD").returncode == 0:
        return False
    for ref in lane_refs(root):
        if _git(root, "merge-base", "--is-ancestor", commit, ref).returncode == 0:
            return True
    return False


def second_parents(root: Path, lines: list[str], branch: str) -> list[str]:
    """The merge parents a reference-transaction batch would bring into branch.

    The shell hook used to walk these lines itself. It is here instead because
    a batch carries ORIG_HEAD and AUTO_MERGE alongside the branch update, the
    ordering varies between a first merge and a repeat, and a `continue` in the
    wrong place silently skips the one line that matters ── which is exactly
    what happened, and what a shell loop cannot be tested for.
    """
    out = []
    for line in lines:
        parts = line.split()
        if len(parts) != 3:
            continue
        _old, new, ref = parts
        if ref != branch or not _SHA.match(new):
            continue
        result = _git(root, "rev-parse", "--verify", "--quiet", f"{new}^2")
        second = result.stdout.strip()
        if result.returncode == 0 and second:
            out.append(second)
    return out


def check_commit(root: Path, commit: str, merged: str | None = None) -> int:
    registry = _load(HERE / "registry.py", "farm_registry")
    registry_path = registry.registry_path(root)
    if not registry_path.is_file():
        return 0
    attest = _load(HERE / "attest.py", "farm_attest")
    # Read only to refuse a registry nobody can parse. The lane set itself comes
    # from the ref store, not from here: an empty registry is not evidence that
    # the repository has no lanes, because a reset of main restores a
    # registry committed before the entry open-lane appended.
    try:
        registry.read(registry_path)
    except registry.RegistryError as exc:
        print(f"hookcheck: registry unreadable: {exc}", file=sys.stderr)
        return 1
    if not _is_lane_work(root, commit):
        return 0
    reason = attest.consume(root / "_dev" / "farm" / "attest", commit,
                            now=time.time())
    if reason is None:
        if merged is not None:
            attest.record_integration(root, merged)
        return 0
    print(f"hookcheck: {reason}", file=sys.stderr)
    return 1


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "--transaction":
        root = Path(argv[2])
        lines = sys.stdin.read().splitlines()
        scripts = str(HERE.parents[1] / 'scripts')
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        try:
            import repo_policy
            config = repo_policy.settings(root)
        except (ValueError, OSError) as exc:
            print(f'hookcheck: {exc}', file=sys.stderr)
            return 1
        branch = 'refs/heads/' + (config['main_branch'] if config else 'main')
        for line in lines:
            fields = line.split()
            if len(fields) != 3 or fields[2] != branch or not _SHA.match(fields[1]):
                continue
            # A tip the configured remote main already holds was merged there
            # (a PR merge); fast-forwarding to it integrates nothing locally.
            fetched = f"refs/remotes/{config['remote']}/{config['main_branch']}" if config else None
            if fetched and _git(root, "merge-base", "--is-ancestor", fields[1], fetched).returncode == 0:
                continue
            for commit in second_parents(root, [line], branch):
                if check_commit(root, commit, fields[1]) != 0:
                    return 1
        return 0
    if len(argv) == 3:
        return check_commit(Path(argv[1]), argv[2])
    print("hookcheck: usage: hookcheck.py [--transaction] <repo-root> [<commit>]",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

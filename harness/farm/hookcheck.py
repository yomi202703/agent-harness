#!/usr/bin/env python3
"""Called by the reference-transaction hook. Exits 0 to allow, 1 to refuse.

Kept out of the shell hook so the decision is testable and so a syntax error
in a judgement lands in one place. In scope this fails closed: a lane head we
recognise with no valid attestation is refused. Out of scope it allows, since
a merge whose second parent is not a registered lane is not a lane integration.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import time
from pathlib import Path

LANE_REF = "refs/heads/lane/{lane}"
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


def _is_lane_work(root: Path, commit: str, lanes: list[str]) -> bool:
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
    for lane in lanes:
        ref = LANE_REF.format(lane=lane)
        if _git(root, "rev-parse", "--verify", "--quiet", ref).returncode != 0:
            continue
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


def check_commit(root: Path, commit: str) -> int:
    farm = root / "harness" / "farm"
    registry_path = farm / "lanes.jsonl"
    if not registry_path.is_file():
        return 0
    registry = _load(farm / "registry.py", "farm_registry")
    attest = _load(farm / "attest.py", "farm_attest")
    try:
        entries = registry.read(registry_path)
    except registry.RegistryError as exc:
        print(f"hookcheck: registry unreadable: {exc}", file=sys.stderr)
        return 1
    if not entries:
        return 0
    if not _is_lane_work(root, commit, [e.lane for e in entries]):
        return 0
    reason = attest.consume(root / "_dev" / "farm" / "attest", commit,
                            now=time.time())
    if reason is None:
        return 0
    print(f"hookcheck: {reason}", file=sys.stderr)
    return 1


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "--transaction":
        root = Path(argv[2])
        lines = sys.stdin.read().splitlines()
        for commit in second_parents(root, lines, "refs/heads/main"):
            if check_commit(root, commit) != 0:
                return 1
        return 0
    if len(argv) == 3:
        return check_commit(Path(argv[1]), argv[2])
    print("hookcheck: usage: hookcheck.py [--transaction] <repo-root> [<commit>]",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

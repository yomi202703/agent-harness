#!/usr/bin/env python3
"""Check that the held-out boundary stands where the kernel enforces it.

Measured premise: every executor here (claude sessions, grok workers, python
subprocesses) runs as one uid, so any file the owner can read the owner's agent
can read. A PreToolUse hook sees only one surface and an environment variable is
satisfied by a one-word prefix. Only a different uid is a boundary, so this
script checks uid and mode and nothing softer.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

VAULT_MODE = 0o700
DROP_MODE = 0o730


def _mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


def check(root: Path, bin_dir: Path, expect_uid: int, drop: Path) -> list[str]:
    problems: list[str] = []
    if os.getuid() == expect_uid:
        problems.append(
            f"running as the vault uid {expect_uid} (same uid as the vault owner): "
            "a check run by the owner of the thing checked proves nothing")
    for path, want, label in ((root, VAULT_MODE, "heldout root"),
                              (drop, DROP_MODE, "drop dir")):
        if not path.is_dir():
            problems.append(f"{label} {path} does not exist")
            continue
        if _mode(path) != want:
            problems.append(
                f"{label} {path} mode is {oct(_mode(path))}, want {oct(want)}")
        if path.stat().st_uid != expect_uid:
            problems.append(
                f"{label} {path} is owned by uid {path.stat().st_uid}, "
                f"want {expect_uid}")
    if not bin_dir.is_dir():
        problems.append(f"wrapper dir {bin_dir} does not exist")
        return problems
    targets = [bin_dir] + sorted(p for p in bin_dir.iterdir() if p.is_file())
    for path in targets:
        info = path.stat()
        if info.st_uid != 0:
            problems.append(
                f"{path} is owned by uid {info.st_uid}, want 0: anything the "
                "tuning uid can rewrite is not a wrapper, it is a suggestion")
        if info.st_mode & 0o022:
            problems.append(f"{path} is group- or world-writable "
                            f"({oct(info.st_mode & 0o777)})")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="/opt/heldout")
    parser.add_argument("--drop", default="/opt/heldout-drop")
    parser.add_argument("--bin", dest="bin_dir", default="/opt/heldout-bin")
    parser.add_argument("--uid", type=int, required=True,
                        help="uid that must own the vault (the _hvault account)")
    args = parser.parse_args(argv)
    problems = check(Path(args.root), Path(args.bin_dir), args.uid, Path(args.drop))
    for problem in problems:
        print(f"vault_check: {problem}")
    if problems:
        print(f"vault_check: {len(problems)} problem(s). The boundary is not standing.")
        return 1
    print("vault_check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())

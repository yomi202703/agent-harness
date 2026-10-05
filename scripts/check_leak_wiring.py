#!/usr/bin/env python3
"""Refuse a tree whose leak-check gate is not wired the way the hooks say.

Usage:
    python3 scripts/check_leak_wiring.py [--root PATH]

Runs `sh skills/leak-check/leak_scan.sh doctor` inside the tree at `--root`
(this repository by default) and returns its verdict: exit 0 when every wire
the doctor reads is in place, exit 1 when one is missing or taken, exit 2 when
the tree is not a git repository.  The doctor's own lines are the report; this
file adds nothing to them.

Why it is on the route and not only at commit time (f-ah-20261005-111717):
on 2026-10-05 the machine-wide `pre-push` in `scripts/git-hooks-global`, the
directory `core.hooksPath` names in `~/.gitconfig`, was found overwritten by a
lefthook stub that fell through to exit 0.  Nothing in this tree had written
it, no lefthook configuration exists on the machine, and the overwrite stood
for the hour until a commit was attempted and `git_gate.py` refused it.  The
doctor was red the whole time (`FAIL pre-push: 在るが leak-check ではない`),
and nothing ran it.  A check that is only consulted at the moment of commit
leaves the leak gate open for every push made by a tool that does not go
through the gate; on the route it is read at every `scripts/check.py`.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCTOR = ROOT / "skills" / "leak-check" / "leak_scan.sh"


def doctor(root: Path) -> int:
    """Run the doctor inside `root` and return its exit code, lines to stdout."""
    completed = subprocess.run(["sh", str(DOCTOR), "doctor"], cwd=root, check=False)
    return completed.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="the tree to read (default: this repository)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not root.is_dir():
        print(f"ERROR: {root} is not a directory", file=sys.stderr)
        print("NEXT: pass --root the tree whose leak gate is to be read.", file=sys.stderr)
        return 2
    code = doctor(root)
    if code == 0:
        print("LEAK-WIRING-OK")
    elif code == 1:
        print("ERROR: the leak-check gate is not wired as the hooks say; the FAIL lines above name what is missing or taken.",
              file=sys.stderr)
        print("NEXT: follow the FAIL line's own instruction (sh leak_scan.sh install, chmod +x, or restore the dispatcher from HEAD: "
              "`git -C ~/harness/agent-harness checkout -- scripts/git-hooks-global`), then rerun.", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

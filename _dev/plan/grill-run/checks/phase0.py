#!/usr/bin/env python3
"""The sealed check of grill-run Phase 0 (plan.md section 4, Phase 0, Validation (a) and (b)).

Written by the dispatching main session, not by the phase's worker, before the worker starts, and
seen red on the unfixed tree (the red receipt sits under the grill-run state directory). The lane
contract forbids the worker this path. It runs the two Validation commands exactly as the plan
states them and nothing else: it does not read the scripts it checks.

Exit 0 only when every observation below holds; every failing one is printed to stderr.

  (a) `python3 scripts/check_plan.py _dev/plan/grill-run/plan.md` returns 0, and returns 1 on a copy
      of the plan with the Open items section removed, naming `Open items` on stderr.
  (b) `python3 scripts/check_generation.py <RUN_DIR> g30` returns 0; on `g10` returns 1 naming
      `refuter` and `outside` on stderr and not `attacker`; on `g17` returns 1 naming `attacker` and
      not `coldread`.

RUN_DIR defaults to the wAZ run directory; `GRILL_RUN_WAZ_DIR` overrides it (for a copy).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # _dev/plan/grill-run/checks/ -> repo root
PLAN = ROOT / "_dev/plan/grill-run/plan.md"
RUN_DIR = Path(os.environ.get("GRILL_RUN_WAZ_DIR",
                              os.path.expanduser("~/.claude/seats-rounds/grill-wAZ-external-20261001")))


def run(*argv: str) -> tuple[int, str]:
    r = subprocess.run([sys.executable, *argv], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, r.stderr


def strip_open_items(text: str) -> str:
    """Remove the level-2 section whose heading begins with `Open items` (after an optional number)."""
    out, skipping, removed = [], False, False
    for line in text.splitlines(keepends=True):
        if line.startswith("## "):
            head = re.sub(r"^##\s+(\d+\.\s*)?", "", line).strip()
            skipping = head.lower().startswith("open items")
            removed |= skipping
        if not skipping:
            out.append(line)
    assert removed, "the plan copy had no Open items section to remove"
    return "".join(out)


def main() -> int:
    failures: list[str] = []

    # (a)
    code, err = run("scripts/check_plan.py", str(PLAN))
    if code != 0:
        failures.append(f"(a) check_plan.py on the plan returned {code}: {err.strip()[:200]}")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "plan-no-open-items.md"
        copy.write_text(strip_open_items(PLAN.read_text(encoding="utf-8")), encoding="utf-8")
        code, err = run("scripts/check_plan.py", str(copy))
        if code != 1:
            failures.append(f"(a) check_plan.py on the copy without Open items returned {code}, not 1")
        if "Open items" not in err:
            failures.append("(a) check_plan.py did not name `Open items` on stderr for the copy")

    # (b)
    code, err = run("scripts/check_generation.py", str(RUN_DIR), "g30")
    if code != 0:
        failures.append(f"(b) check_generation.py g30 returned {code}, not 0: {err.strip()[:200]}")
    code, err = run("scripts/check_generation.py", str(RUN_DIR), "g10")
    if code != 1:
        failures.append(f"(b) check_generation.py g10 returned {code}, not 1")
    for name in ("refuter", "outside"):
        if name not in err:
            failures.append(f"(b) check_generation.py g10 did not name `{name}` on stderr")
    if "attacker" in err:
        failures.append("(b) check_generation.py g10 named `attacker`, which landed")
    code, err = run("scripts/check_generation.py", str(RUN_DIR), "g17")
    if code != 1:
        failures.append(f"(b) check_generation.py g17 returned {code}, not 1")
    if "attacker" not in err:
        failures.append("(b) check_generation.py g17 did not name `attacker` on stderr")
    if "coldread" in err:
        failures.append("(b) check_generation.py g17 named `coldread`, which landed")

    for f in failures:
        print(f, file=sys.stderr)
    print("phase0 sealed check:", "red" if failures else "green", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

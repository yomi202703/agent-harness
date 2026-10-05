#!/usr/bin/env python3
"""The sealed check of grill-run Phase 0 (plan.md section 4, Phase 0, Validation (a) and (b)).

Written by the dispatching main session, not by the phase's worker, before the worker starts, and
seen red on the unfixed tree (the red receipts sit under the grill-run state directory). The lane
contract forbids the worker this path. It runs the two Validation commands exactly as the plan
states them, plus the fault cases the first generation over the admitted commit exposed, and
nothing else: it does not read the scripts it checks.

Exit 0 only when every observation below holds; every failing one is printed to stderr.

  (a) `python3 scripts/check_plan.py _dev/plan/grill-run/plan.md` returns 0, and returns 1 on a copy
      of the plan with the Open items section removed, naming `Open items` on stderr.
  (b) `python3 scripts/check_generation.py <RUN_DIR> g30` returns 0; on `g10` returns 1 naming
      `refuter` and `outside` on stderr and not `attacker`; on `g17` returns 1 naming `attacker` and
      not `coldread`. The three records and their result files are pinned by digest, so the
      outside-tree fixture this observation stands on cannot drift unnoticed.
  (c) generation g1 (2026-10-05) over e59d7cfd, repair round 1; each case names the ledger group:
      A1 a commit-bearing record whose `briefs` omits a dispatch directory is refused (1, naming it);
      A2 a dispatch directory or briefs path that escapes RUN_DIR is a malformed record (2);
      A3 headings and Validation lines inside a fenced code block do not count (1);
      A4 a heading that merely begins with a section name does not satisfy it (1, naming all four);
      A5 a plan with the four sections and no `### Phase` heading is refused (1);
      A6 a record declaring a hole its results contradict is malformed (2);
      A7 the briefs file named by the record, lying inside its dispatch directory, is not a result (0).

RUN_DIR defaults to the wAZ run directory; `GRILL_RUN_WAZ_DIR` overrides it (for a copy).
"""
from __future__ import annotations

import hashlib
import json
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
# sha256 over (relative path, bytes) of <GEN>.record.json and every *.json in its dispatch dirs,
# taken 2026-10-05 before the first repair lane opened.
PINS = {
    "g10": "838653d6b707c11e468941645bcbe0e966e7417ff003de86ac214fc40a4261f8",
    "g17": "b58bba2a62527ae0d2cab1c2bd7f3a6c4023b22700af911966f2bcd23f5f8236",
    "g30": "a3eab46107f1b3f465a3b05bbf4e1ff68ea72cb115d5d752b4075631e8524531",
}
SEATS = ("coldread", "assumption", "attacker", "citation", "refuter", "outside", "external")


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


def fixture_digest(gen: str) -> str:
    rec = json.loads((RUN_DIR / f"{gen}.record.json").read_text(encoding="utf-8"))
    files = [RUN_DIR / f"{gen}.record.json"]
    for d in rec["dispatch_dirs"]:
        files += sorted((RUN_DIR / d).glob("*.json"))
    h = hashlib.sha256()
    for p in files:
        h.update(str(p.relative_to(RUN_DIR)).encode()); h.update(b"\0")
        h.update(p.read_bytes()); h.update(b"\0")
    return h.hexdigest()


def seven_ok(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(SEATS):
        (d / f"{i:02d}-{s}.json").write_text(json.dumps({"seat": f"{s}#0", "ok": True}) + "\n")


def record(run_dir: Path, gen: str, **kw) -> None:
    rec = {"generation": gen, "commit": None, "dispatch_dirs": [gen], "holes": []}
    rec.update(kw)
    (run_dir / f"{gen}.record.json").write_text(json.dumps(rec) + "\n")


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
    for gen, pin in PINS.items():
        try:
            got = fixture_digest(gen)
        except (OSError, KeyError, ValueError) as exc:
            got = f"unreadable: {exc}"
        if got != pin:
            failures.append(f"(b) wAZ fixture {gen} is not the pinned one: {got}")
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

    # (c) the g1 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        # A3
        p = t / "fenced.md"
        p.write_text("intro\n```markdown\n## What\n## Done criteria\n## Open items\n## Phases\n"
                     "### Phase 1: a\nValidation: x\n```\n")
        code, err = run("scripts/check_plan.py", str(p))
        if code != 1:
            failures.append(f"(c) A3 check_plan.py on an all-fenced plan returned {code}, not 1")
        # A4
        p = t / "prefix.md"
        p.write_text("## Whatever\n## Done criterias\n## Open itemsXYZ\n## PhasesXYZ\n"
                     "### Phase 1: a\nValidation: `x`\n")
        code, err = run("scripts/check_plan.py", str(p))
        if code != 1:
            failures.append(f"(c) A4 check_plan.py on prefix-collision headings returned {code}, not 1")
        for name in ("What", "Done criteria", "Open items", "Phases"):
            if f"missing section: {name}" not in err:
                failures.append(f"(c) A4 check_plan.py did not report `missing section: {name}`")
        p = t / "suffix.md"
        p.write_text("## 1. What\n## 7. Done criteria (the oracle)\n## 5. Open items for this discussion\n"
                     "## 4. Phases\n### Phase 1: a\nValidation: `x`\n")
        code, err = run("scripts/check_plan.py", str(p))
        if code != 0:
            failures.append(f"(c) A4 check_plan.py refused headings that continue a name with a space: {err.strip()[:200]}")
        # A5
        p = t / "nophase.md"
        p.write_text("## What\nx\n## Done criteria\n## Open items\n## Phases\n")
        code, err = run("scripts/check_plan.py", str(p))
        if code != 1:
            failures.append(f"(c) A5 check_plan.py on a plan with no `### Phase` heading returned {code}, not 1")
        # A1
        rd = t / "run"
        seven_ok(rd / "g9")
        record(rd, "g9", commit="abc", briefs={})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 1 or "brief digest missing: g9" not in err:
            failures.append(f"(c) A1 commit-bearing record with no digest for g9 returned {code}, stderr {err.strip()[:120]!r}; want 1 and `brief digest missing: g9`")
        # A2
        seven_ok(t / "g9")
        record(rd, "g9", dispatch_dirs=["../g9"])
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2:
            failures.append(f"(c) A2 dispatch dir `../g9` returned {code}, not 2")
        # A6
        record(rd, "g9", holes=["attacker"])
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2:
            failures.append(f"(c) A6 record declaring a hole its results contradict returned {code}, not 2")
        # A7
        bf = rd / "g9" / "briefs.json"
        bf.write_text("[]\n")
        record(rd, "g9", commit="abc",
               briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(bf.read_bytes()).hexdigest()}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(c) A7 briefs file inside its dispatch dir returned {code}, not 0: {err.strip()[:120]}")

    for f in failures:
        print(f, file=sys.stderr)
    print("phase0 sealed check:", "red" if failures else "green", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

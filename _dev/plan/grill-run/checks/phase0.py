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
  (d) generation g2 (2026-10-05) over bd8a6e16, repair round 2:
      A8 a fence closes only on a fence of the same character, at least as long as the opener, with
         nothing but spaces after it (CommonMark 4.5): a tilde fence, a shorter fence or a fence carrying
         an info string inside an open block does not close it (1); a longer closer does (0);
      A9 a `*.json` symlink in a dispatch directory whose target resolves outside RUN_DIR is a malformed
         record (2, naming the entry); one whose target stays inside RUN_DIR is read as a result (0);
      A10 `### Phase` counts as a phase heading only when followed by the end of the line or a character
          that is not a letter or digit: a plan whose only candidate is `### Phasebook` or `### Phases`
          is refused with `no phase headings` (1);
      A11 a briefs entry whose digest differs from the file is `brief digest mismatch: <dir>` (1). The
          admitted code already did this; the case closes a gap of the oracle, not of the code.
  (e) generation g3 (2026-10-05) over 920ef83e, repair round 3:
      A12 a `Validation:` line with nothing, or only spaces, after the colon does not count (q44, ruled
          2026-10-05): the phase is reported `<heading>: no Validation line` (1); `Validation (x):` with
          nothing after the colon likewise (1);
      A13 lines of an HTML comment block (CommonMark 4.6, type 2: from a line whose first non-space
          characters, at most three spaces in, are `<!--`, through the first line containing `-->`) are
          neither headings nor Validation lines (1, naming all four and `no phase headings`); a comment
          opened and closed on one line hides only that line (0); inside a fenced block `<!--` is content (0);
      A14 an ATX heading indented one to three spaces is a heading (CommonMark 4.2): an indented
          `### Phase` heading without a Validation line is reported (1, naming it), an indented `## What`
          satisfies its section (0); four spaces of indent make an indented code line, not a heading (1);
      A15 a phase heading with no Validation line at all is reported `<heading>: no Validation line` (1).
          The admitted code already did this; the case closes a gap of the oracle, not of the code;
      A16 every one of the seven seats missing is `missing seat: <seat>` naming that seat and no other (1).
          The admitted code already did this; the earlier cases exercised three seats only;
      A17 a briefs path that escapes RUN_DIR (`..` or absolute) is a malformed record (2). The admitted
          code already did this (A2); the earlier case constructed the dispatch-directory half only;
      A18 GEN must be a simple name (not empty, no `/`, not `.` or `..`): otherwise the record is refused
          before anything is read, exit 2, stderr `generation name is not a simple name: <GEN>`;
      A19 a closing fence may be followed by spaces or tabs (CommonMark 4.5), so a block closed by a fence
          with a trailing tab is closed (0).
  (f) generation g4 (2026-10-05) over 5a4d1d23, repair round 4:
      A20 the record file `RUN_DIR/GEN.record.json`, when it is a symlink, must resolve inside RUN_DIR:
          otherwise the record is malformed (2, `path escapes the run directory`); a symlink whose target
          stays inside RUN_DIR is read (0);
      A21 the other HTML block kinds of CommonMark 4.6 hide their lines as comment blocks (A13) do: type 1
          (`<pre`, `<script`, `<style`, `<textarea`, through the line with the closing tag), types 3 to 5
          (`<?` to `?>`, `<!X` to `>`, `<![CDATA[` to `]]>`), type 6 (a block-level tag such as `<div`,
          through the next blank line) and type 7 (a complete tag alone on a line, through the next blank
          line); a plan whose sections sit inside one is refused (1, naming all four); the same sections
          after a `<div>` and a blank line count (0);
      A22 an ATX heading is one to six `#` followed by a space, a tab or the end of the line (CommonMark
          4.2): a bare `##` is a heading and ends a phase block, so a phase whose Validation line follows
          one is reported (1); `##\tWhat` satisfies the What section (0);
      A23 a plan missing exactly one of the four sections is refused naming that section and no other
          (1, four cases). The admitted code already did this; the earlier cases removed all four at once
          or Open items alone;
      A24 a briefs entry that is present is always checked against its file, commit null or not: a
          differing digest is `brief digest mismatch: <dir>` (1), a matching one passes (0); a null
          commit waives only the requirement that every dispatch directory have an entry;
      A25 a Validation line indented one to three spaces counts (CommonMark paragraph indent, as A14
          for headings) (0); four spaces or a list item (`- Validation:`) do not (1).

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

    # (d) the g2 fault cases, synthetic
    four = "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n"
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        # A8
        for name, text in (("tilde", "```markdown\n~~~\n" + four + "```\n"),
                           ("shorter", "````\n```\n" + four + "````\n"),
                           ("info-string", "```text\n```markdown\n" + four + "```\n")):
            p = t / f"fence-{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != 1:
                failures.append(f"(d) A8 check_plan.py let a {name} fence close an open block: returned {code}, not 1")
            for section in ("What", "Done criteria", "Open items", "Phases"):
                if f"missing section: {section}" not in err:
                    failures.append(f"(d) A8 {name}: did not report `missing section: {section}`")
        p = t / "fence-longer-closer.md"
        p.write_text("```\nx\n````\n" + four)
        code, err = run("scripts/check_plan.py", str(p))
        if code != 0:
            failures.append(f"(d) A8 check_plan.py refused a block closed by a longer fence: {err.strip()[:200]}")
        # A10
        for name, head in (("Phasebook", "### Phasebook\n"), ("Phases", "### Phases\n")):
            p = t / f"phase-{name}.md"
            p.write_text("## What\n## Done criteria\n## Open items\n## Phases\n" + head + "Validation: `x`\n")
            code, err = run("scripts/check_plan.py", str(p))
            if code != 1 or "no phase headings" not in err:
                failures.append(f"(d) A10 check_plan.py on `{head.strip()}` returned {code}, stderr {err.strip()[:120]!r}; want 1 and `no phase headings`")
        # A9
        rd = t / "run"
        seven_ok(rd / "g9")
        record(rd, "g9")
        outside = t / "outside"
        outside.mkdir()
        target = outside / "attacker.json"
        target.write_text(json.dumps({"seat": "attacker#0", "ok": True}) + "\n")
        (rd / "g9" / "02-attacker.json").unlink()
        (rd / "g9" / "02-attacker.json").symlink_to(target)
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "path escapes the run directory" not in err or "02-attacker.json" not in err:
            failures.append(f"(d) A9 symlinked result outside RUN_DIR returned {code}, stderr {err.strip()[:120]!r}; want 2 naming the entry")
        (rd / "g9" / "02-attacker.json").unlink()
        inside = rd / "shared-attacker.json"
        inside.write_text(target.read_text())
        (rd / "g9" / "02-attacker.json").symlink_to(inside)
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(d) A9 symlinked result inside RUN_DIR returned {code}, not 0: {err.strip()[:120]}")
        # A11
        (rd / "g9" / "02-attacker.json").unlink()
        (rd / "g9" / "02-attacker.json").write_text(target.read_text())
        bf = rd / "g9" / "briefs.json"
        bf.write_text("[]\n")
        record(rd, "g9", commit="abc", briefs={"g9": {"path": "g9/briefs.json", "sha256": "0" * 64}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 1 or "brief digest mismatch: g9" not in err:
            failures.append(f"(d) A11 stale digest returned {code}, stderr {err.strip()[:120]!r}; want 1 and `brief digest mismatch: g9`")

    # (e) the g3 fault cases, synthetic
    sections = "## What\n## Done criteria\n## Open items\n## Phases\n"
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(e) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(e) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(e) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        # A12 and A15: a phase without a usable Validation line is named
        for name, vline in (("bare", "Validation:\n"), ("spaces", "Validation:   \n"),
                            ("paren-bare", "Validation (manual):\n"), ("none", "some text\n")):
            label = "A15" if name == "none" else "A12"
            plan_case(label, f"validation-{name}", sections + "### Phase 1: a\n" + vline, 1,
                      "Phase 1: a", "no Validation line")
        plan_case("A12", "validation-filled", sections + "### Phase 1: a\nValidation: seen red\n", 0)
        # A13: HTML comment blocks hide their lines
        plan_case("A13", "comment-all", "<!--\n" + four + "-->\n", 1,
                  "missing section: What", "missing section: Done criteria", "missing section: Open items",
                  "missing section: Phases", "no phase headings")
        plan_case("A13", "comment-indented", "   <!--\n" + four + "-->\n", 1, "no phase headings")
        plan_case("A13", "comment-one-line", "<!-- a note -->\n" + four, 0)
        plan_case("A13", "comment-in-fence", "```\n<!--\n```\n" + four, 0)
        # A14: indented ATX headings are headings; four spaces are not
        plan_case("A14", "indented-phase", four + "   ### Phase 2: b\ntext\n", 1, "Phase 2: b", "no Validation line")
        plan_case("A14", "indented-section", " ## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n", 0)
        plan_case("A14", "four-space-section", "    ## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n", 1,
                  "missing section: What", absent=("Done criteria", "Open items", "Phases"))
        # A19: tabs may follow a closing fence
        plan_case("A19", "fence-tab-closer", "```\nx\n```\t\n" + four, 0)
        plan_case("A19", "fence-space-closer", "```\nx\n``` \n" + four, 0)
        # A16: every seat missing is named, alone
        rd = t / "run"
        for i, seat in enumerate(SEATS):
            seven_ok(rd / "g9")
            (rd / "g9" / f"{i:02d}-{seat}.json").unlink()
            record(rd, "g9")
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != 1 or f"missing seat: {seat}" not in err:
                failures.append(f"(e) A16 missing {seat} returned {code}, stderr {err.strip()[:120]!r}; want 1 and `missing seat: {seat}`")
            others = [s for s in SEATS if s != seat and s in err]
            if others:
                failures.append(f"(e) A16 missing {seat} also named {others}")
        # A17: a briefs path that escapes RUN_DIR
        seven_ok(rd / "g9")
        for name, path in (("dotdot", "../g9/briefs.json"), ("absolute", str(t / "g9" / "briefs.json"))):
            record(rd, "g9", commit="abc", briefs={"g9": {"path": path, "sha256": "0" * 64}})
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != 2:
                failures.append(f"(e) A17 briefs path {name} returned {code}, not 2: {err.strip()[:120]!r}")
        # A18: GEN must be a simple name
        elsewhere = t / "elsewhere"
        seven_ok(elsewhere / "g9")
        record(elsewhere, "g9")
        for bad in ("../elsewhere/g9", "g9/", ".", ""):
            code, err = run("scripts/check_generation.py", str(rd), bad)
            if code != 2 or "generation name is not a simple name" not in err:
                failures.append(f"(e) A18 GEN {bad!r} returned {code}, stderr {err.strip()[:120]!r}; want 2 and `generation name is not a simple name`")
        record(rd, "g9")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(e) A18 the plain name g9 returned {code}, not 0: {err.strip()[:120]!r}")

    # (f) the g4 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(f) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(f) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(f) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        all_four = ("missing section: What", "missing section: Done criteria", "missing section: Open items",
                    "missing section: Phases")
        # A21: the other HTML block kinds hide their lines
        for name, open_, close in (("pre", "<pre>\n", "</pre>\n"), ("script", "<script>\n", "</script>\n"),
                                   ("style", "<style>\n", "</style>\n"), ("php", "<?php\n", "?>\n"),
                                   ("doctype", "<!DOCTYPE html\n", ">\n"), ("cdata", "<![CDATA[\n", "]]>\n"),
                                   ("div", "<div>\n", "</div>\n"), ("custom", "<custom>\n", "</custom>\n")):
            plan_case("A21", f"html-{name}", open_ + four + close, 1, *all_four, "no phase headings")
        plan_case("A21", "html-div-blank", "<div>\n</div>\n\n" + four, 0)
        plan_case("A21", "html-custom-blank", "<custom>\n\n" + four, 0)
        plan_case("A21", "html-pre-after-blank", "<pre>\n\n" + four + "</pre>\n", 1, *all_four)
        # A22: a bare ## is a heading
        plan_case("A22", "bare-heading", sections + "### Phase 1: a\n##\nValidation: `x`\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A22", "tab-heading", "##\tWhat\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n", 0)
        # A23: each section missing alone is named alone
        for missing in ("What", "Done criteria", "Open items", "Phases"):
            text = "".join(f"## {s}\n" for s in ("What", "Done criteria", "Open items", "Phases") if s != missing)
            text += "### Phase 1: a\nValidation: `x`\n"
            others = tuple(f"missing section: {s}" for s in ("What", "Done criteria", "Open items", "Phases") if s != missing)
            plan_case("A23", f"missing-{missing.replace(' ', '-')}", text, 1, f"missing section: {missing}", absent=others)
        # A25: an indented Validation line counts; four spaces or a list item do not
        plan_case("A25", "validation-indented", sections + "### Phase 1: a\n   Validation: `x`\n", 0)
        plan_case("A25", "validation-four-spaces", sections + "### Phase 1: a\n    Validation: `x`\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A25", "validation-list-item", sections + "### Phase 1: a\n- Validation: `x`\n", 1, "Phase 1: a", "no Validation line")
        # A20: the record file itself as a symlink
        rd = t / "run"
        seven_ok(rd / "g9")
        outside = t / "elsewhere"
        outside.mkdir()
        (outside / "g9.record.json").write_text(json.dumps({"generation": "g9", "commit": None, "dispatch_dirs": ["g9"], "holes": []}) + "\n")
        (rd / "g9.record.json").symlink_to(outside / "g9.record.json")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "path escapes the run directory" not in err:
            failures.append(f"(f) A20 record symlinked outside RUN_DIR returned {code}, stderr {err.strip()[:120]!r}; want 2 and `path escapes the run directory`")
        (rd / "g9.record.json").unlink()
        (rd / "records").mkdir()
        (rd / "records" / "g9.record.json").write_text((outside / "g9.record.json").read_text())
        (rd / "g9.record.json").symlink_to(rd / "records" / "g9.record.json")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(f) A20 record symlinked inside RUN_DIR returned {code}, not 0: {err.strip()[:120]!r}")
        (rd / "g9.record.json").unlink()
        # A24: a present briefs entry is checked even with a null commit
        bf = rd / "g9" / "briefs.json"
        bf.write_text("[]\n")
        record(rd, "g9", briefs={"g9": {"path": "g9/briefs.json", "sha256": "0" * 64}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 1 or "brief digest mismatch: g9" not in err:
            failures.append(f"(f) A24 stale digest with a null commit returned {code}, stderr {err.strip()[:120]!r}; want 1 and `brief digest mismatch: g9`")
        record(rd, "g9", briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(bf.read_bytes()).hexdigest()}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(f) A24 matching digest with a null commit returned {code}, not 0: {err.strip()[:120]!r}")

    for f in failures:
        print(f, file=sys.stderr)
    print("phase0 sealed check:", "red" if failures else "green", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

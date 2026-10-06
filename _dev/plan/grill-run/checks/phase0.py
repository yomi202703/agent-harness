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
  (g) generation g5 (2026-10-05) over d4807882, repair round 5:
      A26 a backtick fence opener whose info string contains a backtick is not a fence (CommonMark 4.5):
          the line is text and a phase heading after it is visible (1, naming the phase); a tilde fence
          opener may carry a backtick in its info string and is a fence (0);
      A27 a fence opened inside a list item (a list marker `-`, `+`, `*` or digits with `.` or `)`,
          then one to four spaces, then the fence) hides its lines like a top-level fence: a plan that
          is entirely such a block is refused (1, naming all four and `no phase headings`); the block
          closes on a matching fence indented to the item's content, and the plan after it counts (0);
      A28 a setext heading (CommonMark 4.3: a paragraph line followed by a line of `=` or `-` alone,
          at most three spaces in) is a heading of level 1 or 2 and ends a phase block, so a Validation
          line after it does not serve the phase (1, naming it); a `---` line after a blank line is a
          thematic break and ends nothing (0);
      A29 a result file or the record whose JSON object repeats a key is malformed (2, `duplicate key:
          <key>`): Python's reader would keep the last value and a contradictory `ok` would pass silently;
      A30 a kind-7 HTML block (A21) cannot interrupt a paragraph (CommonMark 4.6): a complete tag on the
          line after a text line is text, and a phase heading after it is visible (1, naming the phase);
          after a blank line it starts the block (0); a kind-6 tag (`<div>`) may interrupt a paragraph (0);
      A31 the containment refusal of A9 covers the files the check reads, the result files and the
          briefs file named by the record: a symlinked `ledger.json` resolving outside RUN_DIR is not
          read and not refused (0); a symlinked briefs file resolving outside RUN_DIR is refused (2);
      A32 a declared hole that is not one of the seven seat names is malformed (2, `unknown hole:
          <name>`): a misspelt hole beside seven landed results used to pass;
      A33 a seat whose only result says `ok: false` is `missing seat: <seat>`, naming that seat and no
          other (1, seven cases). The admitted code already did this; A16 removed the files instead, so a
          checker that trusted every non-attacker result stayed green.
      The run helper gets a timeout (120 s) so a candidate that does not terminate is red, not a hang.
  (h) the g6 fault cases (audit round 6; A37 is plan text before the owner, P-l, and pins nothing):
      A34 a setext underline makes the whole preceding paragraph the heading (CommonMark 4.3), so a
          Validation line inside that paragraph is heading text and does not serve the phase (1, naming
          it); after a blank line only the lines below the blank are the heading (0); a Validation line
          directly over the underline is heading text (1, the consequence A28 left unpinned);
      A35 a fence opened on a continuation line of a list item (indented to the item's content) belongs to
          the item: its lines are hidden, and it ends when the item ends at a line indented less, which is
          then read normally (0 for a plan after it with no closing fence; 1 naming the visible phase and
          not the hidden one); a closed one is unchanged (0);
      A36 a `*.json` entry of a dispatch directory that is not a readable file once symlinks are followed
          (a dangling symlink, a symlink loop, a directory) is malformed (2, `could not read JSON`, naming
          the entry): the admitted code skipped such an entry silently, against its own every-`*.json` rule;
      A38 a result whose `ok` is missing or not a JSON boolean is malformed (2, `boolean 'ok'`): the
          admitted code did this; no case built such a result, so a checker counting a missing `ok` as
          landed stayed green;
      A39 a record whose `generation` is not the GEN it is checked under is malformed (2, `key
          'generation'`), including `g9.record.json` symlinked to another generation's record: the admitted
          code did this; every record the check wrote carried its own GEN, so a checker without the line
          stayed green.
  (i) the g7 fault cases (audit round 7):
      A40 the continuation lines of a list item (indented to the item's content, A27 and A35) are the
          item's, not the plan's: a Validation line, a phase heading or a section heading there does not
          count (1, naming what is then missing); once the item has ended at a line indented less, the
          plan is read normally (0); an indented line with no list item above it is top-level as before (0);
      A41 a block-quote line (`>`) or a list-marker line ends the paragraph for the setext rule (CommonMark
          4.3, 5.1, 5.2), so a `---` after one is a thematic break and the Validation line above stands (0,
          three shapes); `text` then `---` stays a heading (A34);
      A42 a NUL character in a dispatch name or a briefs path is a malformed record (2, no traceback): the
          admitted code let `ValueError` escape as a traceback and exit 1;
      A43 a result whose `seat` is missing or not a string is malformed (2, `string 'seat'`): the admitted
          code did this; no case built one, so a checker accepting any seat stayed green;
      A44 a `*.json` entry, or the briefs file the record names, that is not a regular file once symlinks
          are followed is refused before it is opened (2, `not a regular file`): a FIFO with no writer made
          the admitted code block forever; the ledger is never opened, so a FIFO `ledger.json` is nothing (0);
      A45 the briefs file the record names must parse as a JSON list (2, `not a JSON list`, with the
          digest matching): the admitted code let a record name a seat result as a directory's briefs file
          and so silence that result; the real briefs files are lists.
  (j) the g8 fault cases (audit round 8):
      A46 lazy continuation (CommonMark 5.1, 5.2): an unindented paragraph line right after a list item's
          or a block quote's paragraph line continues that paragraph and is the container's, not the
          plan's (1, naming the phase, for `- note` then `Validation: x`, for `- note`, `  more`, then
          `Validation: x`, and for `> note` then `Validation: x`); after a blank line the container has
          ended and the line is the plan's (0, both shapes);
      A47 a bare list marker (`-` alone, an item that starts with a blank line) opens the item with a
          content indent of marker width plus one, so an indented Validation line right under it is the
          item's (1, as for A40); the admitted code required text on the marker line. Its second fixture,
          a bare marker, a blank line and an indented plan, pinned 1 in round 8 and pins 0 since round 9:
          CommonMark 5.2 lets an item begin with at most one blank line, so the item is empty and the plan
          below it is top-level (failure record f-ah-20261005-185527, A55 below);
      A48 a record file that is not a regular file once symlinks are followed is refused before it is
          opened (2, `not a regular file`): A44 guarded the result entries and the briefs file, and a FIFO at
          `RUN_DIR/GEN.record.json` still made the admitted code block forever;
      A49 a briefs file that is a JSON list and repeats a key in one of its objects is malformed (2,
          `duplicate key: <key>`, with the digest matching): the admitted code did this; no case built one;
      A50 a result entry must resolve inside its own dispatch directory: a symlink resolving elsewhere inside
          RUN_DIR (another generation's dispatch directory, or RUN_DIR itself) is refused (2, `path escapes
          the dispatch directory`, naming the entry), because another generation's result could otherwise
          discharge a seat that never landed. This replaces A9's inside-RUN_DIR case, which pinned the
          opposite from round 1 and is the premise of failure record f-ah-20261005-180809; a symlink
          resolving inside its own dispatch directory is still read (0).
  (k) the g9 fault cases (audit round 9):
      A51 a tab after a list marker is marker padding (CommonMark 5.2, tabs as columns), so `-` TAB `note`
          opens an item and the next text line, indented or not, is the item's paragraph (1, naming the
          phase, for `-` TAB `note` then `  Validation: x`, and then `Validation: x`); after a blank line the
          line is the plan's (0); the admitted code admitted spaces only and read the line as the plan's;
      A52 a result file, or the record, whose JSON holds `NaN`, `Infinity` or `-Infinity` is not JSON (RFC
          8259) and is refused as unreadable (2, `could not read JSON`): the admitted code took Python's
          default reader, which accepts them, so seven results carrying `"payload": NaN` passed;
      A53 a dispatch directory named by the record that is itself a symlink is a malformed record (2,
          `dispatch directory is a symlink`, naming the directory): `RUN_DIR/g9 -> RUN_DIR/g1` with
          `dispatch_dirs: ["g9"]` read g1's seven regular results, the route one level above A50;
      A54 a plan that is not a regular file once symlinks are followed is refused before it is opened
          (2, `not a regular file`): a FIFO named as PLAN made the admitted check_plan.py block forever,
          the class A44 and A48 closed in check_generation.py only;
      A55 the A47 bare-marker fixture turned (see A47): a bare marker, a blank line and an indented plan
          is a plan (0), the empty item having ended at the blank line; a bare marker directly followed
          by an indented Validation line is still the item's (1);
      A56 a labelled Validation line carrying content (`Validation (manual): x`, `Validation(b): x`) is the
          phase's Validation line (0): until this round the check fed the labelled form bare only (A12,
          expecting 1), and the real plan's Phase 0 carries a plain line beside its labelled one, so a tree
          refusing the label stayed green; the admitted code already accepts it (an oracle gap, as A10 was).
  (l) the g10 fault cases (audit round 10):
      A57 a briefs file is a JSON list whose objects hold `seat` and `brief` (Targets (b) as P-i amended it),
          so a list holding anything else, `[42]`, `[{}]`, `[{"seat": "attacker"}]`, `[{"brief": "x"}]`,
          `[{"x": 1}]`, `[{"seat": 1, "brief": "x"}]`, named as a dispatch directory's briefs file with a
          matching digest is a malformed record (2, `not a list of objects holding seat and brief`); the
          admitted code tested only that the document is a list (A45), the ground on which round 8 dropped
          the element shape, which the P-i ruling then overturned (a ruling revised the design, so no
          failure record; the dropped row was not retriggered by the ruling, which is the round-10 slip);
          an object carrying more keys beside the two is still a brief (0);
      A58 only a bullet or a `1.` item may interrupt a paragraph (CommonMark 5.2), so `Validation: x`,
          `2. note`, `---` is one setext heading and the phase has no Validation line (1, naming the phase;
          `5. item` likewise), where the admitted code let every ordered marker end the paragraph and
          passed the plan (the shape the round-7 log left for a seat to name); `1. note` and `- note` do
          interrupt, so the Validation paragraph stands (0), as it does with no `---` after `2. note` and
          after a blank line;
      A59 every component of a dispatch directory's name under RUN_DIR is judged with `lstat`, not the last
          alone: `RUN_DIR/g9 -> RUN_DIR/g1` with `dispatch_dirs: ["g9/dispatch"]` read g1's seven regular
          results under the A53 rule (2, `dispatch directory is a symlink`, naming the recorded name);
          RUN_DIR itself may still be reached through a symlink; the real nested directory passes (0);
      A60 a briefs file holding `NaN` is refused as not JSON like a result or the record (2, `could not read
          JSON`, naming the briefs file): the A52 cases fed results and the record only, so a tree dropping
          the briefs reader's refusal stayed green; the admitted code refuses it (an oracle gap, as A56 was).
  (m) the g11 fault cases (audit round 11):
      A61 a line ends at LF, CR or CRLF only (CommonMark 2.1); form feed, vertical tab, U+2028 and the other
          characters Python's `str.splitlines()` breaks on are text inside a line, so a skeleton whose
          newlines are form feeds is one line with no section (1, every section missing), `note` FF
          `Validation: x` after a phase heading is one line of text that is no Validation line (1), and
          `intro` VT `## What` is no heading (1, `missing section: What`); CR and CRLF endings are lines (0);
          the admitted code split with `splitlines()` and admitted each;
      A62 an ordered item that cannot interrupt a paragraph cannot do so by holding a fence: `Validation: x`,
          `2. ```, `---` is one setext heading (1, naming the phase), where the admitted code decided the
          list-fence branch before A58's interruption test and passed it; `1. ``` interrupts and the
          Validation paragraph stands (0);
      A63 a brief whose `brief` is not a string is not a brief (2, `not a list of objects holding seat and
          brief`): section (l) fed a non-string `seat` only (an oracle gap; the admitted code refuses it);
      A64 a record of the wrong shape is malformed (2): not a JSON object (`record is not a JSON object`), a
          missing key (`record is missing key 'holes'`), `commit` neither string nor null (`key 'commit'
          must be a string or null`), `dispatch_dirs` or `holes` not a list of strings (`key 'dispatch_dirs'
          must be a list of strings`, `key 'holes' must be a list of strings`), `briefs` not an object (`key
          'briefs' must be an object`), a briefs entry without string `path` and `sha256` (`briefs['g9']
          must be an object with string 'path' and 'sha256'`): no sealed case built one, so a tree dropping
          the record's shape block stayed green (an oracle gap; the admitted code refuses each);
      A65 a briefs entry keyed on a name outside `dispatch_dirs` is checked too (Targets (b): every brief
          digest the record carries), a stale one failing (1, `brief digest mismatch: g1`) and a matching one
          passing (0): every sealed mapping was keyed on the dispatch directory (an oracle gap).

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
    try:
        r = subprocess.run([sys.executable, *argv], cwd=ROOT, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 124, "timed out after 120 s"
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
        # Until round 8 this case wanted 0 (a symlink resolving anywhere inside RUN_DIR was read); A50 and
        # failure record f-ah-20261005-180809 turned it: a result resolves inside its own dispatch directory.
        if code != 2 or "path escapes the dispatch directory" not in err or "02-attacker.json" not in err:
            failures.append(f"(d) A9/A50 symlinked result inside RUN_DIR but outside its dispatch directory returned {code}, stderr {err.strip()[:120]!r}; want 2 and `path escapes the dispatch directory` naming the entry")
        (rd / "g9" / "02-attacker.json").unlink()
        (rd / "g9" / "attacker-real.json").write_text(target.read_text())
        (rd / "g9" / "02-attacker.json").symlink_to(rd / "g9" / "attacker-real.json")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(d) A9/A50 symlinked result inside its own dispatch directory returned {code}, not 0: {err.strip()[:120]}")
        (rd / "g9" / "attacker-real.json").unlink()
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

    # (g) the g5 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(g) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(g) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(g) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        all_four = ("missing section: What", "missing section: Done criteria", "missing section: Open items",
                    "missing section: Phases")
        validated = sections + "### Phase 1: a\nValidation: `x`\n"
        # A26: a backtick fence opener with a backtick in its info string is not a fence
        plan_case("A26", "fence-bad-info", validated + "```bad`info\n### Phase 2: b\n", 1, "Phase 2: b", "no Validation line")
        plan_case("A26", "fence-tilde-bad-info", validated + "~~~bad`info\n### Phase 2: b\n~~~\n", 0)
        # A27: a fence inside a list item hides its lines
        plan_case("A27", "list-fenced-plan",
                  "- ```markdown\n  ## What\n  ## Done criteria\n  ## Open items\n  ## Phases\n  ### Phase 1: a\n  Validation: x\n  ```\n",
                  1, *all_four, "no phase headings")
        plan_case("A27", "ordered-list-fenced-plan",
                  "1. ```\n   ## What\n   ## Done criteria\n   ## Open items\n   ## Phases\n   ### Phase 1: a\n   Validation: x\n   ```\n",
                  1, *all_four, "no phase headings")
        plan_case("A27", "list-fence-closed", "- ```\n  x\n  ```\n" + four, 0)
        # A28: setext headings end a phase block; a thematic break does not
        plan_case("A28", "setext-h2", sections + "### Phase 1: a\n\nOther section\n-------------\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A28", "setext-h1", sections + "### Phase 1: a\n\nOther section\n=============\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A28", "thematic-break", sections + "### Phase 1: a\n\n---\nValidation: x\n", 0)
        # A30: a kind-7 HTML block cannot interrupt a paragraph; kind 6 can
        plan_case("A30", "html-custom-interrupt", sections + "### Phase 1: a\nValidation: x\ntext\n<custom>\n### Phase 2: b\n", 1, "Phase 2: b", "no Validation line")
        plan_case("A30", "html-custom-after-blank", sections + "### Phase 1: a\nValidation: x\n\n<custom>\n### Phase 2: b\n", 0)
        plan_case("A30", "html-div-interrupt", sections + "### Phase 1: a\nValidation: x\ntext\n<div>\n### Phase 2: b\n", 0)
        # A29: a repeated key in a result or the record is malformed
        rd = t / "run"
        seven_ok(rd / "g9")
        (rd / "g9" / "00-coldread.json").write_text('{"seat": "coldread#0", "ok": false, "ok": true}\n')
        record(rd, "g9")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "duplicate key: ok" not in err:
            failures.append(f"(g) A29 result with a repeated `ok` key returned {code}, stderr {err.strip()[:120]!r}; want 2 and `duplicate key: ok`")
        seven_ok(rd / "g9")
        (rd / "g9.record.json").write_text('{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [], "holes": ["attacker"]}\n')
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "duplicate key: holes" not in err:
            failures.append(f"(g) A29 record with a repeated `holes` key returned {code}, stderr {err.strip()[:120]!r}; want 2 and `duplicate key: holes`")
        # A32: an unknown hole name is malformed
        for bad in ("chatgpt", "opus-refuter"):
            record(rd, "g9", holes=[bad])
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != 2 or f"unknown hole: {bad}" not in err:
                failures.append(f"(g) A32 hole {bad!r} beside seven landed results returned {code}, stderr {err.strip()[:120]!r}; want 2 and `unknown hole: {bad}`")
        # A33: a seat whose only result is ok:false is missing
        for i, seat in enumerate(SEATS):
            seven_ok(rd / "g9")
            (rd / "g9" / f"{i:02d}-{seat}.json").write_text(json.dumps({"seat": f"{seat}#0", "ok": False, "error": "x"}) + "\n")
            record(rd, "g9")
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != 1 or f"missing seat: {seat}" not in err:
                failures.append(f"(g) A33 {seat} ok:false returned {code}, stderr {err.strip()[:120]!r}; want 1 and `missing seat: {seat}`")
            others = [s for s in SEATS if s != seat and s in err]
            if others:
                failures.append(f"(g) A33 {seat} ok:false also named {others}")
        # A31: containment covers what is read; a symlinked ledger.json is neither
        seven_ok(rd / "g9")
        record(rd, "g9")
        outside = t / "elsewhere"
        outside.mkdir()
        (outside / "ledger.json").write_text("{}\n")
        (rd / "g9" / "ledger.json").symlink_to(outside / "ledger.json")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(g) A31 symlinked ledger.json outside RUN_DIR returned {code}, not 0: {err.strip()[:120]!r}")
        (rd / "g9" / "ledger.json").unlink()
        (outside / "briefs.json").write_text("[]\n")
        (rd / "g9" / "briefs.json").symlink_to(outside / "briefs.json")
        record(rd, "g9", briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(b"[]\n").hexdigest()}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "path escapes the run directory" not in err:
            failures.append(f"(g) A31 symlinked briefs file outside RUN_DIR returned {code}, stderr {err.strip()[:120]!r}; want 2 and `path escapes the run directory`")

    # (h) the g6 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(h) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(h) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(h) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        # A34: a setext underline takes the whole paragraph as heading text
        plan_case("A34", "setext-multi-line", sections + "### Phase 1: a\nValidation: `x`\ntrailing\n---\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A34", "setext-multi-line-eq", sections + "### Phase 1: a\nValidation: `x`\ntrailing\n===\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A34", "setext-after-blank", sections + "### Phase 1: a\nValidation: `x`\n\ntrailing\n---\n", 0)
        plan_case("A34", "setext-validation-underlined", sections + "### Phase 1: a\nValidation: x\n---\n", 1, "Phase 1: a", "no Validation line")
        # A35: a fence on a continuation line of a list item ends with the item
        plan_case("A35", "list-fence-continuation-unclosed", "- example\n  ```\n  content\n" + four, 0)
        plan_case("A35", "list-fence-continuation-closed", "- example\n  ```\n  content\n  ```\n" + four, 0)
        plan_case("A35", "list-fence-continuation-hides", "- example\n  ```\n  ### Phase 9: x\n" + sections + "### Phase 1: a\n",
                  1, "Phase 1: a", "no Validation line", absent=("Phase 9",))
        # A36: a *.json entry that is not a readable file is malformed
        rd = t / "run"
        for name, make in (("dangling", lambda p: p.symlink_to(p.parent / "nowhere.json")),
                           ("loop", lambda p: p.symlink_to(p)),
                           ("dir", lambda p: p.mkdir())):
            seven_ok(rd / "g9")
            record(rd, "g9")
            entry = rd / "g9" / f"zz-{name}.json"
            make(entry)
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != 2 or "could not read JSON" not in err or entry.name not in err:
                failures.append(f"(h) A36 {name} *.json entry returned {code}, stderr {err.strip()[:120]!r}; want 2 and `could not read JSON` naming {entry.name}")
            if entry.is_dir():
                entry.rmdir()
            else:
                entry.unlink()
        # A38: a result whose ok is missing or not a boolean is malformed
        for name, body in (("missing-ok", '{"seat": "attacker#0"}'),
                           ("string-ok", '{"seat": "attacker#0", "ok": "true"}'),
                           ("int-ok", '{"seat": "attacker#0", "ok": 1}')):
            seven_ok(rd / "g9")
            record(rd, "g9")
            (rd / "g9" / "02-attacker.json").write_text(body + "\n")
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != 2 or "boolean 'ok'" not in err:
                failures.append(f"(h) A38 {name} returned {code}, stderr {err.strip()[:120]!r}; want 2 and `boolean 'ok'`")
        # A39: the record's generation must be the GEN it is checked under
        seven_ok(rd / "g9")
        (rd / "g9.record.json").write_text('{"generation": "g1", "commit": null, "dispatch_dirs": ["g9"], "holes": []}\n')
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "key 'generation'" not in err:
            failures.append(f"(h) A39 record naming generation g1 returned {code}, stderr {err.strip()[:120]!r}; want 2 and `key 'generation'`")
        (rd / "g9.record.json").unlink()
        record(rd, "g1", dispatch_dirs=["g9"])
        (rd / "g9.record.json").symlink_to(rd / "g1.record.json")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "key 'generation'" not in err:
            failures.append(f"(h) A39 g9.record.json symlinked to g1's record returned {code}, stderr {err.strip()[:120]!r}; want 2 and `key 'generation'`")

    # (i) the g7 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(i) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(i) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(i) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        all_four = ("missing section: What", "missing section: Done criteria", "missing section: Open items",
                    "missing section: Phases")
        # A40: a list item's continuation lines are not plan structure
        plan_case("A40", "list-item-validation", sections + "### Phase 1: a\n- note\n  Validation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A40", "list-item-phase", sections + "- note\n  ### Phase 1: a\n  Validation: x\n", 1, "no phase headings")
        plan_case("A40", "list-item-plan",
                  "- example\n\n  ## What\n  ## Done criteria\n  ## Open items\n  ## Phases\n  ### Phase 1: a\n  Validation: x\n",
                  1, *all_four, "no phase headings")
        plan_case("A40", "list-item-ended", sections + "- note\n\n### Phase 1: a\nValidation: x\n", 0)
        plan_case("A40", "indented-no-item", sections + "### Phase 1: a\ntext\n\n  Validation: x\n", 0)
        # A41: a block-quote or list-marker line ends the paragraph for the setext rule
        plan_case("A41", "quote-then-rule", sections + "### Phase 1: a\nValidation: x\n> note\n---\n", 0)
        plan_case("A41", "list-then-rule", sections + "### Phase 1: a\nValidation: x\n- item\n---\n", 0)
        plan_case("A41", "item-rule-then-validation", sections + "### Phase 1: a\n- item\n---\nValidation: x\n", 0)
        # A42: a NUL in a dispatch name or briefs path is malformed, not a traceback
        rd = t / "run"
        seven_ok(rd / "g9")
        record(rd, "g9", dispatch_dirs=["g9\u0000"])
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "Traceback" in err:
            failures.append(f"(i) A42 NUL in a dispatch name returned {code}, stderr {err.strip()[:120]!r}; want 2 and no traceback")
        record(rd, "g9", briefs={"g9": {"path": "g9/br\u0000iefs.json", "sha256": "0" * 64}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "Traceback" in err:
            failures.append(f"(i) A42 NUL in a briefs path returned {code}, stderr {err.strip()[:120]!r}; want 2 and no traceback")
        # A43: a result whose seat is missing or not a string is malformed
        for name, body in (("missing-seat", '{"ok": true}'), ("int-seat", '{"seat": 7, "ok": true}'),
                           ("null-seat", '{"seat": null, "ok": true}')):
            seven_ok(rd / "g9")
            record(rd, "g9")
            (rd / "g9" / "02-attacker.json").write_text(body + "\n")
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != 2 or "string 'seat'" not in err:
                failures.append(f"(i) A43 {name} returned {code}, stderr {err.strip()[:120]!r}; want 2 and `string 'seat'`")
        # A44: an entry that is not a regular file is refused before it is opened
        seven_ok(rd / "g9")
        record(rd, "g9")
        fifo = rd / "g9" / "zz-fifo.json"
        os.mkfifo(fifo)
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "not a regular file" not in err or fifo.name not in err:
            failures.append(f"(i) A44 FIFO *.json entry returned {code}, stderr {err.strip()[:120]!r}; want 2 and `not a regular file` naming {fifo.name}")
        fifo.unlink()
        bfifo = rd / "g9" / "briefs.json"
        os.mkfifo(bfifo)
        record(rd, "g9", briefs={"g9": {"path": "g9/briefs.json", "sha256": "0" * 64}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "not a regular file" not in err:
            failures.append(f"(i) A44 FIFO briefs file returned {code}, stderr {err.strip()[:120]!r}; want 2 and `not a regular file`")
        bfifo.unlink()
        record(rd, "g9")
        os.mkfifo(rd / "g9" / "ledger.json")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(i) A44 FIFO ledger.json returned {code}, not 0: {err.strip()[:120]!r}")
        (rd / "g9" / "ledger.json").unlink()
        # A45: the briefs file must be a JSON list; a seat result named as briefs is malformed
        seven_ok(rd / "g9")
        bad = rd / "g9" / "zz-bad.json"
        bad.write_text('{"seat": "attacker#1", "ok": false, "ok": true}\n')
        record(rd, "g9", briefs={"g9": {"path": "g9/zz-bad.json", "sha256": hashlib.sha256(bad.read_bytes()).hexdigest()}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "not a JSON list" not in err:
            failures.append(f"(i) A45 corrupt result named as the briefs file returned {code}, stderr {err.strip()[:120]!r}; want 2 and `not a JSON list`")
        bad.write_text('{"seat": "attacker#1", "ok": true}\n')
        record(rd, "g9", briefs={"g9": {"path": "g9/zz-bad.json", "sha256": hashlib.sha256(bad.read_bytes()).hexdigest()}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "not a JSON list" not in err:
            failures.append(f"(i) A45 seat result named as the briefs file returned {code}, stderr {err.strip()[:120]!r}; want 2 and `not a JSON list`")
        bad.unlink()
        bf = rd / "g9" / "briefs.json"
        bf.write_text('[{"seat": "attacker", "brief": "x"}]\n')
        record(rd, "g9", briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(bf.read_bytes()).hexdigest()}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(i) A45 list briefs file with a matching digest returned {code}, not 0: {err.strip()[:120]!r}")

    # (j) the g8 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(j) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(j) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(j) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        all_four = ("missing section: What", "missing section: Done criteria", "missing section: Open items",
                    "missing section: Phases")
        # A46: lazy continuation lines belong to the container
        plan_case("A46", "list-lazy", sections + "### Phase 1: a\n- note\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A46", "list-lazy-more", sections + "### Phase 1: a\n- note\n  more\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A46", "quote-lazy", sections + "### Phase 1: a\n> note\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A46", "list-blank-then-validation", sections + "### Phase 1: a\n- note\n\nValidation: x\n", 0)
        plan_case("A46", "quote-blank-then-validation", sections + "### Phase 1: a\n> note\n\nValidation: x\n", 0)
        # A47: a bare list marker opens an item
        plan_case("A47", "empty-marker-validation", sections + "### Phase 1: a\n-\n  Validation: x\n", 1, "Phase 1: a", "no Validation line")
        # Round 8 wanted 1 here (the item kept open past the blank line); failure record f-ah-20261005-185527
        # turned it: CommonMark 5.2 ends an item that begins with a blank line at the next one, and the
        # indented plan below is top-level (A55).
        plan_case("A47/A55", "empty-marker-plan",
                  "-\n\n  ## What\n  ## Done criteria\n  ## Open items\n  ## Phases\n  ### Phase 1: a\n  Validation: x\n",
                  0, absent=all_four + ("no phase headings",))
        # A48: a record that is not a regular file is refused before it is opened
        rd = t / "run"
        seven_ok(rd / "g9")
        os.mkfifo(rd / "g9.record.json")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "not a regular file" not in err:
            failures.append(f"(j) A48 FIFO record returned {code}, stderr {err.strip()[:120]!r}; want 2 and `not a regular file`")
        (rd / "g9.record.json").unlink()
        # A49: a list briefs file with a repeated key is malformed
        bf = rd / "g9" / "briefs.json"
        bf.write_text('[{"seat": "attacker", "seat": "x", "brief": "y"}]\n')
        record(rd, "g9", briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(bf.read_bytes()).hexdigest()}})
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "duplicate key: seat" not in err:
            failures.append(f"(j) A49 list briefs file with a repeated key returned {code}, stderr {err.strip()[:120]!r}; want 2 and `duplicate key: seat`")
        bf.unlink()
        # A50: a result entry resolves inside its own dispatch directory
        seven_ok(rd / "g1")
        seven_ok(rd / "g9")
        (rd / "g9" / "02-attacker.json").unlink()
        (rd / "g9" / "02-attacker.json").symlink_to(Path("..") / "g1" / "02-attacker.json")
        record(rd, "g9")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "path escapes the dispatch directory" not in err or "02-attacker.json" not in err:
            failures.append(f"(j) A50 result symlinked into another generation's dispatch directory returned {code}, stderr {err.strip()[:120]!r}; want 2 and `path escapes the dispatch directory` naming the entry")

    # (k) the g9 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(k) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(k) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(k) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        # A51: a tab after the marker is marker padding
        plan_case("A51", "tab-marker-indented", sections + "### Phase 1: a\n-\tnote\n  Validation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A51", "tab-marker-lazy", sections + "### Phase 1: a\n-\tnote\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A51", "tab-marker-ordered", sections + "### Phase 1: a\n1.\tnote\n  Validation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A51", "tab-marker-blank-then-validation", sections + "### Phase 1: a\n-\tnote\n\nValidation: x\n", 0)
        # A56: a labelled Validation line with content is accepted (oracle gap named by the g9 attacker)
        plan_case("A56", "validation-paren-filled", sections + "### Phase 1: a\nValidation (manual): x\n", 0,
                  absent=("no Validation line",))
        plan_case("A56", "validation-paren-nospace-filled", sections + "### Phase 1: a\nValidation(b): seen\n", 0,
                  absent=("no Validation line",))
        # A54: a plan that is not a regular file is refused before it is opened
        os.mkfifo(t / "plan.fifo")
        code, err = run("scripts/check_plan.py", str(t / "plan.fifo"))
        if code != 2 or "not a regular file" not in err:
            failures.append(f"(k) A54 FIFO plan returned {code}, stderr {err.strip()[:120]!r}; want 2 and `not a regular file`")
        # A52: NaN and Infinity are not JSON
        rd = t / "run"
        seven_ok(rd / "g9")
        for name, const in (("00-coldread.json", "NaN"), ("01-assumption.json", "Infinity"), ("03-citation.json", "-Infinity")):
            (rd / "g9" / name).write_text('{"seat": "%s", "ok": true, "payload": %s}\n' % (name[3:-5] + "#0", const))
            record(rd, "g9")
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != 2 or "could not read JSON" not in err or name not in err:
                failures.append(f"(k) A52 result holding {const} returned {code}, stderr {err.strip()[:120]!r}; want 2 and `could not read JSON` naming {name}")
            seven_ok(rd / "g9")
        (rd / "g9.record.json").write_text('{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [], "briefs": {}, "cost": NaN}\n')
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "could not read JSON" not in err:
            failures.append(f"(k) A52 record holding NaN returned {code}, stderr {err.strip()[:120]!r}; want 2 and `could not read JSON`")
        # A53: a dispatch directory that is a symlink is a malformed record
        seven_ok(rd / "g1")
        (rd / "g9").rename(rd / "g9-real")
        (rd / "g9").symlink_to(rd / "g1")
        record(rd, "g9")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "dispatch directory is a symlink" not in err or "g9" not in err:
            failures.append(f"(k) A53 dispatch directory symlinked to another generation's returned {code}, stderr {err.strip()[:120]!r}; want 2 and `dispatch directory is a symlink` naming g9")
        (rd / "g9").unlink()
        (rd / "g9-real").rename(rd / "g9")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(k) A53 control (real dispatch directory) returned {code}, not 0: {err.strip()[:120]!r}")

    # (l) the g10 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_text(text)
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(l) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(l) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(l) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        # A58: only a bullet or a `1.` item interrupts a paragraph; `2.` does not, so `---` makes a setext heading
        plan_case("A58", "ordered-two-setext", sections + "### Phase 1: a\nValidation: x\n2. note\n---\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A58", "ordered-five-setext", sections + "### Phase 1: a\nValidation: x\n5. item\n---\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A58", "ordered-one-setext", sections + "### Phase 1: a\nValidation: x\n1. note\n---\n", 0, absent=("no Validation line",))
        plan_case("A58", "bullet-setext", sections + "### Phase 1: a\nValidation: x\n- note\n---\n", 0, absent=("no Validation line",))
        plan_case("A58", "ordered-two-no-underline", sections + "### Phase 1: a\nValidation: x\n2. note\n", 0, absent=("no Validation line",))
        plan_case("A58", "ordered-two-after-blank", sections + "### Phase 1: a\nValidation: x\n\n2. note\n---\n", 0, absent=("no Validation line",))

        rd = t / "run"

        def briefs_case(label: str, text: str, want: int, *needles: str) -> None:
            seven_ok(rd / "g9")
            bf = rd / "g9" / "briefs.json"
            bf.write_text(text)
            record(rd, "g9", briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(bf.read_bytes()).hexdigest()}})
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != want:
                failures.append(f"(l) {label} briefs file {text.strip()!r} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(l) {label} briefs file {text.strip()!r}: stderr lacks {needle!r}: {err.strip()[:160]!r}")

        # A57: a briefs file is a list of objects holding seat and brief
        for text in ('[42]\n', '[{}]\n', '[{"seat": "attacker"}]\n', '[{"brief": "x"}]\n', '[{"x": 1}]\n', '[{"seat": 1, "brief": "x"}]\n'):
            briefs_case("A57", text, 2, "not a list of objects holding seat and brief")
        briefs_case("A57", '[{"seat": "attacker", "brief": "x", "runtime": "codex"}]\n', 0)
        # A60: a briefs file holding NaN is not JSON (oracle gap: A52 fed results and the record only)
        briefs_case("A60", '[{"seat": "attacker", "brief": NaN}]\n', 2, "could not read JSON", "briefs.json")
        # A59: a symlinked parent component of a nested dispatch directory name is judged too
        seven_ok(rd / "g1" / "dispatch")
        (rd / "g9").rename(rd / "g9-real")
        (rd / "g9").symlink_to(rd / "g1")
        record(rd, "g9", dispatch_dirs=["g9/dispatch"])
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 2 or "dispatch directory is a symlink" not in err or "g9/dispatch" not in err:
            failures.append(f"(l) A59 dispatch directory under a symlinked parent returned {code}, stderr {err.strip()[:120]!r}; want 2 and `dispatch directory is a symlink` naming g9/dispatch")
        (rd / "g9").unlink()
        (rd / "g9-real").rename(rd / "g9")
        seven_ok(rd / "g9" / "dispatch")
        code, err = run("scripts/check_generation.py", str(rd), "g9")
        if code != 0:
            failures.append(f"(l) A59 control (real nested dispatch directory) returned {code}, not 0: {err.strip()[:120]!r}")

    # (m) the g11 fault cases, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_bytes(text.encode("utf-8"))
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(m) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(m) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(m) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        # A61: lines end at LF, CR or CRLF only; other break characters are text inside a line
        skeleton = sections + "### Phase 1: a\nValidation: x\n"
        plan_case("A61", "formfeed-joined", skeleton.replace("\n", "\x0c"), 1, "missing section: What", "missing section: Phases")
        plan_case("A61", "u2028-joined", skeleton.replace("\n", " "), 1, "missing section: What", "missing section: Phases")
        plan_case("A61", "formfeed-validation", sections + "### Phase 1: a\nnote\x0cValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A61", "vt-heading", "intro\x0b## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: x\n", 1, "missing section: What")
        plan_case("A61", "crlf-endings", skeleton.replace("\n", "\r\n"), 0, absent=("missing section", "no Validation line"))
        plan_case("A61", "cr-endings", skeleton.replace("\n", "\r"), 0, absent=("missing section", "no Validation line"))
        # A62: an ordered item that cannot interrupt a paragraph cannot do so by holding a fence
        plan_case("A62", "fence-item-two-setext", sections + "### Phase 1: a\nValidation: x\n2. ```\n---\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A62", "fence-item-one-setext", sections + "### Phase 1: a\nValidation: x\n1. ```\n---\n", 0, absent=("no Validation line",))

        rd = t / "run"

        def gen_case(label: str, want: int, *needles: str) -> None:
            code, err = run("scripts/check_generation.py", str(rd), "g9")
            if code != want:
                failures.append(f"(m) {label} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(m) {label}: stderr lacks {needle!r}: {err.strip()[:160]!r}")

        # A63: a brief whose brief is not a string is not a brief
        seven_ok(rd / "g9")
        bf = rd / "g9" / "briefs.json"
        bf.write_text('[{"seat": "attacker", "brief": 1}]\n')
        record(rd, "g9", briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(bf.read_bytes()).hexdigest()}})
        gen_case("A63 non-string brief", 2, "not a list of objects holding seat and brief")
        bf.unlink()
        # A64: a record of the wrong shape is malformed
        rp = rd / "g9.record.json"
        for label, text, needle in (
            ("not an object", "[]\n", "record is not a JSON object"),
            ("missing key", '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"]}\n', "record is missing key 'holes'"),
            ("commit a number", '{"generation": "g9", "commit": 5, "dispatch_dirs": ["g9"], "holes": []}\n', "key 'commit' must be a string or null"),
            ("dispatch_dirs a string", '{"generation": "g9", "commit": null, "dispatch_dirs": "g9", "holes": []}\n', "key 'dispatch_dirs' must be a list of strings"),
            ("holes with a number", '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [1]}\n', "key 'holes' must be a list of strings"),
            ("briefs a list", '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [], "briefs": []}\n', "key 'briefs' must be an object"),
            ("briefs entry without digest", '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [], "briefs": {"g9": {"path": "g9/briefs.json"}}}\n', "briefs['g9'] must be an object with string 'path' and 'sha256'"),
        ):
            rp.write_text(text)
            gen_case(f"A64 record {label}", 2, needle)
        # A65: a briefs entry keyed on a name outside dispatch_dirs is checked too
        (rd / "g1").mkdir()
        other = rd / "g1" / "briefs.json"
        other.write_text('[{"seat": "attacker", "brief": "x"}]\n')
        record(rd, "g9", briefs={"g1": {"path": "g1/briefs.json", "sha256": "0" * 64}})
        gen_case("A65 stale digest keyed outside dispatch_dirs", 1, "brief digest mismatch: g1")
        record(rd, "g9", briefs={"g1": {"path": "g1/briefs.json", "sha256": hashlib.sha256(other.read_bytes()).hexdigest()}})
        gen_case("A65 matching digest keyed outside dispatch_dirs", 0)

    for f in failures:
        print(f, file=sys.stderr)
    print("phase0 sealed check:", "red" if failures else "green", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

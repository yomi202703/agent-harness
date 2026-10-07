#!/usr/bin/env python3
"""The sealed check of grill-run Phase 0 (plan.md section 4, Phase 0, Validation (a) and (b)).

Written by the dispatching main session, not by the phase's worker, before the worker starts, and
seen red on the unfixed tree (the red receipts sit under the grill-run state directory). The lane
contract forbids the worker this path. It runs Validation (a) exactly as the plan states it, the
fault cases the generations over the admitted commits exposed, and the record cases of Targets (b)
on synthetic runs, and nothing else: it does not read the scripts it checks.

Exit 0 only when every observation below holds; every failing one is printed to stderr.

  (a) `python3 scripts/check_plan.py _dev/plan/grill-run/plan.md` returns 0, and returns 1 on a copy
      of the plan with the Open items section removed, naming `Open items` on stderr.
  (b) retired at P-o: until 2026-10-06 this observation ran `scripts/check_generation.py` over the three
      hand-written records of the wAZ run directory (g30 0; g10 1 naming `refuter` and `outside`; g17 1
      naming `attacker`), pinned by digest. They read the record shape of the retired dispatch and stand
      in the plan log as rounds 1 to 11's instrument; the reader's observation is section (n) below, and
      Validation (b) is UNKNOWN until Phase 3's first run exists.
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
  (o) the g12 fault cases (audit round 12, the first on the rewritten seats skill) and the P-l rule:
      A66 a heading's name is its raw content stripped of spaces and tabs only (CommonMark 4.2); a form feed is
          text inside its line (A61), so `## What` FF is a heading named `What` FF and no What section (1,
          `missing section: What`), `## Phases` FF is no Phases section (1, `missing section: Phases`), and
          `## What` followed by spaces and a tab is the What section (0); the admitted code cut the name with
          `str.strip()` and passed the first two;
      A67 a link reference definition (CommonMark 4.7) is no text of the phase: a `Validation:` line inside a
          multi-line label (`[note`, `Validation: seen red]: /nowhere`, and with the `]: /nowhere` on a third
          line) is no Validation line (1, naming the phase, `no Validation line`); a one-line definition
          followed by `Validation: x` keeps the Validation line (0), and `[note` followed by `Validation: x`
          with no `]:` destination is a paragraph whose second line is a Validation line, as before (0); the
          admitted code read the definition as text;
      A68 a list item whose first line is an ATX heading holds that heading and no open paragraph, so an HTML
          block of type 7 (`<a>` alone on the next line) opens and runs to the next blank line or the end:
          `- ## What`, `<a>`, then the four sections and a phase is a document whose sections are inside the
          block (1, `missing section: What`, `missing section: Phases`), as is `1. ## What` (1); `- note` then
          `<a>` is a paragraph that `<a>` cannot interrupt and the sections stand (0), and `## Intro` then
          `<a>` is refused as before (1); the admitted code read the item as an open paragraph and passed the
          first two;
      A69 the same root from the other side: after `- ## note` a line `text` is no lazy continuation (no
          paragraph is open) and closes the list, so an indented `### Phase 2: b` at the item's content
          indent is a top-level phase heading: without a Validation line it is refused (1, `Phase 2: b`,
          `no Validation line`), with an indented `Validation: y` after it the plan stands (0); `- note`,
          `text`, the indented heading keeps the heading inside the item (0), as does `- ## note` followed
          directly by the indented heading (0); the admitted code kept the item open and hid the heading;
      P-l a `### Phase` heading counts only inside the Phases section, from `## Phases` to the next level-2
          heading or the end (ruled by the owner 「A」 2026-10-06): an empty Phases section with `### Phase 1:
          a` and its Validation under `## Appendix` is `no phase headings` (1); a `### Phase 2: b` without
          Validation under `## Appendix` after a complete Phases section is that section's text (0, no `no
          Validation line`), as is a `### Phase 0: z` under `## What` (0); an empty Phases section alone is
          `no phase headings` as before (1); the admitted code counted a phase heading anywhere.
  (p) the g13 consultation's two oracle gaps (audit round 13; g13's seats landed nowhere, every seat
      `hole:turn-failed` on codex and the claude worker boundary unqualified twice, so the generation is
      INCOMPLETE; the consultation read the round-12 unit and named what section (o) left unpinned; the admitted
      code already handles each, so these cases are green at writing, as A63 to A65 were):
      A70 the link reference definition parser's title and `<...>` destination paths: a title holding a
          Validation line on the definition's line (`[note]: /nowhere "Validation: x"`) or on its own line
          (`[note]: /nowhere`, `"Validation: seen red"`) is no Validation line (1, naming the phase), and a
          pointy-bracket destination holding a space (`[note]: <no where>`) is a definition, the `Validation: x`
          after it standing (0); section (o) fed bare `/nowhere` destinations only;
      A71 the marker-line generalisation the round-12 worker chose (CommonMark 5.2): a thematic break on a list
          marker line (`- ***`) opens no paragraph, so `<a>` after it opens an HTML block that swallows the
          sections (1, every section missing); an HTML block start on the marker line (`- <a>`) opens no
          paragraph either, so an unindented `Validation: x` after it is a new paragraph serving the phase (0);
          a block quote on the marker line (`- > note`) opens a paragraph inside the quote, so `<a>` after it
          cannot interrupt and the sections stand (0); section (o) pinned the ATX heading on the marker line only.
  (q) the g14 fault cases (audit round 14, the first COMPLETE generation on the instrument of 844c639c and
      1e38d609; five seats landed on codex, the path-form seat on claude at the fourth dispatch with `none`;
      P-r, ruled by the owner 「はい」 2026-10-06, takes the three repeat-theme findings into this round):
      A72 a fenced code block inside a block quote takes no lazy continuation (CommonMark 5.1: a lazy line
          continues a paragraph only): after `### Phase 1: a`, `> ```` then `> code` then an unindented
          `Validation: seen red` is a top-level paragraph and the phase's Validation line (0), as it is after
          a closed fence (0); `> note` then `Validation: x` is lazy text inside the quote (1, `no Validation
          line`), and `> Validation: x` inside the fence is code (1); the admitted code read the line after the
          fence as the quote's text and refused the valid plan;
      A73 `scripts/check_generation.py` reads ledger.jsonl one row per LF, CR or CRLF line; a form feed, a
          vertical tab or U+2028 ends no line (RFC 8259 whitespace is space, tab, LF and CR), so two canonical
          rows joined by one of them on a line are not JSON (2, `could not read JSON`), where the same rows on
          LF, CRLF or CR lines are accepted (0); the admitted code split with `str.splitlines()` and accepted
          the joined rows (the round-11 line-end rule, written into check_plan.py only);
      A74 a list marker is followed by spaces or tabs only (CommonMark 5.2), and any other character begins the
          item's text: `- ` FF `text`, `- ` NBSP `text`, `1. ` FF `text` and `- ` FF alone are list items, so an
          unindented `Validation: x` after each is lazy text inside the item (1, `no Validation line`), as it
          is after `- text` (1); FF `text` alone is a paragraph whose next line serves the phase (0), and the
          item followed by a blank line and then `Validation: x` stands (0); the admitted code's marker pattern
          ended in `\\S`, which Python reads as excluding these characters, and read the item as a paragraph;
      A75 an HTML block opened on a list marker line runs inside the item to its end condition, and after it no
          paragraph is open: `- <!--` then `  -->` then `Validation: x` keeps the Validation line (0), as do
          `  --> tail` (0), `  text -->` then `more` (0) and the one-line `- <!-- -->` (0); `- <!--` then an
          indented `  Validation: x` then `  -->` hides the line inside the comment (1); `- <!--` then an
          unindented `Validation: x` then `-->` closes the list and the two lines are a paragraph (0); the
          admitted code tracked no multi-line HTML block inside an item and read the closing line as a
          paragraph line, so the Validation line after it was lazy text;
      A76 a setext heading formed inside a list item (`- note`, `  ===` or `  ---`) closes the item's
          paragraph (CommonMark 4.3, 5.2): an unindented `text` after it closes the list, so an indented
          `### Phase 2: b` after that is a top-level phase heading, refused without a Validation line (1,
          `Phase 2: b`, `no Validation line`) and accepted with `Validation: y` (0); `- note`, `text`, the
          indented heading keeps the heading inside the item (0), as does `- note`, `  ===`, the indented
          heading (0); `- note`, `  ===`, `Validation: x` after a phase heading is a top-level Validation line
          (0); the admitted code kept the paragraph open after the underline (the other face of A68 and A69).
  (n) the record of the rewritten seats skill (P-o, ruled 「B」, and P-p, ruled 「A」, 2026-10-06), Targets (b)
      as amended; every case is a synthetic run directory built from the shapes `skills/seats/scripts/dispatch.py`
      writes: a destination holds `header.json` (`"header": "header-v1"`, `object_id`, `worker`, ...),
      `gates.json` and `ledger.jsonl`, one canonical-JSON row per seat, each row's `header` the sha256 of
      the header object as `json.dumps(obj, sort_keys=True, separators=(",", ":"))` (gates.digest), its
      `object_id` the run's commit, its `status` one of the skill's words. The record `RUN_DIR/GEN.record.json`
      is `{"generation", "object_id" (40 hex), "run_file": {"path", "sha256"}, "runtime", "destinations":
      [{"path", "sha256" (of header.json's bytes)}, ...], "holes": [seat, ...]}`, paths relative to RUN_DIR.
      The fixture run file is one `skills/seats/scripts/plan.py` accepts (a guard, not a case). Exit 2 wins
      over 1; every failing rule is printed.
      R1 a complete run exits 0: every seat of the run file has a row under its header, and `admitted:new`,
         `admitted:witness_of <check>`, `unverified`, `unverified:one_sided`, `none` and `malformed:stimulus`
         all land;
      R2 a seat whose row is `hole:<kind>` or `blocked:sandbox` is a hole (1, `hole: <seat> <status>`, naming
         that seat and no other) when the record declares it;
      R3 a seat with no row is `missing seat: <seat>` (1), naming that seat and no other;
      R4 destinations are read in record order and the last row for a seat wins: a hole in d1 and a landed
         row in d2 is complete (0); a hole in d1 and in d2, declared, is a hole (1); a landed row in d1 and a
         hole in d2, declared, is a hole (1);
      R5 the declared `holes` are the ledger's or the record is malformed (2, `holes contradict the ledger`):
         a hole row undeclared, or a declared hole whose last row landed; a hole naming a seat outside the
         run file is `unknown hole: <name>` (2);
      R6 a header whose `object_id` is not the record's is `header of another object id: <dest>` (2); a
         header whose `header` is not `header-v1` is `unknown header version: <dest>` (2);
      R7 a row whose `header` is not the digest of its destination's header object is `ledger row under
         another header: <dest> <seat>` (2); a row whose `object_id` is not the record's is `ledger row of
         another object id: <dest> <seat>` (2);
      R8 a destination's recorded `sha256` that is not the sha256 of its `header.json` bytes is `header digest
         mismatch: <dest>` (1); the run file's recorded `sha256` that is not its bytes' is `run file digest
         mismatch` (1); both are checked whatever else holds (P-c, P-i);
      R9 a destination lacking `header.json`, `gates.json` or `ledger.jsonl` is malformed (2, `missing
         <name>: <dest>`);
      R10 a record of the wrong shape is malformed (2): not a JSON object (`record is not a JSON object`), a
          missing key (`record is missing key 'holes'`), `generation` not GEN (`key 'generation'`), `object_id`
          not 40 hex (`key 'object_id' must be a 40-character hexadecimal commit id`), `run_file` not an object
          with string `path` and `sha256` (`key 'run_file' must be an object with string 'path' and 'sha256'`),
          `runtime` not a string (`key 'runtime' must be a string`), `destinations` not a list of such objects
          (`key 'destinations' must be a list of objects with string 'path' and 'sha256'`), `holes` not a list
          of strings (`key 'holes' must be a list of strings`); a repeated key (`duplicate key: <key>`), text
          that is not JSON (`could not read JSON`), and GEN not a simple name (`generation name is not a
          simple name: <GEN>`) as before;
      R11 the run file is a run file only when the seats skill's `plan.py` accepts it (`validate` imported
          from `skills/seats/scripts`, resolved from the repository root): two seats sharing (locus, mode),
          or a document that is not an object, is `run file refused: <reason>` (2); `NaN` in it is
          `could not read JSON` (2);
      R12 one row per seat per destination (`ledger row twice: <dest> <seat>`, 2); a row for a seat not in
          the run file is `ledger row for an unlisted seat: <dest> <seat>` (2); a seat row without string
          `arm`, `seat`, `status`, `object_id` or `header` is `ledger row lacks string '<key>': <dest>` (2);
      R13 a row whose `arm` is not `seat` is not a seat row: it discharges nothing and holes nothing (a control
          row beside landed seats, 0; a `control` row carrying a seat's name leaves that seat missing, 1);
      R14 the files are read strictly: a repeated key in header.json (`duplicate key: <key>`), `NaN` in a
          ledger row (`could not read JSON`), a ledger line that is not an object, a gates.json or a header.json
          that is not an object (`not a JSON object: <path>`), each 2; blank ledger lines are nothing (0);
      R15 every path the record names stays inside RUN_DIR (`path escapes the run directory`, 2, for `..` and
          for an absolute path), holds no NUL (`contains a NUL character`, 2) and names no symlink in any
          component, the three destination files and the run file included (`symlink in path: <path>`, 2);
          a destination file or the record that is not a regular file is refused before it is opened (`not a
          regular file`, 2); the record file itself may be a symlink resolving inside RUN_DIR (0) and not
          outside (2, `path escapes the run directory`), as A20 had it.

At P-o (ruled 2026-10-06, d-ah-20261006-125452) the generation cases of sections (a) to (m) retired with
the record shape they read (seven seat result files of the seats skill's retired dispatch; their code is
at commit 78faa8f4) and the three wAZ observations with them; every check_plan.py case of those sections
stays, and section (n) holds the record cases of the rewritten seats skill, R1 to R15 above.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # _dev/plan/grill-run/checks/ -> repo root
PLAN = ROOT / "_dev/plan/grill-run/plan.md"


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
        # A18: GEN must be a simple name
        elsewhere = t / "elsewhere"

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

    # (o) the g12 fault cases and the P-l rule, synthetic
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_bytes(text.encode("utf-8"))
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(o) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(o) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(o) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        body = "## What\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n"
        phase = "### Phase 1: a\nValidation: x\n"
        # A66: a heading name is stripped of spaces and tabs only; a form feed is text inside its line
        plan_case("A66", "what-formfeed", "## What\x0c\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n" + phase, 1, "missing section: What")
        plan_case("A66", "phases-formfeed", "## What\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\x0c\n" + phase, 1, "missing section: Phases")
        plan_case("A66", "what-spaces-tab", "## What \t \nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n" + phase, 0, absent=("missing section",))
        # A67: a link reference definition is no text of the phase
        plan_case("A67", "validation-in-label", body + "### Phase 1: a\n[note\nValidation: seen red]: /nowhere\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A67", "validation-in-label-third-line", body + "### Phase 1: a\n[note\nValidation: seen red\n]: /nowhere\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A67", "definition-then-validation", body + "### Phase 1: a\n[note]: /nowhere\nValidation: x\n", 0, absent=("no Validation line",))
        plan_case("A67", "bracket-paragraph", body + "### Phase 1: a\n[note\nValidation: x\n", 0, absent=("no Validation line",))
        # A68: a list item headed by an ATX heading holds no open paragraph, so an HTML block opens after it
        plan_case("A68", "bullet-heading-html", "- ## What\n<a>\n" + body + phase, 1, "missing section: What", "missing section: Phases")
        plan_case("A68", "ordered-heading-html", "1. ## What\n<a>\n" + body + phase, 1, "missing section: What", "missing section: Phases")
        plan_case("A68", "bullet-text-html", "- note\n<a>\n" + body + phase, 0, absent=("missing section",))
        plan_case("A68", "heading-html", "## Intro\n<a>\n" + body + phase, 1, "missing section: What")
        # A69: after a heading item, an unindented line closes the list; the indented heading is top-level
        plan_case("A69", "heading-item-text-phase", body + phase + "- ## note\ntext\n  ### Phase 2: b\nnothing here\n", 1, "Phase 2: b", "no Validation line")
        plan_case("A69", "heading-item-text-phase-validation", body + phase + "- ## note\ntext\n  ### Phase 2: b\n  Validation: y\n", 0, absent=("no Validation line",))
        plan_case("A69", "text-item-text-phase", body + phase + "- note\ntext\n  ### Phase 2: b\nnothing here\n", 0, absent=("no Validation line",))
        plan_case("A69", "heading-item-phase", body + phase + "- ## note\n  ### Phase 2: b\nnothing here\n", 0, absent=("no Validation line",))
        # P-l: a phase heading counts only inside the Phases section
        plan_case("P-l", "phase-under-appendix-only", body + "## Appendix\n" + phase, 1, "no phase headings")
        plan_case("P-l", "phase-under-appendix-no-validation", body + phase + "## Appendix\n### Phase 2: b\n", 0, absent=("no Validation line", "no phase headings"))
        plan_case("P-l", "phase-under-what", "## What\n### Phase 0: z\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n" + phase, 0, absent=("no Validation line", "no phase headings"))
        plan_case("P-l", "phases-empty", body, 1, "no phase headings")

    # (p) the g13 consultation's oracle gaps, synthetic; green at writing
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_bytes(text.encode("utf-8"))
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(p) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(p) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(p) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        body = "## What\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n"
        phase = "### Phase 1: a\nValidation: x\n"
        # A70: a definition's title and <...> destination
        plan_case("A70", "definition-title-validation", body + "### Phase 1: a\n[note]: /nowhere \"Validation: x\"\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A70", "definition-title-own-line", body + "### Phase 1: a\n[note]: /nowhere\n\"Validation: seen red\"\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A70", "definition-pointy-then-validation", body + "### Phase 1: a\n[note]: <no where>\nValidation: x\n", 0, absent=("no Validation line",))
        # A71: a thematic break, an HTML block start or a block quote on the marker line
        plan_case("A71", "thematic-item-html", "- ***\n<a>\n" + body + phase, 1, "missing section: What", "missing section: Phases")
        plan_case("A71", "html-item-validation", body + "### Phase 1: a\n- <a>\nValidation: x\n", 0, absent=("no Validation line",))
        plan_case("A71", "quote-item-html", "- > note\n<a>\n" + body + phase, 0, absent=("missing section",))

    # (q) the g14 fault cases, synthetic; red at writing (A72 to A76)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def plan_case(label: str, name: str, text: str, want: int, *needles: str, absent: tuple[str, ...] = ()) -> None:
            p = t / f"{name}.md"
            p.write_bytes(text.encode("utf-8"))
            code, err = run("scripts/check_plan.py", str(p))
            if code != want:
                failures.append(f"(q) {label} check_plan.py on {name} returned {code}, not {want}: {err.strip()[:160]!r}")
            for needle in needles:
                if needle not in err:
                    failures.append(f"(q) {label} {name}: stderr lacks {needle!r}: {err.strip()[:160]!r}")
            for needle in absent:
                if needle in err:
                    failures.append(f"(q) {label} {name}: stderr names {needle!r}, which it must not: {err.strip()[:160]!r}")

        body = "## What\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n"
        phase = "### Phase 1: a\nValidation: x\n"
        # A72: a fenced code block inside a block quote takes no lazy continuation (CommonMark 5.1)
        plan_case("A72", "quote-fence-then-validation", body + "### Phase 1: a\n> ```\n> code\nValidation: seen red\n", 0, absent=("no Validation line",))
        plan_case("A72", "quote-fence-closed-then-validation", body + "### Phase 1: a\n> ```\n> code\n> ```\nValidation: x\n", 0, absent=("no Validation line",))
        plan_case("A72", "quote-paragraph-lazy-validation", body + "### Phase 1: a\n> note\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A72", "quote-fence-quoted-validation", body + "### Phase 1: a\n> ```\n> Validation: x\n", 1, "Phase 1: a", "no Validation line")
        # A74: a list marker is followed by spaces or tabs only; any other character begins the item's text (CommonMark 5.2)
        plan_case("A74", "item-formfeed-text-lazy-validation", body + "### Phase 1: a\n- \x0ctext\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A74", "item-nbsp-text-lazy-validation", body + "### Phase 1: a\n-  text\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A74", "ordered-item-formfeed-lazy-validation", body + "### Phase 1: a\n1. \x0ctext\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A74", "item-formfeed-alone-lazy-validation", body + "### Phase 1: a\n- \x0c\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A74", "item-text-lazy-validation", body + "### Phase 1: a\n- text\nValidation: x\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A74", "formfeed-paragraph-then-validation", body + "### Phase 1: a\n\x0ctext\nValidation: x\n", 0, absent=("no Validation line",))
        plan_case("A74", "item-formfeed-text-indented-validation", body + "### Phase 1: a\n- \x0ctext\n\nValidation: x\n", 0, absent=("no Validation line",))
        # A75: an HTML block opened on a marker line runs inside the item to its end condition; after it no paragraph is open
        plan_case("A75", "item-comment-two-lines-then-validation", body + "### Phase 1: a\n- <!--\n  -->\nValidation: x\n", 0, absent=("no Validation line",))
        plan_case("A75", "item-comment-close-with-tail-then-validation", body + "### Phase 1: a\n- <!--\n  --> tail\nValidation: x\n", 0, absent=("no Validation line",))
        plan_case("A75", "item-comment-then-paragraph-then-validation", body + "### Phase 1: a\n- <!--\n  text -->\nmore\nValidation: x\n", 0, absent=("no Validation line",))
        plan_case("A75", "item-comment-one-line-then-validation", body + "### Phase 1: a\n- <!-- -->\nValidation: x\n", 0, absent=("no Validation line",))
        plan_case("A75", "item-comment-open-hides-validation", body + "### Phase 1: a\n- <!--\n  Validation: x\n  -->\n", 1, "Phase 1: a", "no Validation line")
        plan_case("A75", "item-comment-open-unindented-validation-closes-list", body + "### Phase 1: a\n- <!--\nValidation: x\n-->\n", 0, absent=("no Validation line",))
        # A76: a setext heading formed inside a list item closes the item's paragraph (CommonMark 4.3, 5.2)
        plan_case("A76", "item-setext-then-text-then-phase", body + phase + "- note\n  ===\ntext\n  ### Phase 2: b\nnothing here\n", 1, "Phase 2: b", "no Validation line")
        plan_case("A76", "item-setext-then-text-then-phase-validated", body + phase + "- note\n  ===\ntext\n  ### Phase 2: b\nValidation: y\n", 0, absent=("no Validation line",))
        plan_case("A76", "item-setext-dash-then-text-then-phase", body + phase + "- note\n  ---\ntext\n  ### Phase 2: b\nnothing here\n", 1, "Phase 2: b", "no Validation line")
        plan_case("A76", "item-paragraph-lazy-then-indented-phase", body + phase + "- note\ntext\n  ### Phase 2: b\nnothing here\n", 0, absent=("no Validation line",))
        plan_case("A76", "item-setext-then-indented-phase", body + phase + "- note\n  ===\n  ### Phase 2: b\nnothing here\n", 0, absent=("no Validation line",))
        plan_case("A76", "item-setext-then-validation-lazy", body + "### Phase 1: a\n- note\n  ===\nValidation: x\n", 0, absent=("no Validation line",))

        # A73: check_generation.py reads ledger.jsonl one line per LF, CR or CRLF; a form feed ends no line (RFC 8259 whitespace is space, tab, LF, CR)
        rd = t / "run"
        (rd / "g14" / "d1").mkdir(parents=True)
        oid = "4" * 40
        run_obj = {"kind": "normal", "seats": [
            {"seat": "s-explore", "locus": "subject", "mode": "exploratory", "phase": "pre-fix", "class": "path-form",
             "scope": ["scripts/check_plan.py"], "budget_s": 1800},
            {"seat": "s-mutation", "locus": "subject", "mode": "mutation-gap", "phase": "pre-fix",
             "scope": ["scripts/check_plan.py"], "budget_s": 1800}]}
        (rd / "g14" / "run.json").write_text(json.dumps(run_obj, indent=1) + "\n", encoding="utf-8")
        hdr = {"header": "header-v1", "object_id": oid, "worker": {"runtime": "codex"}}
        hdr_digest = hashlib.sha256(json.dumps(hdr, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        (rd / "g14" / "d1" / "header.json").write_text(json.dumps(hdr, indent=1, sort_keys=True), encoding="utf-8")
        (rd / "g14" / "d1" / "gates.json").write_text('{"oracle": {}}\n', encoding="utf-8")

        def grow(seat: str) -> str:
            return json.dumps({"arm": "seat", "seat": seat, "status": "admitted:new", "object_id": oid, "header": hdr_digest},
                              sort_keys=True, separators=(",", ":"))

        def gen_case(label: str, ledger: str, want: int, *needles: str) -> None:
            (rd / "g14" / "d1" / "ledger.jsonl").write_text(ledger, encoding="utf-8")
            record = {"generation": "g14", "object_id": oid, "runtime": "codex", "holes": [],
                      "run_file": {"path": "g14/run.json", "sha256": hashlib.sha256((rd / "g14" / "run.json").read_bytes()).hexdigest()},
                      "destinations": [{"path": "g14/d1", "sha256": hashlib.sha256((rd / "g14" / "d1" / "header.json").read_bytes()).hexdigest()}]}
            (rd / "g14.record.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
            code, err = run("scripts/check_generation.py", str(rd), "g14")
            if code != want or any(n not in err for n in needles):
                failures.append(f"(q) {label}: returned {code}, stderr {err.strip()[:160]!r}; want {want}" + (f" naming {needles}" if needles else ""))

        gen_case("A73 ledger rows joined by a form feed", grow("s-explore") + "\x0c" + grow("s-mutation") + "\n", 2, "could not read JSON")
        gen_case("A73 ledger rows joined by a vertical tab", grow("s-explore") + "\x0b" + grow("s-mutation") + "\n", 2, "could not read JSON")
        gen_case("A73 ledger rows joined by U+2028", grow("s-explore") + " " + grow("s-mutation") + "\n", 2, "could not read JSON")
        gen_case("A73 ledger rows on LF lines (control)", grow("s-explore") + "\n" + grow("s-mutation") + "\n", 0)
        gen_case("A73 ledger rows on CRLF lines (control)", grow("s-explore") + "\r\n" + grow("s-mutation") + "\r\n", 0)
        gen_case("A73 ledger rows on CR lines (control)", grow("s-explore") + "\r" + grow("s-mutation") + "\r", 0)

    # (n) the record shape of the rewritten seats skill (P-o, P-p), synthetic runs only
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        rd = t / "run"
        rd.mkdir()
        OID = "3f9c2a7e5b1d8046c3e2f7a9b4d6e8c1a5f3b7d9e2c4a6f8b0d2e4f6a8c0b2d4"[:40]
        OTHER = "a" * 40
        SEATS = ("s-explore", "s-mutation", "v-explore", "c-prose", "x-explore")
        RUN = {"kind": "normal", "seats": [
            {"seat": "s-explore", "locus": "subject", "mode": "exploratory", "phase": "pre-fix",
             "class": "rules-contradict", "scope": ["scripts/check_plan.py", "scripts/check_generation.py"], "budget_s": 1800},
            {"seat": "s-mutation", "locus": "subject", "mode": "mutation-gap", "phase": "pre-fix",
             "scope": ["scripts/check_plan.py", "scripts/check_generation.py"], "budget_s": 1800},
            {"seat": "v-explore", "locus": "verifier", "mode": "exploratory", "phase": "pre-fix",
             "class": "validator-hook-split", "scope": ["_dev/plan/grill-run/checks/phase0.py"], "budget_s": 1800},
            {"seat": "c-prose", "locus": "contract", "mode": "exploratory", "phase": "pre-fix",
             "class": "prose-exception", "scope": ["_dev/plan/grill-run/plan.md"], "budget_s": 1800},
            {"seat": "x-explore", "locus": "composition", "mode": "exploratory", "phase": "pre-fix",
             "class": "guards-compose", "scope": ["scripts/", "_dev/plan/grill-run/checks/"], "budget_s": 1800},
        ]}
        TAGS = {s["seat"]: s for s in RUN["seats"]}

        def canon(obj) -> str:
            """gates.digest of the seats skill: sha256 over the canonical JSON text."""
            return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

        def sha(p: Path) -> str:
            return hashlib.sha256(p.read_bytes()).hexdigest()

        def header(oid: str = OID, version: str = "header-v1") -> dict:
            return {"header": version, "ts": "2026-10-06T04:00:00Z", "repo": "/repo", "object_id": oid,
                    "run_kind": "normal",
                    "worker": {"runtime": "codex", "model": "gpt-5-codex", "effort": "high", "version": "0.1", "launcher": "codex"},
                    "boundary": {"runner_profile": "runner-v1", "probe_set": "codex-v1", "runner": "pass", "worker": "pass"},
                    "copy_profile": "git-v1", "mtime_policy": "commit-time",
                    "env": {"manifest": "env-v1", "digest": "0" * 64, "toolchain": ["python3", "git"]},
                    "manifest": {"version": "manifest-v1",
                                 "checks": {"plan": {"self_test": "pass", "baseline": "pass"},
                                            "generation": {"self_test": "pass", "baseline": "pass"}}},
                    "qualified": ["plan", "generation"], "red": [], "work_root": "/work"}

        def row(seat: str, status: str = "admitted:new", hdr: dict | None = None, oid: str = OID, **kw) -> dict:
            tags = TAGS.get(seat, RUN["seats"][0])
            r = {"arm": "seat", "seat": seat, "locus": tags["locus"], "mode": tags["mode"], "phase": tags["phase"],
                 "class": tags.get("class"), "break_id": None, "object_id": oid, "runtime": "codex", "status": status,
                 "header": canon(header() if hdr is None else hdr), "brief_digest": "1" * 64,
                 "transcript_digest": "2" * 64, "ts": "2026-10-06T04:30:00Z"}
            r.update(kw)
            return r

        def dest(name: str, rows: list, hdr: dict | None = None, gates_text: str = '{"oracle": {}}\n',
                 ledger_lines: list[str] | None = None) -> Path:
            d = rd / name
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
            (d / "header.json").write_text(json.dumps(header() if hdr is None else hdr, indent=1, sort_keys=True), encoding="utf-8")
            (d / "gates.json").write_text(gates_text, encoding="utf-8")
            lines = [json.dumps(r, sort_keys=True, separators=(",", ":")) for r in rows] if ledger_lines is None else ledger_lines
            (d / "ledger.jsonl").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
            return d

        def write_run(obj=RUN, gen: str = "g12") -> Path:
            (rd / gen).mkdir(exist_ok=True)
            p = rd / gen / "run.json"
            p.write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8")
            return p

        def rec(gen: str = "g12", dests: tuple[str, ...] = ("g12/d1",), text: str | None = None, **kw) -> None:
            r = {"generation": gen, "object_id": OID, "runtime": "codex", "holes": []}
            if "run_file" not in kw:
                r["run_file"] = {"path": f"{gen}/run.json", "sha256": sha(rd / gen / "run.json")}
            if "destinations" not in kw:
                r["destinations"] = [{"path": d, "sha256": sha(rd / d / "header.json")} for d in dests]
            r.update(kw)
            (rd / f"{gen}.record.json").write_text(json.dumps(r, indent=1) + "\n" if text is None else text, encoding="utf-8")

        def fresh(statuses: dict[str, str] | None = None) -> None:
            if (rd / "g12").exists():
                shutil.rmtree(rd / "g12")
            for p in rd.glob("g12.record.json"):
                p.unlink()
            write_run()
            dest("g12/d1", [row(s, (statuses or {}).get(s, "admitted:new")) for s in SEATS])
            rec()

        def gen_case(label: str, want: int, *needles: str, absent: tuple[str, ...] = (), gen: str = "g12") -> None:
            code, err = run("scripts/check_generation.py", str(rd), gen)
            if code != want or any(n not in err for n in needles) or any(a in err for a in absent):
                failures.append(f"(n) {label}: returned {code}, stderr {err.strip()[:160]!r}; want {want}"
                                + (f" naming {needles}" if needles else "") + (f" and not {absent}" if absent else ""))

        # the fixture is a run file the seats skill itself accepts (a guard on the fixture, not a case)
        p = write_run()
        code, err = run("skills/seats/scripts/plan.py", str(p))
        if code != 0:
            failures.append(f"(n) fixture run file refused by skills/seats/scripts/plan.py: {err.strip()[:200]}")
        # R1 a complete run, every seat landed
        fresh()
        gen_case("R1 complete run", 0)
        fresh({"s-explore": "admitted:witness_of plan", "s-mutation": "unverified", "v-explore": "none",
               "c-prose": "malformed:stimulus", "x-explore": "unverified:one_sided"})
        gen_case("R1 every non-hole status lands", 0)
        # R2 a hole seat is named, and no other
        others = tuple(s for s in SEATS if s != "s-mutation")
        fresh({"s-mutation": "hole:answer"})
        rec(holes=["s-mutation"])
        gen_case("R2 hole:answer", 1, "hole: s-mutation", absent=others)
        fresh({"s-mutation": "blocked:sandbox"})
        rec(holes=["s-mutation"])
        gen_case("R2 blocked:sandbox", 1, "hole: s-mutation", absent=others)
        # R3 a seat with no row is missing, and no other
        fresh()
        dest("g12/d1", [row(s) for s in SEATS if s != "v-explore"])
        rec()
        gen_case("R3 missing row", 1, "missing seat: v-explore", absent=tuple(s for s in SEATS if s != "v-explore"))
        # R4 a re-run destination supersedes: the last destination's row for a seat wins
        fresh({"s-mutation": "hole:answer"})
        dest("g12/d2", [row("s-mutation")])
        rec(dests=("g12/d1", "g12/d2"))
        gen_case("R4 re-run lands", 0)
        fresh({"s-mutation": "hole:answer"})
        dest("g12/d2", [row("s-mutation", "hole:timeout")])
        rec(dests=("g12/d1", "g12/d2"), holes=["s-mutation"])
        gen_case("R4 re-run still a hole", 1, "hole: s-mutation", absent=others)
        fresh()
        dest("g12/d2", [row("s-mutation", "hole:answer")])
        rec(dests=("g12/d1", "g12/d2"), holes=["s-mutation"])
        gen_case("R4 later destination's hole wins", 1, "hole: s-mutation", absent=others)
        # R5 the declared holes must be the ledger's
        fresh({"s-mutation": "hole:answer"})
        rec(holes=[])
        gen_case("R5 hole undeclared", 2, "holes contradict the ledger")
        fresh()
        rec(holes=["s-mutation"])
        gen_case("R5 hole declared on a landed seat", 2, "holes contradict the ledger")
        fresh()
        rec(holes=["nope"])
        gen_case("R5 unknown hole", 2, "unknown hole: nope")
        # R6 the header must carry the record's object id and the version the skill writes
        fresh()
        dest("g12/d1", [row(s, hdr=header(OTHER), oid=OID) for s in SEATS], hdr=header(OTHER))
        rec()
        gen_case("R6 header of another object id", 2, "header of another object id: g12/d1")
        fresh()
        h2 = header(version="header-v2")
        dest("g12/d1", [row(s, hdr=h2) for s in SEATS], hdr=h2)
        rec()
        gen_case("R6 unknown header version", 2, "unknown header version: g12/d1")
        # R7 a ledger row under another header, or of another object id, discharges nothing
        fresh()
        dest("g12/d1", [row(s, hdr=header(OTHER) if s == "s-explore" else None) for s in SEATS])
        rec()
        gen_case("R7 row under another header", 2, "ledger row under another header: g12/d1 s-explore")
        fresh()
        dest("g12/d1", [row(s, oid=OTHER if s == "s-explore" else OID) for s in SEATS])
        rec()
        gen_case("R7 row of another object id", 2, "ledger row of another object id: g12/d1 s-explore")
        # R8 the digests the record carries are checked
        fresh()
        rec(destinations=[{"path": "g12/d1", "sha256": "0" * 64}])
        gen_case("R8 header digest mismatch", 1, "header digest mismatch: g12/d1")
        fresh()
        rec(run_file={"path": "g12/run.json", "sha256": "0" * 64})
        gen_case("R8 run file digest mismatch", 1, "run file digest mismatch")
        # R9 a destination without its three files is malformed
        for name in ("header.json", "gates.json", "ledger.jsonl"):
            fresh()
            (rd / "g12" / "d1" / name).unlink()
            if name == "header.json":
                rec(destinations=[{"path": "g12/d1", "sha256": "0" * 64}])
            else:
                rec()
            gen_case(f"R9 missing {name}", 2, f"missing {name}: g12/d1")
        # R10 a record of the wrong shape is malformed, each with its message
        for label, mutate, needle in (
            ("not an object", {"text": "[]\n"}, "record is not a JSON object"),
            ("missing key", {"text": json.dumps({"generation": "g12", "object_id": OID, "run_file": {"path": "g12/run.json", "sha256": "0" * 64}, "runtime": "codex", "destinations": []}) + "\n"}, "record is missing key 'holes'"),
            ("another generation", {"generation": "g13"}, "key 'generation'"),
            ("object id not a commit id", {"object_id": "abc"}, "key 'object_id' must be a 40-character hexadecimal commit id"),
            ("run_file a string", {"run_file": "g12/run.json"}, "key 'run_file' must be an object with string 'path' and 'sha256'"),
            ("run_file without digest", {"run_file": {"path": "g12/run.json"}}, "key 'run_file' must be an object with string 'path' and 'sha256'"),
            ("runtime a number", {"runtime": 5}, "key 'runtime' must be a string"),
            ("destinations a string", {"destinations": "g12/d1"}, "key 'destinations' must be a list of objects with string 'path' and 'sha256'"),
            ("destination without digest", {"destinations": [{"path": "g12/d1"}]}, "key 'destinations' must be a list of objects with string 'path' and 'sha256'"),
            ("holes with a number", {"holes": [1]}, "key 'holes' must be a list of strings"),
        ):
            fresh()
            rec(**mutate)
            gen_case(f"R10 record {label}", 2, needle)
        fresh()
        (rd / "g12.record.json").write_text('{"generation": "g12", "generation": "g12"}\n')
        gen_case("R10 record repeats a key", 2, "duplicate key: generation")
        fresh()
        (rd / "g12.record.json").write_text("not json\n")
        gen_case("R10 record not JSON", 2, "could not read JSON")
        gen_case("R10 GEN not a simple name", 2, "generation name is not a simple name", gen="../g12")
        # R11 the run file is a run file only when the seats skill's plan.py accepts it
        fresh()
        twin = json.loads(json.dumps(RUN))
        twin["seats"][1]["mode"] = "exploratory"
        twin["seats"][1]["class"] = "index-state"
        write_run(twin)
        rec()
        gen_case("R11 run file sharing (locus, mode)", 2, "run file refused")
        fresh()
        write_run([])
        rec()
        gen_case("R11 run file not an object", 2, "run file refused")
        fresh()
        (rd / "g12" / "run.json").write_text("{\"kind\": NaN}\n")
        rec()
        gen_case("R11 run file holding NaN", 2, "could not read JSON")
        # R12 one row per seat per destination, every row a seat of the run file
        fresh()
        dest("g12/d1", [row(s) for s in SEATS] + [row("s-explore")])
        rec()
        gen_case("R12 row twice", 2, "ledger row twice: g12/d1 s-explore")
        fresh()
        dest("g12/d1", [row(s) for s in SEATS] + [row("zzz")])
        rec()
        gen_case("R12 unlisted seat", 2, "ledger row for an unlisted seat: g12/d1 zzz")
        fresh()
        bad = row("s-explore")
        del bad["status"]
        dest("g12/d1", [bad] + [row(s) for s in SEATS[1:]])
        rec()
        gen_case("R12 row without status", 2, "ledger row lacks string 'status': g12/d1")
        fresh()
        bad = row("s-explore")
        bad["header"] = 7
        dest("g12/d1", [bad] + [row(s) for s in SEATS[1:]])
        rec()
        gen_case("R12 row with a non-string header", 2, "ledger row lacks string 'header': g12/d1")
        # R13 a row whose arm is not `seat` is not a seat row: it discharges nothing and holes nothing
        fresh()
        dest("g12/d1", [row(s) for s in SEATS] + [{"arm": "control", "status": "hole:answer", "object_id": OID, "header": canon(header()), "ts": "x"}])
        rec()
        gen_case("R13 control row beside landed seats", 0)
        fresh()
        dest("g12/d1", [row(s) for s in SEATS if s != "v-explore"] + [row("v-explore", arm="control")])
        rec()
        gen_case("R13 control row does not discharge a seat", 1, "missing seat: v-explore")
        # R14 the files are JSON, read strictly
        fresh()
        hdr_text = json.dumps(header(), indent=1, sort_keys=True)
        (rd / "g12" / "d1" / "header.json").write_text(hdr_text[:-1] + ',\n "object_id": "' + OID + '"\n}')
        rec()
        gen_case("R14 header repeats a key", 2, "duplicate key: object_id")
        fresh()
        dest("g12/d1", [], ledger_lines=[json.dumps(row(s), sort_keys=True, separators=(",", ":")) for s in SEATS[1:]]
             + [json.dumps(row("s-explore"), sort_keys=True, separators=(",", ":")).replace('"ts":"2026-10-06T04:30:00Z"', '"ts":NaN')])
        rec()
        gen_case("R14 ledger row holding NaN", 2, "could not read JSON")
        fresh()
        dest("g12/d1", [], ledger_lines=[json.dumps(row(s), sort_keys=True, separators=(",", ":")) for s in SEATS] + ["[]"])
        rec()
        gen_case("R14 ledger line not an object", 2, "not a JSON object: g12/d1/ledger.jsonl")
        fresh()
        dest("g12/d1", [row(s) for s in SEATS], gates_text="[]\n")
        rec()
        gen_case("R14 gates not an object", 2, "not a JSON object: g12/d1/gates.json")
        fresh()
        (rd / "g12" / "d1" / "header.json").write_text("[]\n")
        rec()
        gen_case("R14 header not an object", 2, "not a JSON object: g12/d1/header.json")
        fresh()
        dest("g12/d1", [], ledger_lines=[json.dumps(row(s), sort_keys=True, separators=(",", ":")) for s in SEATS] + ["", "   "])
        rec()
        gen_case("R14 blank ledger lines are nothing", 0)
        # R15 containment: every path the record names stays inside RUN_DIR, holds no NUL and names no symlink
        fresh()
        rec(run_file={"path": "../run.json", "sha256": "0" * 64})
        gen_case("R15 run file path climbs out", 2, "path escapes the run directory")
        fresh()
        rec(destinations=[{"path": str(rd / "g12" / "d1"), "sha256": "0" * 64}])
        gen_case("R15 destination path absolute", 2, "path escapes the run directory")
        fresh()
        rec(destinations=[{"path": "g12/d\x001", "sha256": "0" * 64}])
        gen_case("R15 NUL in a destination path", 2, "contains a NUL character")
        fresh()
        (rd / "g12" / "d2").symlink_to(rd / "g12" / "d1")
        rec(destinations=[{"path": "g12/d2", "sha256": sha(rd / "g12" / "d1" / "header.json")}])
        gen_case("R15 destination directory is a symlink", 2, "symlink in path: g12/d2")
        fresh()
        (rd / "g12" / "d1" / "header.json").rename(rd / "g12" / "header-real.json")
        (rd / "g12" / "d1" / "header.json").symlink_to(rd / "g12" / "header-real.json")
        rec()
        gen_case("R15 header.json is a symlink", 2, "symlink in path: g12/d1/header.json")
        fresh()
        (rd / "g12" / "run.json").rename(rd / "g12" / "run-real.json")
        (rd / "g12" / "run.json").symlink_to(rd / "g12" / "run-real.json")
        rec()
        gen_case("R15 run file is a symlink", 2, "symlink in path: g12/run.json")
        fresh()
        (rd / "g12" / "d1" / "header.json").unlink()
        os.mkfifo(rd / "g12" / "d1" / "header.json")
        rec(destinations=[{"path": "g12/d1", "sha256": "0" * 64}])
        gen_case("R15 header.json is a FIFO", 2, "not a regular file")
        fresh()
        (rd / "g12" / "d1" / "ledger.jsonl").unlink()
        (rd / "g12" / "d1" / "ledger.jsonl").mkdir()
        rec()
        gen_case("R15 ledger.jsonl is a directory", 2, "not a regular file")
        fresh()
        (rd / "g12.record.json").unlink()
        os.mkfifo(rd / "g12.record.json")
        gen_case("R15 record is a FIFO", 2, "not a regular file")
        fresh()
        outside = t / "outside.record.json"
        outside.write_text((rd / "g12.record.json").read_text())
        (rd / "g12.record.json").unlink()
        (rd / "g12.record.json").symlink_to(outside)
        gen_case("R15 record symlinked outside RUN_DIR", 2, "path escapes the run directory")
        fresh()
        inside = rd / "g12-real.record.json"
        inside.write_text((rd / "g12.record.json").read_text())
        (rd / "g12.record.json").unlink()
        (rd / "g12.record.json").symlink_to(inside)
        gen_case("R15 record symlinked inside RUN_DIR", 0)

    for f in failures:
        print(f, file=sys.stderr)
    print("phase0 sealed check:", "red" if failures else "green", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

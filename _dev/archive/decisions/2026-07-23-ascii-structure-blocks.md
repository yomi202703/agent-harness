# 2026-07-23 ASCII structure blocks at the head of plan, grill, and logic docs

The call (owner, brainstorm session this date; design in `_dev/plan/ascii-structure-blocks.md`,
execution in `_dev/plan/ascii-structure-blocks-impl.md`): the plan-artifact format stays markdown.
The overview a reader needs is carried by an ASCII structure block at the head of the doc, opened
with the info string `structure`. lavish HTML and mermaid were both considered as the overview
carrier and both declined. This closes the reserved brainstorm from `_dev/plan/ade-absorption.md`
and its `docs/TODO.md` P2 entry.

## Why not a separate HTML view

A served view splits view from truth, which imposes freshness management and a running server. A
block inside the same markdown file has neither. The owner had already run that split as ivy, and
the usage audit behind `2026-07-19-ivy-skill-retirement.md` is the evidence: across every `.ivy/`
workspace and its full git history no `*.strikes.md` ever carried content, and the only view-open
trace anywhere was one file nine days stale. The precise reading matters, because the earlier
shorthand ("the HTML surface was dropped as tiresome") is wrong in a way that would have decided
this differently: what failed was the standing pull/strike loop, not HTML as a medium. One-shot
logic-diagram baking was the one capability that did get used.

## Why not mermaid

Not expressiveness, and not the owner's unfamiliarity with it. Mermaid's layout engine, not the
author, owns coordinates: adding one node reshuffles the picture, so spatial arrangement cannot
carry meaning and a remembered shape does not survive the next edit. Its catalogue of roughly
twenty fixed diagram types lets you pick a convention, never compose one. Its popularity is
distribution (it renders in GitHub, Notion, Obsidian, VS Code, artifacts) rather than expressive
range, and a hand-placed ASCII block keeps that distribution (terminal, chat, diff, any markdown
viewer show the same bytes) while returning placement to the author. Above ~20 nodes mermaid's
auto-layout degrades exactly like a hand-drawn node-link diagram does, so it is not an escape from
density either.

## The perceptual basis

The owner supplied WAIS-IV subtest scores: PRI 130, VCI 108, PSI 98. Perceptual reasoning leads
verbal comprehension by 22 points with average processing speed, so reading a doc linearly is the
owner's slowest path to its shape and seeing the shape laid out in space is the fastest. The rule
follows from that and not from a general claim about documentation: lead with shape, then read
prose selectively.

## What landed

- `harness/global/CLAUDE.md` section `## Structure before prose` (four lines: the `structure`
  marker plus vertical main line and the 100-column cap, node-resolves-to-body, the four-node
  floor, and the pointer), plus a `Conditional detail` entry. Re-rendered into
  `harness/generated/AGENTS.md`, so the Codex surface carries it too.
- `harness/global/reference/ascii-structure.md`: the rationale above, the rules, the three forms
  (plan map, grill branch board plus settled list, logic flow), and the density escape route.
- `skills/grill/SKILL.md` and `skills/grill-plan/SKILL.md` point at the reference; grill-plan's
  required header gains a `## 地図` section.
- `scripts/check_ascii_width.py` plus `tests/test_check_ascii_width.py` (8 tests): the width rule
  is machine-checked rather than eyeballed. Fence length and info string are both tracked, so a
  `structure` block quoted inside a four-backtick block is still checked and a `python` block is
  not. This script was an addition to the design, taken because acceptance criterion 4 was
  otherwise unverifiable.

## Corrections made during the work

- "問い木" is retired as a name. The grill artifact was already a flat set of `## Q` headings with
  a separate settled section; what branches is the options under a question, not the questions.
  The reference doc says so explicitly, because drawing a question tree is the natural wrong move.
- The width rule was first written as "every line inside a fenced block". That is too broad: it
  binds quoted markdown and code, and the implementation plan violated it ten times in blocks that
  were quoted prose rather than drawings. Hence the `structure` info string, which scopes the rule
  and makes structure blocks greppable.
- `skills/grill/SKILL.md` named ivy as the surface where the human answers. ivy had been retired on
  2026-07-19. Corrected in passing to "the markdown itself".

## Acceptance

Criteria 1 through 4 of the design doc pass, checked by command: render check clean with the two
expected pointers in `AGENTS.md`, the reference doc present with the density section, both skills
pointing at it with no stale ivy reference, and `check_ascii_width.py` clean over the four docs
touched. 155 tests pass; `skillctl validate --all` reports 38 skills valid; `harnessctl audit`
shows 103 `ok-link` with no drift.

Criterion 5 (a doc with fewer than four nodes carries no block) is UNMEASURED. It can only be
observed once such a doc is actually written. It is recorded as unmeasured rather than assumed.

## Retirement condition

Carried over from the design. If the owner skips the block and reads the body directly, or writers
start omitting it under the authoring cost, narrow the requirement to docs with eight or more
nodes. If it still does not hold, withdraw the rule and record that here. The point of writing the
exit now is that ivy's failure mode was a standing artifact nobody used, and nothing in this change
prevents a repeat on its own.

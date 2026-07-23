# 2026-07-24 The whole doc is the structure, not just its head block

Supersedes `2026-07-23-ascii-structure-blocks.md`, which is left unedited: the
ledger is append-only and the earlier entry is the record of what was tried.

The call (owner, brainstorming session 2026-07-24; design in
`docs/superpowers/specs/2026-07-23-whole-doc-ascii-structure-design.md`, plan in
`docs/superpowers/plans/2026-07-24-whole-doc-ascii-structure.md`): plan docs,
grill question sets, and logic explanations are structured end to end. The
sentences hang off the nodes of the drawing. A single block at the head of an
otherwise linear doc survives as the degenerate case for short docs.

## Why the head block was not enough

It removed one cost and left another. The reader saw the shape at the top, then
jumped down into the prose, lost the shape, and scrolled back. The round trip
between drawing and text was still there, and scroll cost was the thing the
owner wanted gone. Putting the text inside the structure removes it.

## Why the shape is chosen per doc rather than fixed

Two properties of ASCII that a rendered format does not have. Inventing a shape
costs nothing, because there is no styling step; so the drawing can fit this
doc instead of being picked from a catalogue. And editing is cheap, so a shape
can be refined over passes rather than got right once. Fixing a layout in the
rule would have discarded both. The rule therefore constrains what must not be
re-chosen (vertical main line, four-node floor, 100 columns, `file:line` for
outside references) and leaves the rest to the writer.

The cost of that freedom is landing on a wrong shape after the prose is
written. The skeleton-first step pays it: nodes and lines with no prose, one
question to the owner, then fill.

## Why the right edge is never closed

The 2026-07-23 rule kept Japanese out of the boxes and put it in a legend,
because a full-width character is not exactly two columns in every font and the
right-hand rule would not line up. Whole-doc structure makes that rule
impossible to keep, since the prose has nowhere else to go. Dropping the right
edge dissolves the problem instead of solving it: with nothing to align at the
end of a line, font variance has no effect. Box rules are drawn on the left and
the top only. The one exception is an adjacency matrix, whose columns must
align and whose labels stay ASCII.

## Fence granularity

One `structure` fence per section, with markdown headings outside the fences.
Wrapping a whole doc in one fence kills its headings and links. Leaving the
drawing unfenced lets a strict markdown renderer join consecutive lines. This
choice was made in design rather than by the owner, and it is what keeps
`scripts/check_ascii_width.py` working with no change: the extraction logic
still finds fences carrying the `structure` info string. That the script needed
no change was verified by running it, not assumed.

## What landed

- `harness/global/reference/ascii-structure.md`: rewritten. Skeleton-first,
  the left-and-top rule, one fence per section, and the three forms redrawn
  with prose inside them.
- `harness/global/CLAUDE.md` section `## Structure before prose`: six lines,
  re-rendered into `harness/generated/AGENTS.md`.
- `skills/grill/SKILL.md` and `skills/grill-plan/SKILL.md`: the question board
  and the phase map are now the doc, not a summary above one.
- `scripts/check_ascii_width.py`: unchanged, and its 8 tests still pass.

## Verification, including what could not be verified

Passing: `render_harness.py --check` clean, `check_ascii_width.py` clean over
all seven touched or added docs, `pytest tests/test_check_ascii_width.py` 8
passed.

Three checks the plan expected could not be run as written. All of them were
already failing before this work, confirmed by re-running the suite at
`7c2a35c`, the last commit before this session: identical `23 failed, 167
passed`.

- `pytest tests/` fails 23 tests across `test_e2e_harness` (5),
  `test_harnessctl` (7), `test_render_harness` (3), and `test_skillctl` (8).
  The plan expected 155 passing, a figure carried over from 2026-07-23.
- `harnessctl audit` fails outright.
- `skillctl validate --all` reports 29 skills, not the 38 recorded on
  2026-07-23, and every one carries a warning: 27 are the `skill-creator`
  validator failing on `ModuleNotFoundError: No module named 'yaml'` (the
  system python has no PyYAML), and 2 are `personal-ops` and `stream`
  reporting `source directory missing`.

All three reduce to one cause. `packages/personal-ops-skill/skills/stream/
scripts/hook_collect.py` is referenced by a registered hook, does not exist,
and is not tracked in git; `render_harness.py:210` raises
`ValueError: hook script missing` on it. The 2026-07-23 STATUS line predicting
the concurrent personal-ops migration would break the stream hook is the same
event, now arrived. Fixing it is out of scope here and belongs in TODO.

The substitute gate for the skill edits was a before-and-after diff of the full
`skillctl validate --all` output, which came back identical, plus
`render_harness.py --check` clean. So the edits introduced no new failure, but
the repo-wide green light the plan asked for was not available to give.

## Retirement condition

Replaces the condition carried in the 2026-07-23 entry. Fall back to the
head-block-only form if either holds: the owner starts skipping the structure
and reading only the sentences, or the skeleton-confirmation step turns into a
substantial redraw every time. If the fallback also fails to hold, withdraw the
rule and record that here. ivy's failure mode was a standing artifact nobody
used, and nothing in this change prevents a repeat on its own.

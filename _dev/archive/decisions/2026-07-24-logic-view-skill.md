# 2026-07-24 ── the `logic` skill: reverse-engineering code into a byte-honest topology, plus a review-grown router

## What was decided

The logic-view method ── reverse-engineering real code into a byte-honest ASCII
topology where every mechanism is drawn once, with a typed legend, file:line
resolvers, and two completeness ledgers ── is formalized as a skill named `logic`,
reachable from the grill line. It ships with a router that is grown by owner
review rather than written as rules.

## Why a skill, and why entered from grill

The origin was the owner's search for a repo that auto-generates such views
(gh-seek run `~/research/gh/ascii-logic-view/`, decisions context in that vault's
report.md). No repo did the whole pipeline: EXTRACT-half tools (dep-tree) and
RENDER-half tools (ascii-dag) exist separately, none bridges them with an
each-element-once completeness gate. The design was instead validated by
in-context learning: cold-context opus agents given only the distilled method plus
a shared glossary produced conforming, source-grounded, self-correcting views
across seven codebases in Rust, Go, Python, and TypeScript
(`~/research/gh/ascii-logic-view/views/`).

The form went through three readings before settling. First a reference doc
(the ICL result proved a doc-as-brief is sufficient for a cold agent). Then the
owner's sharper framing: a static doc holds the invariant floor, but "which way to
write" (which shape and legend per code-kind) is not invariant and cannot be
frozen; it is a router grown by repeated ICL. Finally the owner chose a skill with
a dependency line drawn from grill, over a bare reference doc, so the capability
has an entry path rather than only passive discovery.

Entered from grill because a logic view is a comprehension artifact, not a plan.
grill's "先に読む" step (skills/grill/SKILL.md, the code-reading bullet) is exactly
where understanding an existing subsystem can become the blocker to grilling; the
skill produces the topology and hands it back to grill / grill-plan, and does not
write the plan itself.

## The invariant floor vs the grown router

Two roles, deliberately split:

- `skills/logic/SKILL.md` holds the floor: topology over spine (the owner's
  standing complaint that a single vertical line reads like a grill tree and hides
  structure), each mechanism drawn once (normalization applied to the drawing), a
  typed legend declared once, every node resolving to file:line, and the two
  completeness ledgers (Left out on purpose / Could not place). The second ledger
  is where forcing each-mechanism-once flushes out dead or vestigial code, a
  diagnostic by-product seen most clearly in the code-diagram-generator view.
- `skills/logic/reference/logic-view-router.md` holds the router: which shape and
  legend fit which code-kind. Its law is right-research's law applied to writing
  ── the judgment lives in the examples, refined by adding or fixing an example
  when a choice turns out wrong, never by piling rules that would rot into a
  hand-maintained table. Seeded with eight entries grounded in the reviewed views
  (dispatcher function, fan-out-and-reconverge, approval-gated pipeline,
  pipeline-with-external-I/O, language-switch preprocessing, two-entries-one-store,
  hourglass, two-process-over-a-boundary). Producing a new view starts by reading
  the router and appends the reviewed result; that append is the training step.

The drawing rules (box left+top only, 100-column width cap, one fence per section,
skeleton-first, adjacency-matrix escape) are inherited from
`harness/global/reference/ascii-structure.md` and not restated; the skill is only
the code-specific delta. ascii-structure.md's "Logic: the flow" form now points to
the skill as the full-topology case.

## Scope held narrow

The router is scoped to logic-view shape selection only, not a general
"which writing convention" router across plan/grill/logic. Widen only if the
narrow router proves out (owner ruling).

## Gates and install state

check_ascii_width.py passes on both docs (exit 0). registry.toml parses with
`[skills.logic]` targets claude+codex. skillctl validate sees `logic` with only
the pre-existing PyYAML-missing warning that hits every skill under the stream-hook
break (decisions/2026-07-24-whole-doc-ascii-structure) ── no new error class, which
is the substitute gate while the real audit/validate signal is down.

Made live by hand symlink on both surfaces (`~/.claude/skills/logic`,
`~/.agents/skills/logic` → canonical), matching the interim pattern already used
for right-research and hn-pulse. A real `harnessctl install` stays pending on the
same stream-hook P1; logic folds into that install when it lands.

# 2026-07-18 Visual house style extracted to a global reference doc, not a skill

## Context
The owner's visual taste (one accent, no literal backgrounds, no box-soup, no tiny/faint
info, avoid the AI/government-template look) lived only inside the ivy skill's
`reference/design.md`, written for baking ivy views. Two problems:

1. It could not reach any other surface. The Anthropic built-in `artifact-design` (which
   fires when building a claude.ai Artifact) never saw it, and neither did any other repo.
   So building an Artifact meant reinventing the look or accepting the tool's generic taste.
2. When ivy split into its own repo (`~/Projects/ivy`, 2026-07-17), the baking tools
   (`view-style.css`, templates, `view-rules.json`, `rebake.py`) moved to the app, but the
   doctrine stayed in the skill. `design.md` still pointed at `templates/...` and
   `scripts/rebake.py` as if skill-local. Those bare paths no longer resolved from the skill.

## Decision
Extract the surface-agnostic visual doctrine to `harness/global/reference/visual-design.md`
and point at it from the global CLAUDE.md conditional-detail list. Not a skill.

- Why a reference doc, not a skill: `artifact-design` and `dataviz` already fire on the
  same "building a chart/page/view" triggers. A third owner-skill on those triggers is
  trigger-crowding that runs against the owner's own anti-bloat gate ("does this mechanism
  survive a smarter harness?"). A reference doc is the surface `artifact-design` is designed
  to defer to ("honor the project's existing system"), so it slots in without new triggers
  and matches how DESIGN-OPINIONS.md already works.
- Scope = prose only. No tokens/CSS in the doc; each surface keeps its own concrete values
  (ivy has `view-style.css`; an Artifact embeds its own). Owner ruling 2026-07-18.
- Precedence stated in the doc: user's words > project's existing system > this house style
  > a tool's generic guidance. `artifact-design` = craft process, `dataviz` = charts, ivy =
  the enactment of this style for its read surfaces, DESIGN-OPINIONS.md = the belief layer
  above (not absorbed).

## Consequence
- `harness/global/reference/visual-design.md` holds the general principles and the
  append-only forbidden ledger (generalised owner strikes, any surface).
- ivy's `reference/design.md` was slimmed to ivy-specific enactment only: the 4-layer bake
  harness, token bindings, and the token/rebake-bound forbidden entries (the #e9ebee ground
  history, the card/bg/line triad recheck, the COLOR_NO_LITERAL machine detector). Bare
  paths were repaired to `~/Projects/ivy/...`. General taste now points at the house doc.
- The feedback loop is now two-target: an owner strike generalises to the house doc's prose
  ledger, and if it is machine-detectable on an ivy read surface, also gets a detector in
  ivy's `view-rules.json`.
- `visual-design.md` renders into AGENTS.md, so the Codex surface carries the same pointer.

## Grill
`_dev/archive/grill/design-skill.md` (settled), plan `_dev/plan/design-skill.md`.

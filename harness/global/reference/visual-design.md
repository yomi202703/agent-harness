# visual-design - the owner's cross-surface visual house style

Read this before designing or building any visual surface: a claude.ai Artifact, an
HTML page or dashboard in any repo, an ivy view. It is the owner's durable taste for how
things should look, distilled surface-agnostic so it applies wherever pixels are made.
It carries prose doctrine only - principles and a forbidden ledger. It owns no tokens,
palette, or CSS; each surface holds its own concrete values (ivy has `view-style.css`, an
Artifact embeds its own tokens).

## Where this sits among the neighbours
Precedence on any visual conflict, highest first: the user's own words in the moment, then
the project's existing design system (a repo's tokens/theme/components), then this house
style, then a tool's generic guidance.

- artifact-design (Anthropic built-in) provides the craft *process* for Artifacts (design
  plan, type pairing, theme handling). It is written to defer to "the project's existing
  system". This doc is that system: when building an Artifact, follow artifact-design's
  process but let these house rules win on any look-and-feel conflict.
- dataviz (Anthropic built-in) owns charts, palettes, and stat tiles. Defer to it for
  chart internals; this doc still governs the surrounding page.
- ivy (`skills/ivy` doctrine + `~/Projects/ivy` app) *enacts* this house style for its
  read surfaces through rebake, `view-style.css`, and the machine-readable
  `view-rules.json` registry. ivy-specific enactment (bake markers, the 4-layer harness,
  editorial/deck genres, concrete token history) stays in ivy and is not repeated here.
- DESIGN-OPINIONS.md (`~/.claude/DESIGN-OPINIONS.md`) is the belief layer above this one:
  broad durable convictions (delegation, coverage, anti-bloat, plus a visual subset). This
  doc is the narrower, enactable house style beneath those beliefs. It does not absorb them.

## Principles (surface-agnostic)
- Hierarchy is carried by both type size and framing, not size alone. Content blocks sit in
  framed regions (a panel ground plus a real hairline), not laid directly on the page ground.
- One focal element per screen. A single thing carries the eye (a large heading, a large
  number, or a lead sentence). Emphasise everything and nothing stands.
- One accent per view. State colours (ok / warning / danger) mean state, never decoration,
  and never double as the accent.
- Never write a literal background/border/text colour inline. Route every ground through a
  token or variable, so a palette shift is one edit, not a hunt.
- Choose neutrals, do not default to them. A pure mid-grey reads as unconsidered; bias the
  neutral slightly toward the accent so it reads as chosen.
- When content will not fit, do not shrink the type below the floor. Omit it or split it.
- Human-facing prose uses plain, recognisable words. No internal jargon, no coined terms,
  no metaphor standing in for the real name.

## Forbidden ledger (append-only - generalised owner strikes)
When the owner strikes a visual choice on any surface, generalise the correction into one
line here so it never has to be made twice. Append only; do not delete past lines. If the
strike is also machine-detectable on an ivy read surface, add a detector to ivy's
`view-rules.json` as well - but the durable prose record lives here.

- No abstract node/arrow diagrams (small text, regular boxes and edges). They read as
  filler; prefer at-a-glance meeting-grade layout.
- No metaphor or renaming in human-facing prose (name the thing, not a figure for it).
- No footnotes, legends, meta-explanation ("this is a diagram of X"), collapsible banners,
  or bold-emphasis spam.
- Do not put information on tiny text (below ~12.5px) or faint colour. Faint is for pure
  decoration only.
- No government-report styling: a deep-navy banner with full-width underlined H2s. Use a
  clean editorial or deck layout instead.
- No box-soup: every element wrapped in its own rounded bordered box. It flattens hierarchy
  and destroys at-a-glance reading.
- No full-grid tables on a reading surface. Horizontal rules only.
- A pure-white (#fff-family) large ground is harsh for a reading surface. Pick a chosen
  off-neutral ground; if the ground shifts, re-check that frames stay visible against it
  (the card/ground/line contrast triad must still separate).

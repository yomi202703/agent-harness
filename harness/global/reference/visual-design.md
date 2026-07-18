# Visual design: the owner's cross-surface house style

Read this before designing or building a visual surface such as an Artifact, HTML page, or dashboard. It defines the owner's durable visual preferences without owning tokens, palettes, or CSS. Each surface keeps its concrete values.

## Precedence

Resolve visual conflicts in this order: the user's words in the current request, the project's existing design system, this house style, then generic tool guidance.

- artifact-design provides the craft process for Artifacts. Use its process while allowing the project's design system and this house style to decide appearance.
- dataviz owns chart internals, palettes, and stat tiles. Apply this document to the surrounding page.
- The ivy app at `~/Projects/ivy` enacts this style through rebake, `templates/view-style.css`, and `templates/view-rules.json`. Ivy-specific bake markers, genre rules, concrete tokens, and the four-layer mechanism stay in that app.
- `~/.claude/DESIGN-OPINIONS.md` holds broader durable beliefs. This document is the narrower enactable layer beneath it.

## Principles

- Carry hierarchy through framing as well as type size. Place content blocks on a panel ground with a visible hairline instead of directly on the page ground.
- Give each screen one focal element: a large heading, number, or lead sentence.
- Use one accent per view. Reserve ok, warning, and danger colours for state.
- Route every background, border, and text colour through a token or variable so palette changes remain local.
- Choose neutrals deliberately. Bias them slightly toward the accent instead of defaulting to pure mid-grey.
- When content does not fit, omit or split it while preserving the type-size floor.
- Use plain, recognisable language on human-facing surfaces. Name the real thing without internal jargon, coined terms, or metaphor.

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

# Visual design: the owner's cross-surface house style

Read this before designing or building a visual surface such as an Artifact, HTML page, or dashboard. It defines the owner's durable visual preferences without owning tokens, palettes, or CSS. Each surface keeps its concrete values.

## Precedence

Resolve visual conflicts in this order: the user's words in the current request, the project's existing design system, this house style, then generic tool guidance.

- artifact-design provides the craft process for Artifacts. Use its process while allowing the project's design system and this house style to decide appearance.
- dataviz owns chart internals, palettes, and stat tiles. Apply this document to the surrounding page.
- The ivy app at `~/Projects/ivy` is the owner's viewer: it opens and annotates HTML. Its old bake/lint loop (`rebake.py`, `view-style.css`, `view-rules.json`) is unused; the concrete design assets now live in the `design/` unit below, not inside ivy.
- `~/.claude/DESIGN-OPINIONS.md` holds broader durable beliefs. This document is the narrower enactable layer beneath it.
- This doc is the prose (the "why"). The concrete assets live in the `design/` unit at the repo root: `design/tokens.css` (canonical palette), `design/templates/` (editorial, deck, explainer), and `design/check_contrast.py` / `design/validate_svg.py`. Start a new surface from there. The `design/` unit is a place to draw from, not a triggered skill.

## Principles

The objective function, above every rule below: a view is an instrument for understanding, not an artifact. Its one metric is the reader's time-to-grasp the subject. A view that must itself be decoded before it can be used has failed, however polished, because it taxes the comprehension it was built to save. So optimise first-pass legibility and never require the reader to iterate on a view to make it legible. Iteration belongs to the reusable layer, not the view: each owner strike is generalised into this doctrine, the forbidden ledger, or a template, so the next first-pass view is better and the per-view fixing cost trends to zero. The v1-to-v9 derivation that produced the readability formula was a one-time investment in that layer; it must not recur per view. Every principle below is a means to this end.

- Carry hierarchy through framing as well as type size. Place content blocks on a panel ground with a visible hairline instead of directly on the page ground.
- Give each screen one focal element: a large heading, number, or lead sentence.
- Use one accent per view. Reserve ok, warning, and danger colours for state.
- Route every background, border, and text colour through a token or variable so palette changes remain local.
- Choose neutrals deliberately. Bias them slightly toward the accent instead of defaulting to pure mid-grey.
- When content does not fit, omit or split it while preserving the type-size floor.
- Use plain, recognisable language on human-facing surfaces. Name the real thing without internal jargon, coined terms, or metaphor. (Exception for dense technical explainers: see that section below.)
- Show the thing rather than describe it. On at-a-glance surfaces (dashboards, decks, explainers) replace an explanatory paragraph with the visual it describes: a chart for a speed claim, a labelled flow for a process, a big number for a stat. Text earns its place as heading, caption, or where a visual genuinely cannot carry the meaning. This is not a call for sparseness: carry the full detail, but through structure rather than prose.
- Verify contrast by computing it, not by eye. Check body-text against background and label against fill with `design/check_contrast.py`; a colour that reads fine as a swatch can fail as a button-label fill.

## Forbidden ledger (append-only - generalised owner strikes)
When the owner strikes a visual choice on any surface, generalise the correction into one
line here so it never has to be made twice. Append only; do not delete past lines. If the
strike is mechanisable, add a check under `design/` (for example a contrast rule) - but the
durable prose record lives here. Before handing back any generated visual surface, run this
ledger as a pre-delivery checklist.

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
- Do not lay serial steps as a parallel grid, or parallel work as a serial chain. The
  layout must match the real concurrency, or it reads as a false structure.
- Do not scatter related information across many small boxes joined by connectors. Contain
  it: nest a part inside its parent, keep one subject in one container.
- Do not euphemise a precise term to seem plain. For a technical explainer, name it (the
  real internal or proper name) and gloss it in the same box.
- Do not build an explainer from a prior generated artifact without re-verifying against the
  primary source. A beautiful but wrong diagram is worse than none.

## Dense explainer genre (logic views, technical walkthroughs)

A dense technical explainer (a logic view, an architecture or flow walkthrough) is read to
grasp the whole and then drill to specifics. It must be dense and readable at once; the two
failure modes are a wall of prose (dense, unreadable) and a sparse diagram (readable, too
little). Build it this way:

- Contain, do not scatter. Give each unit (a stage, a layer) one large container and nest
  its parts inside it. Do not shrink boxes and spread related pieces across the page with
  connectors.
- Render sequence honestly. Serial steps as an ordered chain, parallel work as a grid or
  columns; label which is which. A serial process laid out as a parallel grid reads as false
  concurrency.
- Split by register. One surface can hold an at-a-glance overview, a per-item detail region,
  a parametric table, and a call/return tree. Put each information type in the form that fits
  it, not all as prose.
- Use the real terms and gloss them in place. Here the precise internal or proper name (a
  script name, a domain term, a product name) is clearer than a euphemism. Keep it and attach
  a one-line gloss in the same box. This is the explicit exception to the plain-language
  principle above, taken on the owner's call for model-built technical explainers: do not
  invent euphemisms (they lose precision), and do not leave a coined term unexplained. Real
  external names (git, HuggingFace, arxiv) are not jargon and stay as-is.
- Ground in the primary source, and mark live versus planned. Build from the actual source,
  not from a prior generated artifact, and verify every number against it. Distinguish what
  exists now from what is planned or deferred, so no one decides on something that is not
  built.

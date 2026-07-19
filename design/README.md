# design - the owner's cross-surface design unit

The concrete design assets, in one place, independent of any one surface. The prose
doctrine lives in `harness/global/reference/visual-design.md`; this unit holds the values,
templates, and checks that serve every surface (a claude.ai Artifact, a dashboard, a logic
view). Kept out of the ivy app deliberately: ivy is a viewer, not the home of the design
system.

Not a triggered skill, a place to draw from. `artifact-design` and `dataviz` already fire
on the same "building a chart / page / view" triggers; a third would be trigger-crowding
against the owner's anti-bloat gate. Why a unit and not a skill, and the history of the
extraction from ivy: `docs/decisions/2026-07-18-visual-design-reference.md` and
`2026-07-19-tastemaker-adoption.md`.

## What is here
- `../harness/global/reference/visual-design.md` - the prose doctrine (principles, the
  forbidden ledger, the Dense explainer genre). The source of "why"; owns no values.
- `tokens.css` - the canonical house palette (the source of "what colour/size"). The shared
  starting point: a self-contained surface copies these inline; a repo surface may @import.
- `templates/` - self-contained starting points (tokens inlined, no bake markers):
  - `editorial.html` - a reading / reference document (prefer this when in doubt).
  - `deck.html` - a meeting document, one claim per screen.
  - `explainer.html` - a dense technical explainer (logic view / flow walkthrough); encodes
    the readability formula (contain not scatter, serial-chain vs parallel-grid, split by
    register, real-terms-glossed-in-place, ground and mark live vs planned).
- `check_contrast.py` - WCAG contrast as a computed gate (body/background and label/fill).
- `validate_svg.py` - SVG well-formedness gate.

## How to use
1. Copy the template that fits the genre; keep its structure, replace the placeholders.
2. Start from `tokens.css`; if you recolour, run `python3 design/check_contrast.py --palette
   text=.. bg=.. primary=.. accent=..` and fix any FAIL before shipping.
3. Read `visual-design.md`'s forbidden ledger as a pre-delivery checklist.

## Not here (deliberately)
Per-surface enactment stays with its surface: an Artifact embeds its own tokens; the ivy
app keeps whatever it renders. The dead ivy bake/lint loop (`rebake.py`, `view-rules.json`)
is not moved here - it is unused, and relocating dead machinery would only revive confusion.
If view-baking is ever revived as a live path, a contrast detector belongs there and
`tokens.css`'s `--accent`-as-fill note is the first thing it would flag.

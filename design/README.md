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
- `registers.css` - the cold-start register set: `house` (default), `logic` (dense technical
  explainers), `editorial` (long-form reading). Used only when no reference image is given.
  Density is not a register; see the note at the foot of that file.
- `extract_palette.py` - the reference-first path: sample a palette from a reference image,
  gated by the contrast check and the anti-cluster filter. For surfaces that must match an
  external palette. A reference palette never becomes the house default.
- `templates/` - self-contained starting points (tokens inlined, no bake markers):
  - `editorial.html` - a reading / reference document (prefer this when in doubt).
  - `deck.html` - a meeting document, one claim per screen.
  - `explainer.html` - a dense technical explainer (logic view / flow walkthrough); encodes
    the readability formula (contain not scatter, serial-chain vs parallel-grid, split by
    register, real-terms-glossed-in-place, ground and mark live vs planned).
- `forms.md` - THE FORM CATALOGUE. Structural candidates indexed by what you are trying to
  understand, not by data shape. Read this before choosing a template: it answers the
  question that comes before "what colour" and "what skeleton".
- `slop-test.md` - the 57 live gates and the pre-emit six-axis critique. Moved here from the
  hallmark package so the floor sits with the scripts that enforce it.
- `anti-patterns.md` - the named tells, in four tiers (critical, major, microinteraction,
  minor). Same reason.
- `check_contrast.py` - WCAG contrast as a computed gate (body/background and label/fill).
- `hyab.py` - perceptual separation BETWEEN palette colours (OKLab HyAB). Contrast asks "is
  this readable on that"; this asks "are these two distinguishable at all". Role-aware, so
  tokens that cannot co-occur are not compared.
- `check_structure.py` - structural legibility: heading outline, heading length, measure,
  viewport zoom, unsignified controls, hidden-without-a-count sites.
- `perception_gate.py` - the comprehension gate. Renders, blurs past readability, and emits a
  prompt for a FRESH agent to say where the eye lands; the delta against the builder's
  declared intent is the finding. Needs chromium and Pillow.
- `predelivery.py` - ONE COMMAND to run before handing a view back. Runs the mechanical
  gates, prints the ledger lines that no script can decide, and tells you how to run the
  perceptual gate. Start here.
- `check_browser.py` - the gates that need a real layout: horizontal overflow across ten
  widths, clickable text that takes two lines, ambient motion that ignores
  prefers-reduced-motion, JS errors on load. The house floor demanded all four and no script
  implemented any of them, so every session wrote a throwaway Playwright file and re-derived
  the same two mistakes. Both are fixed in here; the docstring names them. Runs inside
  `predelivery.py`, and prints the capture path a ship needs.
- `capture/` - the multi-state capture and record unit. `--page view.html` captures a single
  self-contained file with no authoring and writes the declaration it used; `--states` runs a
  declared set; `--compare` asks whether something changed against a baseline, `--replay`
  asks whether the same run reproduces. Its own README covers install and exit codes.
- `check_linebreaks.js` - 和文が語の途中で折れていないかをブラウザ上で数える。目視では気づけない
  種類の欠陥なので、読ませる面を出す前に数で見る(既定の行分割は仮名漢字のどこでも折る)。
- `validate_svg.py` - SVG well-formedness gate, on `.svg` files and on the `<svg>` elements
  written inside an `.html` page. SVG built by JS at run time is out of its reach by
  construction: it reads source.

## How to use

Colour is decided reference-first: an external reference, when there is one, outranks the
registers; the registers are the cold-start fallback, not a mood menu.

0. Name the form first. Abstract the question to an {action, target} pair and look the target
   up in `forms.md`. The template is the skeleton; the form is what the view actually has to
   be. Choosing a template before naming the form produces a well-dressed answer to a
   question nobody asked, and no gate here can detect that.
1. Pick the template that fits the genre; keep its structure, replace the placeholders.
2. Decide the palette.
   - A reference exists (the surface sits in someone else's brand context, or the subject's
     own materials set the colours): `python3 design/extract_palette.py ref.png --css`. It
     gates the result and warns on generic clusters. Fix any FAIL. Use it for that surface
     only - a reference palette never becomes the house default.
   - No reference: take a register from `registers.css`. `house` unless the genre is clearly
     `logic` or `editorial`. When in doubt, `house`.
3. Adapt it to the subject. A register or an extracted palette is a starting point, never a
   final look shipped raw.
4. If you recolour anything, re-run `python3 design/check_contrast.py --palette text=..
   bg=.. primary=.. accent=..` and fix any FAIL before shipping. Note the `--palette` mode
   assumes a light register: it tries white-or-`text` as the label on the fill. For a dark
   surface, check the fill against its actual label with the single-pair mode instead.
5. Read `visual-design.md`'s forbidden ledger as a pre-delivery checklist.
6. Run `python3 design/predelivery.py view.html --palette text=.. bg=.. primary=.. accent=..`
   before handing anything back. It runs the mechanical gates, prints the checklist items no
   script can decide, and gives you the perceptual-gate command. Do not review your own view
   at the perceptual step: a model grading its own output rationalizes it.

Know what the gates do not cover. They verify the SHAPE of a view. Whether it is the RIGHT
shape for the subject is an abstraction-level question with no authoring-time test at all -
the only honest check is whether the next question about the subject got easier to answer.
Evaluating a view by how it looks tests the encoding level and learns nothing about the
abstraction level. See the foot of `forms.md`.

Registers are struck in situ. If a view built on one is hard to read, the correction is
generalised back into `visual-design.md` or the register is removed. The set shrinks on
evidence; it does not grow on speculation.

## Not here (deliberately)
Per-surface enactment stays with its surface: an Artifact embeds its own tokens; the ivy
app keeps whatever it renders. The dead ivy bake/lint loop (`rebake.py`, `view-rules.json`)
is not moved here - it is unused, and relocating dead machinery would only revive confusion.
If view-baking is ever revived as a live path, a contrast detector belongs there and
`tokens.css`'s `--accent`-as-fill note is the first thing it would flag.

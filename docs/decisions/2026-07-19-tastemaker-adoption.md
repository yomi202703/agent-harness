# 2026-07-19 tastemaker adoption (harness-side)

Owner call (2026-07-19): after cloning `codeswithroh/tastemaker` (a Claude Code skill for non-generic UI) and comparing it to the owner's visual house style, adopt the worthwhile parts into the harness. Scope chosen: harness side in full; the ivy-app machine-gate wiring is a flagged follow-up, not done here.

## What drove it
A long working session ran a concrete probe: rebuild one superdeepresearch logic view as a readable explainer, iterated v1 to v9 against owner strikes in ivy. That loop both proved the owner's core hypothesis (a readable, structured HTML artifact lets divergence be caught before rework: the owner spotted a missing dictionary layer instantly from the v2 diagram, invisible in prose or chat text) and empirically derived a readability formula. The strikes across the session are the source of the principles below.

## Adopted (fits the "mechanisable gate / one house style" test)
- `design/check_contrast.py`: WCAG contrast as a computed gate, adapted from tastemaker. Checks body-text/background AND label/fill (the pairing that is easy to miss). Immediate real catch: the ivy accent `#4c6ef5` used as a solid button fill fails AA for both white (4.32:1) and dark (3.93:1) labels: an eyeball miss the gate surfaces. (First added under `scripts/`, then moved into the `design/` unit below.)
- `design/validate_svg.py`: SVG well-formedness gate, adapted from tastemaker `validate_assets.py`. Catches the classic `--` inside an XML comment that renders as a broken image in strict browsers.
- `harness/global/reference/visual-design.md`: added two principles (show the thing rather than describe it; verify contrast by computing it), a pre-delivery-checklist framing on the forbidden ledger, four forbidden-ledger lines (false serial/parallel layout; scattering related info across small boxes; euphemising precise terms; building an explainer off a prior generated artifact without re-grounding), and a new "Dense explainer genre" section carrying the derived formula: contain do not scatter; render sequence honestly (serial chain vs parallel grid); split by register; use real terms with an inline gloss (the explicit exception to the plain-language principle, on the owner's call, for technical explainers; real external names like git/HuggingFace/arxiv are not jargon); ground in the primary source and mark live vs planned.

## Not adopted (against the owner's philosophy or out of scope)
- Mood presets / `style-tokens.md` catalogue and reference-image palette extraction (`extract_palette.py`): the owner runs one durable house style, not a per-project mood pick, and does not clone external looks.
- Asset-sourcing pipeline (Openverse photos, Iconify, `fetch_*`, `recolor_svg`, favicons), the vendored `ideagram` illustration skill, and GSAP/motion: the owner's internal read surfaces forbid decoration; these serve marketing/product sites, out of scope. Reconsider only if outward-facing Artifacts become a real recurring need.

## Placement and verification
- Scripts live in `scripts/` (design-check utilities, reusable by any surface). Principles live in `visual-design.md` (the one house-style doc). `render_harness.py --check` passes; both scripts run and exit correctly.
- The owner's own no-jargon rule is deliberately overridden for technical explainers (internal term + inline gloss beats a euphemism that loses precision); recorded as an explicit carve-out in the doc, resolved by precedence (the user's words in the moment).

## No live ivy enforcement side (corrected 2026-07-19)
An earlier draft of this entry flagged "wire a contrast detector into ivy `view-rules.json` + `rebake.py`" as a follow-up. Owner corrected the premise: there is no live ivy enforcement side. The files exist (`~/Projects/ivy/scripts/rebake.py`, `templates/view-rules.json`) and views were baked with lint markers as recently as 2026-07-19, but the view-baking / lint loop showed no real use (same-session ivy-skill retirement audit) and the owner treats ivy as a pure viewer. So the contrast and SVG checks are harness scripts run on demand, not ivy detectors, and there is no ivy-side work. If view-baking is ever revived as a live path, a contrast detector would go there and the `#4c6ef5`-as-fill finding is the first thing it would flag; until then that is moot.

## Design unit consolidated out of ivy (owner call, 2026-07-19)
Owner: the design system should not live inside ivy (a viewer); it should be a separate place. The 2026-07-18 extraction moved the prose out to `visual-design.md` but left the concrete assets (tokens, templates, rules, rebake) inside the ivy app on a "each surface keeps its own values" rationale that only holds if ivy is a real surface, not just a viewer. Finished the extraction: created a `design/` unit at the harness repo root holding `tokens.css` (the canonical house palette, the shared starting point), `templates/` (clean self-contained editorial / deck / explainer, no bake markers; explainer encodes this session's readability formula), and the two check scripts (moved from `scripts/` to `design/`). `visual-design.md` stays the injected prose and now points at `design/` for the concrete assets.

Refinement of the 2026-07-18 "concrete values stay per-surface" line: there is now one canonical starting palette (`design/tokens.css`); `visual-design.md` still owns no values, and a self-contained surface (an Artifact) still embeds its own tokens, but it copies them from the canonical start rather than reinventing. Still NOT a triggered skill (the anti-bloat argument stands); `design/` is a place to draw from.

Not moved: the dead ivy bake/lint loop (`rebake.py`, `view-rules.json`) - unused, and relocating dead machinery only revives confusion. ivy's own copies of `view-style.css` / templates are now redundant; removing them from that live repo is an owner call (not done here).

The `--accent` #4c6ef5 fix landed in `design/tokens.css`: `--accent` stays for text/links/borders (clears the 3:1 UI floor on the ground), and a new `--accent-fill` #3b5bde is the variant for a solid fill behind a white label (white-on-fill 5.62:1, AA). Templates use `--accent-fill` for filled badges/buttons.

## Notes
- The `#4c6ef5` accent failing as a solid label fill is a real finding regardless of where enforcement lives; the `--accent-fill` token above is the fix.
- The demo lives at `~/Projects/ivy/.ivy/demo-showdonttell-p0p5.html` (v9); the grill question tree with the full derivation is `_dev/archive/grill/design-per-project-styling.md` (settled, archived).
- One open content question was never resolved: whether "git worktree" belongs in the superdeepresearch executor-isolation design (not in the current source; the demo left it flagged, not drawn).

## Update (2026-07-19): the ivy baking layer was retired
The "not redundant, live report-bakers" finding above was resolved by retiring the whole ivy baking layer (owner call via grill `_dev/archive/grill/ivy-design-decouple.md`, plan `_dev/plan/ivy-design-decouple.md`). ivy deleted rebake.py, view-style.css, view-editorial/deck.html, view-rules.json, and the stream/selfmodel/attention bakers + their 5 gate stages/tests (ivy commit e2bb697); ivy is now a pure viewer and the design canonical is this repo's `design/` unit alone. So there is no longer a duplicate palette. Verified: ivy-serve boots, serves a view (HTTP 200), injects the strike layer at serve time (annotation intact), gate green at 6 stages. token_report.py (Claude-cost report baker) survives independently (own CSS + strike-layer).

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

## Reconsidered: extract_palette adopted as a gated tool, catalogue stays declined (2026-07-19)
Owner reopened the "Not adopted" line above and split what had been bundled. The earlier entry declined `mood presets / style-tokens.md` and `extract_palette.py` together under one "one durable house style / do not clone external looks" rationale; that conflation was too coarse. Tool and policy separate:

- `extract_palette.py` (sample a palette from a chosen reference image) is a neutral tool that can feed the `check_contrast.py` gate. The categorical "no" on it is lifted: it is the sanctioned path for a surface that must live in someone else's brand context (a client deck, a page embedded in another product), used as reference -> extract -> pass check_contrast -> use for that surface only. The house palette stays the default and still wins for every internal/own surface via precedence (a reference palette never becomes the house default).
- mood presets / `style-tokens.md` catalogue stays declined. Offering a per-project mood pick fragments the one-house-style coherence and is weak against the anti-bloat gate (it only adds choices). A repo that genuinely needs a different look already brings its own tokens via precedence layer 2; the catalogue is not the mechanism for that.

Trigger status: no live outward-facing / other-brand need exists yet (owner: hypothesis stage). So the decision is recorded but the tool is NOT vendored now - adding dormant machinery contradicts the same anti-bloat gate. Implementation is Deferred with a concrete trigger: the first real outward-facing surface that must match an external palette. When it fires, vendor `extract_palette.py` into the `design/` unit gated by `check_contrast.py`; do not add the mood catalogue. Until then the change is doctrine only (the hard "no" on the tool is gone; the catalogue "no" stands).

## Reversed again: mood scaffolding adopted reference-first, presets curated not imported wholesale (2026-07-19)
Owner reopened the mood-preset decline a second time and supplied the deciding fact: "I have no design sense, I can't ever author these myself, so external reference is a must." That reframes the whole design unit. The owner has NEGATIVE taste (can reject a look via a strike) but not POSITIVE taste (cannot author a look from scratch). The house style + forbidden ledger were always negative-taste-derived (accumulated strikes), which is why they work; asking the owner to author a closed register set was the wrong shape.

Re-inspected the actual `codeswithroh/tastemaker` (re-cloned; the original was a temporary clone, only the adapted check_contrast/validate_svg were kept). Key finding: `references/style-tokens.md` is NOT an open per-project vibe catalogue. It is explicitly "Starter style scaffolding (cold start, no references given)": when the user supplies a reference it overrides everything and goes to `extract_palette.py`; the 5-mood classified set is only the no-reference fallback. So tastemaker is already reference-first, exactly what the owner wants. The earlier decline (and the "Reconsidered" section above) mischaracterized it as vibe-picking. Owner's instinct was right.

Decision (supersedes the "Reconsidered" section's catalogue-stays-declined line):
- Adopt the reference-first mechanism: `extract_palette.py` (reference image -> five-role palette) gated by `check_contrast.py`, plus a preset classification as the cold-start fallback. Direction confirmed; NOT yet vendored (see the load-bearing caveat below), so live status is "adopted in direction, implementation pending."
- Do NOT import tastemaker's 5 presets wholesale. Finding: 2-3 of them are the exact AI-design clusters artifact-design tells us to avoid - warm/approachable (cream #FBF7F0 + serif + terracotta #B85A38) is the textbook "warm cream + serif + terracotta" cluster; elegant/editorial (cream #F7F4EE + serif + gold) is the same cream+serif cluster; premium is indigo #2F27CE/#433BFF (the "default gradient" family the anti-slop list itself warns against). The owner cannot catch these by eye (no positive design sense), so the gates are load-bearing precisely here. Curate: the model proposes registers, the owner strikes the generic ones, keep a set that fits the owner's real surfaces (technical/logic-view, editorial-reading, dense-dashboard) and passes both check_contrast AND the anti-cluster filter.
- Stays declined (marketing-only, contradicts "internal read surfaces forbid decoration"): GSAP/motion (`assets/gsap-starter.js`), the asset-sourcing pipeline (photos/icons/favicons: `fetch_photos.py`, `fetch_icons.py`, `export_favicons.py`, `recolor_svg.py`), the vendored `ideagram` illustration skill, and logo-mark sourcing.

Load-bearing safeguards (the protection the owner is explicitly relying on, given "I can't judge design"):
1. check_contrast is a hard gate on every preset and every extracted palette (already own principle; tastemaker's own presets document contrast fixes, so they pass - but a fresh extraction is not guaranteed to).
2. The forbidden ledger applies to any borrowed look (the owner's negative taste is the filter).
3. Anti-cluster: add a forbidden-ledger line generalizing artifact-design's AI-design clusters (warm cream+serif+terracotta; indigo->purple gradient; near-black+lone-acid-pop) so a borrowed preset that IS one of those is rejected. Recommended addition to `visual-design.md`, not yet made.
4. Presets/references are STARTING POINTS the model adapts per subject, not fixed final looks - avoids both the generic-cluster trap and a new monoculture.

tastemaker's own `references/anti-slop-checklist.md` overlaps heavily with the owner's forbidden ledger (show-don't-tell, contrast-checked, consistent tokens, real content, interactive states) and is worth mining for ledger additions - but it also carries marketing-only items (GSAP wired up, logo mark, real photos per section, no asset-empty) that contradict the owner's read-surface doctrine; take the aligned lines, leave the marketing ones.

Implementation is real work (vendor extract_palette gated by check_contrast; author the curated register set with the owner striking generics; wire the reference-first flow into the design unit's how-to; add the anti-cluster ledger line). Queued Active in TODO. Not done in this deliberation thread.

## The objective function, stated (2026-07-19)
Owner articulated the why beneath the whole design unit: "I build views in order to understand something; if the view isn't good, I spend time understanding the view itself, which is meaningless." A view is a comprehension instrument, not an artifact; its single metric is the owner's time-to-grasp the subject. Consequences, now recorded as the lead principle in visual-design.md:
- First-pass legibility is the everyday requirement. The owner must not have to iterate on a view to make it legible - iterating is exactly the comprehension cost the view was meant to remove.
- Iteration belongs to the reusable layer, not the view. Each strike is generalised into the doctrine / forbidden ledger / templates so the next first-pass view is better; per-view fixing cost trends to zero. The v1-v9 formula derivation was a one-time investment, not a per-view loop.
- This corrects an earlier proposal in this session to "fix old views by iterating v1-v9 on each." Mine old views for generalisable strikes (which improve the reusable layer for all future views), not for one-off polish of a view that is no longer needed.
- The anti-cluster / generic-look gate is really a comprehension gate: a generic or cluttered look taxes time-to-grasp; that is why it is rejected, not on aesthetic grounds.
Follow-up candidate (not yet built): a pre-delivery legibility self-check the model runs before handing a view back, derived from the forbidden ledger + readability formula, so the owner's strike is rarely needed - pushing per-view iteration toward zero mechanically rather than by owner effort.

## Forward direction: interactive views, grounded in cognitive engineering (owner, 2026-07-19)
Owner paused the thread here with a forward note, not a decision: the next frontier for the design unit is beyond static reading surfaces. The current templates (editorial / deck / explainer) are static HTML; an operable/interactive view has far wider expressive range for carrying understanding. Doing it well needs cognitive engineering and real UX/UI grounding, not just taste-patching the static formula - which is why it is a separate, larger investment deferred rather than started now. Captured as a Deferred TODO with an owner trigger. Nothing decided about mechanism yet.

## Implemented: register set landed at three, curation method corrected (2026-07-19)

The queued P1 above is done. What shipped differs from what was queued, on one methodological correction.

### The curation method was wrong and was abandoned mid-step
The plan said "the model proposes registers, the owner strikes the generic ones", resting on the owner's negative taste. Six candidates were authored, contrast-gated, anti-cluster-filtered, and baked into a side-by-side comparison page rendering identical real content in each palette. The owner's response: "I can't tell, I have no design sense."

Diagnosis (and the durable lesson): negative taste does not fire on abstract colour specimens. Every prior owner strike - including the whole v1-to-v9 derivation - fired on a real view of a real subject the owner was trying to understand. Time-to-grasp is only measurable against a subject; a palette with no subject has nothing to fail at. So the swatch page asked for a judgement of a kind the owner has never actually made. "Owner strikes the generics" is a valid mechanism only in situ, never in the abstract. This generalises past design: do not route a decision to the owner in a form stripped of the subject that makes the judgement possible.

Correction applied: the model took the call (harness principle - approval judgement belongs to a context-reading model; git-revertable means decide it yourself), and the register set is explicitly positioned as a strikeable initial value rather than a settled artifact. Registers get struck in situ when a real view built on one reads badly.

### Landed
- `design/registers.css`: three registers, each with its rationale stated as function not taste.
  - `house` - default, identical to `tokens.css`. Any surface with no stated genre.
  - `logic` - dense technical explainers. Accent moved blue -> teal (#0f766e / fill #0d635c) because in an explainer the accent carries STRUCTURE while ok/warn/danger carry STATE, and house blue sits near enough those state hues to blur the two readings; teal clears both green and red. Ground darkened slightly (#e4e8ec) because a surface stacking many raised sheets needs more ground/card separation.
  - `editorial` - long-form reading. Warm-grey ground (#eae8e4) with a deep-green accent (#2f6b4f / fill #1f5f4b): warmth for a long sitting, but stopping short of cream, and a cool accent against the warm ground - a warm accent on a warm ground is exactly the terracotta cluster.
- `design/extract_palette.py`: vendored (written fresh; the tastemaker clone was temporary and gone). Samples an image, assigns five roles, then runs the contrast gate (hard, nonzero exit) and the anti-cluster filter (warns, does not block - the reference may genuinely be that palette, which is the owner's call, but the cluster must be said out loud).
- `visual-design.md`: anti-cluster line added to the forbidden ledger, naming the three clusters and grounding the rejection in time-to-grasp rather than aesthetics - a look seen a thousand times carries no signal about this subject. Precedence pointer updated to the reference-first flow.
- `design/README.md`: reference-first colour flow wired into the how-to (reference outranks registers; registers are the cold-start fallback; adapt per subject; never ship raw).

### Dropped from the six candidates
- `archive` (cream + gold): struck. It passed every contrast pairing and looked fine alone - which is precisely why it was kept in the lineup and shown to the owner. It is the elegant/editorial cluster coordinate. Standing evidence that passing the gate and not looking generated are different properties, and that contrast alone is not a sufficient guard. Print is served by `editorial`'s `@media print`.
- `dashboard`: dropped as a register once its content was written out and turned out to be a rule, not a palette - "drop structure colour to neutral so nothing competes with the numbers, reserve the single accent for the one place that should pull the eye" is the existing house rule (one accent per view; state colours mean state) enforced harder. Folded into `registers.css` as a density note.
- `console` (dark): held back. No dark surface exists yet, and adding one would also require a dark mode in `check_contrast.py`. Dormant machinery fails the anti-bloat gate. Deferred in TODO with the trigger.

### Two real findings from the gates
1. `check_contrast.py --palette` silently assumes a light register: it tries white-or-`text` as the label on the fill, and on a dark register `text` is itself light, so the check cannot be satisfied. The `console` candidate hit this - a mid-blue fill cannot simultaneously clear 3:1 against a dark ground and 4.5:1 under a white label. The resolution is to invert (light fill #9dc4ff + dark label #14181d: 9.99:1, separation 9.27:1), verified via single-pair mode. Recorded in the README's step 4 and queued with the `console` deferral.
2. `extract_palette.py` initially assigned the same colour to `text` and `primary` whenever the reference's darkest colour was also among its most saturated (the common case, not an edge case), producing a self-comparison that read as a 1.00:1 contrast failure but was a role-assignment bug. Fixed by excluding the ground and text colours from the chromatic candidate pool. Caught only because the script was run against real references rather than reasoned about.

### Follow-up promoted
The "pre-delivery legibility self-check" noted earlier in this ledger as a candidate is now a TODO item. The curation failure is the argument for it: if the owner cannot supply design judgement on demand, the model must catch its own misses mechanically rather than relying on a strike that may never come.

# Slop test - 57 live gates + pre-emit self-critique

Run this list before handing back any output. Every answer must be no. Update the Step 5 preview block's `Slop test` row to reflect the actual outcome of this run.

The live count and the id space are two different numbers and both are load-bearing. There are 57 live gates. The ids run to 59 because an id is never reused and never renumbered - a decision record citing "gate 59" has to stay true - so 32 and 57 are retired in place as tombstones, 58 was never issued at all, and 38a is a sub-id under 38. That is 59 numbered lines carrying 57 questions.

Cite a gate by its id. Count gates with `python3 design/rule_index.py`, whose `gate_ids()` already drops the retired lines; it prints the live total. Any document that writes the total as a literal goes stale the next time a gate retires, which is how this file came to be titled "59 gates" while asking 57 questions, and how `preview-examples.md` came to ship a `59 / 59` denominator no run could reach (2026-08-03).

Every gate is universal. The genre notes that used to loosen seven of them were removed rather than re-read onto a page property, because the genre vocabulary (editorial, atmospheric, modern-minimal, playful) had its only home in the genre files that are now gone and the macrostructures that replaced them carry no genre, so any re-reading would have been a mapping invented here rather than one the tree already holds - and removing an escape hatch is the direction that fails safe.

---

## Pre-emit self-critique (six axes)

Run this before the gate list, not after. Score the planned output 1–5 on each axis. Anything < 3 on any axis triggers a revision pass before the gate sweep - don't bring known weakness into a fifty-seven-gate review.

Two passes is normal. Three is a sign the brief is wrong, not the design - re-read the brief.

| # | Axis | What you're scoring |
|---|---|---|
| A | Philosophy | Is there a clear *why* - a position the page is taking? Or is it just a layout? |
| B | Hierarchy | Can a reader tell, in 2 seconds, what's primary, secondary, tertiary? Or is everything the same weight? |
| C | Execution | Are the details (rule weight, accent footprint, text-wrap, focus rings, contrast) all in spec, or is there sloppiness even if the bones are right? |
| D | Specificity | Does this look like *this brief* - or does it look like a generic "page that could be anyone"? |
| E | Restraint | Have you removed everything that isn't earning its place? Decoration, redundancy, padding-for-padding's-sake? |
| F | Variety | Does this output share the generic AI template rhythm (hero → 3 features → CTA → footer), or look like a colour-swap of a template rather than a page shaped for this brief? Score by structural distance from the default attractor, not by colour alone. |

Record the six scores in a one-line stamp comment at the top of the file: `/* Hallmark · pre-emit critique: P5 H4 E5 S4 R5 V5 */`.

---

## Visual

1. Is the display font Inter, Roboto, Open Sans, Poppins, Lato, Fraunces, Geist, Plus Jakarta Sans, Space Grotesk, or an *unchosen* system default? (The last four are impeccable's additions to this list; each wave of generated UIs converges on a new handful of faces, so the list is append-only and dated rather than fixed. "Unchosen" narrows the last limb, 2026-08-03: it means display type that inherits whatever the browser supplies because no `font-family` was ever set for it, or a system stack reached for as the path of least resistance. A system stack that was *chosen* - named in the token block and carrying a one-line comment saying why this surface cannot or should not fetch a face - is not a failure here. A self-contained page with no network has two options, and a Japanese surface has the same two, since the alternative is inlining a CJK face of several megabytes; refusing both would make this gate unpassable for every view under `docs/views/`, none of which has ever been recorded as failing it. An unpassable gate is an ignored gate, which costs more than a narrow one. What still fails: a system stack with no such note, on a surface that could have loaded a face.)
2. Is there a purple-to-blue (or cyan-to-magenta) gradient anywhere - including a `background-clip: text` gradient headline?
3. Is there a 3-equal-column card grid with icon-above-heading tiles?
4. Is any card nested inside another card?
5. Is any card using a thick coloured left/right side-stripe border?
6. Hero shape - centred-everything. Is the hero `min-height: 100vh` with everything centred, OR are the eyebrow, title, lede, AND CTA all stacked on the same centred vertical axis? Auto-fail. Pick at most two centred elements and break alignment for the rest; the eyebrow or CTA should sit off-axis (margin-aligned, right-flush, numeral-anchored).
7. Is pure `#000` or pure `#fff` used as a base colour anywhere?

## Structural

8. Does the page reuse a structure it shouldn't - the generic AI template (Hero → 3 features → CTA → footer), or any other structure that is not shaped for this brief's comprehension task? Name the form from agent-harness `design/forms.md` and build from there; the axes in agent-harness `skills/hallmark/references/structure.md` are the vocabulary. (Rotation against prior runs is not required: `.hallmark/log.json` is memory, not a difference rule.)
9. Are sections separated only by equal whitespace, with no rule, no ornament, no colour shift - every section identical in rhythm?

## Microinteractions

10. Is `transition-all` (or `transition: all`) used anywhere? (Specify the properties.)
11. Is `hover:scale-105` (or any uniform hover-scale) applied across multiple unrelated elements?
12. Are bouncy / overshoot easings (`cubic-bezier(0.34, 1.56, ...)`, etc.) used on UI state changes - buttons, modals, tooltips? (Reserve overshoots for physical interactions only.)
13. Does any element have *more than one* hover effect at the same time (translate + scale + shadow + colour + rotate)?
14. Are you animating `width`, `height`, `top`, `left`, `margin`, or `padding` anywhere?
15. Does the focus ring transition into existence (fade in)? (Focus rings must appear instantly - keyboard users need an immediate indicator.)
16. Is there a celebratory success toast for an action whose effect the user can already see? (Silent success is taste; toasts are for failures and invisible effects.)
17. Are tooltip hover-delay and focus-delay equal? (Hover should delay 800–1000 ms; focus should be 0 ms.)
18. Is auto-rotating content (carousel, banner, stats) lacking pause-on-hover-and-focus? (WCAG 2.2.2.)
19. Is there a placeholder name "Jane Doe / John Smith" or a startup cliché (Acme, Nexus, Seamless, Unleash)?

## Variety

20. Is the form/register stamp missing from the top of the CSS? The first non-empty line of the CSS (or the top of `<style>` if inline) MUST be `/* Hallmark · form: <design/forms.md entry> · register: <house|logic|editorial> · form-key: <key> */`. One form only, and nothing else joins that stamp. The key is the one `design/assign_form.py` printed for this run; it is the only durable record that the shape was assigned rather than picked, since the key file is state and not the artifact. A page whose CSS this run did not rewrite may carry an older stamp - no `form-key`, sometimes a `genre:` field - and that is not a failure here; once the CSS is rewritten the current form is required and the `genre:` field is dropped.
21. Did I default to the editorial specimen shape (numbered left-margin labels + huge serif + asymmetric spans + typographic-only CTA) when the brief did not explicitly call for editorial / foundry / specimen energy? That fall-through is banned.

## Implementation gates

22. Does any neutral / surface colour have `oklch(... 0 ...)` (zero chroma)? Pure greys read as flat. Tint every neutral toward the anchor hue - minimum 0.005 chroma.
23. Does the accent colour cover more than ~5 % of any single viewport (count by area: solid fills, large headings in accent, full-bleed accent backgrounds)? If yes, retreat - accent is for emphasis, not for filling.
24. Is any padding / gap / margin a value that isn't on the named spacing scale (`--space-3xs` … `--space-5xl`, multiples of 4 px)? Arbitrary `padding: 17px` is a tell.
25. Is any prose container's `max-width` outside the 45–75 ch range? Measure must read; under 45 ch is choppy, over 75 ch loses the eye.
26. Does any interactive element lack `:focus-visible`, `:active`, OR `:disabled` styling? (Eight states is the rule. Default + hover is two; you need at least default + hover + focus-visible + active + disabled present in code.)
27. Is there any `transform` / `animation` keyframe that is NOT covered by a `@media (prefers-reduced-motion: reduce)` fallback? Every motion gets a reduced-motion alternative.

## Hero and media gates

(When the page carries a hero video, abstract ground, icons, or illustration.)

28. If the page has a demo video, does it autoplay with sound, lack a `poster`, lack `fetchpriority="high"`, or use `loading="lazy"` on the LCP element? (LCP-killers fail this gate.)
29. If the page has an abstract background, is it more than one accent colour, more than ~5 % footprint, or animating mesh-gradient on the whole page? (Aurora blobs and mesh-on-everything fail this gate.)
30. Icon tells. Does the page (a) mix two or more icon libraries (Material + Heroicons + Lucide on the same page), OR (b) use an emoji glyph (✨ 🚀 ⚡ 🔥 🎯 ✅) as a feature-card / value-prop / step / pricing-tier icon? Either is an AI-default tell. Pick one icon library (Lucide / Phosphor / Heroicons), build a custom SVG, or drop the icon and lead with typography.
31. If the page has illustration, did I default to a Lottie library when a hand-built SVG or pure-CSS shape would have worked? (Lottie is last resort, not the default.)

## Accessibility (decorative media)

32. Retired. Within-archetype variation knobs and forced difference from a prior `.hallmark/log.json` entry enforced diversification across a deleted catalogue. Nothing now reads the log to force the next build to differ; the gate goes with that rule.
33. Does any visual-only `<svg>`, custom-art `<div>`, `<canvas>`, or decorative figure lack `aria-label` or `aria-hidden="true"`? Hand-built CSS art and SVG illustrations need an accessible name *or* an explicit hide. Skipping this is the new accessibility tell.

## Layout-safety gates

(The page must survive every viewport.)

34. Does the page horizontally scroll on any viewport between 320 px and 1920 px? Open the rendered page; drag the dev-tools width slider across that range. If a horizontal scrollbar appears at any width, fail. The required fix is `overflow-x: clip` on both `html` and `body` - use `clip`, not `hidden` (`clip` preserves `position: sticky` and `position: fixed` on descendants). This is a hard requirement on every emitted page, not only when scroll is observed.
35. For every decorative effect on text - highlighter `<mark>` / `<em>` band / accent stroke / underline - did I visually confirm the position and size? A highlighter band must sit behind the x-height (`linear-gradient(180deg, transparent ~38%, accent ~38%, accent ~92%, transparent ~92%)`), not at the baseline (which reads as a fat underline). Underlines must be 1–2 px and offset 1–2 px from the baseline, never 5+ px. Decorative strokes must not exceed 5 % of the viewport (gate 23). The check is *visual*: imagine the rendered output and confirm the band lands in the right vertical zone.
36. Are interactive bars (nav, toolbar, command bar, hero CTA row, footer link strip) explicitly vertically centered? Default flex layouts inherit `align-items: stretch`, which makes a button taller than its sibling text and breaks the visual baseline. Every flex row mixing height-different elements (button + text, icon + text, mark + body) must declare `align-items: center` and `line-height: 1` on the items with intrinsic height. Inheriting `line-height: 1.55` from `html` fights the row's vertical rhythm.

## Typography discipline gates

(Three faces is the ceiling.)

37. Does the page use more than three distinct `font-family` families? Count: `--font-display`, `--font-body`, and at most one outlier (`--font-outlier` for wordmark / hero stat / pull quote). A fourth family on the page - e.g. body + display + mono in code blocks + a separate display for the hero - is slop. Same family at different weights counts as one family. Mono counts as a family if used in any non-code context (captions, labels, numerals). If you find four, drop one back to the body or display face.
38. Is the outlier face used in more than two slots on the page? The outlier is a register, not a third surface - wordmark + hero stat is the canonical pair, or wordmark + masthead, or hero stat + pull quote. Three slots = the outlier is now a third body font; collapse it back to the body face.
38a. Is any heading or display type italic (`font-style: italic` on `h1`–`h6`, a `.*__title`, `.hero__title`, a wordmark, a stat figure, a footer statement, or an `<em>`/`<i>` inside a heading)? If yes, fail. Italic headers - above all the single italicised emphasis-word inside an upright headline - are a top AI tell. Headers are roman; emphasis comes from weight, accent colour, or a drawn underline. Italic is allowed *only* as body-copy emphasis inside running paragraphs. (Applies in every register and genre; historically italic-display voices are reworked to roman.)

## Input-state gate

(Inputs are where almost-right UIs lose. See agent-harness `skills/hallmark/references/interaction-and-states.md` § Input field states.)

39. Do input / textarea / select fields handle every state correctly? Fail on any of these five:
    - Border-width shifts between states - default / hover / focus / error must all keep `border-width: 1px`. State changes go to `background-color`, `outline`, `box-shadow`, or `border-color` - never `border-width` (it shifts layout).
    - Focus ring built from `border` instead of `outline` - must be `outline: 2px solid var(--color-focus)` with `outline-offset: 1px`; reserve `outline: 2px solid transparent` at rest to prevent geometry shift on activate.
    - Input height ≠ adjacent button height on the same form - share one base height (44 px floor); 38 px input + 44 px button is the most common form-tuning slop.
    - Helper-text slot collapses when empty - reserve `min-height: 1lh` even with no helper / error, so an appearing error doesn't push the page down.
    - Disabled signalled by `opacity` alone - disabled needs three channels: `opacity: 0.55` AND `cursor: not-allowed` AND the native `disabled` attribute (or `aria-disabled="true"`).

## Contrast & readability

Universal - apply to every page. These gates catch the real-world failures the user flagged: black-text-on-black-button, dark sections with unreadable text, ink-on-ink slop where the LLM forgot to flip the text colour after flipping the surface.

Contrast computation: for every `(color, background-color)` pair on the page, run APCA Lc OR WCAG 2.1 ratio. OKLCH lightness is a fast pre-check - if `|L_text − L_bg| < 50 %`, the pair likely fails 4.5:1 - confirm with a full calculation.

40. Contrast thresholds. Does any text, icon, or `:focus-visible` ring fail its threshold against its *computed* background? Pair every `color` declaration with its effective `background-color` and verify. Thresholds: body text (under 24 px regular OR under 18 px bold) needs WCAG 4.5:1 / APCA Lc ≥ 60; large text (≥ 24 px regular / ≥ 18 px bold), icons, and focus rings need WCAG 3:1 / APCA Lc ≥ 45. The most-missed cases: text inside a card that inherits `color` but the card switched to `background: var(--color-paper-2)`; muted text (`var(--color-muted)`) on `var(--color-paper-3)`; a focus ring whose `--color-focus` clears 3:1 against the element but not the page surface.

41. The contrast failures that ship most often. Fail on any:
    - Button text ≈ button fill - if the computed text colour and fill are within 5 % lightness AND 0.05 chroma in OKLCH, fail. This catches the black-on-black bug (`color: var(--color-ink)` on `background: var(--color-ink)` - the model forgot `--color-accent-ink` / `--color-paper`).
    - `--color-accent-ink` missing or unused - whenever `--color-accent` fills a surface that carries text, `--color-accent-ink` must be defined, verify ≥ APCA Lc 60 / WCAG 4.5:1 against `--color-accent`, and be applied as the `color` on that fill.
    - Dark-section ink-on-ink - any section / panel whose `background-color` is OKLCH lightness < 50 % must also swap its text colour (typically to `--color-paper`) and ensure nested children inherit. A class that sets `background: <dark>` must set `color: <light>` in the same rule (or be wrapped in a parent that does). Common failure: a `.vs__col:first-child` painted with accent / ink but the inner panels still using default ink-coloured text.

If any of 40–41 fail, fix before shipping.

## Nav · footer · hero structural slop

Universal - apply to every page. These gates catch the most-recognised AI fingerprints in nav, footer, and hero shape. They sit alongside the structural-fingerprint gate (gate 8): gate 8 catches the *page* fingerprint; 42–45 catch the *chrome* fingerprints that sit on top of it.

42. Nav fingerprint. Is the page's `<nav>` (or top-of-page `<header>` with role="banner") the AI default - wordmark-left + 4–5 inline text links centred-or-right + button-right at full viewport width + 1 px hairline border-bottom + white background? If yes, fail unless the page genuinely has only two destinations and a minimal bar is the honest fit. That wordmark-left, five-inline-links, button-right full-width bar is the AI default; design a nav that belongs to this brief and genre instead of picking a replacement from a catalogue.

43. Footer fingerprint. Is the `<footer>` the AI default - 4 columns of links (Product / Company / Resources / Legal) + social-icon row + tiny copyright at the very bottom + 1 px hairline top-border + neutral grey background? If yes, fail unless the page is a genuine docs root or hub with a real sitemap. Design a close that fits the page - masthead band, single line, colophon, statement, letter close, newsletter-first, or marquee - not a four-column absent sitemap.

44. Hero fit - sits into the page and fits the fold. Two checks, both on the rendered hero: (a) Is `padding-block-end` ≥ 1.3× `padding-block-start`? Symmetric or top-heavy padding makes the hero float off the page; heavier bottom padding pulls it into the next section's rhythm. (b) On a standard laptop viewport - test at 1280×800 (13″), not just 1440×900 - can the hero's essential content (eyebrow, headline, lede, and the primary CTA, plus any hero visual's focal point) all be seen without scrolling? This is the other half of gate 6 (which caps the hero's *shape*): this caps its *content*. A hero can satisfy `min-height` and still overflow because the content is intrinsically too tall - usual culprits are an oversized display clamp, loose line-height (display at ~1.2 instead of 1.0–1.1), a lede that runs 3+ lines, or bloated `padding-block`. Right-size to the fold: pull the display `clamp()` max down until the headline fits 2–3 lines, set display line-height 1.0–1.1, hold the lede to ~2 lines (≤ ~60 ch), trim hero padding. Don't overcorrect: a hero that already fits passes untouched - this never means tiny type or stripped whitespace. Long-form / art-directed statements (a poem broadside, a scroll-poster) may legitimately run taller, but even then the first screen must read as a complete, deliberate composition - never a headline sliced in half by the fold.

45. Decorative-without-purpose. Does the hero contain a decorative element (cursor, scanline, gradient blob, abstract shape, ornament, badge, sticker) that has no semantic anchor in the content? Fail. Decoration must be motivated: a cursor inside a typed command (signals "you'd type next"), a numeral that names an issue / year / version / chapter, a gradient that responds to interaction (cursor-spotlight), a mark that names an authorship or date. Random ornaments - a "42" in the corner with no edition meaning, a cursor floating beside a hero, a Pantone chip with no colour rationale - are slop.

If any of 42–45 fail, fix before shipping.

## Honest copy · no fabricated content

Universal - apply to every page. The page must not invent facts about the user's product, team, or market.

46. Invented metric. Does the page contain any quantitative claim - "10× faster", "saves 5 hours per week", "trusted by 50,000+ teams", "99.9 % uptime", "+47 % conversion" - that the user did not supply, that has no source, and that the model fabricated to fill a stat-led layout, comparison row, or proof bar? If yes, fail. The fix is one of: replace the number with `—` and a labelled grey block, replace it with a question to the user ("metric to confirm"), or rebuild the section without the proof slot. Stat-led forms are slop the moment their stats become decorative. A stat is also never the hero's *sole* headline - a lead figure carries the hero only alongside a worded headline; a giant number with no words as the dominant hero text is a bare-number tell, so pair it with a line that says what it means. *(See [anti-patterns.md § Invented metrics](anti-patterns.md).)*

## Re-drawn UI chrome

Universal. Hallmark must reuse the user's existing chrome (browser, OS, IDE) instead of redrawing it.

47. Re-drawn chrome. Did Hallmark hand-build a fake browser bar (URL pill + traffic-light dots), a fake phone frame (rounded rectangle + notch + speaker slit), a fake code-block frame (mock window-chrome around a `<pre>`), a fake terminal frame, or a fake IDE chrome (file tabs + activity bar + sidebar) using HTML/CSS or SVG? If yes, fail. Re-drawn chrome is one of the strongest "looks AI-generated" tells - the model invented a UI that already exists in the user's environment. The fix: use a `<picture>` or `<figure>` containing a real screenshot, or omit the chrome and let the content stand on its own. *(See [anti-patterns.md § Re-drawn UI chrome](anti-patterns.md).)*

## Token discipline

Universal. The register (agent-harness `design/registers.css`, reference-first per agent-harness `design/README.md`) supplies the palette and font stack at the top of the run; the rest of the run consumes tokens, never invents them.

48. Mid-render token improvisation. Did Hallmark introduce any colour value (`#hex`, `oklch(...)`, `rgb(...)`, `hsl(...)`), `font-family`, `font-size`, or `border-radius` declaration *outside* the design tokens defined in `:root` / `[data-theme="..."]`? If yes, fail. Every colour, font, size step and radius in the artifact must reference a named token (`var(--color-accent)`, `font-family: var(--font-display)`, `font-size: var(--text-lg)`, `border-radius: var(--radius-md)`). Inline OKLCH or one-off hexes are mid-render improvisation - the model set the tokens, then forgot them and freestyled. Size and radius are here because the package contract declares `--text-xs`…`--text-4xl` and `--radius-sm`…`--radius-pill` and this gate previously reached neither, so a literal `font-size: 13px` or `border-radius: 14px` laundered straight past it (impeccable's `design-system-font-size` and `design-system-radius`). Adding the value to the ramp is not the fix when the value is the problem: a size added to the ramp is still too small to read. The fix: lift the value into the token block as a new named variable, or replace it with an existing token. *(See agent-harness `skills/hallmark/SKILL.md` § Locked tokens and [anti-patterns.md § Mid-render token improvisation](anti-patterns.md).)*

## Responsive - clickable affordances

Universal. Buttons, links, and nav items must remain readable as single-line affordances when the viewport shrinks.

49. Two-line clickable text. Does any button label, primary nav link, footer link, tab label, breadcrumb, or CTA text wrap to two or more lines at any viewport between 320 px and 1920 px? If yes, fail. Clickable text reading on two lines looks broken - visitors read it as a styling error, not as intentional. The fix is one of: shorten the label (the best fix; "Get started free" → "Start free"), set `white-space: nowrap` on the affordance and let the parent reflow, drop a non-essential nav item at narrow widths via `hidden=until-found`, or collapse the nav into a sheet/menu. Never let a CTA or nav link wrap. *(See agent-harness `skills/hallmark/references/responsive.md` § Clickable text - never wraps.)*

Any failure of 46–49 or 30 must be fixed before shipping.

## Mobile-responsiveness - the non-negotiables

Universal. Every emitted page must render flawlessly at 320 px, 375 px, 414 px, and 768 px CSS-pixel widths. Gates 34 (no horizontal scroll) and 49 (no two-line clickable text) already cover the headline cases; 50–57 below codify the patterns the marketing-site responsiveness pass uncovered. Eyeball each viewport before marking the output complete.

50. Image-bearing grid track without `minmax(0, 1fr)`. Does any `grid-template-columns` (or `grid-template-rows`) containing a `1fr` track render an `<img>` / `<picture>` / image-bearing element inside one of those tracks? If yes, the track must be `minmax(0, 1fr)` instead. Plain `1fr` resolves to `minmax(auto, 1fr)`, where `auto` minimum is the largest content's intrinsic width - for a 1024 + px native image, that's 1024 + px minimum, which pushes the layout past viewport on phones. The fix is one character per track: `1fr` → `minmax(0, 1fr)`.

51. Display headers without long-word wrap. Does any element rendering display-size text (`h1`, `.hero__display`, `.section__title`, `.skill-row__title`, hero-equivalent classes) lack `overflow-wrap: anywhere; min-width: 0`? If yes, fail. Long hyphenated words ("AI-generated", uppercase compound brand names) overflow viewport because the only break opportunity is at the hyphen - `overflow-wrap: anywhere` lets the engine break inside the word as a last resort.

52. Section-head override without mobile collapse. When any build or variant overrides `.section__head { grid-template-columns: ... }` to anything other than `1fr`, does it also include the mobile-collapse rule, OR does a global rule collapse `.section__head { grid-template-columns: 1fr }` at `@media (max-width: 48rem)` with matching specificity? If neither, fail. Two-column heads that keep their template on mobile wrap the title onto the section label, and the page reads broken (most visible when a heavy all-caps display title overlaps a mono section label).

53. CSS-only radio tab pattern that scroll-jumps. When implementing tab toggles via `<input type="radio">` siblings + `:checked` selectors, does the artifact either (a) keep the radios in normal document flow with zero size + opacity 0 (no `position: absolute; top: 0`), OR (b) ship a JS handler that intercepts label clicks, calls `e.preventDefault()`, manually sets `radio.checked = true`, dispatches `change`, and focuses with `{ preventScroll: true }`? If the radios are at `position: absolute; top: 0` with no JS guard, fail. Default-position radios cause the page to jump to the section's top on every tab click - visible on every viewport but most disruptive on mobile.

54. Section eyebrow / tag beside the heading (tag-left, header-right). Does any section render an eyebrow / number / mono-cap label (`01 · THE TOUR`, `02 / FEATURES`, `Chapter Three`) in a column to the left of, or to the right of, the section heading on the same horizontal row? Auto-fail. The pattern reads as a templated editorial-SaaS tell within seconds. When an eyebrow is used at all (see [`anti-patterns.md § Eyebrow on every section`](anti-patterns.md) - default OFF), the heading goes directly underneath it in the same column, vertical stack only. Concretely: any `<header>`, `<div>`, or `<section>` wrapper - regardless of class name (`.section__head`, `.workbench__head`, `.pricing__head`, `.catches__head`, `.foo__intro`, anything form- or section-specific) - that contains both an eyebrow / label / number / kicker element AND a heading element MUST resolve to single-column layout: `display: block`, `display: flex; flex-direction: column`, or `display: grid; grid-template-columns: 1fr` (or `minmax(0, 1fr)`). Any multi-column grid on such a wrapper (`grid-template-columns: 1fr 2fr`, `minmax(0, 0.4fr) minmax(0, 1fr)`, `auto 1fr`, etc.) is banned. The rule binds on the *content shape* - eyebrow + heading in the same wrapper - not on a specific class-name allowlist. It supersedes the "Left-margin" and "Hanging" head placements in agent-harness `skills/hallmark/references/structure.md` for any head that carries an eyebrow. NOT bypassable by "preserve structural parity" / "mirror this reference" / "match the prior build" instructions - if a reference build ships the banned pattern (most pre-rule builds do), silently flatten it in the new build. The rules win over parity. Reference builds may pre-date this gate; the gate is authoritative.

55. All-caps display heads with line-height < 1.0 → cap-collision on wrap. Does any display-size element (`.hero__display`, `.section__title`, `h1`, `h2`, or anything `≥ --text-2xl`) declare both `text-transform: uppercase` AND a `line-height` (or `--lh-tight`) below `1.0`? If yes, fail. Uppercase glyphs have no descenders and their cap-tops sit at the very top of the line box - at `line-height: 0.94` (an old display-heavy default) the cap-tops of line N+1 visibly collide with the baseline or commas of line N when the title wraps. The condensed display faces (Anton, Inter Tight 900, Bebas Neue) make this worse. Floor for all-caps display heads is `line-height: 1.0`; recommended `1.02–1.08`. Either bump `--lh-tight` ≥ 1.0 for the build, or drop `text-transform: uppercase` on the display element. Most visible when a two-line `.section__title` wraps with a trailing comma on line one ("SAME PROMPT, TWO / DIFFERENT OUTPUTS.") - the comma + cap-D fuse into a single glyph blob.

56. Sticky element at `top: 0` below a sticky page-level nav → bleed. Does the artifact declare `position: sticky; top: 0;` on any element OTHER than the page's top-level nav / banner / header, when a sticky `<header>` / `<nav>` / `.banner` also exists at `top: 0` (i.e. there are two sticky-at-top-0 elements on the page)? Auto-fail. Both stick to the viewport top during scroll and overlap; the deeper-in-DOM element paints over the nav (visible as a "section header bleeding into the nav bar" glitch). Fix: define a `--banner-height` token (~44–64 px depending on nav design) and offset every secondary sticky to `top: var(--banner-height)`, so it docks beneath the nav. Also give the nav a higher z-index than in-page sticky elements - split `--z-sticky` (in-page, e.g. 200) from `--z-sticky-nav` (top nav, e.g. 300) so the nav always out-paints when sticky boxes momentarily overlap. This gate fires only when the page actually has sticky elements (sticky-pinned section heads, sticky-scroll feature stacks, sticky tables-of-contents); pages without sticky behaviour pass trivially.

57. Retired. Catalog-theme vs studied-DNA enforcement belonged to the deleted theme pick stage (old Step 2.6). There is no theme catalogue and no custom-theme protocol; colour comes from the registers in agent-harness `design/registers.css`. The gate goes with that machinery.

## Surface-boundary contrast

Universal - apply to every page. Gate 40 and its sub-cases cover text, icons, and focus rings against their background. This gate asks the complementary question: can a raised surface be told from the surface under it. Nothing in the list enforced a 3:1 boundary between one surface and the surface beneath it until this gate.

59. Does any surface that needs identification fail to clear WCAG 3:1 against the surface beneath it - whether the separation is carried by fill contrast or by a hairline border? Surfaces that need identification: any operable control (input, select, textarea, button, or anything with a role, tabindex or click handler that makes it operable); the outermost raised surface of a view, which the reader must tell from the page ground; and sibling surfaces at the same level that the reader must tell apart from each other. Fail. Separation by fill alone, by hairline alone, or by both is fine as long as at least one channel clears 3:1. Nested same-token fills (a child and its parent both `var(--card)`, so fill separation is 1.00:1) pass only if the hairline clears 3:1 against that fill, and only when the surface is under this rule. The 3:1 boundary is not required for a non-operable container nested inside one surface whose only job is to group content, where the reader never needs to locate its edge - but that container must still carry a grouping channel (a fill shift, a contour, a rule, or a tint). Absence of every channel is still a failure. (Cross-reference: agent-harness `harness/global/reference/visual-design.md` 2026-07-31 raised-surface strike.)


---

If any answer is yes, fix it. Do not ship slop.

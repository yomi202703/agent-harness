# Visual design: the owner's cross-surface house style

Read this before designing or building a visual surface such as an Artifact, HTML page, or dashboard. It defines the owner's durable visual preferences without owning tokens, palettes, or CSS. Each surface keeps its concrete values.

## Precedence

Resolve visual conflicts in this order: the user's words in the current request, the project's existing design system, this house style, then generic tool guidance.

- artifact-design provides the craft process for Artifacts. Use its process while allowing the project's design system and this house style to decide appearance.
- dataviz owns chart internals, palettes, and stat tiles. Apply this document to the surrounding page.
- The ivy app at `~/Projects/ivy` is the owner's viewer: it opens and annotates HTML. Its old bake/lint loop (`rebake.py`, `view-style.css`, `view-rules.json`) is unused.
- `~/.claude/DESIGN-OPINIONS.md` holds broader durable beliefs. This document is the narrower enactable layer beneath it.
- This doc is the prose (the "why") and, since 2026-08-06, it is also the whole of the layer. The `design/` unit at the repo root and the `hallmark` skill were retired together that day at the owner's ruling (d-ah-20260806-007): the tokens, the registers, the templates, `predelivery.py`, `perception_gate.py`, `capture/`, the slop test and the anti-pattern catalogue are all gone from the repo and sit outside it at `~/harness/_retired/hallmark-2026-08-06/`, to be read as material rather than run. Two things survive because they run without being remembered: this ledger, and `harness/design-guard/` (`visual_guard.py`, `check_contrast.py`, `rule-suppress.toml`), which the `visual-guard` PostToolUse hook fires on every write to a visual surface. Every rule this document states still binds. What no longer exists is the machinery that generated a surface for you, so a new surface starts from the rules below rather than from a template, and its colours are computed with `harness/design-guard/check_contrast.py`. A replacement for the build layer is the owner's open question, not a gap this document fills.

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
- Verify contrast by computing it, not by eye. Check body-text against background and label against fill with `harness/design-guard/check_contrast.py`; a colour that reads fine as a swatch can fail as a button-label fill. Body text has a 4.5:1 floor, and `visual_guard.py` computes that pair on every write. <!-- rule:house-verify-contrast-by-computing-it -->

## Forbidden ledger (append-only - generalised owner strikes)
When the owner strikes a visual choice on any surface, generalise the correction into one
line here so it never has to be made twice. Append only; do not delete past lines. If the
strike is mechanisable, add a check under `harness/design-guard/` (for example a contrast rule) - but the
durable prose record lives here. Before handing back any generated visual surface, run this
ledger as a pre-delivery checklist.

Two rules about what goes in, added 2026-07-19 after a field survey found this ledger was
partly spending its entries on public knowledge:

- Name the replacement, not just the prohibition. A line that only forbids removes an
  option; a line that names its substitute is actionable. This matters most for a reader with
  reliable negative taste and no positive taste, who can tell that something is wrong and
  cannot author what should replace it. Older lines below predate this rule and are being
  brought up to it as they are touched. <!-- rule:house-name-the-replacement-not-just-the -->
- Do not spend entries on the public anti-slop consensus. Purple gradients, uniform
  rounded corners, Inter, centred single columns, equal card grids: at least four widely
  used design skills ship that same list. Rediscovering it costs an append-only entry and
  buys nothing. The two things this ledger can hold that nobody else's can are entries about
  STRUCTURAL decoration, and entries generalised from the owner's own rejected outputs -
  the only genuinely private signal in the loop. <!-- rule:house-do-not-spend-entries-on-the -->

- No abstract node/arrow diagrams (small text, regular boxes and edges). They read as
  filler; prefer at-a-glance meeting-grade layout. <!-- rule:house-no-abstract-node-arrow-diagrams-small -->
- No metaphor or renaming in human-facing prose (name the thing, not a figure for it). <!-- rule:house-no-metaphor-or-renaming-in-human -->
- No footnotes, legends, meta-explanation ("this is a diagram of X"), collapsible banners,
  or bold-emphasis spam. <!-- rule:house-no-footnotes-legends-meta-explanation-this -->
- Do not put information on tiny text (below ~12.5px) or faint colour. Faint is for pure
  decoration only. <!-- rule:house-do-not-put-information-on-tiny -->
- No government-report styling: a deep-navy banner with full-width underlined H2s. Use a
  clean editorial or deck layout instead. <!-- rule:house-no-government-report-styling-a-deep -->
- No box-soup: every element wrapped in its own rounded bordered box. It flattens hierarchy
  and destroys at-a-glance reading. <!-- rule:house-no-box-soup-every-element-wrapped -->
- No full-grid tables on a reading surface. Horizontal rules only. <!-- rule:house-no-full-grid-tables-on-a -->
- A pure-white (#fff-family) large ground is harsh for a reading surface. Pick a chosen
  off-neutral ground; if the ground shifts, re-check that frames stay visible against it
  (the card/ground/line contrast triad must still separate). <!-- rule:house-a-pure-white-fff-family-large -->
- Do not lay serial steps as a parallel grid, or parallel work as a serial chain. The
  layout must match the real concurrency, or it reads as a false structure. <!-- rule:house-do-not-lay-serial-steps-as -->
- Do not scatter related information across many small boxes joined by connectors. Contain
  it: nest a part inside its parent, keep one subject in one container. <!-- rule:house-do-not-scatter-related-information-across -->
- Do not euphemise a precise term to seem plain. For a technical explainer, name it (the
  real internal or proper name) and gloss it in the same box. <!-- rule:house-do-not-euphemise-a-precise-term -->
- Do not build an explainer from a prior generated artifact without re-verifying against the
  primary source. A beautiful but wrong diagram is worse than none. <!-- rule:house-do-not-build-an-explainer-from -->
- No generic AI-design clusters, whatever their source (a borrowed preset, an extracted
  reference palette, or the model's own default reach). The named ones: warm cream ground +
  serif display + terracotta accent; indigo-to-purple gradient (and the whole default-gradient
  family); near-black ground + one lone acid pop; broadsheet-editorial hairlines + italic
  display serif + small tracked mono labels. A look that lands in a cluster is rejected
  even when it passes contrast, because a look the reader has seen a thousand times carries no
  signal about this subject and taxes time-to-grasp. This line applies to any borrowed look:
  a preset or extracted palette is a starting point to adapt per subject, never a final look. <!-- rule:house-no-generic-ai-design-clusters-whatever -->

### Corrections to earlier lines (2026-07-19)
Append-only means earlier lines stay as written; these narrow their scope. Each came from
checking a folk rule against its mechanism, and each is a case where the rule as stated
forbids the very thing that fixes another rule.

- The tiny-text-and-faint-colour line applies to INFORMATION-BEARING CONTENT only, not to
  structural cues. Grouping works at very low salience: a dashed contour, an illusory
  contour, or merely a slightly different background lightness all group as strongly as a
  solid line. Faint is a defect in the content layer and a virtue in the structure layer, and
  a container tint should be quiet enough not to compete with what it contains. As written
  the original line would forbid the fix for box-soup. <!-- rule:house-the-tiny-text-and-faint-colour -->
- The no-box-soup line names the wrong culprit. The defect is uniform, undifferentiated,
  single-level regions, not boxes or borders as such. A view can be entirely boxes and read
  perfectly if they are nested at distinct levels with distinct weight; a view with no
  borders at all can still be box-soup if every unit gets an identical tint. <!-- rule:house-the-no-box-soup-line-names -->
- The split-by-register line in the Dense explainer section is overstated. The registers are
  not peers: measured against the same content, prose and a parametric table are three to six
  times harder to read than a diagram, and the table sits much closer to prose than to the
  diagram despite its strong spatial indexing. Split by register still, but do not treat the
  four registers as four equally good instruments - the table is the weak one and must earn
  its place rather than inherit it from its grid. <!-- rule:house-the-split-by-register-line-in -->

### Structural decoration (2026-07-19)
The harder and more valuable case than colour: a structural device that decorates instead of
encoding. Numbering, dividers, eyebrows, badges, and connectors all make a claim; if the
claim is not true of the content, the reader parses a structure that is not there.

- Do not number items that are not a sequence. `01 / 02 / 03` asserts order; use it only when
  the order is real and the reader needs it. -> Replace with plain headings, or with the
  containment the items actually have. <!-- rule:house-do-not-number-items-that-are -->
- Do not let layout assert a sequence you did not mean. A vertical stack claims order, a grid
  claims independence, and reading direction is a claim you cannot switch off. Audit the
  claims you did not intend to make. -> Replace an incidental grid of unrelated cards with a
  list, and an incidental stack of parallel items with a grid. <!-- rule:house-do-not-let-layout-assert-a -->
- Do not give every unit an identical frame. Equal regions carry zero grouping information -
  region membership becomes one-to-one with element identity - and because the smaller region
  wins when regions conflict, box-soup also destroys any higher-level grouping. -> Replace
  with one drawn border at exactly one level, and express the other levels with fill, spacing
  and depth. A background tint groups as strongly as a drawn line. <!-- rule:house-do-not-give-every-unit-an -->
- Do not use a border for a soft relationship. Spacing is graded and can encode degree;
  a border is binary. There is no way to draw a 60% border. -> Replace with spacing for
  degrees of relatedness, and reserve borders for categorical boundaries. <!-- rule:house-do-not-use-a-border-for -->
- Do not nest a peer inside a peer for layout convenience. Embedding depth is read as
  conceptual depth. -> Replace with a sibling arrangement, and keep nesting under four levels. <!-- rule:house-do-not-nest-a-peer-inside -->
- Do not let a frame and a type size disagree about which parent an element belongs to. The
  region wins for grouping and the size wins for salience, producing an element that reads as
  important but as belonging to the wrong place. -> Replace by resizing to match the frame,
  not by re-framing to match the size. <!-- rule:house-do-not-let-a-frame-and -->
- Do not ship a node/arrow diagram whose positions carry no meaning. The test: permute the
  node positions; if the diagram is still equally true, position was encoding nothing. ->
  Replace with a layout that encodes something real (time, layer, call order, magnitude), or
  with an adjacency matrix over a computed ordering when the graph is dense, or delete it. <!-- rule:house-do-not-ship-a-node-arrow -->
- Do not trust a grid to do a diagram's work. A table costs nearly as much to read as prose
  despite its strong spatial indexing. -> Replace with the diagram when the question is about
  structure; keep the table only when exact values are the point. <!-- rule:house-do-not-trust-a-grid-to -->

### From the first three perception-gate runs (2026-07-19)
Three independent blind reviewers, on three revisions of the same template. Two findings
survived every revision, which is what makes them ledger lines rather than fixes.

- Do not expect a number to carry order at a glance. Digits are not read in the first pass, so
  a numbered stack of containers reads as a parallel list no matter how large the numerals.
  A rail with node markers did not fix it either. -> Replace with a difference that survives
  the blur: make the containers physically progress (indent, shrink, step down), or fold the
  sequence into a single container with internal steps, or accept that they are peers and stop
  claiming an order the layout cannot express. <!-- rule:house-do-not-expect-a-number-to -->
- Do not build a row of equal boxes with one highlighted and expect it to read as a stage
  sequence. Every reviewer read it as a form: a control row of input fields with the first one
  active. The pattern is claimed by inputs and the claim is stronger than the intent. ->
  Replace with an explicit direction cue between the boxes (arrows sized to survive a glance,
  or a connecting line), or with a shape that is not a row of rounded rectangles. <!-- rule:house-do-not-build-a-row-of -->
- Do not let the only saturated colour on a page sit on something that is not the most
  important thing. Colour outranks weight at a glance, so a status chip buried mid-page steals
  the entry from the title and the eye ping-pongs. -> Replace by spending the accent on the
  focus, and rendering mid-page status in a channel that is not the page's strongest colour. <!-- rule:house-do-not-let-the-only-saturated -->

### From gating a real view (2026-07-19)
The template findings above were re-tested on a view with real content (`docs/views/install-pipeline.html`). One reproduced, one was a rule violation of mine, and one turned out to be a misreading of the gate.

- Do not use a state colour to mark a structural category. Colour is read as severity whatever you meant by it: tinting two phases of a pipeline with the warning colour made a blind reviewer read the whole page as a severity-ranked findings register instead of a sequence. Removing the tint alone flipped the reading back to "ordered steps". -> Replace with a non-state channel for category (position, weight, a label), and keep ok/warn/danger for state only. This is the existing one-accent rule, and the failure mode is that violating it makes the page assert a structure that is not there. <!-- rule:house-do-not-use-a-state-colour -->
- Score a repulsion finding against the declared intent, not at face value. "The cards are near-uniform and nothing signals which one matters" is a defect when a hierarchy was intended and a TRUE READING when the content is a flat sequence, where no step outranks another. The gate cannot tell those apart - that is precisely why the intent is declared first. A flat page whose intent says "sequence" is a pass. <!-- rule:house-score-a-repulsion-finding-against-the -->

### From gating a pipeline view (2026-07-20)
Three blind passes on `docs/views/scar-run.html`. One finding was fatal and fixed, one
survived every revision in a different costume, and one is about the gate rather than the view.

- Do not expect a drawn connector and node markers to make a stack read as a sequence. The
  install-pipeline rail (vertical rule + dots + a number per stage) was reused for a funnel and
  the first blind pass read it as "repeating rows, peers, not a hierarchy, no order": the
  connector survives the blur as texture, not as direction. -> Replace by encoding a real
  quantity in the container itself. Setting each stage's WIDTH to its surviving count made the
  next pass report "each shorter and slightly narrower than the last, which reads as ordered
  items rather than parallel alternatives" unprompted. Position or size must carry something
  true; a connector alone carries nothing at a glance. <!-- rule:house-do-not-expect-a-drawn-connector -->
- Do not put a rail-shaped sequence and a peer list on the same page with the same treatment.
  The first pass merged the funnel and the findings list into one "list of cases" because both
  were tinted panels with a coloured marker in the left gutter. -> Replace by giving only one
  of them the gutter marker, and letting the other be carried by heading weight alone. <!-- rule:house-do-not-put-a-rail-shaped -->
- Connective prose between structured regions is the wall, and emphasis makes it worse. The
  same defect was reported in all three passes in three costumes: first "a four-line grey
  paragraph pressed up against the numeral", then "bold fragments at irregular intervals, so it
  reads as speckle rather than structure", then "undifferentiated full-width grey text with no
  sub-heads". Scattered `<b>` inside `--muted` prose is the same blur-layer failure already
  recorded for inline monospace: irregular dark fragments become speckle. -> Replace with a
  short measure and a real sub-head, and let the structured regions carry the claims. Do not
  answer a prose wall with emphasis; emphasis is what turns a wall into speckle. <!-- rule:house-connective-prose-between-structured-regions-is -->
- The perception gate renders ONE viewport (1280x1024), so on a long view every blind pass is
  scoring the first screen only. The third reviewer gave it away by reporting a panel "visibly
  cut off at the page bottom". -> Read every gate verdict as a verdict on the entry screen, and
  do not conclude anything about a region that never entered the image. This is a limit of the
  instrument, not a finding about the view. <!-- rule:house-the-perception-gate-renders-one-viewport -->

### From gating a dense reference view (2026-07-22)
Three blind passes on a capability-map view (`~/Projects/ivy/.ivy/agent-swarm-capability-map-20260722.html`).
Both lines below were fixed between passes and the fix was confirmed by the next pass, so
they are mechanism findings rather than one-off corrections.

- Do not let a table of uniformly-styled rows stand as a reference region. The first pass
  reported "uniform grey with no weight differentiation between its rows or leading column,
  so it flattens into a grey field where the eye has no first cell" ── a table costs nearly
  as much to read as prose already, and with no entry point it costs more. -> Replace by
  giving the LEADING COLUMN a fill and heavier ink than the body cells, and the header row a
  fill plus full ink. The next pass reported unprompted that "its first column is shaded a
  distinct grey and carries visibly heavier, shorter text, so the row entry point survives
  the blur ── you can count rows and enter at the left. It does not flatten." <!-- rule:house-do-not-let-a-table-of -->
- Do not render a table of contents in the page's link colour. A TOC is a dozen-plus lines
  of the accent stacked in a panel, which makes it the only saturated mass on a reading
  surface; the second pass reported it "pulls the eye off the headline without offering a way
  in" and "drags the eye past the lede". The general saturated-colour line already covers the
  principle, but the TOC is the case where the default styling produces the violation without
  anyone choosing it. -> Replace with ink-coloured entries and put the accent on hover/focus
  only, keeping the accent for the kicker and for links inside body prose. The third pass
  then reported "no colour theft". <!-- rule:house-do-not-render-a-table-of -->
- Scoring note that saved a revision: "nothing inside either block is emphasised over
  anything else" is a TRUE READING for a flat peer set (a list of same-rank sections, a
  comparison of same-rank entities) and a defect only where a hierarchy was intended. This is
  the install-pipeline scoring rule reproducing on a different genre; declare the intent first
  and score against it rather than fixing the report at face value. <!-- rule:house-scoring-note-that-saved-a-revision -->

### From gating a status view whose point is one outlier (2026-07-22)
Three blind passes on `~/Projects/ivy/.ivy/foundation.html`, a table of repos whose whole
purpose is to surface the few that have stalled. Both lines were fixed between passes and
confirmed by the next, so both are mechanism.

- Do not let the summary callout be more legible than the rows it summarises. Two independent
  reviewers on different models converged unprompted: the flagged conclusion below the table
  read clearly while "the outlier the callout names gets no visual mark at all", so the reader
  reaches the finding through the prose and never through the data. This inverts the order ──
  the table stops being evidence and becomes decoration under a claim. -> Mark the finding
  ON THE ROW (tinted row fill, a saturated inset left edge, and the deciding cell in the
  status colour at weight 700), and let the callout restate rather than announce. The next
  pass entered on the flagged row itself and named the offending repo and its number cold,
  before reading any prose. <!-- rule:house-do-not-let-the-summary-callout -->
- Type size has to track consequence, not availability. The template's `.kpi` tiles at 30px/800
  were used for four incidental counts; the reviewer reported they "hijack attention from the
  actual finding above" and that "their type size vastly outweighs their informational value".
  A kit component being present is not a reason to spend the page's largest type on it. ->
  Demote incidental counts to pills and reserve the KPI treatment for a number that is
  genuinely the headline. The next pass reported nothing out of proportion. <!-- rule:house-type-size-has-to-track-consequence -->
- Watch for emphasis nobody chose: a long value wrapping to three lines inflates its row and
  reads as intentional weight. `white-space:nowrap` on mono cells removes it. Same class of
  defect as a header wrapping into single-character columns at the point where the eye enters. <!-- rule:house-watch-for-emphasis-nobody-chose-a -->
- Gate note: `check_structure` MEASURE fires on any `ch`-capped cell below 45ch, including a
  `nowrap`+ellipsis cell that by construction has no measure. Leave the warn standing and say
  why; re-expressing the cap in px silences the gate without changing the artifact, which is
  the wrong reason to choose a unit. <!-- rule:house-gate-note-check-structure-measure-fires -->

### From gating a two-bar comparison (2026-07-30)
Three blind passes on `docs/views/gh-seek-two-instruments.html`, whose whole claim is that
two search instruments overlapped by 18 out of 2048. Two lines were fixed between passes and
confirmed by the next. The third survived two revisions, so by this unit's own rule it stops
being a fix and becomes mechanism.

- Equal frames on every section flatten the page after the header. All three sections carried
  the same card and the same hairline, and the reviewer reported "a wall of peer rectangles"
  with the hierarchy stalling after the title, ranking the section that carried the entire
  claim outside its top three. -> Frame only the section carrying the claim; ground the rest
  by fill and spacing. This is the existing ONE BORDER LEVEL checklist line, and it failed in
  practice because it is easy to read as being about nesting depth rather than about siblings.
  Read it as siblings too. The next pass cleared the repulsion. <!-- rule:house-equal-frames-on-every-section-flatten -->
- A data mark must not be confusable with a decorative rule. The 0.88 % shared segment was a
  3px accent-filled bar at the left edge of each track, and the callout below it had a 3px
  accent-filled left border. At a glance the two are the same object, so the quantity read as
  chrome. -> Either the rule goes or the mark changes. Kill decorative left rules on any page
  where a thin saturated mark carries data. <!-- rule:house-a-data-mark-must-not-be -->
- Mechanism, not a fix: two bars inside one framed section, under a full-width title band, are
  read as a hierarchy (an announcement, then its expansion), not as a comparison. Both later
  passes named the title mass as the entry and ranked the bars below it; the third answered
  the topic question with "hierarchy" after the repulsion had been cleared. Two marks are not
  enough to assert comparison at blur resolution, and a title band that spans the full measure
  outweighs whatever single panel follows it. -> When the comparison IS the page, do not put
  it inside one panel under a full-width head. Give the comparison the page's dominant mass,
  or accept that the reader will be told the finding in prose rather than seeing it. Do not
  spend another revision trying to out-weight the title from inside the panel; that was the
  revision that did not work here. <!-- rule:house-mechanism-not-a-fix-two-bars -->

### From gating a sequence view with a stop in it (2026-07-31)
Three blind passes on `hallmark-flow.html`, a serial process with one hard stop in the middle.
That view was retired on 2026-08-03 when the stop it is built on was removed from the skill;
its bytes are unchanged and it now sits at
`docs/archive/hallmark-flow-2026-07-31/hallmark-flow.html`, so the renders behind the two
lines below are still the renders these lines were written from. Entry, priority and shape passed by the third pass. Two repulsion findings did
not, and both are the same class, so they become mechanism rather than a fourth revision.

- A block whose only job is to be loud must still be differentiated inside. The stop band was
  the page's one inverted full-bleed mass, and the third reviewer named it the entry and then
  said "loud container, flat contents": its own lines were all one weight, so the eye arrived
  with high expectation and found a wall. -> Weight promises differentiation. Any region built
  to win the glance must carry an internal hierarchy of its own, or it converts attention into
  disappointment at exactly the moment it has the reader. <!-- rule:house-a-block-whose-only-job-is -->
- A vocabulary band placed before the content reads as a wall however light you make it. The
  band existed because REAL TERMS GLOSSED requires a term to be glossed before use, and the
  revision that removed its fill, its box and a point of type size did not move the finding:
  both reviewers that saw it called it preamble to chew through, and the second said outright
  it would skip it and be wrong to. Uniform small type at the top of a page is a wall at blur
  resolution no matter what it says, because the blur removes the only thing distinguishing a
  glossary from a paragraph. -> Do not open with a definition list. Gloss each term in the
  node that first uses it, which is what the checklist line actually asks for, and keep a band
  only when the same term is used by three or more nodes. Do not spend a revision making the
  band quieter; that was the revision that did not work here. <!-- rule:house-a-vocabulary-band-placed-before-the -->
- Accepted as a true reading, not a defect: every reviewer said row weight is flat and that
  you cannot tell which step matters without reading. The content is a flat sequence in which
  no stage outranks another, so a hierarchy would be a lie. Scoring a repulsion finding
  against intent is the rule that makes this an accept rather than a fix. <!-- rule:house-accepted-as-a-true-reading-not -->

### Interactive and operable views (2026-07-19)
Added before building any operable view, from the named failure modes of interfaces. The
first two are the ones that make a view lie.

- Do not let a filtered or collapsed view look like a whole view. The filtering action is
  easy and its aftermath is undetectable, so the reader takes a subset for the population. ->
  Replace with a live count on every affected container: showing n of N, rendered inside the
  region whose meaning it changes. <!-- rule:house-do-not-let-a-filtered-or -->
- Do not put the state marker outside the region it governs. A badge in a toolbar is not
  visibility; a signal outside the reader's locus of attention at the moment of reading does
  not exist. -> Replace with a marker inside the affected container, and prefer altering the
  container's own appearance so it is carried in peripheral vision. <!-- rule:house-do-not-put-the-state-marker -->
- Do not restore a saved view state silently on load. A view that reopens filtered lies
  before the reader has done anything to be responsible for. -> Replace with opening in the
  whole state, or with an explicit dismissible notice naming what was restored. <!-- rule:house-do-not-restore-a-saved-view -->
- Do not encode hidden, filtered, and absent the same way. Three different facts with one
  visual treatment destroys the distinction between a gap in the data and a gap you created.
  -> Replace with three treatments: a stub with a count for collapsed, an excluded-count for
  filtered, and an explicit absent marker for missing. <!-- rule:house-do-not-encode-hidden-filtered-and -->
- Do not make a control that is operable but does not look operable. On a surface where
  decoration is forbidden, the usual signals of interactivity have been stripped out, so this
  failure is more likely here than elsewhere. -> Replace with an explicit signifier: a
  disclosure triangle, a cursor change, an underline. This is the one place a non-decorative
  visual cue is mandatory. <!-- rule:house-do-not-make-a-control-that -->
- Do not hand the reader the job of managing what is expanded. Computed disclosure beat
  hand-managed disclosure on both speed and preference in the one study where a
  focus-driven collapsing view won at all. -> Replace manual expand/collapse with an open
  state computed from distance to the focal point. <!-- rule:house-do-not-hand-the-reader-the -->
- Do not put load-bearing content behind hover. Hover content cannot be compared side by
  side, cannot be reached by keyboard, and does not exist on touch. -> Replace with laid-out
  content; if it matters enough to be compared, it matters enough to occupy space. <!-- rule:house-do-not-put-load-bearing-content -->
- Do not make any view-state change irreversible. Undo conventionally covers data and not
  view state, so a reader who cannot get back to the whole will not risk exploring. ->
  Replace with one visible route back to the unfiltered whole. <!-- rule:house-do-not-make-any-view-state -->
- Do not let two regions respond differently to the same control. If one panel obeys a filter
  and a summary silently does not, every number on the page becomes unreliable. -> Replace by
  recomputing derived figures from the filtered set, or by labelling them as whole-set. <!-- rule:house-do-not-let-two-regions-respond -->
- Do not answer a careless action and a wrong belief with the same fix. A misfire wants a
  constraint that makes the action impossible; a wrong belief wants the view to expose its own
  model. Warnings fix neither. -> Replace warnings with constraints for the first and with
  visible structure for the second. <!-- rule:house-do-not-answer-a-careless-action -->

## Dense explainer genre (logic views, technical walkthroughs)

A dense technical explainer (a logic view, an architecture or flow walkthrough) is read to
grasp the whole and then drill to specifics. It must be dense and readable at once; the two
failure modes are a wall of prose (dense, unreadable) and a sparse diagram (readable, too
little). Build it this way:

- Contain, do not scatter. Give each unit (a stage, a layer) one large container and nest
  its parts inside it. Do not shrink boxes and spread related pieces across the page with
  connectors. <!-- rule:house-contain-do-not-scatter-give-each -->
- Render sequence honestly. Serial steps as an ordered chain, parallel work as a grid or
  columns; label which is which. A serial process laid out as a parallel grid reads as false
  concurrency. <!-- rule:house-render-sequence-honestly-serial-steps-as -->
- Split by register. One surface can hold an at-a-glance overview, a per-item detail region,
  a parametric table, and a call/return tree. Put each information type in the form that fits
  it, not all as prose. <!-- rule:house-split-by-register-one-surface-can -->
- Use the real terms and gloss them in place. Here the precise internal or proper name (a
  script name, a domain term, a product name) is clearer than a euphemism. Keep it and attach
  a one-line gloss in the same box. This is the explicit exception to the plain-language
  principle above, taken on the owner's call for model-built technical explainers: do not
  invent euphemisms (they lose precision), and do not leave a coined term unexplained. Real
  external names (git, HuggingFace, arxiv) are not jargon and stay as-is. <!-- rule:house-use-the-real-terms-and-gloss -->
- Ground in the primary source, and mark live versus planned. Build from the actual source,
  not from a prior generated artifact, and verify every number against it. Distinguish what
  exists now from what is planned or deferred, so no one decides on something that is not
  built. <!-- rule:house-ground-in-the-primary-source-and -->

### From gating a logic view of a research loop (2026-07-19)
Four blind passes on one view, each finding surviving into the next until fixed. Both lines
below are about a channel that fails at the structure layer while looking correct in source.

- Do not use a type-size increase to make one item in a stack read as primary. A 14.5px→17px
  bump was invisible to every blind reviewer; the row still read as one of six equals, and the
  reviewer said so in the same words before and after the change. Size is a content-layer
  channel and the blur destroys it. -> Replace with a SURFACE change: lift the item onto its
  own fill, inset it, give it a border the others do not have. The next pass named the row
  unprompted and by position. <!-- rule:house-do-not-use-a-type-size -->
- Do not let inline monospace sit darker than the prose around it. Term chips set in `--ink`
  inside `--muted` body text read as evenly distributed speckle at blur, which the reviewer
  reported as "noise without structure" and as a reason to skip the region ── the emphasis was
  intended at the content layer and landed as damage at the structure layer. -> Replace by
  matching the code colour to its surrounding text and letting the family alone carry the
  distinction; keep the precise term, per the real-terms-glossed-in-place rule. <!-- rule:house-do-not-let-inline-monospace-sit -->

### From an owner strike on Japanese line breaking (2026-07-27)
Struck on a logic explainer: the owner pointed at a lead paragraph breaking mid-word (約|束,
言い|方, 見|通し) and asked whether the model can even perceive it. Two findings, one about the
defect and one about the blind spot.

- Do not ship a Japanese reading surface on default line breaking. Browsers break between any two
  kana or kanji, so long prose splits words at the line end at a high rate: measured on one real
  view, 20 of 73 breaks (27%) fell inside a word. -> Replace by setting `word-break: auto-phrase`
  on the body, which picks break points at phrase boundaries; the same view dropped to 3 of 73
  (4%), and across nine pages to 14 of 777 (1.8%). Non-supporting browsers fall back to the
  default, so it costs nothing. `line-break: strict` adds nothing on top (measured, no change).
  Narrowing the side padding, the owner's first guess, does help but only by making lines longer
  so there are fewer breaks to get wrong (20 -> 14); the per-break rate is unchanged and every
  width still splits words somewhere. Re-check horizontal overflow after applying, since phrase
  breaking makes some runs unbreakable. <!-- rule:house-do-not-ship-a-japanese-reading -->
- The blind spot is worth naming: rendering a view and looking at it does NOT catch this, because
  the reviewer reads for meaning and the eye repairs the split word. It is only visible when
  measured. -> Add it to the pre-delivery pass as a number, not a glance: walk the text nodes, use
  a Range per character to find where the top offset changes (the real break points), and test each
  break offset against `Intl.Segmenter('ja', {granularity:'word'})` segment starts. Breaks that are
  not segment starts are split words. Roughly 15 lines of JS run in the page; a working copy lives
  with the design unit's checks. <!-- rule:house-the-blind-spot-is-worth-naming -->

### From an owner strike on raised surfaces that disappear (2026-07-31)
Struck while building real views: the background and a raised surface (a panel, a card, an
input box) keep landing on colours so close that the boundary is invisible. The 2026-07-19
faint-structural-cues correction is narrowed here, not deleted; grouping and identification
are different tasks.

- Do not put a raised surface on a ground so close in lightness that the edge cannot be told.
  Measured on the house register: `--bg` #e9ebee against `--card` #f8f9fb is 1.13:1, and
  `--line` #ccd2da against `--card` is 1.44:1. In the explainer template, `.node` and `.sheet`
  both paint `background: var(--card)`, so fill separation is 1.00:1 and the edge is carried by
  `--line` alone. The 3:1 requirement for UI component boundaries came from the slop test's
  gate 59, and that list covered text-against-background exhaustively without ever asking
  whether a surface can be told from the surface under it. -> Replace with a fill or a
  hairline that clears 3:1 against the surface beneath (either channel is enough when both are
  present). For operable controls (input, select, textarea, button) the edge is what identifies
  the control, so the stricter reading applies: a low-salience fill that only groups is not
  enough. This line is now where the requirement lives: the slop test was retired with the rest
  of `design/` on 2026-08-06 (d-ah-20260806-007), and `harness/design-guard/visual_guard.py`
  computes it on every write, reporting it under the id below while still saying "gate 59" in
  the message so an older record citing that number stays followable.
  <!-- rule:house-do-not-put-a-raised-surface -->
- The 2026-07-19 correction that faint structural cues are a virtue does not extend to
  identifying a control or a raised surface. That line was derived from grouping content
  regions: a dashed contour, an illusory contour, or a slight background lightness shift all
  group as strongly as a solid line, so low salience is enough to read "these things belong
  together". Identification is a different task. Low salience is not enough to find the edge of
  an operable control or to tell a panel from the page ground it sits on. The correction has been
  over-applied to controls. -> Narrow it to grouping of content regions. Keep the original
  virtue for structure that only groups; do not cite it to excuse a raised surface or a control
  whose boundary fails 3:1. <!-- rule:house-the-2026-07-19-correction-that -->

### Gate 59 narrowed to identification (2026-07-31)
Within hours of the raised-surface strike above, gate 59's scope was narrowed. The first
wording made the 3:1 requirement turn on whether a surface is raised; the thing that decides
it is whether the reader has to find the surface's edge.

- Do not require a 3:1 boundary on every raised surface. The first wording of gate 59 failed
  any raised surface that did not clear 3:1 against the surface beneath it, and so forbade the
  grouping-at-low-salience pattern the 2026-07-19 correction already measured and endorsed: a
  dashed contour, an illusory contour, or a slight background lightness shift all group as
  strongly as a solid line. The concrete case that exposed the over-breadth was
  `design/templates/explainer.html`'s `.unit` / `.group` / `.comp` - fill-only at 1.07-1.13:1,
  non-operable, nested inside one sheet. Those containers group content; the reader never needs
  to locate their edge. -> Replace with a 3:1 requirement scoped to identification only:
  operable controls (input, select, textarea, button, or anything with a role, tabindex or
  click handler that makes it operable); the outermost raised surface of a view against the
  page ground; and sibling surfaces at the same level that the reader must tell apart. A
  non-operable nested grouping container keeps a grouping channel (fill shift, contour, rule,
  or tint) and fails only when every channel is absent. Enforced as the narrowed slop-test
  gate 59. <!-- rule:house-do-not-require-a-3-1 -->

### Inherited from impeccable (2026-08-02)

- Inherited, not measured here: impeccable reports a measured rendition prior for Claude,
  warm and bookish on family and child-facing subjects. It is recorded as their measurement
  and carries no authority of its own until a run here reproduces it. Source:
  pbakaus/impeccable `skill/reference/new-work.md` (Apache-2.0). This line is rewritten as
  our own measurement only when one of our runs shows it, and is struck if a run contradicts
  it. <!-- rule:house-inherited-not-measured-here-impeccable-reports -->

### From gating a page of repeated pairs (2026-08-02)
Two blind passes on `design/absorption/audit-station.html`, a comparison built from 13
identical diptychs. Entry and priority matched the declared intent both times. The shape
verdict did not, and did not move under revision, so it is mechanism rather than a fix.

- Do not declare the shape of a long page to the perception gate; declare the shape of its
  ENTRY SCREEN. The gate renders one viewport, so on a page built from N repeated units it
  sees a lede plus part of one unit, and one unit is not enough marks to assert a
  comparison: the reviewer reads an announcement and its expansion and answers "hierarchy"
  however flat the body below it is. Cutting the lede from four paragraphs to one and
  folding the count block into two columns raised the first pair's share of the 1280x800
  fold from 36px to 178px and did not move the verdict. -> Replace the declaration rather
  than the page: write the shape the entry screen actually carries, and check the repeated
  body against a capture that starts inside it. This narrows the 2026-07-20 one-viewport
  line from "read the verdict as a verdict on the entry screen" to "declare the intent
  about the entry screen too", because a declaration about the whole page reads back as a
  design defect and buys a revision that cannot succeed. <!-- rule:house-do-not-declare-the-shape-of -->

### From gating a magnitude set annotated with prose (2026-08-03)
Two blind passes on `docs/views/hallmark-skill.html`, six measured bands whose only claim is
the ratio between them. The first pass never mentioned a magnitude at all and read the page
as "a list of like-shaped entries"; the second, after one revision, read the disparity
correctly and led with it. Three lines come out of the pair.

- A magnitude set exists only as a comparison, so anything that separates its members
  destroys it, and prose between them is the usual separator. The first build put each band
  next to the paragraph explaining that stage, which is the obvious reading order and which
  pushed the full-measure band past the fold: the reviewer saw two empty tracks, part of a
  third, and no basis for a ratio. Moving every band into one frame at the head and every
  paragraph below it, unchanged in wording, moved the verdict in one revision. -> Put the
  whole set in one region and put its annotations somewhere else. Interleaving is not a
  layout preference on a magnitude encoding; it is deleting the encoding.
  <!-- rule:house-a-magnitude-set-exists-only-as -->
- An empty track reads as data that failed to load, not as zero. This survived one revision
  in two different forms: drawn as a bare 3px tick with no track, the reviewer called it an
  orphaned mark adding noise without weight; drawn as a full-length empty track, the reviewer
  called a third of the chart "empty track that reads as broken or as data that failed to
  load rather than as near zero". Both readings are the same failure - the reader cannot tell
  a measured zero from an absent measurement - and the numeric label in a right-hand column
  did not carry it, because at blur the label column is not legible. -> Mark a measured zero
  at the mark, not in a column beside it, or accept in the run record that zero reads as
  missing. Do not spend a third revision on the track's styling; that is the revision that
  did not work here. <!-- rule:house-an-empty-track-reads-as-data -->
- On a page whose visual language is "horizontal length means quantity", every horizontal run
  of accent is read as a quantity, including the ones that are not. The first build drew the
  flow's one hard stop as a full-width 3px accent rule under a stage heading, and the reviewer
  ranked it the second most important element on the page - a stop, marked with the strongest
  bar on the entry screen, sitting on the one stage whose measurement is zero. -> Once an axis
  is spent on a quantity, nothing else may use it. Draw non-quantities on the other axis: the
  stop became a leading-edge rule and the inversion went away in one revision.
  <!-- rule:house-on-a-page-whose-visual-language -->

# Forms - structural candidates indexed by what you are trying to understand

This is the catalogue the design unit was missing. `tokens.css` answers "what colour",
`templates/` answers "what document skeleton". This answers the question that comes before
both: **given what I am trying to understand, what shape should this view be?**

Why it exists: a survey of the field (2026-07-19, ten parallel investigations, recorded in
`docs/decisions/2026-07-19-form-catalogue.md`) found that every existing body of knowledge
indexes forms by DATA SHAPE - time series, distribution, part-to-whole - and not one indexes
them by comprehension goal. Draco, the most-cited machine-readable visualization knowledge
base, declares a task axis and leaves every one of its weights at zero. So this file is
original work, not a transcription, and it should be read as a first draft that gets struck
in situ rather than as settled doctrine.

The objective function is unchanged: time-to-grasp the subject. A form is better than
another form here only because it gets the reader to understanding faster, never because it
looks more considered.

---

## How to pick a form

Munzner's procedure, adapted. The abstraction step is mandatory and is where the leverage is.

1. Write the question in your own domain words.
2. **Strip every domain-specific noun.** "Which skill is loading the harness slowly" becomes
   "which item in a set has an extreme value on one attribute".
3. Name the pair: **{action, target}**. Action is one of `identify` (one), `compare` (some),
   `summarize` (all). Target is one of the rows in the index below.
4. Look the target up. The target selects the form family; the action selects how much
   machinery you need. `identify` usually needs one view; `compare` needs juxtaposition;
   `summarize` needs aggregation or a derived ordering.
5. **Derive the ordering before you render.** This is stated three separate times in the
   source material (heatmap row/column order, adjacency-matrix node order, Trellis
   main-effects ordering) and it is very often the single change that makes a static view
   legible. Sorting rows by a computed median costs nothing at runtime.
6. Adapt the form to the subject. A form here is a starting point, never a final look.

If you cannot name the target, you have not abstracted the question yet, and choosing a form
now will produce a view that answers a question nobody asked. That failure is invisible to
every check in `design/` - see "What the gates cannot see" at the foot of this file.

---

## The index

| If the target is... | Reach for | Entry |
|---|---|---|
| Trend over an ordered key | Line chart, honest serial chain | 1 |
| Distribution, extremes over one attribute | Bar chart, sorted; annotated artifact | 2, 11 |
| Correlation between two quantities | Scatterplot | 3 |
| Correlation among many quantities | SPLOM (prefer) or parallel coordinates | 4 |
| Topology - what connects to what | Node-link if sparse, adjacency matrix if dense | 5, 6 |
| Paths - how flow moves through | Node-link, or the pivot | 5, 8 |
| The role of ONE node in a whole | The pivot (callers above, callees below) | 8 |
| Magnitude at the leaves of a hierarchy | Treemap or icicle; enclosure with two channels | 7 |
| Part-to-whole across items | Stacked length, never angle | 9 |
| Sequence - a process | Serial chain or parallel grid, matched to reality | 10 |
| Comparison across many instances | Small multiples on shared scales | 12 |
| One moment, many facets | Selection index driving N panels | 13 |
| A complex object, walked through | Sticky artifact + dim-the-rest pointing | 14 |
| "Where should I look" in a large result | Detected-findings table above the detail | 15 |
| A large linear artifact, in situ | Annotated primary artifact, counts as filters | 11 |
| A large structure, reduced | Named reversible reduction; collapse linear chains | 16, 17 |
| Whether a conclusion survives remeasurement | Same view, switchable magnitude encoding | 18 |

---

## Entries

Each entry: the comprehension task, the form, the MECHANISM (why it works, not "it looks
clean"), BREAKS WHEN (the documented failure condition), and the HTML realization under the
unit's constraint of self-contained HTML/CSS/JS with no external libraries.

### 1. Trend over an ordered key
- FORM: points plus connecting lines. The line is not decoration; it encodes adjacency.
- MECHANISM: position on a common scale is the top-ranked magnitude channel.
- BREAKS WHEN: **the key is categorical, not ordered.** This is an expressiveness violation
  and the implication of trend is strong enough to override the semantics - the reader will
  see a trend that does not exist. Also: hundreds of key levels is the ceiling.
- HTML: inline SVG polyline over a linear scale. Include zero at the baseline unless the
  zero is arbitrary; a cropped axis misleads on slope.

### 2. Extremes and distribution over one attribute
- FORM: bar chart, one row per item, **sorted by the quantitative attribute, not
  alphabetically.**
- MECHANISM: aligned length on a shared baseline is the highest-precision comparison
  available. Sorting converts a search task into a look-at-the-end task.
- BREAKS WHEN: dozens-to-hundreds of items; beyond that aggregate or switch to a
  distribution summary.
- HTML: CSS grid, one row per item, bar width as a percentage of a shared max. No JS.
  Put the number in the cell with a proportional fill behind it, so the cell is both the
  value and its magnitude.

### 3. Correlation between two quantities
- FORM: scatterplot.
- MECHANISM: both position channels are top-ranked, which is why two-variable correlation is
  the easiest relationship to see. Positive reads as a low-to-high diagonal, negative as
  high-to-low, uncorrelated as a spread.
- BREAKS WHEN: you need a third quantity. Two axes is the sweet spot, three is problematic,
  four or more is impossible, and there is no graceful extension in place.
- HTML: inline SVG circles on two linear scales.

### 4. Correlation among many quantities
- FORM: prefer a SPLOM (a grid of small scatterplots, all pairs, shared scales). Parallel
  coordinates is the alternative.
- MECHANISM: the SPLOM works by repeating the two-axis form that already works, so every
  cell is read with a reliable mechanism.
- BREAKS WHEN: the SPLOM dies quadratically at about a dozen attributes. Parallel
  coordinates scales further but **shows patterns only between neighbouring axis pairs**, so
  the axis order determines what is visible and there is no good algorithm for choosing it;
  it also carries a real training cost. For this unit's purposes SPLOM is the safer pick
  because it needs no axis-ordering decision and no training.
- HTML: CSS grid of small inline-SVG scatterplots on shared scales.

### 5. Topology, sparse
- FORM: node-link diagram.
- MECHANISM: intuitive, flexible, no training needed, and good for path tracing.
- BREAKS WHEN: **edges exceed roughly 4x nodes**, at which point force-directed layout
  degenerates into a hairball. Most real codebases blow past this. Also: spatial position
  encodes nothing, so proximity is an artifact of the layout algorithm and reads as meaning
  that is not there; and long edges are more visually salient than short ones, which biases
  attention.
- HTML: precompute the layout at build time and emit static SVG, so the view is
  deterministic and identical every time it is opened. Do not ship a live force simulation
  for a comprehension surface - the animation is engaging and distracting, and spatial
  memory cannot form against a layout that moves.
- THE TEST, before shipping any node-link diagram: **permute the node positions. If the
  diagram is still equally true, position was carrying no information and the diagram is
  filler.** Delete it or make the layout encode something real (time, layer, depth, call
  order).

### 6. Topology, dense
- FORM: adjacency matrix. Transform the network into a table, then render it as a grid of
  cells indexed by the node list on both axes.
- MECHANISM: cannot degenerate; layout is straightforward and predictable; scales to about
  1K nodes and 1M edges.
- BREAKS WHEN: **path tracing.** The matrix is well suited to neighbourhood questions ("what
  does this touch") and badly suited to following a chain. The controlled comparison is
  explicit: node-link wins for small networks, matrix wins for large ones, *provided the task
  does not involve tracing paths*.
- **Node order is not incidental.** An unordered matrix is a speckled grid and shows nothing;
  the block structure only emerges under a clustering permutation. The one shipping
  implementation found in the field survey omits this step, and that omission is the single
  largest improvement available in that whole tool.
- HTML: CSS grid, one background-coloured cell per pair, over a precomputed ordering.

### 7. Magnitude at the leaves of a hierarchy
- FORM: treemap (area) or icicle plot (position). Or the enclosure variant: nested regions
  from the hierarchy, one channel for size and one for a second metric, **no edges drawn at
  all.**
- MECHANISM: containment encodes the parent-child relation without spending a position
  channel on it, which is what buys the scale. The edgeless variant cannot degenerate,
  because there is no layout algorithm to fail.
- BREAKS WHEN: the question is about tree SHAPE rather than leaf magnitude - use the icicle
  plot, which shows parent-child through relative position. Also **area is systematically
  underestimated**: the perceptual exponent is about 0.7, so a rectangle truly 4x another
  reads as roughly 2.6x. If the comparison must be numeric, print the value in the cell.
- COUNTERINTUITIVE: **1:1 aspect ratio is the WORST case for area comparison**, measured.
  Squarified treemap algorithms optimise toward 1:1, which is optimising the wrong way; the
  reader benefits from the algorithm's failure to reach it. Do not chase square cells.

### 8. The role of one node in a whole (the pivot)
- FORM: a list of every entity on one side; selecting one splits the other side horizontally
  into "what leads into this" above and "what flows out of this" below.
- MECHANISM: answers "what is this thing's role" without traversing the structure, and
  answers it for an arbitrary node rather than a privileged root.
- BREAKS WHEN: nothing documented - this form was found exactly once in the entire field
  survey, in a profiler, for call trees only. It generalises to dependencies, citations,
  causes and effects, and appears to be under-used rather than limited.
- PAIR IT WITH: two identical small stat tables side by side, "this instance" vs "all
  instances", which answers "is this one call unusual, or is this thing always like this" in
  one glance with no navigation.
- HTML: CSS grid, a left pane list, a right pane split into two rows. Selection sets a
  `data-` attribute on the root; CSS does the rest.

### 9. Part-to-whole
- FORM: stacked length on a shared 100% width. **Not angle, and not a pie.**
- MECHANISM: length outranks angle, which outranks area.
- BREAKS WHEN: the stack is asymmetric in a way that is easy to miss - **only the bottom
  segment is aligned to a common baseline.** Every other segment floats, and unaligned
  position is a strictly lower-ranked channel. So only the bottom segment and the total are
  read accurately. Put the series you most need to read accurately at the bottom. Ceiling:
  about 10-12 segments per bar, though the number of bars can be in the hundreds.

### 10. Sequence - a process
- FORM: serial steps as an ordered chain; parallel work as a grid or columns. Label which is
  which.
- MECHANISM: the layout is read as a claim about concurrency whether or not you intend it.
  **This is the important form of the rule**: you are always making a sequence claim, so the
  real work is auditing the ones you did not mean to make. An incidental grid of unrelated
  cards asserts independence; a vertical stack asserts order; reading direction is a sequence
  claim you cannot switch off.
- BREAKS WHEN: for a reader who already holds the schema, explicit serial/parallel labelling
  becomes redundant, and redundancy is a cost rather than a neutral.

### 11. A large linear artifact, understood in situ
- FORM: show the artifact itself - source code, a transcript, a table - unmodified and in
  order. Comprehension comes from per-element marks, not from a summary that replaces it.
  **The per-category counts in the header are also the filter controls**, so the same element
  states the fact and operates the view and no separate legend is needed.
- MECHANISM: preserves the reader's ability to see the thing being discussed, rather than a
  claim about it. Marks convert a long document into a short worklist without restructuring
  it.
- ADD: keyboard jumps between marked regions (next/previous). This turns a 2000-line file
  into a handful of interesting places at zero structural cost.
- HTML: per-line spans with a class per mark type; header buttons toggling a root
  `data-` attribute; CSS hides by class. A hidden checkbox plus a `<label>` gives you
  disclosure with no JS at all - two unrelated mature projects converged on exactly this.

### 12. Comparison across many instances
- FORM: small multiples. The same encoding repeated, one view per slice, **on shared
  scales.** Shared scales are not optional; without them the comparison is a lie.
- MECHANISM: **eyes beat memory.** Side-by-side placement converts a memory retrieval into an
  eye movement. This is the single most load-bearing principle in the catalogue.
- BREAKS WHEN: the question is local and pointwise over a few series - then superimpose
  instead (up to a few dozen lines, not hundreds). Juxtapose for global questions and for
  many items; superimpose for local questions and few items.
- **The split order decides what is comparable.** Whichever dimension you split by last
  becomes the hard comparison. Put the comparison you most need adjacent and innermost. Same
  data, same marks, opposite comprehension outcome, decided entirely by split order.
- NOT ANIMATION: for analysis, both static forms beat animation significantly, and small
  multiples are significantly more accurate. Animation wins only on presentation speed and
  enjoyment, while producing many errors.

### 13. One moment, many facets
- FORM: one selection index - a timeline, a list - driving N synchronized panels, each
  showing a different facet of the same instant.
- MECHANISM: lets the reader ask many different questions about one moment without losing
  their place. This is the strongest structural candidate for an operable comprehension view.
- BREAKS WHEN: the panels become exhaustive rather than curated, at which point it is a
  lookup surface rather than a comprehension surface.
- HTML: CSS grid panes; one delegated listener setting `data-current` on the root; each
  panel keyed off that attribute.

### 14. A complex object, walked through
- FORM: keep ONE copy of the artifact, make every part id-addressable, and let the narrative
  point at parts by naming ids. The named parts stay at full opacity; **everything else drops
  to about 0.3 rather than disappearing.**
- MECHANISM: solves the explainer's core problem - how prose points at part of a structure
  without duplicating the structure once per step. The unnamed parts stay visible as context,
  so the reader never loses the whole.
- BREAKS WHEN: welded to scroll. The one mature implementation drives this from scroll
  position, which means the reader cannot skip, revisit, or branch. **A version driven by a
  step list or by clicking the artifact directly does not appear to exist** - that is open
  design work, not a transcription job.
- HTML: id-bearing spans in the artifact; a step list whose entries carry the id set;
  a root `data-step` attribute; CSS `[data-step="3"] :not(...)` dimming. Optionally a
  transform to bring the named region to fill.

### 15. "Where should I look" in a large result
- FORM: a separate detection pass produces typed, named findings; list them FIRST, above the
  detail, each badged by type and linking down into the body.
- MECHANISM: answers "where should I look" before "what is everything". Without this layer
  the reader must find the anomalies themselves among hundreds of uniform cards, which is the
  work the view was supposed to do.
- COMPANION RULE: **problems flat, non-problems counted and collapsed.** Failures render open
  and inline; passed and not-applicable items fold into labelled groups carrying their counts.
  This shows the signal without lying about the denominator.

### 16. Reduction as an explicit, named, reversible stage
- FORM: a pipeline of named reductions applied BEFORE layout - drop below a threshold,
  aggregate repeats, merge consecutive, group by origin - each surfaced with a human name so
  the reader can see and adjust what was hidden.
- MECHANISM: makes a 10,000-node structure graspable without pretending it was small.
  Comprehension here comes from principled data destruction before layout, not from better
  layout.
- WHY IT MATTERS MOST HERE: for a generated view the reader has **no other way to know what
  was elided.** Nearly every report either dumps everything or silently truncates. See the
  forbidden-ledger lines on filtered views; this is the same rule stated as a form.
- ORDERING IS LOAD-BEARING: reduce before layout. Filtering after layout leaves a sparse
  hairball rather than a diagram.

### 17. Collapse linear chains, show only branch points
- FORM: hide any node in a pass-through chain; show only nodes where the structure actually
  branches.
- MECHANISM: extracts the shape of a deep structure. `src/main/java/com/foo/bar` eating four
  levels of nesting carries no information; the branch points carry all of it.
- GENERALISES to dependency trees, call graphs, directory trees, argument trees.
- RELATED: compute disclosure, do not hand it to the reader. The one place where a
  focus-driven collapsing view beat a flat listing on both speed AND preference is the one
  where the open/closed state was **computed** from distance to the focal point. The variant
  that made the reader manage every expansion by hand raised generalizability concerns. This
  is the sharpest operational finding in the whole survey.

### 18. Same view, switchable magnitude encoding
- FORM: keep the layout fixed; change what drives the size/length (raw vs derived vs
  normalized measure).
- MECHANISM: tests whether a conclusion survives a change in the definition of the measure.
- COMPANION: **search as highlight, never as filter.** Paint matches onto the unchanged
  structure. The structure never changes shape, so the reader keeps their spatial memory.

---

## Cross-cutting rules

These apply regardless of which form you picked.

- **Eyes beat memory.** Any comparison a state transition would force into working memory
  should instead be laid out. This is the reason the static split is a first-class choice and
  not a limitation: for document comprehension specifically, no alternative has been found
  more effective than overview-and-detail in separate regions.
- **But link the regions.** Coordinated overview-and-detail beat BOTH detail-only and
  *uncoordinated* overview-and-detail by a wide margin. The uncoordinated comparison isolates
  the value of the linking itself. Spatially split but causally silent regions are the
  deficiency; the fix is brushing and linking, not collapsing the split.
- The cheapest linking implementation: give every element representing entity E the attribute
  `data-entity="E"` in every region; one delegated listener on the root sets
  `document.body.dataset.brush`; CSS dims non-matching and highlights matching. Roughly ten
  lines, adds no state the reader must track, degrades to a fully readable static page with
  JS off. It buys the "relate" task that Shneiderman himself flagged as the least solved of
  his seven.
- **Interaction is not free.** Every unordered axis, unsorted matrix, and hidden tooltip
  converts a design decision into reader labour. For a view whose metric is time-to-grasp
  that is a direct cost.
- **Hover-only content is effectively absent.** Three independent lines of the survey
  converged on this. If it matters, lay it out; do not disclose it on hover. Hover content
  cannot be compared side by side, cannot be reached by keyboard, and does not exist on touch.
- **Preference and performance dissociate consistently.** Readers preferred overviews that
  measurably slowed them down and disliked techniques that sped them up. "Which feels better"
  is not evidence. Neither is "which looks more designed".
- **Count chunks, not elements.** Working-memory capacity is about 3 to 5 chunks, and chunk
  size is set by what the reader already knows. So the lever is never "show fewer things", it
  is "make the things chunkable". Containment builds chunks; framing hierarchy builds chunks
  of chunks; an honest serial chain makes n steps into one chunk.
- **Absolute judgement is a different budget.** Reading a value off a channel WITHOUT a
  legend is limited to roughly 5-7 distinguishable levels, and that is a different number
  answering a different question from the 3-5 chunk limit. Do not mix them; the literature
  routinely does.

---

## What the gates cannot see

`design/check_contrast.py`, `check_structure.py`, and `hyab.py` verify the shape of a view.
None of them can verify that it is the RIGHT shape, and it is worth being explicit about
where the floor ends.

There are four distinct levels at which a view can be wrong, and each needs a different test:
the problem is misunderstood, the abstraction is wrong, the encoding is ineffective, or the
implementation is slow. **Upstream errors cascade**: if the abstraction is wrong, a perfect
encoding and a perfect implementation will not save it.

The consequence that matters here: **if a view is legible and fast and still does not help,
the failure is in the abstraction, not the encoding.** No amount of restyling reaches it, and
no gate in this directory can detect it. Worse, the abstraction level has no immediate
validation at all - it can only be tested by using the view for real work. So the only
honest test of a comprehension view is whether the next question about the subject got easier
to answer, and that cannot be assessed at authoring time.

Corollary: evaluating a view by how it looks is testing the encoding level and learning
nothing about the abstraction level.

The gates are strongest exactly where negative taste is already reliable, and weakest exactly
where it is not. Mechanisation does not close that gap; it hardens the floor beneath it.

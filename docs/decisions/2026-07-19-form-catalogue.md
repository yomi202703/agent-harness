# 2026-07-19 the design unit gets a form catalogue, and gates that reach past compliance

Owner redirect, mid-session: "I want structure and element candidates from outside, not fonts
and colours. And weren't we going to do operable HTML, grounded in cognitive engineering?"

That reopened the Deferred interactive-view item and demoted the colour work finished earlier
the same day. The redirect was correct and the evidence is below.

## The survey

Ten parallel investigations, each required to read primary sources and to state its read depth
per finding. Five on the academic canon (Munzner's task abstraction; interaction patterns;
perceptual encoding effectiveness; Norman and the interaction-failure canon; cognitive load and
Gestalt). Five on GitHub prior art (LLM-facing design skills; comprehension-artifact generators;
mechanised design/legibility checkers; code-comprehension visualisers; visualization grammars).

The discipline paid. The agents caught two fabricated statistics in circulation (a "common
region is 34% stronger than proximity" claim with no primary source, and Bertin-attributed
per-hue value-step numbers that are not in his text), one source-substitution accident (a search
returned a student's summary slides in place of the Shneiderman paper; the agent noticed and
re-fetched the real one), and repeatedly separated "verified in source this session" from
"general knowledge" without being asked twice.

## What the survey overturned

- **The colour axis is a commodity.** A de-facto standard token format with a linting CLI and
  15+ derivative wrappers has 26k stars; a registry sells 67 pre-built style registers via one
  `npx` command. A canonical palette plus genre registers is table stakes that can be pulled in
  a single command. The owner's instinct that colour and fonts are the least valuable axis is
  correct and the market proves it. `registers.css`, written earlier the same day, is the
  weakest thing in the unit.
- **My own hypothesis was wrong.** I had proposed that "split by register" is a static
  workaround for missing interaction, to be replaced by state transitions. The literature says
  the opposite: spatial separation is a first-class branch, and for document comprehension
  specifically no alternative has been found more effective. The decisive experiment ran
  linear/overview+detail/fisheye on scientific documents: the fisheye produced the FASTEST
  reading and the WORST comprehension; overview+detail the slowest reading and the best. Speed
  and grasp came apart and interaction bought the wrong one. What is actually missing is not
  the collapse of the split but the LINK across it - coordinated views beat both detail-only
  and *uncoordinated* multiple views by a wide margin, and that uncoordinated comparison
  isolates the value of the linking itself.
- **Three of the seven hand-derived readability rules needed correction.** "Split by register"
  is overstated: measured on identical content, prose and a parametric table are 3-6x harder
  than a diagram, and the table sits near prose despite its grid. "No box-soup" names the wrong
  culprit: the defect is uniform undifferentiated single-level regions, not boxes - equal
  contours carry zero grouping information, and since the smaller region wins on conflict,
  box-soup also destroys higher-level grouping. "No tiny or faint" over-reaches: grouping works
  at very low salience, so faint is a defect in the content layer and a virtue in the structure
  layer, and as written the rule forbade the fix for box-soup. All three are recorded as
  scope-narrowing corrections in the ledger rather than edits, per append-only.
- **Miller's 7±2 was doubly miscited** in the usual way. Modern consensus is 3-5 chunks. More
  useful than the number: capacity is counted in CHUNKS whose size is set by what the reader
  already knows, so the lever is never "show fewer things" but "make things chunkable" - which
  reframes every existing ledger rule as a chunk-manufacturing device.

## The gap, confirmed independently four times

Every existing body of knowledge indexes forms by DATA SHAPE. Not one indexes them by what the
reader is trying to understand.

- Draco, the most-cited machine-readable visualization knowledge base, declares a task axis with
  ~40 task-to-form slots and leaves every weight at zero. The slot is reserved and empty.
- CompassQL has no task input at all.
- The LLM-facing design skills key on page type (landing/pricing/onboarding), data shape, or
  atomic principle. The closest miss offers five reader goals, but only over quantitative data.
- The comprehension-artifact generators each solved the problem once for their own data shape
  and buried the solution in a framework.

Also: LIDA, the flagship LLM-facing visualization evaluator at 3.3k stars, states its entire
design knowledge as the words "CONSIDER VISUALIZATION BEST PRACTICES" and stops. Draco has the
knowledge and no LLM interface; LIDA has the interface and no knowledge. Nobody joined them.

## What was built

1. **`design/forms.md`** - the form catalogue. 18 entries indexed by comprehension target, each
   with the mechanism, the documented break condition, and a dependency-free HTML realization.
   Original work, not a transcription, and marked in the file as a first draft to be struck in
   situ. Includes the Munzner abstraction procedure (strip domain jargon, name {action,
   target}, look up the target) as the selection step, and closes with an explicit statement of
   what the gates cannot see.
2. **`design/perception_gate.py`** - the comprehension gate. Renders headless, blurs past
   readability, and emits a prompt for a FRESH agent to report where the eye lands; the delta
   against the builder's pre-declared intent is the finding. Three properties are load-bearing:
   the reviewer is not the builder (a model grading its own output rationalizes it), the
   reviewer sees a degraded image so only hierarchy survives, and intent is declared first so
   the comparison is falsifiable. As far as the survey could tell, nobody is doing this: every
   other mechanised check in the field measures a compliance proxy.
3. **Ledger overhaul** in `visual-design.md` - two intake rules (name the replacement not just
   the prohibition; do not spend append-only entries on the public anti-slop consensus, which at
   least four shipped skills already carry), a corrections section narrowing three earlier
   lines, 8 structural-decoration entries, and 10 interactive/operable entries covering the
   failure modes that make a view lie about its own completeness.
4. **`design/check_structure.py` and `design/hyab.py`** - the cheap gates. Heading order,
   heading length, measure, viewport zoom, letter-spacing, unsignified controls, hidden-without-
   count sites; and perceptual separation between palette colours via OKLab HyAB.

## Findings from running the new gates on our own work

- **The perception gate failed `templates/explainer.html` on its first real run.** Declared
  intent was that the eye lands on the title (matched) and that the focus is the three-stage
  serial chain (did not match: the blind reviewer ranked it third, behind a bordered card). It
  also independently reported the repulsion "the two big cards are near-identical in weight,
  border, and header treatment, so nothing tells you which one matters - they read as a
  repeating list where a hierarchy was probably intended." That is the equal-regions mechanism
  written into the ledger the same hour, found from the outside, in our own template. Queued in
  TODO; not fixed here.
- **`hyab.py` needed roles.** A naive all-pairs sweep flagged `--card` against `--paper` at
  0.024. Not a defect: `--paper` is print-only and the two never share a surface. Tokens now
  carry a role and only co-occurring pairs are compared, with `--all-pairs` to audit what the
  exemption hides. The general lesson, which recurs: relational checks are the valuable kind and
  they are the kind that require context, so they cost more to build than threshold checks.
- **`check_structure.py`'s negative-tracking rule was wrong twice**, both caught by running it
  against our own templates. It compared a px value against an em threshold (`-.3px` on a 27px
  heading is -0.011em, ordinary display typography) and it did not exempt display type despite
  its own docstring saying it should. Also its finding labels scooped up the markup preceding
  the `<style>` block.
- **Headless Chrome does not exit after `--screenshot`.** It writes the file and keeps running,
  so waiting for a clean exit hangs on a render that already succeeded. The gate polls for the
  artifact to stop growing and treats file-exists as success. Separately, the Homebrew
  `chromium` shim on this machine resolves through `which` and then fails to exec, so the
  browser is probed with `--version` rather than trusted from the lookup.

## Honest limits

The strongest single line in the survey, from the mechanised-checking investigation: the gates
are strongest exactly where negative taste is already reliable, and weakest exactly where it is
not. Mechanisation does not close that gap; it hardens the floor beneath it.

Munzner's nested model gives the precise shape of the remaining hole. There are four levels at
which a view can be wrong and upstream errors cascade. The perception gate reaches the encoding
level. The abstraction level - is this the right question, abstracted the right way - has NO
immediate validation and can only be tested by using the view for real work. So if a view is
legible and fast and still does not help, no gate in `design/` will say so, and the only honest
test is whether the next question about the subject got easier to answer.

Also unresolved and deliberately not papered over: measure (line length) has no prior art
anywhere in the accessibility/lint ecosystem, so the 45-85ch range in `check_structure.py` is
conventional advice the survey could not verify against a primary source. It is flagged as
chosen, not measured, in the rule's own docstring.

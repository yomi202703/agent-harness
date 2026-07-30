---
name: arxiv
description: >-
  Exhaustive literature filter on one question. Settle a decidable scope criterion with the owner, enumerate every arxiv hit in a date-partitioned window (never a top-N), union, then judge each abstract in-scope or out with one line of why, and hand the owner the surviving list. Absence is claimable only from a proven partition. The criterion is the owner's to set and is never inferred. Fires when the owner wants a field covered exhaustively rather than sampled (「このテーマを網羅的に調べて」). Not for one-shot questions (use WebSearch).
---

# arxiv

Three filters over a provably-complete pool, each backed by a free mechanical check: a sonnet filter over abstracts, an agent filter over full texts when the owner asks, and the main loop over judgment and synthesis. Everything else here exists only to keep those three trustable while unattended. The checks (coverage proof, verdict check, span verification) are not a fourth filter and are never cut. Reasoning lives in `_dev/decisions.md`, never inline here.

## Settle the criterion first (mandatory)
Do not start from the owner's sentence: a run that derives its own criterion writes one broader than what was asked, and every later stage faithfully executes the wrong one. Invoke `/superpowers:brainstorming`, settle subject / contribution / the boundaries the owner has an opinion about, and write the result verbatim into the vault `STATUS.md` under `## criterion`. `triage.py prompt` builds the executors' instructions from that section, never by hand.

Ask one question at a time here, not a tree at once. Each answer changes which boundaries are still live, and a tree posted up front spends the owner's attention on branches the first answer closes. The vault `STATUS.md` stays the record: append each boundary to it as it settles.

Once subject and contribution are roughly fixed, stop asking axis questions and put 2-3 whole candidate criteria in front of the owner. One line per candidate for what it buys and what it drops.

The aspects fall out of that same conversation, so never ask for them separately: the boundaries the owner argued over are the axes their reading splits on. Settle them in the same conversation and write them into the vault `STATUS.md` above `## criterion`, under `## aspects` (a convention: keeping `## criterion` last makes its extent heading-to-EOF, so nobody adding a section later has to reason about where it ends), one per line as `- <slug>: <one sentence defining it>`, each slug matching `[a-z][a-z0-9-]{1,23}`. Anything no slug covers is `other`. A single-subject question that does not split is left without the section rather than forced apart.

Cases the criterion does not settle default to `in` and ship inside the deliverable as labeled blocks, one glance to skip a class. Never send them back as abstract axis questions: in-or-out is relative to what the owner is looking for that week. Rulings are harvested from reactions, not demanded.

## Fix the window
Agree the span before the first fetch; `~/Projects/trawl/sweep.py` refuses past one week without `--window-days`. Offer spans with record counts; default to the shortest the question admits, and start at the newest end -- reaching back is a later round's job, never this one's. A wide first sweep is not cheaper than the same ground taken a round at a time, only earlier: it spends the whole triage budget before one verdict has been read, and the verdicts are what say whether reaching back was worth anything. Date windows are disjoint, so neither direction taxes the other: narrowing later refunds nothing already triaged, and an older round later adds records without re-paying for the ones already judged. Both readings point the same way, which is why "settle the window first" never means "take the widest span the question might eventually want".

`walk.py` moves the window and nothing else, anchored to the watermark the sweep observed rather than to today. `next` proposes the window one step older than the oldest recorded round; `record` writes it only once that window was actually swept, and refuses forward, overlapping, tampered-ledger and below-floor requests.

    python3 scripts/walk.py next <vault> [--step-days N]
    python3 scripts/walk.py record <vault> --since D --until D

Reach stops at `REACH_DAYS` (120) before the watermark, enforced in both commands: the subject is AI, and a preprint four months old is no longer what is being asked for. Sweeping a hand-picked older span instead of walking leaves the days in between unswept forever, because nothing ever revisits a window.

## Author the predicates (add, never drop)

The predicate set is the one stage with no mechanical check behind it, and the only defect the coverage proof structurally cannot see. It fails one way: the arms carry no word for a class the criterion declared in scope, so that class's papers are lost in-window and the proof still passes. A hand-written predicate set loses most to a set built by the procedure below, and the gap is concentrated in a handful of strings the hand set never thought to write.

So the authoring rule is the same shape as the attention rule below it. A move that adds predicates can only raise recall; wrong, it costs reading. A move that drops a candidate predicate, or routes to one path over another, can lose a paper invisibly. Adding moves are adopted on judgment. Dropping moves are not adopted until something the author does not hold can score them. The moves below are the ones two independent readers both folded in; where they disagreed, nothing was adopted.

Run the moves in this order, appending to one predicate set. Never replace the set a person wrote: union it. A built set can be the narrower of the two and still contribute records the hand set never saw, so as a replacement it is a large loss and as an added arm it pays.

- Write the answer's vocabulary, not the criterion's. Before looking at any
  result, have the model write terms and a short pseudo-passage that a relevant
  abstract would contain and the criterion does not use, then lift predicates
  from that text. This is the move that produces the vocabulary a hand-written set never thinks to write (`agent harness`, `agent trajectory`, `agent benchmark` on one worked subject).
- Say the criterion's boundary classes out loud, one arm each. A default-in
  class names itself with its own words (benchmark, evaluation, empirical
  study); the subject's vocabulary never reaches it.
- Split the need into parallel sub-needs and give each its own predicate. Splitting
  the need is not the same as conjoining terms inside one predicate: that is the
  second form arm under the form rules, authored over vocabulary already spent and
  unioned in, never a way to narrow one of these.
- Do not decompose at the first stage. Take a multi-condition criterion whole in
  the first predicates and let the conditions separate in triage, not in the query.
- Read what came back and name what is missing in a typed way, then turn that
  phrase into the next predicate. "Broaden" is not a phrase; "no arm says
  evaluation" is.
- Keep a note of the titles already returned and feed it to the next round's
  authoring rather than re-deriving from the criterion each time.
- Grade the returned titles against the criterion and let the high-graded ones,
  not the criterion, supply the next round's vocabulary.
- Score whether each round moved you closer, and extend the direction that moved.
  A round that adds nothing new is the signal to change move, not to repeat.
- Resolve pronouns and ellipsis before issuing. Anything carried over from an
  earlier turn or an earlier round has to stand alone inside the predicate.
- When the need names attributes (a venue, a year band, an artifact type), turn
  each attribute into its own arm rather than conjoining it into an existing one.

    python3 scripts/armcheck.py <vault> --predicates preds.json [--explain] [--force "<reason>"]

Run it before the sweep and do not sweep on exit 1. It refuses a predicate set that carries no word for something the vault declared in scope: every `- slug:` line under `## aspects`, and every `## criterion` paragraph declaring a boundary class. An item's words are its own content words minus the subject's, so a set that merely names the subject does not clear every class ── a gate that counted the subject word itself would pass every item on `agent` alone, which is the same as no gate. An item left with no word of its own is reported `undecidable` and fails: the gate says it cannot speak rather than passing the item quietly.

What it sees is absence of a class's vocabulary, never thinness, because one matching word clears an item and no threshold above one can be set here without tuning it against the case it is meant to catch. It prints the matching word for that reason. On `agent-experience` 2026-07-28 the hand-written set cleared "Boundary class 1, measurement papers" on `analysis`, from an arm reading `failure analysis`, which is the narrow reading that criterion's own text rejects; the built set cleared it on `benchmark`, and 26 of the 86 records it found that the hand set never saw came through that arm. Both read "covered". Read the word. `--force "<reason>"` exits 0 and prints the reason, so an override is recorded rather than silent.

A round that returns nothing new twice is the stop condition, not a fixed count. `triage.py terms` and `crosscheck.py` are the mechanical halves of two of these moves and run against the corpus rather than the model; prefer them where they apply.

## Enumerate (never rank)
A top-N sweep has `recall ~= N/total` and no other lever; total hits is the only design variable. The date axis sheds count without shedding coverage; a semantic term sheds both. Absence is claimable from `total == returned` over a partition whose leaves sum to their parent, never from "not in the top N".

The same rule binds any recall figure, not only an absence claim. A predicate whose fetch stopped at the runner's result cap holds a truncation, not a result, and an arm scored from such rows understates itself by whatever the cap removed: one arm read as worse than the arm it was being compared against, and better on every target once refetched with no cap. `cap_hit` is not the check, because a runner may write it as a constant; `total == n_ids` per row is. Verify it before any arm is compared to another (`d-ah-20260730-012`).

The sweep's window ends at the watermark it observed, not the date requested: arxiv announces on a delay, so a window's trailing days are empty at fetch time and `total == returned` passes trivially over nothing. When the declared window outran the index, `enumerate` prints `next_since`; carry that value into the next run's `--since` by hand. Nothing does this for you, and windows are disjoint, so a next run started from the declared end skips those days permanently. Report the effective window, never the declared one.

    python3 ~/Projects/trawl/trawl.py review --predicates preds.json --since YYYY-MM-DD
    python3 ~/Projects/trawl/trawl.py enumerate --predicates preds.json --since YYYY-MM-DD --out recs.json --manifest manifest.json

Post the review output in full: the strings and their live counts, not a paraphrase, and stop until the owner answers. That stop is the approval, and it holds because an agent cannot author the owner's turn; the scripts only bind what ran to what was displayed.

Predicate form: enumerate over `(ti:X OR abs:X)`, never `all:` (which spans comments and authors); quote phrases or write the operator (a bare space is OR); anchor phrases with content words (stopwords are dropped before matching); aim a phrase at two content words and correct by dropping the generic word; never a bare year. `abs:` alone does not search titles and loses papers whose title carries the term their abstract phrases differently. `~/Projects/trawl/sweep.py` refuses the mechanically detectable forms, abs:-only among them, and prints the rewritten form. The one defect no proof can see is a predicate set that misses the criterion's own vocabulary: check the arms against the criterion's named subject areas before running, and bias wide, because a loose arm with a poor in-rate can still be the top unique contributor. A criterion carrying a default-in boundary class needs arms for that class's own vocabulary, not just the subject's: a criterion whose boundary class is benchmarks loses in-window in-scope papers when no arm speaks "benchmark / evaluation / empirical study".

Run two forms and union them. The quoted phrase is the cheap arm and it is not the ceiling: `"query routing"` cannot match a paper titled "Query-Type-Aware Routing", and a conjunction of two content words the phrase arms have already spent can. Measured against a target whose labels were re-read in full rather than judged from abstracts, the phrase arm reaches 35 of 41, a 54-predicate conjunction arm over no new vocabulary reaches 39, and the union reaches 40, missing one paper neither form reached. The second form is not free: about three and a half times the papers returned per verified paper found. So run both, union them, and state the reading cost; never replace one form with the other, and never read the conjunction arm's recall off a capped fetch. The order matters, because the two arms are not doing the same job. At a matched reading budget the phrase arm buys recall more cheaply at every level either arm can reach, without exception, so spend the budget on phrase vocabulary first. The conjunction arm is not an efficiency move, it is a ceiling move: of the target papers only it reaches, not one has its pair sitting adjacent anywhere in the title or abstract, so no quoted phrase over that vocabulary reaches them at any budget. On one verified target the split is 25 papers reachable by adjacency over the conjunction arm's own vocabulary, 10 more bought by a much larger phrase inventory and still by adjacency, and 5 more reachable only by dropping adjacency (`d-ah-20260730-019`).

## Triage the abstracts
The only judgment the standard line makes, and the abstract is enough for it.

    python3 scripts/triage.py prompt STATUS.md --out triage-prompt.md
    python3 scripts/triage.py split recs.json --batch 120 --out batches/ --criterion STATUS.md
    python3 scripts/triage.py check recs.json verdicts.json

Post the generated prompt in full and stop, as with the queries; `split` refuses a criterion whose prompt was never generated or was edited since. Every enumerated id gets one verdict and one sentence of why, the dropped ones included; `check` must exit 0 before handover, because the silent drop is the one catastrophic failure. When the vault declares aspects (a `## aspects` section in STATUS.md), run the check as `python3 scripts/triage.py check recs.json verdicts.json --aspects STATUS.md` instead: it is the only gate that catches a post-approval edit to `## aspects`, which moves no criterion hash, verifying every `in` carries a declared-slug flag. A vault with no aspects runs the plain `check` above -- passing `--aspects` there is a caller error. Bias toward recall: a wrong `in` costs one list line, a wrong `out` is invisible loss. Executors report the cases the criterion did not settle; those become the labeled blocks.

Toolbox, not phases: `split --canary K` measures batch drift, `terms` mines the in set for uncovered vocabulary, `yield` scores arms by `unique_in`. Reach for them when drift or a predicate hole is suspected; the standard line runs without them.

## Crosscheck the vocabulary (standard line)

    python3 scripts/crosscheck.py run <vault> --query "subject + boundary-class vocabulary as a person would search it"

One relevance-sorted arxiv query over the same `submittedDate` window, diffed against `recs.json`. Relevance sort is term-match ranking, not popularity, and it sees the window through different vocabulary than the predicates, so a large share of what it returns can be in-window in-scope papers no predicate arm matched, which the coverage proof structurally cannot see. Measured on one vault: a single K=100 relevance query returned 57 in-scope papers against a predicate pool holding 104, and only 20 of the 57 were papers the pool already held. The other 37 sit inside the 39-paper leak the gpt-researcher A/B exposed, sonnet-judged and owner-unratified (`d-ah-20260730-011`). Its outside-pool rows land in `crosscheck-recs.json` in recs-row shape: run them through the same triage line (`split crosscheck-recs.json ... --out batches-crosscheck/`, verdicts to `crosscheck-verdicts.json`, `check crosscheck-recs.json crosscheck-verdicts.json`). There is no alarm threshold constant: the raw outside-pool count is meaningless, and the post-triage `in` count is the signal. Any `in` here is a real leak: ship it with the survivors as a labeled `via=crosscheck` block, and widen the arms next round with the vocabulary those papers actually use (`terms` over them names it). A clean crosscheck never upgrades "exhausted these predicates" into "covered the topic"; it is one more arm with unknown recall, weighting the claim, not rewriting it.

## Annotate attention (weights, never decides)

    python3 scripts/attention.py annotate <vault>

After triage, annotate the `in` survivors with external attention: Semantic Scholar batch citations (`S2_API_KEY` from the owner's `~/.zshenv` rides as the x-api-key header when exported; OpenAlex is rejected by prior owner ruling and is never the fallback), Hugging Face daily_papers membership, which carries upvotes, implementation-repo existence, and that repo's stars in one endpoint, and OpenReview venue metadata by exact-title match (metadata only: review text and ratings sit behind an account token and are deliberately not fetched, by owner ruling; venue acceptance is the one attention signal that is hard to buy). Fields and limits per source are in `_dev/decisions.md`. A rate-limited source degrades to zeros with a stderr note; annotation never crashes the run. The output (`attention.json`) orders the reading and marks rows in the deliverable; it never touches a verdict and never filters. That line is absolute for the same reason gh-seek's screen keeps its tier 3 advisory: attention is buyable (citation rings, bought stars), so a filter keyed on it hands the filter to whoever buys it, while an ordering keyed on it costs at worst a misordered read. An all-zeros row is information ("no external attention yet"), not a defect, and stays in the deliverable unmarked.

## Hand it over

    python3 scripts/report.py <vault> --blocks blocks.json --manifest manifest.json --window "..." --out report.md

The deliverable is the verdict list: criterion, reduction trail `enumerated N → unique M → in K`, and the block families as skippable sections. Deterministic: no model in the path; the why lines are the checked verdicts verbatim. No model narrates papers in the unattended line; narration exists only in the owner-triggered layer below.

Render it as `report.md`. The layer is a list of ids, verdicts and one-line reasons, so markdown loses no structure, and it gains what the page cannot give: a diff between rounds, and it opens in whatever annotation surface the reader already keeps. `--out` picks the format by extension, so `report.html` still bakes the page, byte-identical, for the one thing only it carries -- the per-row 読む/違う marks kept in localStorage. Both formats render from one computed group list; neither can show an in set the other does not. The cards layer below stays html, where a failed span rendering red and a one-click link to the localized pdf are doing real work.

## Answer the want (owner-triggered, never in the weekly plumbing)
When the owner asks which papers actually answer them: write their `## want` into the vault STATUS above `## criterion` (same convention: the criterion stays the last section). The one edit that does move the hash is a `## ` heading landing inside the criterion's own body, which is true of any heading, not of sections placed after it. `trawl localize` each paper in the named slice, one sonnet judge per paper with the rubric = want + criterion sections only. Card: mechanism, 2-4 verbatim spans, a mandatory refute even on fit=answers, fit verdict, one transplant sentence.

    python3 scripts/answers.py <vault> --ids slice.json --check --synthesis-dir synth
    python3 scripts/answers.py <vault> --ids slice.json --synthesis-dir synth

`answers.py` verifies every span against the localized md independently of the judge (a failed span renders the card REJECTED on the page, loudly), greps measured numbers mechanically, and links each card to the local md/pdf so checking a claim costs one click. Write the synthesis as `synth/_top.md` (plus, when aspects are declared, one `synth/<slug>.md` per flag), citing cards as `[[2607.14256]]`. Always pass `--synthesis-dir`: it is the checked route, where a citation to a card that failed verification or was never read fails the run before a page is written; the older `--synthesis <file>` flag renders its file verbatim with no citation check at all (reference/vault-schema.md), so a run that only passes `--synthesis` never exercises that gate. Pilot ~10 cards and show the owner before spending a full slice.

Once the synthesis clears `answers.py --check`, bake the page the owner actually reads:

    python3 scripts/bake.py <vault> --check
    python3 scripts/bake.py <vault> --out closed.html

`closed.html` renders a rejected or missing card red on the page, same as `answers.html`, never dropped; the page write is refused only when a synthesis citation is bad or a `synth/` file's name matches no declared aspect. `bake.py --check` is the stricter health gate: it exits 1 on a rejected card too (no page written either way), so the unattended loop can read the exit code and know to stop (reference/vault-schema.md).

Main's read of `closed.html` is bounded on purpose: one pass per aspect section, its one synthesis paragraph and the card headings under it, not a re-read on every later append -- a core set in the dozens would otherwise spend main's whole context re-confirming what it already read. When that read finds the page thin, the only lever main moves on its own is the date window, one `walk.py` round back at a time as `## Fix the window` has it; predicates are never added from this loop without stopping in front of the owner first, the same approval discipline `## Enumerate` already holds to.

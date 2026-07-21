---
name: superdeepresearch
description: >-
  Exhaustive literature filter on one question. Grill the owner into a decidable scope criterion, enumerate every arxiv hit in a date-partitioned window (never a top-N), union, then judge each abstract in-scope or out with one line of why, and hand the owner the surviving list. Absence is claimable only from a proven partition. The criterion is the owner's to set and is never inferred. Fires when the owner wants a field covered exhaustively rather than sampled (「このテーマを網羅的に調べて」). Not for one-shot questions (use deep-strict / WebSearch).
---

# superdeepresearch

Three filters over a provably-complete pool, each backed by a free mechanical check: a sonnet filter over abstracts, an agent filter over full texts when the owner asks, and the main loop over judgment and synthesis. Everything else here exists only to keep those three trustable while unattended. The checks (coverage proof, verdict check, span verification) are not a fourth filter and are never cut. Reasoning lives in `_dev/decisions.md`, never inline here.

## Grill the criterion first (mandatory)
Do not start from the owner's sentence: a run that derives its own criterion writes one broader than what was asked, and every later stage faithfully executes the wrong one. Invoke `/grill`, settle subject / contribution / the boundaries the owner has an opinion about, and write the result verbatim into the vault `STATUS.md` under `## criterion`. `triage.py prompt` builds the executors' instructions from that section, never by hand.

Cases the criterion does not settle default to `in` and ship inside the deliverable as labeled blocks, one glance to skip a class. Never send them back as abstract axis questions: in-or-out is relative to what the owner is looking for that week. Rulings are harvested from reactions, not demanded.

## Fix the window
Agree the span before the first fetch; `sweep.py` refuses past one week without `--window-days`. Offer spans with record counts; default to the shortest the question admits. Narrowing later refunds nothing already triaged, which is why the window is settled first. Date windows are disjoint, so a narrower span is a free subset of what was enumerated.

## Enumerate (never rank)
A top-N sweep has `recall ~= N/total` and no other lever; total hits is the only design variable. The date axis sheds count without shedding coverage; a semantic term sheds both. Absence is claimable from `total == returned` over a partition whose leaves sum to their parent, never from "not in the top N".

The sweep's window ends at the WATERMARK it observed, not the date requested:
arxiv announces on a delay, so a window's trailing days are empty at fetch time and
`total == returned` passes trivially over nothing. When the declared window outran
the index, `enumerate` prints `next_since`; carry that value into the next run's
`--since` by hand. Nothing does this for you, and windows are disjoint, so a next
run started from the declared end skips those days permanently. Report the
effective window, never the declared one.

    python3 ~/Projects/trawl/trawl.py review --predicates preds.json --since YYYY-MM-DD
    python3 ~/Projects/trawl/trawl.py enumerate --predicates preds.json --since YYYY-MM-DD --out recs.json --manifest manifest.json

Post the review output in full: the strings and their live counts, not a paraphrase, and stop until the owner answers. That stop is the approval, and it holds because an agent cannot author the owner's turn; the scripts only bind what ran to what was displayed.

Predicate form: enumerate over `(ti:X OR abs:X)`, never `all:` (which spans comments and authors); quote phrases or write the operator (a bare space is OR); anchor phrases with content words (stopwords are dropped before matching); aim a phrase at two content words and correct by dropping the generic word, not conjoining it; never a bare year. `abs:` alone does not search titles and loses papers whose title carries the term their abstract phrases differently: measured +4.6% recovered, 0 lost, including a central match carrying no predicate vocabulary in its abstract at all. `sweep.py` refuses the mechanically detectable forms, abs:-only among them, and prints the rewritten form. The one defect no proof can see is a predicate set that misses the criterion's own vocabulary: check the arms against the criterion's named subject areas before running, and bias wide, because a loose arm with a poor in-rate can still be the top unique contributor.

## Triage the abstracts
The only judgment the standard line makes, and the abstract is enough for it.

    python3 scripts/triage.py prompt STATUS.md --out triage-prompt.md
    python3 scripts/triage.py split recs.json --batch 120 --out batches/ --criterion STATUS.md
    python3 scripts/triage.py check recs.json verdicts.json

Post the generated prompt in full and stop, as with the queries; `split` refuses a criterion whose prompt was never generated or was edited since. Every enumerated id gets one verdict and one sentence of why, the dropped ones included; `check` must exit 0 before handover, because the silent drop is the one catastrophic failure. Bias toward recall: a wrong `in` costs one list line, a wrong `out` is invisible loss. Executors report the cases the criterion did not settle; those become the labeled blocks.

Toolbox, not phases: `split --canary K` measures batch drift, `terms` mines the in set for uncovered vocabulary, `yield` scores arms by `unique_in`. Reach for them when drift or a predicate hole is suspected; the standard line runs without them.

## Hand it over

    python3 scripts/report.py <vault> --blocks blocks.json --manifest manifest.json --window "..."

The deliverable is the verdict list rendered as one self-contained report.html: criterion, reduction trail `enumerated N → unique M → in K`, and the block families as skippable sections. Deterministic: no model in the path; the why lines are the checked verdicts verbatim. No model narrates papers in the unattended line; narration exists only in the owner-triggered layer below.

## Answer the want (owner-triggered, never in the weekly plumbing)
When the owner asks which papers actually answer them: write their `## want` into the vault STATUS above `## criterion` (below would change the criterion hash), `trawl localize` each paper in the named slice, one sonnet judge per paper with the rubric = want + criterion sections only. Card: mechanism, 2-4 verbatim spans, a mandatory refute even on fit=answers, fit verdict, one transplant sentence.

    python3 scripts/answers.py <vault> --ids slice.json --check
    python3 scripts/answers.py <vault> --ids slice.json --synthesis synthesis.md

`answers.py` verifies every span against the localized md independently of the judge (a failed span renders the card REJECTED on the page, loudly), greps measured numbers mechanically, and links each card to the local md/pdf so checking a claim costs one click. The synthesis is main-loop-written from card content only, and the page labels it as such. Pilot ~10 cards and show the owner before spending a full slice.

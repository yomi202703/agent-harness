---
name: superdeepresearch
description: >-
  Exhaustive literature filter on one question. Grill the owner into a decidable scope criterion, enumerate every arxiv hit in a date-partitioned window (never a top-N), union, then judge each abstract in-scope or out with one line of why, and hand the owner the surviving list. Absence is claimable only from a proven partition. The criterion is the owner's to set and is never inferred. Fires when the owner wants a field covered exhaustively rather than sampled (「このテーマを網羅的に調べて」). Not for one-shot questions (use deep-strict / WebSearch).
---

# superdeepresearch

The run is a filter, not a report writer. It sweeps a window exhaustively, decides in-scope or out from each abstract, and hands the owner what survives. Nothing summarizes the papers for the owner: reading them is the owner's job, and the value here is that the pile they read is complete and was cut down honestly. The reasoning behind every rule lives in `_dev/decisions.md`, never inline here.

## Grill the criterion first (mandatory)
Do not start from the owner's sentence. Invoke `/grill` and settle the in-scope criterion with them before anything else. This phase is not optional and not a formality; skipping it is the single largest source of wasted work this skill has produced.

The reason is measured, not stylistic. Left to derive a criterion from a one-line request, a run writes one broader than what was asked, and every later stage faithfully executes the wrong one. Sharpening it afterwards does not recover the loss, because enumeration and filtering were already aimed at it.

A criterion is finished when it decides cases by rule rather than by example. Grill toward the axes, not the papers:

- Subject: what class of thing must the work be about, and what near neighbours are excluded? Name the neighbours, because they are what the borderline cases will be.
- Contribution: what must the paper actually offer? Mentioning the topic, measuring it, and running under its constraint are three different things, and only the owner knows which of them counts.
- Boundaries the owner has an opinion about: adjacent stages (training against inference), adjacent components (the model against the system around it), adjacent directions (spending a resource against saving it).

Write the criterion into the vault's `STATUS.md` under a `## criterion` heading, verbatim. It is the run's contract, and `triage.py prompt` builds the executors' instructions from it rather than from the original request.

When triage returns cases the criterion did not settle, that list goes back to the owner and their rulings become criterion text. This loop is the skill; the sweep is what feeds it.

## Fix the window
Agree how far back to reach before the first fetch. `sweep.py` refuses a span past one week unless `--window-days` states it on purpose, so the span appears in the command that ran. Offer spans with their record counts; widen only on an explicit ask.

Narrowing later costs no fetches, since date windows are disjoint and the shorter span is exactly the subset already enumerated. It does not refund triage already spent, which is why the window is settled first.

## Enumerate (never rank)
Ranking does not concentrate a target, it spreads it: a paper's rank sits at a roughly constant fraction of the result set however the window is drawn, so a top-N sweep has `recall ~= N/total` and no other lever. Total hits is the only design variable.

The owner approves the queries before anything is fetched. `review` prints each expanded query with its live hit count and records what it displayed beside the predicates file; `enumerate` refuses a set that was never reviewed, and refuses again if the predicates or the span changed since.

    python3 ~/Projects/trawl/trawl.py review --predicates preds.json --since YYYY-MM-DD
    python3 ~/Projects/trawl/trawl.py enumerate --predicates preds.json \
        --since YYYY-MM-DD --out recs.json

Post the review output in full and stop until the owner answers. That stop is the approval, and it is the only part of this that actually binds: what a script can check is that the set did not change between the display and the run, never that anyone consented to it. The stop holds for a different reason, which is that an agent cannot write the owner's turn.

So show the strings and their counts, not a summary of what the queries do. A predicate set is the one input the coverage proof cannot check, and a paraphrase is precisely the form in which a hole in it survives review.

- Narrowing axes divide in two. A semantic term (`abs:llm`, `abs:agent`) conditions on the very property being searched for, so it sheds count and coverage together. The date axis is independent of both, so it sheds count alone. Never buy count with a semantic term; never discard an over-budget predicate, bisect its window instead.
- Absence is claimable from `total == returned` over a partition whose leaves sum to their parent. Never from "not in the top N".
- Enumerate over `abs:`, never `all:`. `all:` spans comments and authors, where venue strings and surnames match words that say nothing about a paper's subject; it is the same seam that makes a year token match every accepted paper. When titles carry a term the abstracts phrase differently, add a `ti:` arm rather than widening back to `all:`. `sweep.py` rejects `all:`.
- Write the operator. A space is OR on this backend, not AND, so an unquoted multi-word predicate returns the union of its words and is dominated by the commonest one. Quote a phrase or spell out AND; `sweep.py` rejects a bare term sitting beside a field term.
- A quoted phrase loses its stopwords before matching, so a phrase distinguished only by them (`"speech-to-speech"`, `"any-to-any"`, `"end-to-end"`) collapses into a loose match on what remains. Anchor it with a content word. `sweep.py` rejects the collapsed form.
- Aim a phrase at two content words. Three or more demands an exact adjacency that is a titling convention rather than a topic boundary, so it sheds most of the field while looking precise. Correct it by dropping the generic word (`generation`, `model`, `language`), not by conjoining it: a generic word costs nothing to match, so AND'ing it back overshoots as far as the phrase undershot.
- Never put a bare year in a predicate. arxiv's `all:` spans comments, where venue acceptance lives, so a year promotes work that cleared review months ago and buries fresh preprints.
- Cover the criterion's own vocabulary. A predicate set assembled from the owner's phrasing alone misses whole sub-areas whose terms of art differ, and the sweep proves it swept the net it was given, never that the net covered the subject. This is the one defect the coverage proof cannot see, so check the predicate list against the criterion's named subject areas before running.

## Triage the abstracts
This is the only judgment the run makes, and the abstract is enough for it. Nothing downstream reads the full text.

    python3 scripts/triage.py prompt STATUS.md --out triage-prompt.md
    python3 scripts/triage.py split recs.json --batch 200 --out batches/ --criterion STATUS.md
    python3 scripts/triage.py check recs.json verdicts.json

The prompt is generated from the criterion, never written by hand: a hand-written prompt is where a run drifts back to reasoning from the owner's original sentence. Post the generated file in full and stop, the same way the queries do. `split` then refuses a criterion whose prompt was never generated, or one edited since. It keys on the criterion rather than the run, so one showing covers every re-run against it.

Every enumerated id gets exactly one verdict (`in`/`out`) and one sentence of why, including the ones dropped. `check` must exit 0 before the result is handed over: an agent handed hundreds of abstracts can silently drop some, and an unexplained drop breaks the one promise this skill makes.

Bias the filter toward recall. A wrong `in` costs the owner one abstract; a wrong `out` is invisible loss, and the point of enumerating exhaustively was not to lose things invisibly. Roughly half surviving is the expected shape, and it is a size a human can read.

Batches share no context, so each settles borderline cases on its own and they drift apart. Require every batch to report the calls the criterion did not settle, and reconcile those against each other before handing over. Consistency across batches is not something `check` can see.

    python3 scripts/triage.py yield recs.json verdicts.json

Judge a predicate by in-scope yield and by `unique_in`, never by hit count: a hit count is predicate times window and says nothing about the subject. A predicate with high `in_scope` and zero `unique_in` is covered by its neighbours, though note that a phrase and its own AND-decomposition are subsumed by construction, so that pairing tells you nothing.

## Hand it over
The deliverable is the verdict list: every id, its verdict, its one-line reason, and the reduction trail `enumerated N → unique M → in-scope K`. The owner reads the papers.

Numbers are extracted mechanically when wanted, never transcribed by a model. A grep for sentences carrying a figure and a unit recovers the measured claims from a localized full text with no model in the path to garble them.

Return with the cases the criterion did not settle. After the list itself these are the run's most valuable output, because they are what the next grill fixes.

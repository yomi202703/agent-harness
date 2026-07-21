# vault-schema

What a run writes to disk. It lives once here, never copied into a vault.

    <vault>/
      STATUS.md            the owner's question and the grilled criterion, verbatim
      predicates.json      the predicate set, one string per arxiv query
      triage-prompt.md     generated from the criterion; what the executors receive
      recs.json            the enumeration: every record, with `via` naming which predicates found it
      batches/batch-NN.json   the enumeration split for the triage agents
      batches/canaries.json   only when `split --canary` was used (toolbox, not standard)
      verdicts.json        one verdict per enumerated id, with one line of why
      unsettled.md         cases the criterion did not decide, for the next grill
      blocks.json          labeled unsettled sections for the report, {"sections": [{"label", "ids"}]}
      report.html          baked by `report.py`: deterministic rendering of the artifacts above,
                           plus the owner's reaction marks (localStorage; exported as text)
      raw/arxiv/<id>.*     localized originals, only for ids the owner asks to keep

`git init` at bootstrap: git history is the operation log, and a run's writes show up as a reviewable diff. Vaults never live under the skill (`~/.claude` is a shared tree; a vault there bloats it).

## STATUS.md
Two blocks, both verbatim.

The owner's request as they wrote it, so nothing downstream paraphrases it. Then, under a `## criterion` heading, what the grill settled: subject, contribution, and the boundaries the owner ruled on. The heading is load-bearing, since `triage.py prompt` reads that section and refuses a STATUS without it. The criterion is the run's contract, and a run that finds itself reasoning from the request instead has lost it.

Its exact text is also what `triage.py split` hashes for approval, so editing it withdraws the owner's approval of the prompt built from it.

## verdicts.json
    [{"id": "2607.14647", "verdict": "in", "why": "cross-request draft pruning with a runtime cost table"}]

`verdict` is exactly `in` or `out`. `why` names the mechanism for an `in`, and what the paper is about instead for an `out`; at least twelve characters, never a bare "not relevant". Every enumerated id appears exactly once (canary ids, when the toolbox flag was used, carry one verdict per batch; first counts, disagreement routes to `unsettled.md`). `scripts/triage.py check` enforces coverage, duplicates, hallucinated ids, and empty reasons, and must exit 0 before the result is handed over.

The `why` on an `out` is the expensive field and the load-bearing one. It is the only record of what was discarded, and it is what makes a filter auditable rather than a black box that returned a shorter list.

## unsettled.md
One entry per case the criterion did not decide: the id, the call that was made, and one clause naming the gap in the criterion text rather than the paper. A gap named as "the criterion does not say whether training-time compute counts" is reusable; "this paper was hard" is not.

This file is the input to the next grill, so it is written even when the run is otherwise clean.

## recs.json
Written by `trawl enumerate`. Each record carries `id`, `title`, `abstract`, `comment`, `categories`, `published`, and `via`, the list of predicates that returned it. `via` is what makes per-predicate yield computable after triage without re-reading anything.

Records are unioned across predicates before batching, so one paper is judged once. Date windows within a predicate are disjoint by construction; the overlap lives across predicates, and one union at the end removes all of it.

## Retired
Earlier runs wrote a ledger of dated `reinforce | refute | update` lines under per-question pages, each citing a verbatim span, plus source nodes carrying `verdict` / `grounding` / `refute` / `refute_by`, checked by `quotes.py`, `grounding.py` and `current_numbers.py`. That layer is retired; the reasoning is in `_dev/decisions.md`. Frozen vaults on the old schema stay readable and are not migrated.

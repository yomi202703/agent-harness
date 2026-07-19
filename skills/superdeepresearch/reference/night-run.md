# night-run

The three-layer unattended run: the owner starts one run before sleeping and the
coordinator drives cycles until morning, with no single context accumulating the
whole topic. This file is the coordinator's operating manual ── the dispatch
procedure, the prompt templates for the cycle executor and the surface workers,
the budget proxy, and the morning-report shape. Doctrine lives in SKILL
("Executors and compose", "Night-run conduct"); the loop order in
loop-controller.md.

## The three layers (who reads what)
- Coordinator (true main, driver's seat): carries the last gate verdict + a
  bounded report. Never reads raw. Dispatches, accepts reports (by reading the
  vault diff), branches on the gate, schedules the next cycle.
- Cycle executor (opus, one fresh context per cycle): runs P0→P5, spawns surface
  workers, returns a ≤50-line report, is discarded.
- Surface workers (sonnet, per surface): search/extract/draft on one surface with
  the nodemap frozen; return ≤50 lines, never raw.

## Coordinator procedure (one cycle)
1. Governor. `python3 ~/.claude/governor.py check --json`. On `park`, do not
   dispatch: write the morning report early with the window reset as the resume
   time and stop. Fails open to `go`.
2. Gate. `python3 scripts/gate.py --vault <v>`. Read the typed verdict
   (continue|escalate|switch|stop-and-report) and the decaying previous verdict.
   `stop-and-report` / `escalate` → stop the night run and write the report
   (escalate means real debt exists; do not paper over it). `switch` → carry the
   switch instruction into the executor's scope. `continue` → proceed.
3. Dispatch ONE cycle executor (opus, background). Hand it: the vault path, the
   gate verdict + scope note, and the frozen nodemap (existing node ids).
   Template below.
4. Accept the report. When the executor returns its ≤50-line report, read the
   VAULT DIFF (`git -C <v> diff`), not the prose ── the diff is the ground truth;
   the prose only points at where to look.
5. Budget proxy (the coordinator cannot read the executor's token count). Watch
   the report's line count and the cycle wall-time. On overflow (report >50 lines,
   or wall-time past the per-cycle ceiling), narrow the next cycle's scope: fewer
   frontier items, fewer surfaces, or shallower per-surface reads. Record the
   overflow in the report.
6. Schedule the next cycle. `ScheduleWakeup` with the same night-run prompt (or
   cron headless as fallback). Stop conditions: gate stop/escalate, budget
   ceiling reached, or the morning cutoff time. Otherwise loop to step 1.
7. At the cutoff (or a stop condition), write the morning report (shape below).

## Cycle-executor prompt template (opus)
Follow the four executor rules (global reference/llm-executor-prompts.md): no
induced bias, no eval leakage, no overfitting, and a defined termination +
return shape.

```
You run ONE superdeepresearch cycle (P0→P5) on the vault at <path>, then stop and
return a bounded report. Do not carry state beyond this cycle.

Inputs: vault <path>; gate verdict <verdict> with scope note <note>; frozen
nodemap (the existing node ids, use these for entity resolution, do not invent
new ids for things that already have one).

Do: run P0 orient (gaps.py + relatedness + cite_graph missing_refs; governor was
already checked upstream), P1 query with surface-routing attributes, P2 sweep
(papers = one trawl harvest call; hf/github/web = one sonnet surface worker each,
in parallel, each with the frozen nodemap and the return contract below), P3
verify per-claim on primaries, P4 ingest, P5 lint + gen_index + completeness
critic.

Accept a surface worker's output ONLY through `scripts/worker_report.py`. A
report it rejects is NOT a thin result to work around ── it is a failed unit, and
a failed unit must stay distinguishable from a thin one. Re-dispatch or record the
surface as unavailable; never hand-repair a rejected report into the vault.

Citation is not optional: every ledger line you append carries a verbatim quote
from its original (`q: "<span>"`, or `q@<path>: "<span>"` for a clone), and
scripts/quotes.py re-checks that the span occurs there. Papers are read from the
full text at raw/arxiv/<id>.md, never from the meta.json abstract. Before P5
returns, run quotes.py and drive `quote_not_found` / `quote_unresolvable` to
zero ── fix them by re-opening the original, never by loosening the quote.

Night conduct: no AskUserQuestion; do not pin any free variable; collect any
decision that needs the owner as a question candidate for the report.

Return EXACTLY a report of at most 50 lines in the SKILL Return-shape form. Do
NOT return raw source content, PDF text, or full page bodies ── the coordinator
reads the vault diff for detail. If a step is blocked, return the SKILL BLOCKED
shape naming what blocked where. Write all node changes into the vault
(that is the durable output); the report only points at them.
```

## Surface-worker prompt template (sonnet; hf / github / web)
One worker per surface. The web worker keeps the WebSearch floor for
freshness/disconfirming queries; hf/github workers clone and read primaries
(trawl clone; code-read grounding).

```
You sweep the <hf|github|web> surface for this cycle. Queries: <list>. Frozen
nodemap: <ids> ── resolve every mention to an existing id when one exists; only
propose a new id when nothing matches, and say so.

Do: for hf/github, clone the primary (trawl clone) and read card/config/kernels
(no build/run/install); for web, search and read the page. For a paper, read the
FULL TEXT at raw/arxiv/<id>.md ── the whole paper is already there as plain text.
Never work from the meta.json abstract. Extract the claims, measurements, and
lineage that answer the queries.

Every claim you write into the vault carries a VERBATIM quote from its original
── `q: "<span>"` for a file-backed source, `q@<path>: "<span>"` for a clone. The
span is machine-checked against the original (scripts/quotes.py), so copy it, do
not reconstruct it from memory. If you cannot find a span that supports the
claim, you do not have the claim.

Return the worker contract as a FILE, not as prose. Write
`<vault>/reports/cycle<N>-<surface>.json`:

    {"surface": "<papers|hf|github|web>", "cycle": <N>,
     "changed": [{"node": "<vault path, no .md>", "line": "<one line, what changed>"}],
     "open_questions": ["<one line>"],
     "unavailable": [{"query": "<q>", "reason": "<why>"}]}

Then run `python3 scripts/worker_report.py --vault <v> --report <that file>` and
fix what it rejects BEFORE returning. Your reply to the coordinator is the report
path plus the accept/reject line ── nothing else. Quotes go in the VAULT, not in
this return, so the entry budget never competes with citing properly. Raw content
(page text, file dumps, PDF bodies) goes in the vault raw/ layer and is
referenced, never returned upward. On a fetch failure record the query under
`unavailable` rather than guessing.
```

## Budget mechanization
The asymmetry is the point: LOAD the disposable layers heavily, keep the
non-disposable one nearly empty. Only what crosses UPWARD is rationed.
- Cycle executor / sweep workers: no frugality target. A fresh context that is
  thrown away at the end of the cycle is the cheap resource; underloading it
  wastes a whole dispatch. Measured 2026-07 on a live run, single workers spent
  97k-195k productively, and the deepest readers produced the run's best output
  (the refutation executor that inverted a cover-to-cover reader's conclusion on
  the same primary). A prior "≤ ~100k" cycle-executor ceiling is RETIRED: it sat
  below what one surface worker actually used. Give a worker more primaries per
  dispatch before adding another worker.
- Coordinator increment target: ≤ a few thousand tokens per cycle ── the one
  ceiling that is real, because the coordinator is the only layer that is not
  disposable. Guaranteed by it reading only the gate verdict + the ≤50-line
  report + the vault diff, never raw.
- The failure mode is ATTENDED runs. When a human is watching, main is tempted to
  flatten to 2.5 layers and read each worker's result itself "to check". That
  puts the whole topic into the one context the three-layer split exists to keep
  empty, and it happened on this loop's first live run. Inspect the vault diff
  instead; it is the ground truth anyway, and it is what step 4 already says.
- The coordinator's proxy signals (report line count, wall-time) drive the
  scope-narrowing in step 5. Overreads show up as an oversized report or a slow
  cycle, both visible without token introspection.

## Morning report shape
Coverage and verdict changes first, then the rest. The owner reads this instead
of predicting the night.
```
NIGHT-RUN report <date> (--vault <v>) ── <N> cycles, stopped on <cutoff|gate|budget>
- coverage added (lead): <new nodes / families / regimes charted this run> / notable verdict changes (from the hubs + the decisions ledger)
- verification: grounded <confirmed/contested> / refuted <survived/weakened/refuted> on the load-bearing subset
- question candidates (for the owner): <decisions that needed a commitment; each with the negation + unconstrained options as equals, never a single pinning option>
- gate trail: per-cycle verdict + the rule that fired
- open frontier: top gaps / stale / un-ingested citation candidates
```

## Fallback (re-delegation blocked)
If a background subagent cannot itself spawn workers (environment limit on
executor → worker re-delegation), flatten to 2.5 layers: the coordinator lines up
the surface workers directly and dispatches an opus integrator that does P3→P5
synthesis + per-claim verify + completeness critic. The carry-item limits do not change
(coordinator still holds only gate + report); only the dispatch topology
flattens. Record which topology ran in the report.

# night-run

The three-layer unattended run: the owner starts one run before sleeping and the
coordinator drives cycles until morning, with no single context accumulating the
whole topic. This file is the coordinator's operating manual ── the dispatch
procedure, the prompt templates for the cycle executor and the surface workers,
the budget proxy, and the morning-report shape. Doctrine lives in SKILL
("Executors and compose", "Night-run conduct"); the board contract in board.md;
the loop order in loop-controller.md.

## The three layers (who reads what)
- Coordinator (true main, driver's seat): carries the board + the last gate
  verdict + a bounded report. Never reads raw. Dispatches, accepts reports (by
  reading the vault diff), branches on the gate, schedules the next cycle.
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
   gate verdict + scope note, the frozen nodemap (existing node ids), and the
   board (read-only, for its P0 orient). Template below.
4. Accept the report. When the executor returns its ≤50-line report, read the
   VAULT DIFF (`git -C <v> diff`), not the prose ── the diff is the ground truth;
   the prose only points at where to look. Update the board in place if a
   dethroning occurred (log the dethroning to the vault decisions ledger first).
5. Budget proxy (the coordinator cannot read the executor's token count). Watch
   the report's line count and the cycle wall-time. On overflow (report >50 lines,
   or wall-time past the per-cycle ceiling), narrow the next cycle's scope: fewer
   frontier items, fewer surfaces, or the audit-body count trimmed. Record the
   overflow in the report.
6. Schedule the next cycle. `ScheduleWakeup` with the same night-run prompt (or
   cron headless as fallback). Stop conditions: gate stop/escalate, budget
   ceiling reached, or the morning cutoff time. Otherwise loop to step 1.
7. At the cutoff (or a stop condition), write the morning report (shape below).

## Cycle-executor prompt template (opus)
Follow the four executor rules (global reference/llm-executor-prompts.md): no
induced bias, no eval leakage (never pass it our own idea conclusions ── it may
not read ideas/ for projection/query composition, only the auditor may), no
overfitting, and a defined termination + return shape.

```
You run ONE superdeepresearch cycle (P0→P5) on the vault at <path>, then stop and
return a bounded report. Do not carry state beyond this cycle.

Inputs: vault <path>; gate verdict <verdict> with scope note <note>; frozen
nodemap (the existing node ids, use these for entity resolution, do not invent
new ids for things that already have one); board is read-only context for P0.

Do: run P0 orient (gaps.py + relatedness + cite_graph missing_refs; governor was
already checked upstream), P1 query with surface-routing attributes, P2 sweep
(papers = one trawl harvest call; hf/github/web = one sonnet surface worker each,
in parallel, each with the frozen nodemap and the return contract below), P3
verify per-claim on primaries, P4 ingest + the mandatory ≥2 donor projections +
the mandatory idea-audit (a SEPARATE opus auditor per new/updated candidate;
reference/idea-audit.md), P5 lint + gen_index + completeness critic.

Night conduct: no AskUserQuestion; do not pin any free variable; collect any
decision that needs the owner as a question candidate for the report.

Return EXACTLY a report of at most 50 lines in the SKILL Return-shape form. Do
NOT return raw source content, PDF text, or full page bodies ── the coordinator
reads the vault diff for detail. If a step is blocked, return the SKILL BLOCKED
shape naming what blocked where. Write all node/board changes into the vault
(that is the durable output); the report only points at them.
```

## Surface-worker prompt template (sonnet; hf / github / web)
One worker per surface. The web worker keeps the WebSearch floor for
donor/freshness/disconfirming queries; hf/github workers clone and read primaries
(trawl clone; code-read grounding).

```
You sweep the <hf|github|web> surface for this cycle. Queries: <list>. Frozen
nodemap: <ids> ── resolve every mention to an existing id when one exists; only
propose a new id when nothing matches, and say so.

Do: for hf/github, clone the primary (trawl clone) and read card/config/kernels
(no build/run/install); for web, search and read the page. Extract the claims,
measurements, and lineage that answer the queries.

Return the worker contract: a list of the nodes you changed or propose, ONE line
each stating what changed, plus any open question you hit. At most 50 lines. Do
NOT return raw content (page text, file dumps, PDF bodies) upward ── write it into
the vault raw/ layer and reference it. On a fetch failure, return the query with
`unavailable:<reason>` rather than guessing.
```

## Budget mechanization
- Cycle-executor terminal context target: ≤ ~100k tokens. It cannot self-measure,
  so the contract enforces the ceiling indirectly: workers never return raw up
  (the biggest context source), and the executor returns ≤50 lines.
- Coordinator increment target: ≤ a few thousand tokens per cycle ── guaranteed by
  it reading only the board + the ≤50-line report + the diff, never raw.
- The coordinator's proxy signals (report line count, wall-time) drive the
  scope-narrowing in step 5. Overreads show up as an oversized report or a slow
  cycle, both visible without token introspection.

## Morning report shape
Board diff first, then the rest. The owner reads this instead of predicting the
night.
```
NIGHT-RUN report <date> (--vault <v>) ── <N> cycles, stopped on <cutoff|gate|budget>
- board diff (lead): dethronings <old→new per axis/regime, each with the unseating measurement> / new champions / rows gone stale
- idea yield: candidates <titles> / adopted-to-date <n> / audit guarded <n> strengthened <n> killed <n>
- question candidates (for the owner): <decisions that needed a commitment; each with the negation + unconstrained options as equals, never a single pinning option>
- gate trail: per-cycle verdict + the rule that fired
- open frontier: top gaps / unaudited-idea / board-unchallenged / stale
```

## Fallback (re-delegation blocked)
If a background subagent cannot itself spawn workers (environment limit on
executor → worker re-delegation), flatten to 2.5 layers: the coordinator lines up
the surface workers directly and dispatches an opus integrator that does P3→P5
synthesis + projection + idea-audit dispatch. The carry-item limits do not change
(coordinator still holds only board + gate + report); only the dispatch topology
flattens. Record which topology ran in the report.

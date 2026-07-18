# loop-controller

Run one cycle in the fixed order P0→P5. The P5 completeness critic's output becomes the next cycle's P0 frontier.

## Running
A run opens once with the intake phase (reference/intake.md) at its kick-off, before cycle 1. Kick-off with a human present (including starting a night-run before sleeping ── the kick-off is attended, the cycles after are not): ask the owner for scope / constraints / completion condition with the unconstrained answer as the equal default. Headless kick-off (nobody to ask): skip it, use the defaults (free exploration / none / until stopped / vault map + report), defer the questions to the report. A continuation (later cycle / auto-wakeup of an existing run) does NOT re-run intake ── it reads the scope already in the vault STATUS.md. Intake writes the answers into the vault STATUS.md `## scope` block (preserved across the per-cycle rewrite) + the assumptions register, and its completion condition becomes a stop trigger the coordinator checks each cycle.

One cycle runs in one context. For long-term operation, fire on an interval with the loop skill or schedule periodic refresh with CronCreate. At the head of each cycle, first consult the quota-budget governor (`python3 ~/.claude/governor.py check --json`): on a `park` verdict, stop-and-report with the window reset as the resume deadline instead of starting a cycle a session-limit wall would kill mid-run (it fails open to `go` when the rate-limit cache is unreadable). Then build the frontier from `scripts/gaps.py --vault <v>` plus relatedness-mining, and consult `python3 scripts/gate.py --vault <v>` and branch on its typed verdict (`continue|escalate|switch|stop-and-report`; thresholds readable in `scripts/gate_rules.json`). The two are orthogonal: the governor gates on remaining quota (can I afford a cycle now), the gate on knowledge state (what should this cycle do). The gate verdict is deposited as a decaying trace `<vault>/gate-verdict.json` and a fresh previous verdict is surfaced on the next run (convention: agent-harness `docs/traces.md`).

## Three-layer running (unattended)
For an unattended night run the loop runs across three layers (SKILL "Executors and compose"); the coordinator is the driver's seat and this controller is written from its view.
- The coordinator carries only the gate verdict and a bounded report. Per cycle it: dispatches ONE cycle executor (opus, background, one fresh context), waits for that executor's bounded report (≤50 lines; it reads the resulting vault diff, not the prose), branches on `gate.py`, then schedules the next cycle with ScheduleWakeup (fallback: cron headless). It never pulls raw content up.
- The cycle executor runs P0→P5 in its own context and spawns per-surface sweep workers (sonnet) with the nodemap frozen. It returns the bounded report and is discarded.
- Budget is proxy-monitored: the coordinator cannot read the executor's token count, so it watches the report's line count and the cycle's wall-time; on overflow it narrows the next cycle's scope (fewer frontier items / fewer surfaces). Detailed dispatch steps, prompt templates, and the morning-report shape: reference/night-run.md.
- Night conduct: no AskUserQuestion, no pinning free variables, question candidates deferred to the morning report (SKILL "Night-run conduct"). Stop conditions: gate `stop-and-report` / `escalate`, budget ceiling, or the morning cutoff time.

## Frontier carryover
The frontier may be truncated to one cycle's search budget; the truncated part is not deleted, it remains for the next cycle. The four generation sources (gap / relatedness / freshness / citation) refill it, so it never runs dry.

## Per-cycle acquisition (P2/P4)
The in-domain sweep is a single `python3 ~/Projects/trawl/trawl.py harvest --vault <v> --queries <queries.json>` call per cycle (P1's frontier compressed to keyword queries in the JSON list); it fans out to openalex + arxiv, does 1-hop citation expansion, eagerly localizes new arxiv papers, and writes receipts to `raw/harvest-<stamp>.jsonl`. In that JSONL, one line per localized paper carries `id` / `title` / `via` / `rank_signals` / `localization`; when transcribing, skip the two trailing bookkeeping lines keyed by `record` (`{"record": "unlocalized_candidates", ...}` and `{"record": "run_meta", ...}`). Freshness and disconfirming axes go through WebSearch. At cycle end run `python3 ~/Projects/trawl/trawl.py gc --vault <v>` (dry-run) to surface harvested raw artifacts that no source node ingested.

## Yield-aware allocation
Do not split the search budget evenly across generation sources. Read `yield_by_via` from gaps.py (per-source survival = verdicts settled / became load-bearing) and lean toward high-yield sources, but keep a floor on every source and never zero any (cutting freshness causes echo-chamber formation). High internal self-citation density in the dominant cluster (citation-graph) is a saturation signal: lean toward exogenous (implementation / other-field) and disconfirming (refutation / citation-gap) sources. Re-measure the allocation per topic (SKILL's yield-aware section). Tag each ingested source with `via:` to make this measurement possible.

## Stop rule
Stop when the frontier is empty AND all nodes are fresh (gaps.py frontier_size 0, stale 0) ── the gate's `converged` rule fires `stop-and-report` on exactly this condition, and any convergence declaration must first pass `gate.py --context pre-conclusion` (non-`continue` blocks it). Also stop when the intake completion condition is met (the owner's N rounds reached / target question answered); a completion of "until stopped" leaves only the frontier-empty convergence stop. Even then, output a state report, not a dead end: open gaps (gaps.py output), unexplored links seen by relatedness, un-ingested citation candidates, upcoming TTL expiries. Schedule a refresh; the next TTL expiry auto-reopens the loop.

Never output "no terms left / nothing to gain from another pass". The frontier is generated from the graph, so that cannot happen; if it seems to, one of the frontier generation sources is not running (gaps not read, relatedness skipped, citation-frontier not analyzed).

## What goes to the human
Only direction changes: a new sub-direction to converge on, new constraints, an explicit cutoff. Never ask whether to continue.

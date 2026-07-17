# loop-controller

Run one cycle in the fixed order P0→P5. The P5 completeness critic's output becomes the next cycle's P0 frontier.

## Running
One cycle runs in one context. For long-term operation, fire on an interval with the loop skill or schedule periodic refresh with CronCreate. At the head of each cycle, build the frontier from `scripts/gaps.py --vault <v>` plus relatedness-mining, then consult `python3 scripts/gate.py --vault <v>` and branch on its typed verdict (`continue|escalate|switch|stop-and-report`; thresholds readable in `scripts/gate_rules.json`). The verdict is deposited as a decaying trace `<vault>/gate-verdict.json` and a fresh previous verdict is surfaced on the next run (convention: agent-harness `docs/traces.md`).

## Donor candidates at P0
P0 pulls donor candidates from two places, one per slice (reference/donor-projection.md):
- near slice: read the zeitgeist velocity feed at `~/.claude/skills/zeitgeist/feed.json` (velocity-ranked fresh agent-domain arrivals). Read-only ── zeitgeist's anti-SNS line means the loop records no click, no preference, no engagement signal against the feed; it only harvests candidate mechanisms from it.
- far slice: cross-domain / other-field search for a mechanism from a genuinely different field.
Feed at least 2 donors (across both slices) into projection this cycle ── the mandatory minimum. The frontier may be truncated to one cycle's search budget; the truncated part is not deleted, it remains for the next cycle.

## Per-cycle acquisition (P2/P4)
The in-domain sweep is a single `python3 ~/Projects/trawl/trawl.py harvest --vault <v> --queries <queries.json>` call per cycle (P1's frontier compressed to keyword queries in the JSON list); it fans out to openalex + arxiv, does 1-hop citation expansion, eagerly localizes new arxiv papers, and writes receipts to `raw/harvest-<stamp>.jsonl`. In that JSONL, one line per localized paper carries `id` / `title` / `via` / `rank_signals` / `localization`; when transcribing, skip the two trailing bookkeeping lines keyed by `record` (`{"record": "unlocalized_candidates", ...}` and `{"record": "run_meta", ...}`). Freshness/donor axes still go through WebSearch / the zeitgeist firehose. At cycle end run `python3 ~/Projects/trawl/trawl.py gc --vault <v>` (dry-run) to surface harvested raw artifacts that no source node ingested.

## Yield-aware allocation
Do not split the search budget evenly across generation sources. Read `yield_by_via` from gaps.py (per-source survival = verdicts settled / became load-bearing) and lean toward high-yield sources, but keep a floor on every source and never zero any (cutting freshness/donor causes echo-chamber formation). High internal self-citation density in the dominant cluster (citation-graph) is a saturation signal: lean toward exogenous (donor/implementation/other-field) and disconfirming (refutation/citation-gap) sources. Re-measure the allocation per topic (SKILL's yield-aware section). Tag each ingested source with `via:` to make this measurement possible.

The allocation input is not only `yield_by_via`. Because the primary deliverable is idea candidates, weigh the two-tier idea-yield measure alongside it: fast proxy = projection survival rate within a cycle (donors projected that yielded an ideas/ page vs a killed-donor); slow ground truth = ideas the owner actually adopts (`status: adopted` in ideas/, surfaced by gaps.py's ideas section). Lean the donor slices (near/far) and the generative sources toward whatever is producing surviving and adopted ideas, floors kept on every source.

## Stop rule
Stop only when the frontier is empty AND the donor queue is empty AND all nodes are fresh (gaps.py frontier_size 0, stale 0, donor queue empty) ── the gate's `converged` rule fires `stop-and-report` on exactly this condition, and any convergence declaration must first pass `gate.py --context pre-conclusion` (non-`continue` blocks it). Even then, output a state report, not a dead end: open gaps (gaps.py output), unexplored links seen by relatedness, next donor-queue candidates, upcoming TTL expiries, promoted idea candidates. Schedule a refresh; the next TTL expiry auto-reopens the loop.

Never output "no terms left / nothing to gain from another pass". The frontier is generated from the graph and other fields, so that cannot happen; if it seems to, one of the frontier generation sources is not running (gaps not read, relatedness skipped, donor queue left empty).

## What goes to the human
Only direction changes: new donor fields, new constraints, an explicit cutoff. Never ask whether to continue.

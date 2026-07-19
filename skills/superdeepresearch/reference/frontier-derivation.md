# frontier-derivation

The frontier is the list of what to search next. It comes from machines and the wiki, not from AI imagination.

## From gap kinds to queries
Convert the JSON gaps emitted by `scripts/gaps.py --vault <v>` into search queries.

- orphans (inbound 0): search what the node would connect to ("methods related to X", "what X gets compared against").
- single_inbound (a method/source with only one edge): search to glean the dropped relations.
- sources_missing_verdict: re-acquire the primary and settle the verdict (straight to P3 verify).
- stale (TTL expired): re-search that topic's news on the freshness axis.
- assumption_risk (weak grounding × load-bearing): a source many depend on whose grounding is explicitly weak (abstract etc.). Re-acquire the primary and raise the grounding (straight to P3 verify). The machine signal of framing risk.
- missing_grounding (high inbound but grounding unset): backfill the grounding field. Groundwork that aligns provenance so assumption-audit can work.
- arrival_gap (a recent month whose corpus density is under the floor): the EXOGENOUS entry. Unlike every kind above, it is NOT derived from any node ── it is computed from per-month corpus density, so it fires on months the graph has no reason to point at. Convert to an undated topical sweep SCOPED TO THAT MONTH ("<topic terms> submitted <YYYY-MM>"), routed to `papers` (the harvest recent-arrivals slice: `--recent-months` / `--recent-quota`). Tag the results `via: arrival | <YYYY-MM>` so their yield is comparable against the endogenous four. Two rules: do NOT require the results to connect to an existing cluster (that requirement is what made them invisible), and do NOT compose the query from the dictionary's established terms alone ── a genuinely new arrival often names its own mechanism, so keep the query at topic level rather than mechanism level.
- unrefuted_load_bearing (inbound≥2 but no `refute` record): a depended-on source that never went through a refutation pass. Send it to a refutation sweep (P3 adversarial + per-claim grounding) and record `refute: survived` for survivors. The machine signal of the promotion gate (promotion-gate.md). context/reference/out-of-scope are not load-bearing and are excluded.

citation-frontier comes from a separate script (`cite_graph.py analyze`): take `missing_refs_frontier` (works cited by multiple corpus materials but not ingested) as ingest candidates in external in-degree order. Where gap-fuel is the vault's internal missing, this is the external missing that citation data points at. Substrate (generic foundations that are not levers of the topic) is removed by a human. Details in reference/citation-graph.md.

## Surface routing attribute
Each frontier query carries a routing attribute naming which surface answers it: `papers` / `hf` / `github` / `web`. The surfaces run in parallel within one cycle (SKILL P2). `papers` queries are the ones collected into the harvest JSON (openalex + arxiv + citation hop, one CLI call, no agent). `hf` / `github` / `web` queries each go to a per-surface sonnet sweep worker so the surface-specific craft (API quirks, dedup rules) is learned once per surface, not re-derived per query. A gap kind maps to a default surface (implementation-shaped gaps → github/hf, freshness/disconfirming → web, everything else → papers), but the executor may re-route a specific query when the better surface is obvious. The routing attribute rides alongside the keyword form below.

## Keyword compression for harvest
Each frontier item converts to a keyword query (2-6 terms, the P1 craft), and the cycle's `papers`-routed queries are collected into one JSON list file the executor writes per cycle under the vault's `queries/` dir by convention `<vault>/queries/harvest-<date>.json`, then passed to `trawl harvest --queries <vault>/queries/harvest-<date>.json`. Verbose natural-language questions must be compressed to keywords first: measured, paragraph-length queries score near-zero on all backends, keyword reformulation is ~3x better, and the harvest's citation hop recovers buried seminal work the keywords alone miss.

## Query axes
Split each gap along two axes (same as deep-strict): the freshness axis (dated, latest) and the canonical axis (undated: foundations/standards/baselines). A link seen by relatedness becomes a verification query ("does this link really exist").

## Cutoff and carryover
Process the frontier top-down within one cycle's search budget. Carry the remainder to the next cycle instead of deleting it. The frontier shrinks but relatedness, freshness, and citation-frontier refill it, so it never runs dry.

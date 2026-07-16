# freshness-ledger

Convergence is only ever "as of date X". Give nodes freshness and re-enter them into the frontier on TTL expiry. Snapshots rot.

## Representation
Each node's frontmatter carries `last_searched: YYYY-MM-DD` (when the node was last searched) and `refresh_ttl: <N>d` (days until re-search).

## Judgment
`scripts/gaps.py --vault <v> [--today YYYY-MM-DD]` reports nodes with last_searched + refresh_ttl <= today as stale in the frontier. A stale node converts to "re-search that topic's news on the freshness axis" (frontier-derivation).

## Assigning TTLs
Fast-moving areas (production systems, SOTA that moves monthly) get short TTLs. Foundations/classics/out-of-scope settled families get long TTLs. Even nodes declared converged get a TTL. An infinite TTL designs staleness in: a reproduction of the model-cutoff failure.

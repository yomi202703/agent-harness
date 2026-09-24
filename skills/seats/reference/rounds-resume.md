# Resuming a seat: the measurement

Why the rounds loop resumes a seat instead of opening a fresh one, measured
once and kept here rather than in SKILL.md. This is a record of runs that
happened, so it names the runtimes those seats actually ran on. Nothing here
is a statement about which runtime a panel should use today; that is
`scripts/runtimes.py` and the roles in the catalogue.

Measured before it became the default (2026-09-02, TDF audit, same four seats, same plan, both rounds landed in full):

| seat | round 3 fresh | round 4 resumed + compact 35 | round 5 resumed again | round 9 (all four resumed) |
|---|---|---|---|---|
| coldread (grok) | $3.92, input 192K, 2 findings | $1.63, input 246K, 1 | $0.83, input 42K, 0 | $1.17, 0 |
| reach (grok) | $2.26, input 167K, 1 | $0.98, input 114K, 2 | $0.74, input 52K, 0 | $0.65, 0 |
| citation (grok) | $9.36, input 375K, 2 | $1.46, input 113K, 1 | $0.83, input 54K, 0 | $1.34, 0 |
| refuter (opus; fresh through round 8, resumed from round 9) | $7.45, 3 | $8.28, 3 | $5.38, 5 | $1.09, cached input 1.10M, 0 |
| round total | $22.99 | $12.36 | $7.78 | $4.24 |

Rounds 6, 7 and 8 kept the round-5 shape (three grok seats resumed at $0.7 to $1.7 each, opus fresh at $7.16 to $8.29) and cost $10.76, $10.12 and $12.87; the fresh refuter was 60% or more of every one of those rounds. Round 9 was the first with the refuter resumed: $1.09 against $5.38 to $8.29 fresh, and it read the plan plus the five files the round-8 folds had touched before returning zero.

Findings held: in round 4 the three resumed seats converged independently on one real defect that the previous fold had introduced, and the refuter found three more; in round 5 the resumed seats returned zero on a diff that carried no new defect of their kind while the fresh refuter still found four that folded. In rounds 6 to 8 about half of what the fresh refuter raised were ripples of the previous fold (a stale clause the fold left behind, an import the fold forgot); grep the plan for every identifier a fold touches before dispatching the next round, or the refuter charges you for finding them. Each resumed session compacted exactly once per round (one checkpoint per session per round). The prompt cache is cold on resume (`cache_read` 0), so the saving is the re-reading the seat skips, not cache hits; a resumed brief that re-pastes the plan gives it back.
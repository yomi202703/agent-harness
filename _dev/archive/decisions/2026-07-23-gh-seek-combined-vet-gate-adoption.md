# 2026-07-23 gh-seek: owner adopts the combined vet gate, waiving the pre-registered fpr cap

## Context

gh-seek's deployed vet gate (`skills/gh-seek/scripts/vet.py`) is parsed at
import time from a fenced `measured-gate` JSON block in
`skills/gh-seek/reference/api-facts.md`. Since Task 4's A/B measurement
round, the deployed gate has been the single clause `stars<2` -- the best
candidate under the pre-registered rule (bad-recall>=0.85 at
good-fpr<=0.05, else max recall under the fpr cap) -- because a stronger
candidate, the stars-vs-fork_ratio AND-compound gate
(`stars<2 OR (stars>=22 AND fork_ratio<=0.027211)`, named
`NEAR_TARGET_COMBINED_GATE` in `skills/gh-seek/_dev/decisions.md`), missed
the good-fpr<=0.05 cap by 3 good rows (0.05333 measured vs 0.05 cap) and so
was recorded but never adopted, per the pre-registered rule and the
explicit refusal to loosen the cap post-hoc after seeing the number.

`stars<2` alone has zero measured recall (0/13) on the bought-star
cohort -- reputation-farmed repos with high stars and near-zero forks --
which is the owner's actual past incident. `docs/TODO.md` carried this as
a Deferred item pending an owner ruling on the cap-vs-recall tradeoff.

## Decision

Owner ruling 2026-07-23: adopt the combined gate
`stars<2 OR (stars>=22 AND fork_ratio<=0.027211)` as deployed, explicitly
waiving the pre-registered good-fpr<=0.05 cap in favor of the measured
0.05333... (rounds to 0.053). Motivation: it is the only measured gate
with real recall (10/13, 0.769) on the bought-star threat profile.

- `reference/api-facts.md`'s `measured-gate` block now carries both
  clauses (the AND-compound leg carries `combine_with` for its exact
  `fork_ratio<=0.027210884353741496` threshold), a rewritten
  `advisory_reason` naming the waiver and both measured numbers, and a new
  `"adopted_by": "owner 2026-07-23"` field for machine-visible provenance.
  `advisory_only` stays `true`.
- `skills/gh-seek/_dev/measure/check_facts.py` is now provenance-aware:
  when the block carries `adopted_by`, it verifies the gate against a
  fresh `choose_gate()`'s `near_target_combined_gate` instead of the
  formal `winner` (which would never match a two-clause gate), still
  checking every clause and every cited number byte-exact against
  `ab-signals.json`. Plant-tested (corrupted threshold, then removed
  `adopted_by`): both fail with a clear message, both restored to green.
- `vet.py` needed no code change -- its gate parser already supports an
  OR-of-clauses list with optional per-clause `combine_with`. Two existing
  tests in `test_vet.py` needed a realistic non-zero `forks` count on
  their high-star fixtures (the `_search_item` helper's `forks=0` default
  now reads as the exact bought-star profile the new clause targets);
  fixed by giving the fixtures honest fork counts, not by loosening
  assertions. Full gh-seek suite: 203 passed.
- Live verification: `vet.py one karpathy/nanoGPT` still passes.
  `vet.py one starriver030515/Benchmark` (147 stars, fork_ratio
  0.027210884353741496, an exact boundary match) now drops, tripping the
  AND-compound clause.

## Consequence

- Named fpr cost (4 good repos, all visible drops, never silent, per the
  advisory contract): `GizClaw/flowcraft` (486 stars/11 forks, flagged
  solely by the AND-compound leg), `facebookresearch/hst-bench`,
  `facebookresearch/SaliMory`, `apple/ml-calibatt` (already misflagged by
  the retained `stars<2` clause alone). No new false positives beyond what
  fix-round-1 already measured and named.
- Pooled bad-recall is 0.742, still short of the 0.85 target -- a pass is
  not proof of cleanliness and a drop is not proof of malice; the
  `advisory_only` contract and its reason string say so explicitly.
- Full per-cohort numbers, the plant-test evidence, and the fix-round-1
  measurement history live in `skills/gh-seek/_dev/decisions.md`'s
  2026-07-23 adoption entry.
- `docs/TODO.md`'s Deferred line for this adoption is removed (work moved
  to decisions per house rule).

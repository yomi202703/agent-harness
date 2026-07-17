# stream daily-review: budget exhaustion diagnosis and spend halt

## 2026-07-17

The daily review had been failing silently for 2026-07-14..16 with "model CLI
failed (1): " and an empty detail. Root cause chain, established today:

- The claude CLI reports failures as JSON on stdout with empty stderr; the
  script surfaced only stderr, so every failure was blank. Fixed: the error
  now carries the stdout tail (this is what made the rest diagnosable).
- With stdout visible, every failure was `budget_exhausted` at the hardcoded
  $0.35. The compile contract re-emits the whole prior state plus delta, so a
  full 240-event day produces ~16-25k output tokens on sonnet; multi-machine
  shard arrival (mac-main + the second MacBook, since 2026-07-15) pushed
  input to 100-200k tokens.
- Budget moved to `PERSONAL_OPS_REVIEW_BUDGET` (default $1.00, mirroring the
  self-model weekly precedent) and the call timeout 240s -> 600s. Measured
  after the raise: 2026-07-15 still exceeded $1 (cost $0.92 sonnet + $0.09
  haiku before the cap), 2026-07-16 measured $1.62. One day (2026-07-14)
  compiled 240 events successfully before a later delta pass failed
  validation (model dropped a prior item; retryable).
- Owner halted further spend ("ちょっと使いすぎた") before a $2.00 retry
  completed; the retry was stopped mid-flight. Roughly $5 went into the
  retries that produced these measurements.

Standing state: pending shards for 07-14 (partial) / 07-15 / 07-16 remain in
`00-inbox/pending` and will fold on whatever daily review next succeeds.

Open (owner's call, see TODO): the full-replacement compile is structurally
expensive ── every delta re-buys the whole prior state. Options, roughly
cheapest first: run the review on a cheaper model via
`PERSONAL_OPS_REVIEW_MODEL=haiku` (est. ~$0.4/day at current volume); accept
a higher budget (~$2/day on sonnet); or redesign the compile to emit only
the delta and merge locally (prompt/contract change, PROMPT_VERSION bump,
validate/commit surgery). Until decided, scheduled runs will keep failing on
multi-machine days at the $1.00 default.

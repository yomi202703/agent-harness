# Mutation policy

The harness may write observations, counters, proposals, and proposal-delivery state automatically. Proposal classification never edits the target. Execution and rollback are separate mechanisms.

A `self-harness-proposal/v2` proposal contains the target, action, change type, evidence, SHA-256 baseline, required validation, risk reasons, and delivery state. Version 1 proposals remain readable, but omitted safety information makes them questions rather than auto-apply candidates.

The initial delivery state is `pending`. Allowed transitions are `pending -> asked|applied`, `asked -> applied|observed|rejected`, and `applied -> rolled_back`. The state record and transition history live under the private local harness root. A content-derived dedup key prevents duplicate processing. Its identity uses the canonical resolved managed target, so equivalent path spellings share one state, while target safety is still checked independently. Its suppression identity excludes the execution baseline, so an unrelated baseline change cannot revive rejected content. Rejected or observed content may return to `pending` only when at least one newly added stable evidence ID proves new independent evidence. Changing an aggregate count or rationale alone does not reopen it.

Automatic eligibility is an allowlist, not a risk score. The first allowlisted shape is one exact frontmatter-description replacement in `skills/<declared-skill>/SKILL.md`; the target path and parsed content establish the shape rather than the proposal's change-type label alone. The target must be clean, its baseline must match, and the proposal must declare golden replay, skill validation, and package tests. Unknown schemas, actions, or delivery states; malformed or inconsistent evidence counts; other malformed safety metadata; unmanaged or dirty targets; stale baselines; incomplete legacy proposals; and any stated risk reason are sent to a question.

Explicit `apply` creates a local backup, verifies the hash, replaces, validates, and restores the backup on failure. `rollback` restores only when the current target still matches the applied hash. Automatic execution is added by the next implementation layer and must consume this policy result rather than bypass it.

Generated changes are initially limited to trigger descriptions and routing vocabulary. Workflow invariants, storage schemas, deletion policy, external writes, and clinical or personality claims require manual review outside the harness.

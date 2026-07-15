# Architecture decisions

## ADR-001: Stream owns personal operations

Use `stream` as the canonical skill for ideas, walling, commitments, tasks, decisions, and reviews. Preserve `personal-ops` as a compatibility alias without giving it independent storage or behavior.

## ADR-002: Separate analysis roles

Use `self-model` to infer falsifiable recurring tendencies, `pattern-coach` to propose behavioral experiments, and `self-harness` to evaluate agent and skill trajectories. Do not let one component become a second writer for another component's canonical state.

## ADR-003: Keep raw evidence local

Store raw transcripts and normalized trajectories under machine-local `~/.local/share/personal-ops-*` roots. Sync only bounded derived observations and events under `~/personal-ops` using device-specific shards.

## ADR-004: Require approval for behavior changes

Let self-harness create evidence-backed proposals and replay them against regression fixtures. Apply skill changes only through an explicit operation with a matching baseline hash, validation, backup, and rollback path.

## ADR-005: Defer recommender integration

Keep personal-recommender independent until a shared trace and evidence interface is stable. Sharing evidence references does not transfer mutation ownership.

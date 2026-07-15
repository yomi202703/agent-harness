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

## ADR-006: Stream owns scheduled daily review

Run a stream-owned LaunchAgent at 03:00 with `RunAtLoad` to compile pending ingress through yesterday. Give the model only a bounded delta and the prior validated structured state, require structured source-backed output, and publish a completion manifest. Route ingress only after validation and preserve the last valid projection on failure. Automatic review may write daily review and reviewed-ingress state only; it never captures or promotes ideas and never creates or changes projects, tasks, or decisions.

Use validated structured state, non-overwriting content-addressed routing, and a day-scoped recovery journal so late deltas retain prior citations and interrupted cross-directory publication can be reconciled. Process at most 240 records per day per run and continue across later eligible days. Keep lifecycle review notices intentionally scoped to yesterday.

Record exact original, selected, and remainder byte identities in the journal rather than inferring publication state from content prefixes. Restore a stranded canonical backup before retrying model work. Treat a delta fingerprint already named by the current manifest as a journaled replay no-op, preserving projection, counts, fingerprints, and audit sources.

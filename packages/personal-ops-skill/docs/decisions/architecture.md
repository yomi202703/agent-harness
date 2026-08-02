# Architecture decisions

## ADR-001: Stream owns personal operations

Use `stream` as the canonical skill for ideas, walling, commitments, tasks, decisions, reviews, and investigations. Preserve `personal-ops` as a compatibility alias without giving it independent storage or behavior.

## ADR-002: Separate analysis roles

Use `self-model` to infer falsifiable recurring tendencies, `stream` to propose behavioral experiments through its investigation route, and `self-harness` to evaluate agent and skill trajectories. Do not let one component become a second writer for another component's canonical state.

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

## ADR-007: Automate only narrow reversible self-improvement

Classify self-harness proposals with durable evidence identity and ask whenever ownership, baseline, target shape, validation, or risk metadata is uncertain. Automatically apply only a tracked canonical `skills/<skill>/SKILL.md` description replacement with an exact clean baseline and required validation. Treat questions as unanswered until an explicit apply, observe, or reject response.

Run every accepted mutation through a durable transaction with target-scoped serialization, bound backup and manifest, validation, atomic rollback, conflict isolation, and a private report. Prefer retaining ambiguous temporary content over deleting a mutable pathname. Never turn observed ideas into tasks or projects.

Give Codex a single idempotent `deliver-next` boundary after nightly processing. Show applied reports and pending judgment questions once, remain quiet on no-op, and ask the independent monthly correction question even when no proposal exists.

## ADR-008: Stream owns nothing; ADR-001, ADR-002 and ADR-006 are history

`stream` and its `personal-ops` alias were retired on 2026-07-23 (`2026-07-23-retire-stream.md`), and this file was not updated with them, so for eleven days the standing architecture record named a deleted skill as the canonical owner of three roles. ADR-001 and ADR-006 are superseded outright: nothing owns idea seeds, walling, commitments, reviews, or the scheduled 03:00 daily review, and no LaunchAgent runs one. ADR-002 survives with its middle clause removed: `self-model` still infers falsifiable tendencies and `self-harness` still evaluates trajectories, but nothing proposes behavioral experiments, which `skills/self-harness/references/ownership.md` states as "No skill owns the investigation route" rather than leaving a dangling name.

The other three of these ADRs are untouched by the retirement and still hold: raw evidence stays machine-local (ADR-003), behavior changes require approval through the transaction machinery (ADR-004), and recommender integration stays deferred (ADR-005).

What this entry is really recording is that a retirement decision and the architecture record it invalidates were written on the same day into the same directory, and only one of them was written. The dated file said the skill was gone; the topic file kept saying it was canonical, and a reader following the README's own instruction to consult the topic file would have got the wrong answer. Whichever form a future retirement takes, it lands in both.

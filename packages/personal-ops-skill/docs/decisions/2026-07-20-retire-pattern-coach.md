# 2026-07-20: Retire pattern-coach into a stream investigation route

## Context

`pattern-coach` was defined as one of four canonical skills, owning behavioral
hypotheses and reversible experiments. Reading the implementation showed it owned
no data of its own:

- `prepare_evidence.py` (181 lines) reads only `30-reviews/daily`,
  `00-inbox/pending`, and `00-inbox/routed`, all written by `stream`. It packs,
  redacts, and samples; it produces no canonical state.
- The storage shape for the loop already existed on the stream side.
  `personal_ops.py investigation create` writes `40-investigations/active/Q-.../`
  with `FRAME.md`, `STATUS.md`, `HYPOTHESES.md`, `EXPERIMENT.md`, and
  `EVIDENCE.md`, carries a TTL, and hard-codes the boundary sentence "this
  investigation may produce evidence and proposed experiments. It does not create
  tasks automatically" - the same promise as the pattern-coach acceptance
  guardrail, but enforced in code rather than in a prompt.

The split also violated ADR-002's own rule. Both skills wrote under
`~/personal-ops`: stream owned `30-reviews/daily`, pattern-coach owned
`30-reviews/coaching/experiments/`. Two writers, one root, two contracts.

Only two things were genuinely unique to pattern-coach: the interpretive
contract (79 lines across `analysis-contract.md`, `interventions.md`,
`privacy.md`) and the loop's step 8, which requires evaluating an active
experiment against its declared metric before proposing another.

## Decision

Retire the `pattern-coach` skill. Fold its capability into the stream
Investigate route.

- The three reference docs merge into `skills/stream/references/investigation.md`
  (evidence order, output contract, experiment policy, interpretation
  guardrails, privacy boundary, claim example).
- `prepare_evidence.py` moves to `skills/stream/scripts/`. Its pack schema id
  becomes `investigation-evidence/v1`; nothing consumed the old id.
- The evaluate-before-propose ordering becomes a stream invariant rather than a
  numbered prompt step, so it survives paraphrase.
- `self-model` step 9 and `references/storage.md` now hand supported features to
  a stream investigation instead of a skill that no longer exists. Experiments
  land in `40-investigations`, not `30-reviews/coaching`.
- `tests/test_pattern_coach.py` becomes `tests/test_investigation_evidence.py`
  against the moved script.

The package now supplies three canonical skills: stream, self-model,
self-harness.

## Consequence

The general rule, recorded in `AGENTS.md`: a role that owns no data of its own
is not a skill. Fold it into the owner of the data it reads. A separate skill is
justified by separate canonical state, not by a separate verb.

ADR-002 is superseded on the three-way split; its non-duplication principle
stands and is what this change enforces.

Risk: an investigation capsule now carries both the walling role and the
coaching role. If the investigation route later grows its own storage and
scheduling distinct from stream's, this decision should be revisited rather than
worked around.

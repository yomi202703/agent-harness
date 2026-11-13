## Scope

On 2026-11-05, after the formal-verification survey of every test
(`_dev/explore/formal-verification/`), the owner said the harness should be
guaranteed by formal verification rather than hardened test by test:
「私は、harnessはtestdrivenでの堅牢化,というよりも形式検証で保証されるべきものだと捉えている。テストを作らない、保証を作るという形だ.」
Then, about a Spec alone: 「ちなみにspecだけ、でも形式検証できると思うんだよね.」
and 「いや、これは今後specをかくinvestigateの調整をするという意味だ。todoに残しておいて.」

The intent: when `/investigate` writes or refines a Spec, the Spec carries a
formal model of what it guarantees (for example TLA+ or Quint for protocols and
state machines, Alloy 6 for relational rules), and that model is checked before
the Spec is adopted, so the design is verified before code is written.

Files the change is expected to touch:

- `scripts/investigate.py`
- `skills/investigate/SKILL.md`
- `docs/specs/spec-writing.md`

Open questions, not settled: which Specs need a model (all, or only those with
a protocol or relational rule); which model checker runs, where and with what
bounds; how a lane later ties code to the model; and whether the model lives in
the Spec or beside it.

Finished behaviour: not settled yet. This row is a note to settle later.
The Acceptance stays the placeholder until the owner settles the approach.

## Owned paths

- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-185440.md`
- `docs/failures/f-ah-20261026-150752.md`
- `docs/failures/f-ah-20261028-033905.md`
- `docs/failures/f-ah-20261028-222449.md`
- `docs/failures/f-ah-20261029-150830.md`
- `docs/failures/f-ah-20261030-040950.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261104-154927.md`
- `docs/failures/f-ah-20261104-200327.md`
- `docs/failures/f-ah-20261104-203317.md`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/commit-auto.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3.md`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/todo_v3.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_investigate_rounds.py`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261105-141932`

## Source text

# Investigations verify the Spec formally before any code exists

## Scope

On 2026-11-05, after the formal-verification survey of every test
(`_dev/explore/formal-verification/`), the owner said the harness should be
guaranteed by formal verification rather than hardened test by test:
「私は、harnessはtestdrivenでの堅牢化,というよりも形式検証で保証されるべきものだと捉えている。テストを作らない、保証を作るという形だ.」
Then, about a Spec alone: 「ちなみにspecだけ、でも形式検証できると思うんだよね.」
and 「いや、これは今後specをかくinvestigateの調整をするという意味だ。todoに残しておいて.」

The intent: when `/investigate` writes or refines a Spec, the Spec carries a
formal model of what it guarantees (for example TLA+ or Quint for protocols and
state machines, Alloy 6 for relational rules), and that model is checked before
the Spec is adopted, so the design is verified before code is written.

Files the change is expected to touch:

- `scripts/investigate.py`
- `skills/investigate/SKILL.md`
- `docs/specs/spec-writing.md`

Open questions, not settled: which Specs need a model (all, or only those with
a protocol or relational rule); which model checker runs, where and with what
bounds; how a lane later ties code to the model; and whether the model lives in
the Spec or beside it.

Finished behaviour: not settled yet. This row is a note to settle later.
The Acceptance stays the placeholder until the owner settles the approach.

## Owned paths

- `scripts/investigate.py`
- `skills/investigate/SKILL.md`
- `docs/specs/spec-writing.md`
- `docs/specs/investigate-formal-spec.md`

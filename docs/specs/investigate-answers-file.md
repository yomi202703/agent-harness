# Owner answers to an investigation live in a question-and-answer file beside the Spec

## Scope

### The owner's words (verbatim)

- 2026-10-29: 「あらま。仕様書に私の答えって書く設計なの？今。それってspecがどんどん冗長になっていくだけでは？本来はspecと紐付けられた、jsonの１問１答のような別fileに格納されるべきではないの？」
- 2026-10-29: 「この作業もtodoに残しておいて」

### Now

- `scripts/investigate.py` keeps the owner's words of each round in
  `_dev/explore/NAME/owner-words.md`, and each round's questions in
  `_dev/explore/NAME/round-N/report.md`. `_dev/explore/` is ignored by git and
  never lands.
- The investigator copies the owner's answers into the Spec it writes, for
  example the "answers to this investigation's questions" list in
  `docs/specs/agent-supervisor2.md`, next to the requirements that already
  carry those answers.
- `docs/specs/spec-writing.md` neither requires nor forbids owner answers in a
  Spec.

### Finished

1. Each question an investigation asks the owner and the owner's verbatim
   answer to it are stored as one question-and-answer pair in a JSON file
   that is tracked by git and linked to the Spec.
2. A Spec written by an investigation does not copy the owner's answers into
   its text; it states the behaviour those answers lead to.

Create `tests/test_investigate_answers.py`.

## Owned paths

- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261026-150752.md`
- `docs/failures/f-ah-20261028-033905.md`
- `docs/failures/f-ah-20261028-222449.md`
- `docs/failures/f-ah-20261029-150830.md`
- `docs/human-input.jsonl`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-one-role.md`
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
- `scripts/investigate.py`
- `scripts/todo_v3.py`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_investigate_answers.py`
- `tests/test_investigate_rounds.py`

Derived by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -m pytest -q tests/test_investigate_answers.py`

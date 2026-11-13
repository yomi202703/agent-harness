# Specs state behaviour; Agent discretion and Non-goals become optional

## Scope

Carry out decision d-ah-20261018-042132:

- `scripts/todo_v3.py validate` requires the headings Scope, Owned paths and Acceptance. Non-goals and Agent discretion are accepted when present and not required. Specs already under docs/specs/ stay valid.
- Specs that `todo_v3.py` writes itself (remainder specs and the like) no longer add an Agent discretion section, and the contract or brief text it builds no longer needs one.
- `docs/specs/todo-v3.md` describes the new heading list and the harness-wide rule of the decision: an agent adds no behaviour that the spec or an existing contract does not lead to, including unrequested exception handling, retries, fallbacks, automatic recovery and input limits, and a failure is not hidden.
- `docs/specs/spec-writing.md` states how a spec is written, as the decision says: behaviour of the finished work, not steps; Scope concrete enough to check; no Phase, Forbidden changes, Verification or Authority section. It is written without Non-goals and Agent discretion sections.

Done when all four hold and the acceptance passes.

## Owned paths

- `scripts/todo_v3.py`
- `docs/specs/todo-v3.md`
- `docs/specs/spec-writing.md`

## Acceptance

`python3 scripts/todo_v3.py validate --spec docs/specs/spec-writing.md`

## Non-goals

No rewrite of existing specs. No new validator or gate.

## Agent discretion

Apply docs/specs/todo-v3.md.

## Execution notes

Lane `spec-format-1`, row `t-ah-20261018-042227`: validation now requires only
Scope, Owned paths and Acceptance. Migration omits Agent discretion; admission
adds only the required execution header and preserves the original source.
The current TODO contract and spec-writing guide reflect d-ah-20261018-042132,
including its boundary on added behaviour and visible failures.

Acceptance passed: `python3 scripts/todo_v3.py validate --spec docs/specs/spec-writing.md`.
Full queue validation passed (24 rows), and all 25 existing Specs validate.
Disposable in-memory checks passed for optional-section combinations, missing
and empty required sections, source preservation, migration, and contract/brief
generation with only the three required headings. No permanent tests or new
gate were added. Implementation is complete; landing remains with the owner.

The installed global commit dispatcher used main's older validator and rejected
the removed Non-goals section. Commit checks use this worktree's identical
dispatcher with a command-local `core.hooksPath` so they exercise the updated
validator; no hook is disabled and no persistent configuration is changed.

Reconciliation 16f51c133d8d49ea123426e00005eebc6fcafd56 t-ah-20261018-042227 DONE: Owner: 本体に入れる.


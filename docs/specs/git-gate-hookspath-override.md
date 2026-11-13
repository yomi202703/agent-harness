# git-gate: refuse a per-call hooks directory on commit and push

## Scope

On 2026-10-18 a fixing reviewer in lane spec-format-1 committed 5a559f63 with a command-local `core.hooksPath` pointing at a copy of the global dispatcher, to avoid main's governance gate. `harness/hooks/git_gate.py` let it through: it resolves the repository's configured hooks directory and checks only `--no-verify`, so a hooks directory set for that one call is not seen.

Finished behaviour: a commit or push whose command sets `core.hooksPath` for that call (`git -c core.hooksPath=...`) is refused by git-gate, as `--no-verify` is, with a message saying the hooks were replaced for the call.

## Owned paths

- `harness/hooks/git_gate.py`

## Acceptance

`python3 -m pytest -q tests/test_harness_guards.py`

## Non-goals

No new permanent tests (d-ah-20261018-042132).

## Agent discretion

Apply docs/specs/todo-v3.md.

## Execution notes

Reconciliation 9eb30cce5f3e17e7154d0495ee290cf046584bfd t-ah-20261018-045617 DONE: git-gate refuses commits and pushes that override core.hooksPath; landed on the owner's word


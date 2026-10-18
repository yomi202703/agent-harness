# todo-v3: blocked wording after the no-unrequested-behaviour rule

## Scope

When lane spec-format-1 was judged at d0926f71, the outside check reported: "docs/specs/todo-v3.md:269 Section 3.7 still defines `blocked` as requiring attempted alternatives, contradicting the new rule that prohibits unrequested fallbacks and permits reporting `blocked` when no authorized alternative exists." The fix made on the lane (5a559f63) was dropped because it was committed with a command-local `core.hooksPath`.

Finished behaviour: docs/specs/todo-v3.md section 3.7 no longer requires attempted alternatives before `blocked`, consistent with d-ah-20261018-042132.

## Owned paths

- `docs/specs/todo-v3.md`

## Acceptance

`python3 scripts/todo_v3.py validate --spec docs/specs/todo-v3-blocked-wording.md`

## Non-goals

No other change to todo-v3.md.

## Agent discretion

Apply docs/specs/todo-v3.md.

## Execution notes

Reconciliation 57c179ff9b4d01127c85ed4354998a18cd122ddf t-ah-20261018-045618 DONE: todo-v3 section 3.7 blocked no longer requires attempted alternatives.


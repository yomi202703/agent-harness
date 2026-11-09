# herdr-ops: outside check verifies the spec; a second left_behind no longer stops for the owner

## Scope

Carry out decisions d-ah-20261018-042133 and d-ah-20261018-042134 in `skills/herdr-ops/**`:

- The outside check prompt (`outside_check.py`, bare Opus and ChatGPT alike) asks for both spec verification and bug finding, in four directions: spec to code (the required behaviour is there), code to spec (no behaviour added that the spec does not lead to), code to existing behaviour (nothing working was broken), and code to generality (no exception handling, special case or fine-grained branch the spec does not ask for, where one general rule would do; a missing handler for a rare case the spec does not name is not a finding; owner, 2026-11-09). Each finding cites the spec and the code; internal code is not rejected only because the spec does not name it.
- The fixing reviewer's brief keeps its current job: search the changed sites and the paths they reach thoroughly, fix, and look elsewhere only by choice.
- A second left_behind on one item no longer exits 13 and no longer needs `--owner-continue`; it is handled like the first (exit 14, the session's approach brief). Exit 13 and `--owner-continue` are removed.
- SKILL.md and the reference files no longer say that an exhausted row or a second left_behind goes to the owner. The owner's part is spec changes, undelegated acts and landing.

Done when all four hold and the acceptance passes.

## Owned paths

- `skills/herdr-ops/**`

## Acceptance

`python3 -m pytest -q skills/herdr-ops/scripts/tests`

## Non-goals

No new permanent tests. Re-submitted findings and the closures the outside check never sees are not in this row.

## Agent discretion

Apply docs/specs/todo-v3.md.

## Execution notes

Reconciliation e62d6b9f8d8eed8bf8e9db902f458138d0a75066 t-ah-20261018-042228 DONE: herdr-ops review roles: fixing reviewer owns findings; landed on the owner's word


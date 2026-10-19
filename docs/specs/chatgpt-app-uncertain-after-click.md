# chatgpt-app: an instance left uncertain after a click is not reused as is

## Scope

On 2026-10-18 attempt 4148cadf (a 873,999-character send on port 9337) clicked, then timed out in the check stage with exit 5, outcome `click_unknown` and composer `uncertain`. At 05:03 the next send, attempt 8da77512 (the real-app test `long`), was allocated to the same port 9337 and refused with exit 8 because the composer already held text. Commit 5b15709d quits a managed instance after a pre-click refusal that may leave composer text, so its next start clears the draft; the after-click case has no such step.

Finished behaviour: after a send on a managed instance ends with the click possibly executed and the composer uncertain, that instance is not given to a later send until it has been restarted, which clears its draft, as 5b15709d does for a pre-click refusal. The issued ledger, attempt records and any issued conversation id stay as they are.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`python3 -m pytest -q skills/chatgpt-app/scripts/tests`

## Non-goals

No new permanent tests (d-ah-20261018-042132).

## Agent discretion

Apply docs/specs/todo-v3.md.

## Execution notes

Reconciliation c0977f1c68cb602bc06a184c49e2bd14668bb2f0 t-ah-20261018-050712 DONE: Landed chatgpt-uncertain-2; round 49 ok


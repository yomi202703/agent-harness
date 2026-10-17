# TODO v3: findings left open when lane todo-v3-4 landed

## Scope

Fix the three findings the herdr-ops round loop left open on lane todo-v3-4 (judged at 1ac513b6, landed as 3493c8bf):

1. `skills/herdr-ops/scripts/_spec.py` `landing_input` writes `docs/TODO.jsonl` and `docs/human-input.jsonl` into main's tree and leaves them uncommitted until `spec.finish` commits them. Asking for landing through the Human Input Queue is the controller's write (docs/specs/todo-v3.md section 7.1), so the write is committed when made.
2. `harness/farm/integrate.py` `finish_landing`: when the queue is v3 and main already carries the lane head, it reads the candidate receipt before checking whether the lane is bound to a row, so a legacy unbound lane whose head is already on main (for example after a plain merge, with no receipt) exits 7 ("reconciliation incomplete") instead of reporting that there is nothing to land.
3. `harness/farm/spec.py` preflight accepts any non-empty answer on the answered LANDING item, so an owner answer that refuses landing does not stop a landing run with `--owner-approved`.

Done when each item is fixed and the suites below pass.

## Owned paths

- `skills/herdr-ops/scripts/**`
- `harness/farm/**`

## Acceptance

`python3 -m pytest -q tests skills/herdr-ops/scripts/tests`

## Non-goals

No new permanent tests. No change to who approves landing.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices.

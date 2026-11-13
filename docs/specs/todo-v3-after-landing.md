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

## Execution notes

Lane `todo-after-landing-1`, row `t-ah-20261018-000114`: LANDING request
registration now commits the queue and Human Input Queue on main immediately,
under one queue lock, committing only the files this request changed and
preserving unrelated staged work. An unchanged retry makes no commit; a failed
commit undoes the request and raises, so a retry registers and commits it.

An already-carried legacy lane without a row binding reports nothing to land
before looking for a candidate receipt. Bound lanes retain receipt-based
reconciliation recovery; newly landed unbound lanes retain automatic closure.

Preflight requires an explicit affirmative owner answer, in addition to the
existing owner flag, row and head evidence. It accepts complete affirmative
English tokens and the Japanese approval phrases already used in the queue,
including a lane-name prefix. Refusals, conditional answers and unrecognized
prose stop landing; the controller flag cannot override them. This deliberately
avoids guessing permission from a substring of free text.

Disposable Git fixtures reproduced all three failures against the starting
commit and passed with these changes. Additional checks covered request
idempotence, commit failure/retry, unrelated staged work, approval/refusal
answers, and bound versus unbound recovery. Acceptance
`python3 -m pytest -q tests skills/herdr-ops/scripts/tests` passed: 80 tests
and 3 subtests (34.03s). Temporary/cache paths were directed into worker
scratch. No permanent tests, queue edits or decision records were added.

Reconciliation c2e29ed600e563b618e3f21b83c48067eb128a1c t-ah-20261018-000114 DONE: Landed todo-after-landing-1; round 8 ok


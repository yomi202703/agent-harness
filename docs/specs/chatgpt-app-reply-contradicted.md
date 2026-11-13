# chatgpt-app: a reply refused as "earlier turns changed" right after a fetch

## Scope

On 2026-10-18 a reply to conversation 6ad39a42-9d88-83e8-b85e-6f6bbd2c41ef was refused before the click:

- 01:32 `agent.py fetch` of that id returned a settled snapshot of 5 turns (the first send plus four turns the owner added in the app).
- 01:35 `agent.py reply` on the same id (invocation 91c5102eef405723827a0cb99d1018dc, attempt d30ec845bc755e75acaf3d0d6ab64917) exited 9 in stage prepare with `ERROR: earlier turns changed from the saved conversation; nothing sent`; click `no`, composer `clean`, outcome `contradicted`, owner action required.
- The owner reports changing nothing in between and calls this a chatgpt-app defect.

Find why the saved history and the page disagreed, for example a fetch that does not save the history the next reply compares against, a comparison that treats owner-added turns or a branch as a change, or a real edit. Fix the tool if the refusal was wrong, so that a reply after a settled fetch of owner-added turns is sent. If the refusal was right, make its message say which turn changed.

Done when the cause is stated with its evidence, the fix (if any) is in place, and the guard suite passes.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`python3 -m pytest -q skills/chatgpt-app/scripts/tests`

## Non-goals

No new permanent tests. A contradicted reply is never sent without proof; the owner's resolution rule stays.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. A change to how a reply is checked or sent is done only when `test_e2e_reply.py` passes with `CHATGPT_APP_E2E=1` (SKILL.md); the controller runs it.

## Execution notes

Reconciliation c1a972dd171ab69c92c50758b9bd2b754edd3121 t-ah-20261018-014504 CONSOLIDATE: Carried into t-ah-20261018-021244 per d-ah-20261018-020957 Target: t-ah-20261018-021244.


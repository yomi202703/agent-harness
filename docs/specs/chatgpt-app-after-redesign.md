# chatgpt-app: findings left open when lane chatgpt-redesign-2 landed

## Scope

Fix the five findings the herdr-ops round loop left open on lane chatgpt-redesign-2 (judged at 287ec431, landed as e8eefdec). Each is stated as the outside check or the session observed it:

1. `skills/chatgpt-app/scripts/ask.py` `port_held` counts any held attempt whose composer is not `clean`, and `run_prompt`/`run_reply` set composer `uncertain` at insertion, so every in-flight send makes its whole managed instance unclaimable by other senders. It also counts for `quit_if_free` and the attestation retire check until issuance, not only for unresolved evidence as `reference/parallel.md` describes.
2. A `begin_attempt` refusal from a held attempt, or an attempt-ledger OSError, returns exit 5 although nothing was allocated or sent. SKILL.md and `outcomes.py` define exit 5 as an unknown send outcome before proof, so callers get the misleading "owner must check the attempt" recovery.
3. When the pre-click `verify_effort` check fails in `_run_prompt`, the send returns 7 without the guarded take-back. The inserted prompt stays in the composer, the attempt is classified `composer_hold` and the instance stays held for owner resolution, while SKILL.md and `outcomes.py` say exit 7 means nothing was sent.
4. `skills/chatgpt-app/scripts/client.py` inserts the chatgpt-app scripts directory at `sys.path[0]` of every importing process (herdr-ops `outside_check`, and skills importing it through the `chatgpt_client.py` symlink), so generic module names such as `client`, `cdp` and `ask` can resolve to chatgpt-app files instead of the caller's own modules.
5. On 2026-10-17 `test_e2e_two_cases.py` at 287ec431 failed once on its second (long) send with exit 1, `CDP port 9336 endpoint /json/list: Connection refused`, attempt outcome `safe_before_click`; the immediate rerun passed. Find whether a send can meet a managed instance that was quit after the previous send without starting it, and fix it if so.

Done when each item is fixed or shown not to be reachable, and the guard suite passes.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`python3 -m pytest -q skills/chatgpt-app/scripts/tests`

## Non-goals

No new permanent tests. No change to the send, reply or fetch interface beyond what an item requires. Commit messages of the landed lane stay as they are.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. A change to how a prompt is loaded, inserted, sent or checked is done only when `test_e2e_two_cases.py` passes with `CHATGPT_APP_E2E=1` (SKILL.md); the controller runs it.

## Execution notes

Reconciliation c1a972dd171ab69c92c50758b9bd2b754edd3121 t-ah-20261018-000113 CONSOLIDATE: Carried into t-ah-20261018-021244 per d-ah-20261018-020957 Target: t-ah-20261018-021244.


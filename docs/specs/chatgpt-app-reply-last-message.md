# chatgpt-app: reply checks only the last message; no owner hold

## Scope

Carry out decision d-ah-20261018-020957 in `skills/chatgpt-app/**`:

1. `reply ID` opens the saved conversation, types the prompt, sends it, and confirms that the sent text is now the last user message. It no longer compares the earlier history prefix, the preceding assistant turn or the branch with the saved conversation. A conversation that gained turns in the app is replied to without a fetch first.
2. The owner hold is removed: no attempt is put on owner hold, `ask.py resolve-attempt` is removed, and nothing refuses a new send or reply because an earlier attempt was held, uncertain or contradicted. `show` is no longer owner-only; `agent.py` accepts it.
3. SKILL.md, the reference files and `scripts/outcomes.py` describe the new behaviour; text about the history proof, owner hold and resolution is removed.

This row also carries the open items of rows t-ah-20261018-000113 and t-ah-20261018-014504. Items of docs/specs/chatgpt-app-after-redesign.md that the removal above makes moot are reported as moot; the rest are fixed:

- `client.py` inserts the scripts directory at `sys.path[0]` of every importing process, so names such as `client`, `cdp` and `ask` can resolve to chatgpt-app files in the caller.
- On 2026-10-17 `test_e2e_two_cases.py` failed once on its second send with `CDP port 9336 endpoint /json/list: Connection refused`; find whether a send can meet a managed instance quit after the previous send without starting it, and fix it if so.

Existing held or contradicted attempt records stay on disk and block nothing.

Done when the three points are in place, each carried item is fixed or reported moot, and the guard suite passes.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`python3 -m pytest -q skills/chatgpt-app/scripts/tests`

## Non-goals

No new permanent tests. No change to send, fetch or the issued-id ledger beyond what the points require. The one-click rule stays: a click that may have happened is not repeated by the tool itself.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Guard tests that assert the removed behaviour are deleted or changed. A change to how a reply is checked or sent is done only when `test_e2e_reply.py` and `test_e2e_two_cases.py` pass with `CHATGPT_APP_E2E=1` (SKILL.md); the controller runs them.

## Execution notes

Reconciliation 3bf654210979b8f3a2ada500ff57e12a2e4f3b5b t-ah-20261018-021244 DONE: reply-last


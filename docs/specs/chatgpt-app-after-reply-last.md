# chatgpt-app: outside-check findings left when chatgpt-reply-last landed

## Scope

Lane chatgpt-reply-last landed as 3bf65421 with these outside-check findings open, judged at 07853b80. Three later commits on the lane (0c25fe53, 7d55104f, 75482800) landed with it unreviewed and may already cover some. Each is stated as the outside check wrote it:

1. [blocking] skills/chatgpt-app/scripts/ask.py:1518 The carried 9336 item is not fixed: `open_window` (and `launch`'s `main_target`) still raises an uncaught CDPError from `/json/list` when a managed instance is shutting down, and the new lifecycle lock does not prevent this, because the instance that fails is quit by the previous run's own `fetch` (`main` → `quit_if_free`). That quit finishes before the next send starts, and `stop_instance` can return after its 15-second wait while the port still answers `/json/version`, so the next send can meet it exactly as the 2026-10-17 failure did.
2. [minor] skills/chatgpt-app/scripts/ask.py:1566 With `port_held` removed and nothing in its place, a managed instance whose new-chat draft may still hold text (an insert refusal that returns 8 with 'composer may hold text', or a failed take-back) is allocated first again, and every later send there refuses 'not empty' (exit 8) until the reaper restarts it. Before, the instance was skipped.
3. [minor] skills/chatgpt-app/scripts/ask.py:5138 The new `_abandon` call when the effort check fails before a new send's click changes send behaviour outside the reply/owner-hold points; it is defensible as a replacement for the removed hold, but it should be reported as a choice given the Non-goal 'No change to send ... beyond what the points require'.
4. [minor] skills/chatgpt-app/scripts/ask.py:5046 `settled_reply_snapshot` dropped the old separate wait budget for an owner turn written after the reply, so a stream that is still open counts against the 30 ordinary tries and the reply becomes unsettled (exit 11) after about 60 seconds, where before it waited up to about 15 minutes.
5. [minor] skills/chatgpt-app/scripts/ask.py:2715 `mark_replied` and the digest/`after` branch of `pending_reply_error` (with `PENDING_REPLY_DIFFERS` and its `inspection_failure` handling) can no longer be reached now that replies only write an empty mark. This is leftover machinery from the removed history proof, and its docstrings still describe reservations made before the click.
6. [minor] skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl:40 Several kept guard records describe behaviour that is gone: the reply-mark 'reservation' restore, 'Registration retains a concurrent longer proof' (whose owner=True case was dropped) and 'freshly verified history'. They should be updated to the new guarantee, as was done for the other changed guards.
7. [minor] skills/chatgpt-app/scripts/agent.py:150 The usage error still lists 'send, reply, fetch, invocation, attempt, status or instances' and does not name `show`, which the agent now accepts.

Done when each item is fixed, shown already fixed on main, or shown not reachable, and the acceptance passes.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`python3 -m pytest -q skills/chatgpt-app/scripts/tests`

## Non-goals

No new permanent tests. No new retry, fallback or recovery path beyond what an item requires (d-ah-20261018-042132).

## Agent discretion

Apply docs/specs/todo-v3.md.

## Execution notes

Reconciliation 49167e0dc42b34c543b7954b39251141e3071ccb t-ah-20261018-042229 DONE: Owner: 本体に入れる.


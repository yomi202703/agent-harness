# chatgpt-app: request-module lookup follow-ups

## Scope

Lane chatgpt-module-1 landed at 3219800f with four minor outside findings left open; the owner approved landing with 「取り込み」. The findings, verbatim from round 1:

- "skills/chatgpt-app/scripts/cdp.py:338 When Debugger.enable fails, script_urls raises CDPError (an OSError) out of _app_get_once instead of returning an error string. Before this change a missing module came back as an error string, which fetch_conversation and await_issue handled; now fetch, issue and stored_prompt reads end in an uncaught exception (exit 1, or exit 5 via exception_exit after a click)."
- "skills/chatgpt-app/scripts/cdp.py:342 The finally block always calls self.cmd(\"Debugger.disable\") when the connection has not timed out. If Debugger.enable failed with a non-timeout error such as ConnectionError or a closed socket, this second call can raise and hide the original exception."
- "skills/chatgpt-app/scripts/ask.py:2108 On build 20770 every app_get call (five per snapshot, plus each fetch poll and each retry) runs two page evaluations and a full Debugger.enable/disable script listing, because the discovered module URL is never cached on the connection. While the debugger is enabled, any `debugger;` statement in the app's bundle would also pause the page."
- "skills/chatgpt-app/scripts/tests/test_send_guards.py:1 No test exercises the new fallback: the stand-in Window never answers request_module_missing and has no script_urls method."

Finished behaviour: a failure while listing the app's scripts returns through the same error path as a missing module; the original error is not hidden by the cleanup call; the discovered module URL is reused for the rest of a connection; the existing guards cover the fallback lookup.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`bash -c 'env -u CHATGPT_APP_E2E python3 -m pytest -q skills/chatgpt-app/scripts/tests && python3 skills/chatgpt-app/scripts/agent.py fetch 6ad39a42-9d88-83e8-b85e-6f6bbd2c41ef'`

## Non-goals

No send, reply, sign-in, show or attempt resolution as part of the work or its checks.

## Execution notes

Reconciliation 74309f94b338f7c9daf46e8cff70bc55cac4935c t-ah-20261019-022525 DONE: Landed request-minors-1; round 2 ok


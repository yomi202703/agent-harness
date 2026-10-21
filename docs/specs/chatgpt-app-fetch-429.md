## Scope

The owner said: 「これはエラーケースだな. Projectsで動いているagentにバグとして報告しておいて。」 (relayed verbatim by the session that saw the failure).

Observed:
- `skills/chatgpt-app/scripts/agent.py fetch` on an issued conversation, after the owner added turns in the app, failed twice on 2026-10-19 and 2026-10-20, several minutes apart.
- Each run started a new managed instance (port 9336, then 9337).
- Each logged only "HTTP 429 on /conversation/{conversation_id}; read retry N in ~60s (within the deadline)". The retry counter restarted mid-run (1, 2, 3, 4, then 1, then 1).
- Each ended with "NEXT: run `ask.py fetch <id>` again later; never resend the prompt", empty stdout, and exit 11, although nothing was read.

Finished:
1. A fetch that read nothing because of rate limiting exits with its own code, documented in `skills/chatgpt-app/scripts/outcomes.py`, not 11.
2. All read retries in one fetch share one retry count and one wait schedule, so separate read paths do not multiply requests.
3. A fetch uses an already running ready managed instance rather than starting another, as the allocator rule in `skills/chatgpt-app/SKILL.md` states; if it must start one, the output says why.
4. The final NEXT line gives a concrete wait before retrying, taken from the server's Retry-After when present.

Do not add kept tests.

## Owned paths

- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/outside-check-material-size.md`
- `skills/chatgpt-app/SKILL.md`
- `skills/chatgpt-app/reference/faq.md`
- `skills/chatgpt-app/reference/owner-view.md`
- `skills/chatgpt-app/reference/parallel.md`
- `skills/chatgpt-app/reference/ui-contract.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/scripts/outcomes.py`
- `skills/chatgpt-app/scripts/render_check.py`
- `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`
- `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`
- `skills/chatgpt-app/scripts/tests/test_send_guards.py`
- `skills/herdr-ops/scripts/outside_check.py`

## Acceptance

`env -u CHATGPT_APP_E2E python3 -m pytest -q -p no:cacheprovider skills/chatgpt-app/scripts/tests`

## Execution notes

Reconciliation 4c15654fdee5e667b2e32b25e8707e381a819a72 t-ah-20261020-032829 DONE: Landed 032829-1 at 586a2cfa466e93628750c7695f0a7ddad7ceef74

## Source text

# chatgpt-app fetch stuck on HTTP 429

## Scope

The owner said: 「これはエラーケースだな. Projectsで動いているagentにバグとして報告しておいて。」 (relayed verbatim by the session that saw the failure).

Observed:
- `skills/chatgpt-app/scripts/agent.py fetch` on an issued conversation, after the owner added turns in the app, failed twice on 2026-10-19 and 2026-10-20, several minutes apart.
- Each run started a new managed instance (port 9336, then 9337).
- Each logged only "HTTP 429 on /conversation/{conversation_id}; read retry N in ~60s (within the deadline)". The retry counter restarted mid-run (1, 2, 3, 4, then 1, then 1).
- Each ended with "NEXT: run `ask.py fetch <id>` again later; never resend the prompt", empty stdout, and exit 11, although nothing was read.

Finished:
1. A fetch that read nothing because of rate limiting exits with its own code, documented in `skills/chatgpt-app/scripts/outcomes.py`, not 11.
2. All read retries in one fetch share one retry count and one wait schedule, so separate read paths do not multiply requests.
3. A fetch uses an already running ready managed instance rather than starting another, as the allocator rule in `skills/chatgpt-app/SKILL.md` states; if it must start one, the output says why.
4. The final NEXT line gives a concrete wait before retrying, taken from the server's Retry-After when present.

Do not add kept tests.

## Owned paths

- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/outcomes.py`
- `skills/chatgpt-app/SKILL.md`

## Acceptance

## Non-goals

Changing send or reply behaviour.

## Execution notes

## Source text

「これはエラーケースだな. Projectsで動いているagentにバグとして報告しておいて。」

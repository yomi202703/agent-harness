# chatgpt-app: read conversations on app build 20770

## Scope

The owner said: 「chatgptのアプリは更新済みだから先にそれを解決して.」

The ChatGPT desktop app updated from build 20398 (26.1007.71326) to build 20770 (26.1013.40934) at 2026-10-19 00:45:20 JST. Since then every `agent.py fetch` fails with "the app request module was found 0 times, not once for /conversation/{conversation_id}". `skills/chatgpt-app/scripts/ask.py:2075-2083` looks for `/assets/chatgpt-request-*.js` only among Resource Timing entries and `script[src]`/`link[href]` URLs. Build 20770 still ships `chatgpt-request-<hash>.js` exporting `Request`, but it loads it by dynamic import with no modulepreload link and no Resource Timing entry.

Finished behaviour: on the installed app build, `agent.py fetch` returns a settled snapshot of an issued conversation, and every send, reply and fetch path that reads the conversation graph or stream status finds the app's request module. `reference/ui-contract.md` describes how the module is found on the current build.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`bash -c 'env -u CHATGPT_APP_E2E python3 -m pytest -q skills/chatgpt-app/scripts/tests && python3 skills/chatgpt-app/scripts/agent.py fetch 6ad39a42-9d88-83e8-b85e-6f6bbd2c41ef'`

## Non-goals

No send, reply, sign-in, show or attempt resolution as part of the work or its checks.

## Execution notes

Reconciliation 3219800f40b0dab121d540ce7e3176c67d805aa8 t-ah-20261019-012406 DONE: chatgpt-app finds the request module on app build 20770; four minor outside findings remain for a follow-up


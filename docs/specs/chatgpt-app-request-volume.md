## Scope

The owner said: 「明らかに、chatgptに対するリクエスト数過多だったわ。これも解決するようTODOに残しておく必要がある。」

Observed on 2026-10-19 and 2026-10-20:
- `skills/chatgpt-app/scripts/agent.py fetch` and `read --all` failed repeatedly with HTTP 429 from ChatGPT.
- Up to three managed instances (ports 9336-9338) ran at once, serving outside checks from `skills/herdr-ops/scripts/outside_check.py`, this session's fetches and another session's fetches.
- Retry logs restarted their counts mid-run, which suggests separate read paths retrying independently. Row t-ah-20261020-032829 (`docs/specs/chatgpt-app-fetch-429.md`) fixes that inside one fetch.
- The owner then stopped ChatGPT use in every session with the file `~/.local/state/chatgpt-app/off` (commit 59d86c71).

Finished:
1. Every ChatGPT request made by `skills/chatgpt-app/scripts/ask.py` in any session on this machine passes one shared, cross-process limit on how many requests are made per minute.
2. After any HTTP 429, no session makes another ChatGPT request until the wait the server gave (Retry-After), or a fixed wait when none was given, has passed. Callers are told how long remains.
3. Execution notes give the number of ChatGPT HTTP requests one send, one reply and one fetch made before and after the change, counted from the client's own log.
4. The owner's off file keeps working.

Do not add kept tests.

## Owned paths

- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/t-ah-20261013-210908.md`
- `skills/chatgpt-app/SKILL.md`
- `skills/chatgpt-app/reference/owner-view.md`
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
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`

## Acceptance

`env -u CHATGPT_APP_E2E python3 -m pytest -q -p no:cacheprovider skills/chatgpt-app/scripts/tests`

## Source text

# Too many requests to ChatGPT

## Scope

The owner said: 「明らかに、chatgptに対するリクエスト数過多だったわ。これも解決するようTODOに残しておく必要がある。」

Observed on 2026-10-19 and 2026-10-20:
- `skills/chatgpt-app/scripts/agent.py fetch` and `read --all` failed repeatedly with HTTP 429 from ChatGPT.
- Up to three managed instances (ports 9336-9338) ran at once, serving outside checks from `skills/herdr-ops/scripts/outside_check.py`, this session's fetches and another session's fetches.
- Retry logs restarted their counts mid-run, which suggests separate read paths retrying independently. Row t-ah-20261020-032829 (`docs/specs/chatgpt-app-fetch-429.md`) fixes that inside one fetch.
- The owner then stopped ChatGPT use in every session with the file `~/.local/state/chatgpt-app/off` (commit 59d86c71).

Finished:
1. Every ChatGPT request made by `skills/chatgpt-app/scripts/ask.py` in any session on this machine passes one shared, cross-process limit on how many requests are made per minute.
2. After any HTTP 429, no session makes another ChatGPT request until the wait the server gave (Retry-After), or a fixed wait when none was given, has passed. Callers are told how long remains.
3. Execution notes give the number of ChatGPT HTTP requests one send, one reply and one fetch made before and after the change, counted from the client's own log.
4. The owner's off file keeps working.

Do not add kept tests.

## Owned paths

- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/SKILL.md`

## Acceptance

## Non-goals

Changing which rounds use ChatGPT for outside checks.

## Execution notes

## Source text

「明らかに、chatgptに対するリクエスト数過多だったわ。これも解決するようTODOに残しておく必要がある。」

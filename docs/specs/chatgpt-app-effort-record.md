## Scope

The owner said: 「あと、気になったのはchatgptのeffortが確認されていない気がするんだけど.」 and, choosing to record it: 「1,記録は機械的にできそうだ.」

Today `skills/chatgpt-app/scripts/ask.py` sets the effort before each send and reads it again just before the click (`ensure_effort` / `verify_effort`). If the effort is wrong, the send stops with exit 7. The level that was read is written only into the optional `--meta` file (`finish_prompt`, key `effort`). A send without `--meta` leaves no trace of it, and neither does the durable attempt record (`begin_attempt` / `update_attempt`). This includes sends started through `agent.py send`.

Finished behaviour:

- In `skills/chatgpt-app/scripts/ask.py`, every send and reply writes the effort level it verified before the click into its attempt record. It uses `update_attempt(clock, effort=...)` under the key `effort`.
- `--effort keep` records the level that was read, not the word `keep`.
- `inspect_attempt` and `agent.py invocation` show the recorded effort.
- Do not add kept tests.

## Owned paths

- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/outside-check-material-size.md`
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
- `skills/herdr-ops/scripts/outside_check.py`

## Acceptance

`python3 -c 'import os,re,sys,subprocess as s;t=open("skills/chatgpt-app/scripts/ask.py").read();assert re.search(r"update_attempt\(clock,[^)]*effort=",t);e=dict(os.environ);e.pop("CHATGPT_APP_E2E",None);sys.exit(s.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider","skills/chatgpt-app/scripts/tests"],env=e).returncode)'`

## Execution notes

Settled by the session on 2026-10-20 after outside checks in rounds 1-3 asked for opposite behaviour:

- Recording never changes whether a send or reply goes ahead. A `keep` send still never refuses; if no level could be read, it records `effort: null`.
- A failed attempt-record write does not refuse the send, does not exit 7, and does not skip the post-typing cleanup; it is reported on stderr.

Reconciliation a5c767b9b725864da80b1256483af1567e61bdb9 t-ah-20261019-223525 DONE: Landed effort-record-1: every ChatGPT send and reply records its verified effort in the attempt record

## Source text

# Record the reasoning effort of every ChatGPT send

## Scope

The owner said: 「あと、気になったのはchatgptのeffortが確認されていない気がするんだけど.」 and, choosing to record it: 「1,記録は機械的にできそうだ.」

Today `skills/chatgpt-app/scripts/ask.py` sets the effort before each send and reads it again just before the click (`ensure_effort` / `verify_effort`). If the effort is wrong, the send stops with exit 7. The level that was read is written only into the optional `--meta` file (`finish_prompt`, key `effort`). A send without `--meta` leaves no trace of it, and neither does the durable attempt record (`begin_attempt` / `update_attempt`). This includes sends started through `agent.py send`.

Finished behaviour:

- In `skills/chatgpt-app/scripts/ask.py`, every send and reply writes the effort level it verified before the click into its attempt record. It uses `update_attempt(clock, effort=...)` under the key `effort`.
- `--effort keep` records the level that was read, not the word `keep`.
- `inspect_attempt` and `agent.py invocation` show the recorded effort.
- Do not add kept tests.

## Owned paths

## Acceptance

## Execution notes

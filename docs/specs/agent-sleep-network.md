# Agents survive a network drop or machine sleep

## Scope

The owner said: 「あと、wifi接続できないorsleepみたいなケースでagentが落ちてしまうみたいなケースの解決策を考えるをtodoに残しておいて.」 Earlier the owner said: 「私が止めることはない,あるとすればwifiが途切れたかsleepになったくらいだ。私がlaneを止めることは絶対にないと思っていい」

Observed so far (2026-10-18 to 2026-10-19):

- At 15:19:44-49 JST on 2026-10-19 the display turned off and the Mac entered idle sleep on battery; three concurrent ChatGPT outside-check sends on ports 9336-9338 ended within the same second with "CDP socket closed" (`_dev/explore/outside-timeout/report.md`, from `pmset -g log`). The sends go through `skills/chatgpt-app/scripts/ask.py`, called by `skills/herdr-ops/scripts/outside_check.py`.
- A read-only investigation worker stalled for about 10 hours while the network was down (the owner: 「ネット切れてた」); its round machinery kept polling.
- An investigation of failure times found three failures matching a network drop or sleep and two that did not (2026-10-18, summary only; its directory was deleted).
- `skills/herdr-ops/scripts/round.py` treats a lost worker as `died` and allows one counted retry; a second loss is `exhausted`.

Finished behaviour: not settled yet. The work is to find the solution: which agents and calls fail on a network drop or sleep, how each failure shows up today, and what keeps a round, a worker or an outside check from being lost or from spending its retry because of it. The Acceptance stays the placeholder until the owner settles the behaviour.

## Owned paths

- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/controller.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/t-ah-20261013-124717.md`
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
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261019-223110`

## Execution notes

Admitted 2026-10-19 on the owner's word as a row to think about; the controller escalates it as acceptance-missing until its behaviour is settled.

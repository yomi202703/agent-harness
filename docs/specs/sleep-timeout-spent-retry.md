# Worker timeouts during a recorded sleep spent the round's retry

## Scope

On 2026-11-07 the owner said the two exhausted rounds below failed because they moved and the network dropped (「なぜ落ちたかというと私が移動してネットが切れたからです.」), then 「supervisorが定期実行でwifi状況を記録するとかできていればね...」. The session answered that nothing recorded it, then found that `harness/infrastructure/monitor.py` already does; the owner said 「todoに入れて」.

Facts at main `51a63251e` (2026-11-07):

- `harness/config/infrastructure-monitor.plist` runs `monitor.py once` every 60 seconds; `launchctl list` shows `local.agent-harness.infrastructure-monitor` loaded. It writes `~/.local/state/agent-harness/infrastructure/state.json` and `history.jsonl`.
- `history.jsonl` holds sleep intervals for boot B6D91F38-046E-4113-85B3-0B340592AEC6 on 2026-11-06 (UTC): 11:50:09–11:56:35, 11:57:39–13:00:31, 13:01:35–14:36:20, 14:37:23–15:57:44 and 15:58:45–17:08:21.
- `_dev/farm/rounds/182433-1-c3/round-11.json`: first reviewer attempt started 11:47:09, recorded `timeout` ("worker did not report before its deadline"), `failure_event` `TRANSIENT_FAILURE`, `stop_state` `died` at 14:20:54; the retry started 14:21:01 and also timed out; the round ended `exhausted` (`round_retry_exhausted`), escalated as item 0872a355a851ab4ee74d.
- `_dev/farm/rounds/223933-1-c5/round-10.json`: the same, first attempt from 11:39:09, retry from 14:21:03, `exhausted`, item 3e3602cebd7ba76572b4.
- `skills/herdr-ops/scripts/round.py` lines 57–60 name an `infrastructure_hold` stop whose retry spends no counted retry, and `skills/herdr-ops/scripts/_worker_failure.py` reads the monitor. Neither round record names `infrastructure_hold`.
- Failure records: `docs/failures/f-ah-20261107-030343.md` (the session's unchecked "load" cause).

Finished behaviour: not settled yet. Whether a worker timeout overlapping a recorded sleep or outage should stop as `infrastructure_hold`, and what the session or a cause-finding agent reads before answering an exhausted row, is the owner's to decide through an investigation; the Acceptance stays the placeholder until then.

## Owned paths

- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-135301.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261026-021734.md`
- `docs/failures/f-ah-20261026-030330.md`
- `docs/failures/f-ah-20261026-030544.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-130034.md`
- `docs/failures/f-ah-20261026-130149.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-200529.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-030049.md`
- `docs/failures/f-ah-20261027-180736.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261105-125945.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/config/infrastructure-monitor.md`
- `harness/config/infrastructure-monitor.plist`
- `harness/farm/controller.py`
- `harness/infrastructure/monitor.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `tests/test_failure_guards.py`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261107-031413`

## Scope

The owner said: 「herdr で動くagentそれぞれの役割や名前がagent側はわからないという課題がある.これも解決したい」, chose to investigate first (「1」), and after the report said: 「herdr の作業者の名前と役割をどう渡すか.これは後で考えるtodo」

Facts from `_dev/explore/agent-identity/report.md` (2026-10-21, read-only investigation):

- `skills/herdr-ops/scripts/spawn.py` records each agent's name, run id, task id, lane, attempt number and dispatch id in the run ledger and `report.md.identity.json`.
- The brief composed by `skills/herdr-ops/scripts/_common.py` carries the attempt id to every agent, the row id only to round workers (`skills/herdr-ops/scripts/round.py`), and a role sentence only to fixing and read-only reviewers; a round writer gets no role sentence.
- No brief states the agent's name, lane, round or retry. The name is available only through `herdr agent get`, which no brief mentions, and reviewer briefs say not to touch herdr.

Finished behaviour: not settled yet. Which channel carries the identity (the brief header, or a pointer to the identity file or `herdr agent get`) is the owner's to decide later; the Acceptance stays the placeholder until then.

## Owned paths

- `docs/failures/f-ah-20261005-153841.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/farm/controller.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/contract-0.9.0.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_run_state.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_delegation.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/measure.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/pin_check.py`
- `skills/herdr-ops/scripts/review_summary.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261021-142655`

## Source text

# A herdr-started agent knows its own name and role

## Scope

The owner said: 「herdr で動くagentそれぞれの役割や名前がagent側はわからないという課題がある.これも解決したい」, chose to investigate first (「1」), and after the report said: 「herdr の作業者の名前と役割をどう渡すか.これは後で考えるtodo」

Facts from `_dev/explore/agent-identity/report.md` (2026-10-21, read-only investigation):

- `skills/herdr-ops/scripts/spawn.py` records each agent's name, run id, task id, lane, attempt number and dispatch id in the run ledger and `report.md.identity.json`.
- The brief composed by `skills/herdr-ops/scripts/_common.py` carries the attempt id to every agent, the row id only to round workers (`skills/herdr-ops/scripts/round.py`), and a role sentence only to fixing and read-only reviewers; a round writer gets no role sentence.
- No brief states the agent's name, lane, round or retry. The name is available only through `herdr agent get`, which no brief mentions, and reviewer briefs say not to touch herdr.

Finished behaviour: not settled yet. Which channel carries the identity (the brief header, or a pointer to the identity file or `herdr agent get`) is the owner's to decide later; the Acceptance stays the placeholder until then.

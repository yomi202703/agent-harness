# Close an exhausted round's tabs when the controller continues the lane

## Scope

The owner said: 「TODOにして」, after being told why a finished worker tab stayed open.

On 2026-10-20 the tab of round 6 of lane 210908-1 (`_dev/farm/rounds/210908-1/round-6/ledger.json`) stayed open and idle after its ChatGPT outside check failed twice. `skills/herdr-ops/scripts/round.py` closes a round's tabs only when the round completes (its `cleanup` stage) or before a retry. An `exhausted` round keeps them. `continue_lane` in `harness/farm/controller.py` then moves the lane to a new round directory without closing them, so every exhausted round leaves its tabs behind.

Finished, in `harness/farm/controller.py`:
- Before `continue_lane` moves to the new round directory, it closes the tabs of the exhausted round through `self.call` with `skills/herdr-ops/scripts/cleanup.py --created-file <that round's ledger.json>`.
- A failed or missing cleanup does not stop the lane from continuing; the result is logged.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/human-input.jsonl`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/farm/controller.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/read-next-full.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/wait_report.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;sys.path.insert(0,"harness/farm");import controller as C;t=p.Path(tempfile.mkdtemp());c=C.Controller(t);c.directory.mkdir(parents=True);d=t/"rounds/x";(d/"round-6").mkdir(parents=True);(d/"round-6/ledger.json").write_text("{}");(d/"round-6.json").write_text(json.dumps({"round":6,"stop_state":"exhausted","exit_code":2}));seen=[];c.call=lambda a,cwd=None:(seen.append([str(x) for x in a]),s.CompletedProcess(a,0,"{}",""))[1];st={"round_dir":str(d),"offset":0,"continued":False,"flags":[]};c.continue_lane("x",st,6);assert st["continued"] and st["round_dir"]!=str(d);assert any(x.endswith("cleanup.py") for a in seen for x in a) and any(str(d/"round-6/ledger.json") in a for a in seen),seen'`

## Non-goals

Changing when `round.py` closes tabs; closing tabs of rounds that are not exhausted.

## Execution notes

Reconciliation 46a4d8068997d2472898f71f9d0cb02cfd4ce68d t-ah-20261020-042700 DONE: Landed on owner word 取り込み

## Source text

「TODOにして」

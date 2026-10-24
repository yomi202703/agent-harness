# close_lane refuses to abandon a lane whose worker tab is still working

## Scope

The owner said: 「これはProjectsにエラーとして報告しておいて.」 and then 「TODOにして.」, after a live lane was abandoned on 2026-10-20.

On 2026-10-20 the owner ran `harness/farm/close_lane.py 150938-2 --repo ~/harness/agent-harness --abandon` on this session's word. Round 2 of that lane had been started with `skills/herdr-ops/scripts/round.py` outside the controller, so `_dev/farm/controller/150938-2.json` still read waiting. close_lane abandoned six commits, removed the worktree, and only afterwards reported, from `close_herdr_runs` calling `skills/herdr-ops/scripts/scratch.py lane`: "worker tab wBH:tR is working". Failure record: `docs/failures/f-ah-20261020-153702.md`.

Finished:
- `skills/herdr-ops/scripts/scratch.py lane --check-only` reports the lane's working worker tabs and closes or removes nothing.
- `close_lane.py` has `live_worker_tabs(repo, lane, script)`, which runs that check and returns the working tabs it names.
- `close_lane.py LANE --abandon`, with or without `--check-only`, refuses before abandoning, removing or writing anything while `live_worker_tabs` returns a tab, and names each tab.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-153702.md`
- `docs/human-input.jsonl`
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
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/open_lane.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`

## Acceptance

`python3 -c 'import sys,json,subprocess as s,pathlib as p;sys.path.insert(0,"harness/farm");import close_lane as L;h=s.run([sys.executable,"skills/herdr-ops/scripts/scratch.py","lane","--help"],capture_output=True,text=True);assert "--check-only" in h.stdout,h;seen=[];real=s.run;L.subprocess.run=lambda a,*k,**w:(seen.append([str(x) for x in a]),s.CompletedProcess(a,1,json.dumps({"kept":[{"run":"r","reason":"worker tab wX:tY is working"}]}),""))[1] if any(str(x).endswith("scratch.py") for x in a) else real(a,*k,**w);t=L.live_worker_tabs(p.Path("."),"zz-1",p.Path("skills/herdr-ops/scripts/scratch.py").resolve());assert t and "wX:tY" in json.dumps(t),t;assert any("--check-only" in a for a in seen),seen'`

## Non-goals

Changing how a lane closes when no worker tab is working.

## Execution notes

Reconciliation ea967ac3d355b0af56f71b5feb14b0209f681af1 t-ah-20261020-160348 DONE: Landed on owner word 取り込み

## Source text

「これはProjectsにエラーとして報告しておいて.」「TODOにして.」

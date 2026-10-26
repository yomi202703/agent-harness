# Resume an exhausted lane without discarding its work

## Scope

The owner said: 「待つ.テストケースとして使えるね. 2OK」, after being told that lane 210908-1 stopped and that no command could resume it while keeping its work.

On 2026-10-20 a Wi-Fi outage made the reviewer of lane 210908-1 time out twice in round 3 of `_dev/farm/rounds/210908-1-c1`. `skills/herdr-ops/scripts/round.py` marked the round `exhausted`. `harness/farm/controller.py` continues a lane only once (`continue_lane`, guarded by `continued`), so it escalated to the session (item e8fe7fdcb2ea3edf4ca6) with `resume_kind` None, and answering that item does nothing. The only way forward was `close_lane.py --abandon`, which starts the row again from main and drops the lane's commits.

Finished, in `harness/farm/controller.py`:
- When the session answers an escalation of an `exhausted` round with `python3 harness/farm/controller.py answer --id ID --text TEXT`, the driver continues the lane in a new round directory (`<lane>-c2`, `<lane>-c3`, and so on), keeping its branch, worktree and commits, and adds the rounds already spent to `offset`, as `continue_lane` does for the first exhaustion.
- Unanswered, the lane stays waiting, as today.
- After this lands, the session answers item e8fe7fdcb2ea3edf4ca6 and lane 210908-1 continues; Execution notes record the outcome.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/human-input.jsonl`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/controller-exhausted-tabs.md`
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
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/open_lane.py`
- `scripts/todo_v3.py`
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
- `skills/herdr-ops/scripts/worktrees.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);sys.path.insert(0,str(t/"harness/farm"));import controller as C;V=C.V;c=C.Controller(t);c.directory.mkdir(parents=True,exist_ok=True);L=t/"contracts/lanes.jsonl";L.write_text((L.read_text() if L.exists() else "")+json.dumps({"lane":"x","worktree":str(t)})+"\n");row=next(json.loads(l)["id"] for l in (t/"docs/TODO.jsonl").read_text().splitlines() if l.strip() and json.loads(l)["status"]=="open");d=t/"_dev/farm/rounds/x-c1";d.mkdir(parents=True);rec={"round":3,"stop_state":"exhausted","exit_code":2,"error":{"code":"round_retry_exhausted","message":"m"}};(d/"round-3.json").write_text(json.dumps(rec));st={"state":"running","row":row,"base":"HEAD","round_dir":str(d),"offset":6,"continued":True,"flags":[]};c.waiting("x",st,2,rec,d/"round-3.json",{});c.answer(st["input"],"ok");seen=[];c.call=lambda a,cwd=None:(seen.append([str(x) for x in a]),s.CompletedProcess(a,2,"{}",""))[1];c.drive_loop("x",st);assert st["round_dir"]!=str(d) and st["offset"]==9 and any(st["round_dir"] in a for a in seen),(st,seen)'`

## Non-goals

Changing how many times `round.py` retries within a round; deciding which failures are outages (row t-ah-20261020-034625).

## Execution notes

Reconciliation 8c4163f8696f8dfa8026c5913af59d61ea326cd5 t-ah-20261020-120056 DONE: Landed 120056-1 at 369943b25013aba9502b151012198de4c1c57c8a

## Source text

「待つ.テストケースとして使えるね. 2OK」

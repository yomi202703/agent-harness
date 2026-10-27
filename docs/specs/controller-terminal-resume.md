# An answered terminal stop resumes its lane

## Scope

The owner said: 「これはProjectsにエラーとして報告しておいて.」 and then 「TODOにして.」, after a live lane was abandoned on 2026-10-20.

On 2026-10-20 starting round 2 of lane 150938-2 stopped terminal with "outside owned_paths" (escalation c44caac876a6abcc4dac). `waiting` in `harness/farm/controller.py` records such a stop with `resume_kind` None, and `actionable` and `drive_loop` resume only `resume_kind` 12 or 14, so answering the escalation never resumes the lane. After fixing the cause, the session that owned the row ran `skills/herdr-ops/scripts/round.py` by hand outside the controller, and the controller state no longer showed the live round.

Finished:
- After a terminal stop, answering its escalation with `controller.py answer --id ID --text WORDS` resumes the lane: the controller runs the next round in the same round directory, with no recovery flag.
- Escalations of other stops that carry `resume_kind` None today stay as they are.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/human-input.jsonl`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/farm/controller.py`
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
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`

## Acceptance

`python3 -c 'import os,sys,tempfile,subprocess as s,pathlib as p;os.environ.pop("HERDR_ENV",None);t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);sys.path[:0]=["scripts","harness/farm"];import controller as C;c=C.Controller(t);c.directory.mkdir(parents=True,exist_ok=True);st=dict(state="running",row="t-ah-20261020-150938",round_dir=str(t/"rd"),offset=0,continued=False,flags=[]);c.waiting("zz-1",st,2,{"round":2,"stop_state":"terminal","error":{"code":"round_error","message":"x: outside owned_paths"}},t/"rd/round-2.json",{});assert st["state"]=="waiting" and not c.actionable(st),st;c.answer(st["input"],"fixed");assert c.actionable(st),st'`

## Non-goals

Changing what `round.py` treats as terminal.

## Execution notes

Implemented in lane 160338-1. Answered terminal records advance to the next
round in the same round directory without recovery flags, including older null
resume kinds. A LANDING request left pending by a terminal stop
in the round's final cleanup is withdrawn first, so the row is open again. When the owner already answered that LANDING, which cannot be withdrawn, the next round still runs: `round.py` no longer counts a LANDING requested by a terminal-stopped round of the same directory as holding the row out of open when no other owner input is pending. A refusal before that next round is recorded, such as a failed tab cleanup, stays resumable as terminal. Startup refusals without a round record, start-refused
escalations and other null-kind stops stay as they were. The round allocator preserves terminal records while
allowing the next round; terminal classification is unchanged. No kept tests
were added.

The Spec Acceptance failed before the change and passed afterwards. Disposable
checks covered terminal records/refusals, legacy escalation evidence, driver
restart, unchanged nonterminal waits, and the real round allocator. Existing
herdr-ops guards: 69 passed; kept tests remain unchanged.

Reconciliation 68712975cb79699e78212a30103d65d9bd391a24 t-ah-20261020-160338 DONE: Landed 160338-1 at 3fea7272564c0610d02b162523da7c597c2e800e

## Source text

「これはProjectsにエラーとして報告しておいて.」「TODOにして.」

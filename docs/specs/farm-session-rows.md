# Farm rows and their questions belong to the session that admitted them

## Scope

The owner said: 「これはProjectsにエラーとして報告しておいて.」 and then 「TODOにして.」, after two sessions operated the farm in this repository at once on 2026-10-20.

Observed on 2026-10-20 (reported by the session that admitted row t-ah-20261020-150938, and by this session):
- ESCALATION items in `docs/human-input.jsonl` are written by `escalate` in `harness/farm/controller.py` with `recipient: "session"` and no session identity. Both sessions treated every lane's questions as their own and answered the same item (b7aecb133a39636d15df, c44caac876a6abcc4dac).
- `admit` in `scripts/todo_v3.py` triggers `controller.py run`, whose `pass_once` starts every ready row. Lane 150938-1 started within a minute of admission, before its session could check the derived Owned paths, and one session's run also started the other session's row as lane 151422-1.
- Claude Code exports `CLAUDE_CODE_SESSION_ID` to each session's shell.

Finished:
- `admit` records the admitting session's `CLAUDE_CODE_SESSION_ID` on the new row as `session`.
- Every ESCALATION item the controller writes for a row carries that row's `session`.
- `controller.py wait` prints only items whose `session` is the caller's, or that carry none.
- `controller.py answer` refuses an item whose `session` is another session's, and writes nothing.
- A controller pass started in one session does not start a row whose `session` is another session's. Rows without `session` start as today.
- `admit --hold` admits the row without starting it: `ready_rows` does not offer a held row. `python3 scripts/todo_v3.py release --row ROW` clears the hold through the scripted queue write and triggers the controller.
- `docs/specs/todo-v3.md` and `docs/specs/controller.md` name the field, the option and the command.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261001-233739.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261014-163314.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-122804.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/t-ah-20261017-032330.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`

## Acceptance

`python3 -c 'import os,sys,json,tempfile,subprocess as s,pathlib as p;os.environ.pop("HERDR_ENV",None);t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);q=chr(96);(t/"docs/specs/zz.md").write_text("# z\n\n## Scope\n\nChange "+q+"scripts/check.py"+q+".\n\n## Acceptance\n\n"+q+"python3 scripts/check.py"+q+"\n");E=lambda sid:{**os.environ,"CLAUDE_CODE_SESSION_ID":sid};A=lambda *a,sid="A":s.run([sys.executable,str(p.Path("scripts/todo_v3.py").resolve()),*a,"--root",str(t)],cwd=t,env=E(sid),capture_output=True,text=True);v=t/"_dev/explore/zz";v.mkdir(parents=True);(v/"status.json").write_text(json.dumps({"state":"completed"}));r=A("admit","--spec","docs/specs/zz.md","--investigation","zz","--owner-words","x","--why","x","--hold");assert r.returncode==0,r;row=[r for r in map(json.loads,filter(str.strip,(t/"docs/TODO.jsonl").read_text().splitlines())) if r["spec"]=="docs/specs/zz.md"][0];assert row.get("session")=="A",row;sys.path[:0]=["scripts","harness/farm"];import todo_v3 as V,controller as C;assert row["id"] not in [x["id"] for x in V.ready_rows(t)];r=A("release","--row",row["id"]);assert r.returncode==0,r;assert row["id"] in [x["id"] for x in V.ready_rows(t)];os.environ["CLAUDE_CODE_SESSION_ID"]="B";c=C.Controller(t);started=[];c.starting=lambda lane,st:started.append(st["row"]);c.start_check=lambda r:None;c.pass_once();assert row["id"] not in started,started;i=c.escalate(row["id"],"zz-1",["probe"],"probe",{});assert i.get("session")=="A",i;N=lambda sid:s.run([sys.executable,str(p.Path("harness/farm/controller.py").resolve()),"answer","--id",i["id"],"--text","w"],cwd=t,env=E(sid),capture_output=True,text=True);assert N("B").returncode,"answered from session B";r=N("A");assert r.returncode==0,r'`

## Non-goals

Settling how several main sessions share agent-harness in general (row t-ah-20261019-224528).

## Execution notes

On 2026-10-26 the owner abandoned lane 160327-1, whose queue still showed this row waiting on the owner and so could not start another round. Its implementation is kept on branch `keep/160327-1` (282634e5) and can be merged into the next lane instead of being rebuilt.

On 2026-10-26 the owner abandoned lane 160327-2 so that the next lane starts from a main carrying the corrected Acceptance (cae675bb). Its implementation is kept on branch `keep/160327-2` (34fddef5) and can be merged into the next lane instead of being rebuilt. Its last outside check (loop round 5) reported: when session A admits or releases a row while session B's `run` holds the lock, the rerun pass runs under B's session id and skips A's row (harness/farm/controller.py `run` and `pass_once`).

Owned paths re-derived on readmission: Lane 160327-1 was abandoned; re-derive ownership before a new lane opens.

On 2026-10-26 lane 160327-3 carried forward the session and admission-hold
implementation from `keep/160327-2`, adapting it to the current next-step queue
logic. Concurrent `run` requests now retain the triggering session and herdr
environment in atomic request files; the lock holder serves each request under
that context and restores its own environment after success or failure.
Disposable real-process checks reproduced the lost session-A request on the
preserved implementation and passed five handoffs with the new implementation,
including a failed holder pass and an absent session identity. The specified
Acceptance passed. Disposable checks also verified wait filtering, unchanged
files after foreign answers with either answer option, both escalation
recipients, plan filtering and saved-start recovery. Existing failure guards
passed (32 cases). No kept tests were added.

The focused controller/admission guards passed (13 cases). Moving the row
lookup into the saved-start branch also preserved the existing isolated resume
fixtures. The full herdr guard file finished with 62 passes and two failures:
`test_a_launch_herdr_never_registered_is_tracked_sealed_and_closed_by_its_process`
and
`test_a_published_unregistered_launch_ends_both_waits_and_a_corrupt_ledger_is_one_envelope`.
Both failures were reproduced in a disposable clone at the lane's unchanged
base `f835c465`: the first expected a `died` event and the second expected
`stalled_suspect`, but both observed no event. They remain outside this row's
session-routing and admission-hold scope.

Reconciliation a5cb53370e18feaa3589be1fcc712f7d0ef13914 t-ah-20261020-160327 DONE: Landed 160327-3 at 5c268909ec915d7373bcd717617c9a86334ebc7d

## Source text

「これはProjectsにエラーとして報告しておいて.」「TODOにして.」

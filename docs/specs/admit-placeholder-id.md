# admit writes the placeholder Acceptance with the row id it allocates

## Scope

The owner said, after being told how the placeholder named the wrong row: 「それはスクリプトで強制できそうだな.todoにしましょう」

Observed on 2026-10-21 (`docs/failures/f-ah-20261021-153846.md`):

- `scripts/todo_v3.py` admit refuses a spec with no Acceptance unless `--acceptance` is given (`execution_header`, "controller must supply --acceptance for a spec missing its execution check"), and allocates the row id only afterwards (`allocate_id` in `admit`).
- `harness/farm/controller.py` `start_check` treats a row as acceptance-missing only when its Acceptance equals `python3 scripts/todo_v3.py acceptance-missing --row <row id>` exactly.
- A caller who wants the placeholder must therefore guess the id from the clock. The session guessed t-ah-20261021-153820 and admit allocated t-ah-20261021-153821 (df7d122f, fixed by hand in a661570b).

Finished:

- `scripts/todo_v3.py` admit, given a spec with no Acceptance and no `--acceptance`, admits it and writes the placeholder naming the id it allocates for that row, so `start_check` reports acceptance-missing.
- A spec that has an Acceptance, or an admission given `--acceptance`, is admitted as today.
- The Acceptance writes a probe spec `docs/specs/zz-adm.md` only inside a temporary clone.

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
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);n="/".join(["docs","specs","zz-adm.md"]);(t/n).write_text("# z\n\n## Scope\n\nThe owner said: x. Edit README.md.\n");r=s.run([sys.executable,"scripts/todo_v3.py","admit","--spec",n,"--owner-words","x","--why","y"],cwd=t,capture_output=True,text=True);assert r.returncode==0,r.stderr;row=next(json.loads(l) for l in (t/"docs/TODO.jsonl").read_text().splitlines() if l.strip() and json.loads(l)["spec"]==n);sys.path.insert(0,str(t/"harness/farm"));import controller as C;c=C.Controller(t);c.directory.mkdir(parents=True,exist_ok=True);f=c.start_check(row);assert f and f["reason"]=="acceptance-missing",f;print("admit-placeholder: ok")'`

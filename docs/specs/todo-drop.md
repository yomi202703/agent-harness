## Scope

The owner said: 「やめてOK」, approving dropping row t-ah-20261017-022732 after being told that no command drops a single row.

- `scripts/todo_v3.py` has no way to mark one row `dropped` except `reconcile` after a landing. A hand edit of `docs/TODO.jsonl` is refused by the pre-commit queue guard, as intended.
- Finished:
  - `python3 scripts/todo_v3.py drop --row ROW --owner-words WORDS` sets that row's status to `dropped` and its reason to a text containing WORDS verbatim, publishes the queue through the same scripted write `admit` uses, and commits it.
  - It refuses a row that is already `done` or `dropped`, and an empty WORDS.
  - It accepts `--root` like the other commands.
  - `docs/specs/todo-v3.md` names the command.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/human-input.jsonl`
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
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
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
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);rows=lambda:{r["id"]:r for r in (json.loads(l) for l in (t/"docs/TODO.jsonl").read_text().splitlines() if l.strip())};i=next(k for k,v in rows().items() if v["status"]=="open");d=lambda w:s.run([sys.executable,"scripts/todo_v3.py","drop","--root",str(t),"--row",i,"--owner-words",w],capture_output=True,text=True);assert d("").returncode;a=d("やめてOK");assert a.returncode==0,a;r=rows()[i];assert r["status"]=="dropped" and "やめてOK" in r["reason"],r;assert not s.run(["git","-C",str(t),"status","--porcelain","docs/TODO.jsonl"],capture_output=True,text=True).stdout;assert d("やめてOK").returncode;assert "todo_v3.py drop" in p.Path("docs/specs/todo-v3.md").read_text()'`

## Execution notes

Owned paths re-derived on readmission: Owner 「仕様を直してやり直す」: the Acceptance typo is fixed and the row runs again in a new lane (2026-10-25).

Implemented `drop` through the existing queue lock, receipt-backed `publish`,
and queue-only `commit_paths`, with the same commit-failure rollback as `admit`.
The supplied Acceptance passed. Disposable clone checks also passed for `done`,
whitespace-only words, unknown rows, verbatim multiline owner words, and changing
only the selected row's status and reason. Queue validation passed for 71 rows.
No kept tests were added; the lane's queue was not changed.

Reconciliation 3aa3d320480ee4b0f414e1b929c2641f7c89b3ab t-ah-20261020-032005 DONE: Landed on owner word 取り込み

## Source text

# Drop one TODO row on the owner's word

## Scope

The owner said: 「やめてOK」, approving dropping row t-ah-20261017-022732 after being told that no command drops a single row.

- `scripts/todo_v3.py` has no way to mark one row `dropped` except `reconcile` after a landing. A hand edit of `docs/TODO.jsonl` is refused by the pre-commit queue guard, as intended.
- Finished:
  - `python3 scripts/todo_v3.py drop --row ROW --owner-words WORDS` sets that row's status to `dropped` and its reason to a text containing WORDS verbatim, publishes the queue through the same scripted write `admit` uses, and commits it.
  - It refuses a row that is already `done` or `dropped`, and an empty WORDS.
  - It accepts `--root` like the other commands.
  - `docs/specs/todo-v3.md` names the command.

Do not add kept tests.

## Owned paths

- `scripts/todo_v3.py`
- `docs/specs/todo-v3.md`

## Acceptance

## Non-goals

Dropping several rows at once, undoing a drop, and editing other fields.

## Execution notes

## Source text

「やめてOK」

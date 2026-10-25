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

- `docs/human-input.jsonl`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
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
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);rows=lambda:{r["id"]:r for r in (json.loads(l) for l in (t/"docs/TODO.jsonl").read_text().splitlines() if l.strip())};i=next(k for k,v in rows().items() if v["status"]=="open");d=lambda w:s.run([sys.executable,"scripts/todo_v3.py","drop","--root",str(t),"--row",i,"--owner-words",w],capture_output=True,text=True);assert d("").returncode;a=d("やめてOK");assert a.returncode==0,a;r=rows()[i];assert r["status"]=="dropped" and "やめてOK" in r["reason"],r;assert not s.run(["git","-C",str(t),"status","--porcelain","docs/TODO.jsonl"],capture_output=True,text=True).stdout;assert d("やめてOK").returncode;assert "todo_v3.py drop" in p.Path("docs/specs/todo-v3.md").read_text()'`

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

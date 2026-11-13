## Scope

The owner said: 「順番指定のTODOも追加して」, after being told that rows in `docs/TODO.jsonl` have a `depends_on` field but no command can fill it.

On 2026-10-20 three rows split from one draft (t-ah-20261019-223110, t-ah-20261020-034625, t-ah-20261020-034711) had to run in order, and nothing could make the second wait for the first.

Finished, in `scripts/todo_v3.py`:
- `admit` takes `--after ROW`, repeatable, and writes each ROW into the new row's `depends_on`.
- `python3 scripts/todo_v3.py after --row ROW --on OTHER` adds OTHER to an existing unfinished row's `depends_on` through the same scripted queue write `admit` uses, and commits it. It accepts `--root` like the other commands.
- Both refuse an unknown row, a row depending on itself, and a dependency cycle, before writing anything.
- A row whose dependency is not done is not offered by `ready_rows`, as today.
- `docs/specs/todo-v3.md` names the option and the command.

Do not add kept tests.

## Owned paths

- `docs/human-input.jsonl`
- `docs/specs/admit-dropped-paths.md`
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
- `docs/specs/todo-drop.md`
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

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);L=lambda:[json.loads(l) for l in (t/"docs/TODO.jsonl").read_text().splitlines() if l.strip()];o=[r["id"] for r in L() if r["status"]=="open"][:2];a,b=o;A=lambda r,n:s.run([sys.executable,"scripts/todo_v3.py","after","--root",str(t),"--row",r,"--on",n],capture_output=True,text=True);assert A(a,a).returncode;x=A(a,b);assert x.returncode==0,x;assert b in next(r for r in L() if r["id"]==a)["depends_on"];assert A(b,a).returncode;sys.path.insert(0,"scripts");import todo_v3 as V;assert a not in [r["id"] for r in V.ready_rows(t)];assert "--after" in s.run([sys.executable,"scripts/todo_v3.py","admit","--help"],capture_output=True,text=True).stdout'`

## Execution notes

Reconciliation 55d9298792667b6f6b32af2922cc277f21232dd0 t-ah-20261020-040442 DONE: Landed on owner word 取り込み

## Source text

# Set the order of TODO rows

## Scope

The owner said: 「順番指定のTODOも追加して」, after being told that rows in `docs/TODO.jsonl` have a `depends_on` field but no command can fill it.

On 2026-10-20 three rows split from one draft (t-ah-20261019-223110, t-ah-20261020-034625, t-ah-20261020-034711) had to run in order, and nothing could make the second wait for the first.

Finished, in `scripts/todo_v3.py`:
- `admit` takes `--after ROW`, repeatable, and writes each ROW into the new row's `depends_on`.
- `python3 scripts/todo_v3.py after --row ROW --on OTHER` adds OTHER to an existing unfinished row's `depends_on` through the same scripted queue write `admit` uses, and commits it. It accepts `--root` like the other commands.
- Both refuse an unknown row, a row depending on itself, and a dependency cycle, before writing anything.
- A row whose dependency is not done is not offered by `ready_rows`, as today.
- `docs/specs/todo-v3.md` names the option and the command.

Do not add kept tests.

## Owned paths

## Acceptance

## Non-goals

Removing a dependency; ordering rows that are already running.

## Execution notes

## Source text

「順番指定のTODOも追加して」

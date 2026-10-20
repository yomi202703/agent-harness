# start_check does not read a git ref as a missing path

## Scope

The owner said: 「TODO」, after being told why row t-ah-20261014-163314 was escalated.

On 2026-10-20 `start_check` in `harness/farm/controller.py` escalated row t-ah-20261014-163314 as `missing-path` with `"missing": "origin/main"`. Its acceptance runs `git merge-base --is-ancestor f8481bbe origin/main`. `start_check` takes a piece holding `/` as a file name and reports it when no such file is at HEAD; `origin/main` is a git ref that resolves (e2322f9d), not a file. Failure record: `docs/failures/f-ah-20261020-151023.md`.

Finished:
- `start_check` does not report a piece such as `origin/main` that names an existing git ref as a missing path.
- A missing file named in the acceptance, such as `scripts/nope.py`, is still reported as `missing-path`.
- The acceptance writes a probe spec `docs/specs/zz.md` only inside a temporary clone.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/farm/controller.py`
- `scripts/todo_v3.py`

## Acceptance

`python3 -c 'import sys,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);sys.path.insert(0,str(t/"harness/farm"));import controller as C;q=chr(96);c=C.Controller(t);chk=lambda cmd:((t/"docs/specs/zz.md").write_text("# z\n\n## Scope\n\nx\n\n## Owned paths\n\n- "+q+"scripts/check.py"+q+"\n\n## Acceptance\n\n"+q+cmd+q+"\n"),c.start_check({"id":"t-ah-00000000-000000","spec":"docs/specs/zz.md"}))[1];a=chk("git merge-base --is-ancestor HEAD origin/main");assert a is None,a;b=chk("python3 scripts/nope.py");assert b and b["reason"]=="missing-path",b'`

## Non-goals

Changing the other start checks.

## Execution notes

Reconciliation 590f2e8a5ebc1dd053275523b47c56affa97d055 t-ah-20261020-151422 DONE: Landed 151422-1 at b2a42a1ad64d431be44e7110f10faa03e7a459e7

## Source text

「TODO」

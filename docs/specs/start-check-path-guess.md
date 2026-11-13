# start_check does not read a joined expression as a missing path

## Scope

The owner said: 「todoにして」, after being told why row t-ah-20261015-132553 did not start.

On 2026-10-20 `start_check` in `harness/farm/controller.py` escalated row t-ah-20261015-132553 as `missing-path` with `"missing": "c.stdout+c.stderr"`. It splits the acceptance command on whitespace and quotes and takes a piece ending in `.letters` as a file name unless the piece holds one of `; | & < > ( ) { } [ ] * ? ! $ \ =`. `+` is not one of them, so a Python expression joining two attributes was taken as a file name. The session worked around it by parenthesising the expression (commit 5926e97f).

Finished:
- `start_check` does not report a piece such as `c.stdout+c.stderr` as a missing path.
- A missing file named in the acceptance, such as `scripts/nope.py`, is still reported as `missing-path`.
- The acceptance writes a probe spec `docs/specs/zz.md` only inside a temporary clone.

Do not add kept tests.

## Owned paths

- `docs/specs/admit-dropped-paths.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/farm/controller.py`
- `scripts/todo_v3.py`

## Acceptance

`python3 -c 'import sys,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);sys.path.insert(0,str(t/"harness/farm"));import controller as C;q=chr(96);d=chr(34);c=C.Controller(t);chk=lambda cmd:((t/"docs/specs/zz.md").write_text("# z\n\n## Scope\n\nx\n\n## Owned paths\n\n- "+q+"scripts/check.py"+q+"\n\n## Acceptance\n\n"+q+cmd+q+"\n"),c.start_check({"id":"t-ah-00000000-000000","spec":"docs/specs/zz.md"}))[1];a=chk("python3 -c "+d+"import subprocess as s;c=s.run([1]);assert 1 in c.stdout+c.stderr and 1"+d);assert a is None,a;b=chk("python3 scripts/nope.py");assert b and b["reason"]=="missing-path",b'`

## Non-goals

Changing the other start checks.

## Execution notes

Owned paths re-derived on readmission: Re-derive after naming the probe spec in Scope

- `Controller.start_check` skips a token that is a sum of dotted names, so
  `c.stdout+c.stderr` bypasses the missing-path lookup while `missing+file.py`
  and `docs/c++.md` are still looked up.
- The supplied Acceptance passed (exit 0): the joined expression is accepted and
  `scripts/nope.py` still produces `missing-path`.
- Ran Acceptance with `TMPDIR` set to the worker scratch directory. The probe
  `docs/specs/zz.md` exists only in its temporary clone, not in the worktree.
- No kept tests were added.

Reconciliation eb4dbfd14dbe96ddfb542df8b94ee0f2ecb23618 t-ah-20261020-121336 DONE: Landed 121336-1 at f09c4a4ce2c9bf4cbf9cf6106938b07a618c736e

## Source text

「todoにして」

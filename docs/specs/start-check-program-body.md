# start_check does not read an interpreter's `-c` program as paths

## Scope

The owner said: 「確認の仕組みを直す」, after being told that work stopped as `missing-path` was misread by the start check.

`start_check` in `harness/farm/controller.py` splits the whole Acceptance on whitespace and quotes and looks up every path-like piece at HEAD. For an Acceptance of the form `python3 -c '...'` or `bash -c '...'` it therefore reads the program body: paths the program joins onto a temporary directory (`t/"rounds/x"`), the value side of an assignment (`;d=t/`), and string literals (`"MacOS/ChatGPT" in l`). On 2026-10-24 this stopped rows t-ah-20261020-040111, t-ah-20261020-042700, t-ah-20261020-120056, t-ah-20261020-160327, t-ah-20261020-160338, t-ah-20261022-134605, t-ah-20261024-034149, t-ah-20261024-192330 and the blocked t-ah-20261020-043104, although none of those pieces names a file the row needs at HEAD.

Finished:
- When a word of the Acceptance argv is `-c` and an earlier word is an interpreter (`python`, `python3` or another `python` version, `bash`, `sh`, `zsh`, also by full path), the word after `-c` is not looked up as a path.
- Every other argv word is judged as today, including words after the program (`python3 -c '...' scripts/nope.py`) and the `-c` value of a program that is not an interpreter (`git -c x=missing/y.md status`).
- A missing file in the outer argv, such as `python3 scripts/nope.py` or `python3 -m pytest -q tests/zz_nope_test.py`, is still reported as `missing-path`.
- The guarantees of done rows t-ah-20261020-121336 (a joined expression such as `c.stdout+c.stderr` is not a path) and t-ah-20261020-151422 (an existing git ref such as `origin/main` is not a path) still hold, and the `acceptance-missing` placeholder is still detected.
- The acceptance writes a probe spec `docs/specs/zz.md` only inside a temporary clone. Its probe commands name pieces that are absent at HEAD on purpose: `rounds/zz-x.json`, `zz/MacOS/App`, `zz-none/x.txt`, `zz-none/y.md`, `scripts/nope.py` and `tests/zz_nope_test.py`. They are named here so the start check lets this row start before the change lands.

Rows t-ah-20261017-022732 and t-ah-20261015-182507 stay stopped: their Acceptance runs `python3 -m pytest` on test files that test sunset f92a0c8f deleted, so the file really is absent.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/farm/controller.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`

## Acceptance

`python3 -c 'import sys,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);sys.path[:0]=["scripts","harness/farm"];import controller as C;q=chr(96);d=chr(34);e=chr(39);c=C.Controller(t);chk=lambda cmd:((t/"docs/specs/zz.md").write_text("# z\n\n## Scope\n\nx\n\n## Owned paths\n\n- "+q+"scripts/check.py"+q+"\n\n## Acceptance\n\n"+q+cmd+q+"\n"),c.start_check({"id":"t-ah-00000000-000000","spec":"docs/specs/zz.md"}))[1];R=lambda cmd:(chk(cmd) or {}).get("reason");ok=["python3 -c "+e+"import pathlib as p;t=p.Path(1);(t/"+d+"rounds/zz-x.json"+d+").write_text(1);L=t/;a="+d+"zz/MacOS/App"+d+" in 1"+e,"python3 -c "+d+"import json;d=t/;print(1)"+d,"bash -c "+e+"cat zz-none/x.txt"+e,"git merge-base --is-ancestor HEAD origin/main"];bad=["python3 scripts/nope.py","python3 -c "+e+"print(1)"+e+" scripts/nope.py","python3 -m pytest -q tests/zz_nope_test.py","git -c x=zz-none/y.md status"];r=[R(x) for x in ok]+[R(x) for x in bad]+[R("python3 scripts/todo_v3.py acceptance"+"-missing --row t-ah-00000000-000000")];assert r==[None]*len(ok)+["missing-path"]*len(bad)+["acceptance-missing"],r'`

## Non-goals

Changing the other start checks, the Acceptance of any row, or the state of any escalation.

## Execution notes

Reconciliation 180473464507f80865038c252fed403bbf6cf3ed t-ah-20261025-154856 DONE: Landed on owner word 取り込み


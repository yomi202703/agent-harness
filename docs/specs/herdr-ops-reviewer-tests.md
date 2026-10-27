# herdr-ops: the fixing reviewer decides a bug finding by running a test

## Scope

### The owner's words (2026-10-24, verbatim)

The session asked, as the owner's own question, which the session confirmed:
「指摘が正しいかどうかを自分で考えない、そのテストを走らせてやってみる.を徹底させるということか？」

The session listed open points (findings hard to make a test of, such as docs
against behaviour; keep or discard the tests; the same method for the
reviewer's own search). The owner:
「指摘には2種類ある。specとの食い違い、または bug.　前者は多分間違っているという指摘が正しいんじゃないか？後者は検証しないとわからない」

On whether to keep the tests, the owner:
「テストについてはリファくたーでの決定を参考にしよう。どうしたんだっけ？なんか,本物を拾えたものだけ残すみたいな感じだったっけ？」
The session answered from d-ah-20261014-133351 and `_dev/plan/test-reset-design.md`
R-c and its guard table.

The session asked: 「残っているのは「自分で探すときも、不具合については同じやり方を求めるか」の1つです。」
The owner:
「現在仕様を調整しましたか？していない場合はしてみてください.
自分で探す場合も、同じやり方を求めます」

The session listed six open points of its first Spec (spec defaults): 1 the
reviewer tells the kinds apart by whether the finding cites Spec or contract
text; 2 a misquoting mismatch finding is still taken as correct; 3 a wrong
closure is checked by shape only; 4 fixed or left-unfixed bugs need not name a
test; 5 no exception for bugs hard to test; 6 keeping a test that caught a
real defect is optional, not required. The owner:
「残すの必須でいいと思うけど,なんで？　それ以外はOK」

The session explained why the first Spec made keeping optional
(d-ah-20261014-133351 permits it and does not require it; the Owned paths
limit it) and, as its opinion, that requiring it grows suites in long lanes.
The owner:
「でも思うのは、並列を可能にしたらそのうざったい長さのtestもそこまで気にならなくなるのでは？と感じたんだよね.もちろん今後も残し続ける、というのは微妙かもしれないがそのlaneを閉じるまでは残す、はありかもしれない、」

The session asked:
1. 「残したテストを、あとの回でも毎回走らせますか。」 (for example, a test
   that caught a real defect in round 12 is run by every later fixing
   reviewer to check the earlier fix still holds)
2. 「lane を閉じたあと、テストは main に入れますか。」 A. 全部捨てる。 B. 今の決定どおり、条件を満たすもの（本物を捕まえ、証拠があり、触ってよいファイルの範囲の中にあるもの）は、main に残してもよい。

The owner: 「1はい 2B」

The owner's remark on running tests in parallel is a thought, not a
requirement; this Spec does not change how tests run.

### Behaviour

Today the fixing reviewer brief (`FIXING_REVIEWER` in
`skills/herdr-ops/scripts/_common.py`) tells the reviewer to "run only the
checks the task names" and to close a handed item as wrong with a one-line
reason; a reason alone is enough, so a finding can be closed as wrong by
reasoning without running anything. After this change:

1. **Spec mismatch.** A finding that says the code disagrees with the Spec or
   an existing contract (a decision unit, SKILL.md or a reference file that
   states a contract) is a `spec mismatch`. The fixing reviewer takes it as
   correct and fixes it, without a test. It does not close a spec mismatch as
   wrong.
2. **Bug.** A finding that claims a bug (a failure: a crash, a wrong result, a
   lost or corrupted state) is decided by writing a test that reproduces the
   claimed failure and running it, not by reasoning:
   - the test fails: the bug is real; the reviewer fixes it and reruns the test
     until it passes;
   - the test passes: the reviewer closes the item as wrong, with the test and
     its result as the reason.
   The brief's "run only the checks the task names" is amended so the reviewer
   also runs the tests it writes for this and the kept tests of point 6.
3. **Own search.** The same method applies to a bug the fixing reviewer finds
   in its own search of the changed sites: it fixes a suspected bug only after
   a test reproducing it fails, and it neither fixes nor reports one whose
   test passes.
4. **Where tests live.** The reviewer writes these tests under `_dev/explore/`
   in the lane worktree, which git ignores. A test whose run showed the
   finding wrong is not kept.
5. **A test that caught a real defect is kept, until the lane closes.** A test
   that failed before the fix is kept (required) under
   `_dev/explore/kept-tests/` in the lane worktree, as a `test_*.py` file,
   until the lane closes. The reviewer does not delete or weaken a kept test.
   That fixed location is written in the fixing reviewer brief, so every later
   fixing reviewer of the lane is told where the kept tests are.
6. **Every later fixing reviewer runs every kept test.** Before its verdict,
   when `_dev/explore/kept-tests/` holds a test, the fixing reviewer runs
   `python3 -m pytest -q -p no:cacheprovider _dev/explore/kept-tests`. A
   failing kept test is a finding to fix: the reviewer fixes it and reruns
   until every kept test passes, or reports it as a finding when its fix is
   outside the row's requirements.
7. **At lane close.** A kept test reaches main only as before
   (d-ah-20261014-133351): as a regression guard that caught a real defect,
   valid RED before the fix and GREEN after, with its line in the skill's
   `EVIDENCE.jsonl`, and only within the Spec's Owned paths; such a guard is a
   tracked file committed on the lane branch. Any other kept test goes with
   the worktree when the lane closes and its worktree is removed.

The closure line of a wrong bug finding has this shape:

`closed: R:I wrong: test <path> passed: <one-line reason>`

where `<path>` starts with `_dev/explore/`. `skills/herdr-ops/scripts/review_summary.py`
admits a `wrong` closure only in that shape and returns the admitted item with
a `test` field holding the path. A `wrong` closure without it (a reason alone,
a path outside `_dev/explore/`, or a result other than `passed`) is listed in
`rejected_closures` and the item stays open, as any other closure it cannot
admit. The other dispositions (fixed, already resolved, out of scope) keep
their current shape. The fixing reviewer brief's closure instruction shows the
wrong shape.

The brief names the two kinds with the words `spec mismatch` and `bug`, and
says `without a test` for the first, `_dev/explore/` and `EVIDENCE.jsonl` for
where the tests live and how one reaches main, `own search` for point 3,
`_dev/explore/kept-tests/` and `until the lane closes` for point 5, the
pytest command above and `a failing kept test is a finding to fix` for point
6, and `goes with the worktree` and `reaches main only as a regression guard`
for point 7.

### Files

These files state the reviewer's duty and the closure shape, and change to
say points 1 to 7 and the wrong shape:

- `skills/herdr-ops/scripts/_common.py` (`FIXING_REVIEWER` and the closure
  instruction in `compose_reviewer_brief`; the read-only reviewer brief is
  unchanged);
- `skills/herdr-ops/scripts/review_summary.py` (the wrong-closure check and its
  docstring);
- `skills/herdr-ops/SKILL.md` (the paragraph on handed items and closures);
- `skills/herdr-ops/reference/ops/readers-writers.md` and
  `skills/herdr-ops/reference/ops/recipe-writer.md` (the closure paragraphs);
- `skills/herdr-ops/scripts/tests/test_guards.py`
  (`test_closed_handed_items_do_not_reach_the_next_round` closes a `wrong`
  item with a reason alone; it uses the new shape) and its line in
  `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`.

`round.py` persists `closed_items` as `review_summary.py` returns them and is
not changed. No lane, round or ignore file changes; the section Observations
below gives the reasons.

Done when points 1 to 7 and the wrong shape hold and the acceptance passes.

## Owned paths

- `docs/failures/f-ah-20261005-153842.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-010012.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261024-015334.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/farm/controller.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/operations.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-full.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_run_state.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/measure.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/pin_check.py`
- `skills/herdr-ops/scripts/review_summary.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`

## Acceptance

`python3 -c 'import os,re,sys,json,shutil,atexit,tempfile,subprocess as s,pathlib as p;r=p.Path.cwd();d=p.Path(tempfile.mkdtemp());atexit.register(shutil.rmtree,d,True);b=d/"bin";b.mkdir();L=d/"herdr.log";h=b/"herdr";h.write_text("#!/bin/sh\necho \"$@\" >> "+str(L)+"\nexit 1\n");h.chmod(0o755);E=dict(os.environ,PATH=str(b)+os.pathsep+os.environ["PATH"],HERDR_ENV="1",HERDR_WORKSPACE_ID="zz",HERDR_OPS_TRACE=str(d/"t.jsonl"),HERDR_OPS_RUNS_ROOT=str(d/"runs"));P=d/"prior.json";P.write_text(json.dumps([{"id":"1:"+str(i),"finding":"- [minor] a.py:"+str(i)+" x."} for i in range(1,9)]));x="_dev/explore/zz/t_1_1.py";R=d/"r.md";R.write_text("verdict: ok\nchecks: none named\nclosed: 1:1 wrong: test "+x+" passed: the claimed crash does not occur.\nclosed: 1:2 wrong: spawn.py writes now_iso with +00:00, so nothing breaks.\nclosed: 1:3 wrong: test tests/t.py passed: x.\nclosed: 1:4 wrong: test _dev/explore/zz/t.py failed: x.\nclosed: 1:5 fixed: x.\nclosed: 1:6 already resolved: x.\nclosed: 1:7 out of scope: x.\n");o=s.run([sys.executable,str(r/"skills/herdr-ops/scripts/review_summary.py"),"--report",str(R),"--prior-findings",str(P)],env=E,capture_output=True,text=True,cwd=d);v=json.loads(o.stdout)["result"];c={i["id"]:i for i in v["closed_items"]};assert c.get("1:1",{}).get("test")==x and c["1:1"]["disposition"]=="wrong","a wrong closure carrying its passing test under _dev/explore/ is not admitted with its test";assert v["rejected_closures"]==[4,5,6],("a wrong closure by reasoning alone, with a test outside _dev/explore/ or with a failing result was admitted",v);assert [c.get(k,{}).get("disposition") for k in ("1:5","1:6","1:7")]==["fixed","already resolved","out of scope"],"the other dispositions changed";assert not L.exists(),"herdr was called";sys.path.insert(0,str(r/"skills/herdr-ops/scripts"));import _common as C;n=lambda t:" ".join(t.split()).lower();B=n(C.compose_reviewer_brief(str(d/"rep.md"),"TASK","base","branch",prior_findings=[],fixing=True));O=n(C.compose_reviewer_brief(str(d/"rep.md"),"TASK","base","branch"));assert "spec mismatch" in B and "without a test" in B,"point 1: the brief does not say a spec mismatch is fixed without a test";assert "bug" in B and "wrong: test <path> passed" in B and "run only the checks the task names." not in B,"point 2: the brief does not decide a bug by a test, show the wrong closure shape, or still limits runs to the named checks";assert "own search" in B,"point 3: the brief does not apply the method to the reviewer s own search";assert "_dev/explore/" in B and "its line in evidence.jsonl" in B and "regression guard" in B,"point 4: the brief does not place tests under _dev/explore/ or keep only regression guards with an EVIDENCE line";assert "caught a real defect: keep it under _dev/explore/kept-tests/" in B and "until the lane closes" in B and "do not delete or weaken a kept test" in B,"point 5: the brief does not require keeping a test that caught a real defect under _dev/explore/kept-tests/ until the lane closes";assert "python3 -m pytest -q -p no:cacheprovider _dev/explore/kept-tests" in B and "every kept test" in B and "a failing kept test is a finding to fix" in B,"point 6: the brief does not have every fixing reviewer run all kept tests and fix a failing one";assert "goes with the worktree" in B and "reaches main only as a regression guard" in B,"point 7: the brief does not say a kept test goes with the worktree at lane close unless it reaches main as a regression guard";assert s.run(["git","-C",str(r),"check-ignore","-q","_dev/explore/kept-tests/test_x.py"]).returncode==0,"point 7: a kept test under _dev/explore/kept-tests/ is not ignored by git, so it would dirty the worktree or be committed";assert "spec mismatch" not in O and "kept-tests" not in O,"the read-only reviewer brief changed";D=[n((r/f).read_text()) for f in ("skills/herdr-ops/SKILL.md","skills/herdr-ops/reference/ops/readers-writers.md","skills/herdr-ops/reference/ops/recipe-writer.md")];assert all("spec mismatch" in t and "without a test" in t and "wrong: test <path> passed" in t and "_dev/explore/" in t and "own search" in t and "_dev/explore/kept-tests/" in t and "until the lane closes" in t and "finding to fix" in t and "goes with the worktree" in t and "reaches main only as a regression guard" in t for t in D),"SKILL.md or a reference file does not state the two kinds, the wrong shape, the test location, the own search, keeping until the lane closes, running kept tests and the close";t=s.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider",str(r/"skills/herdr-ops/scripts/tests")],env=E,capture_output=True,text=True);assert t.returncode==0,t.stdout[-2000:];assert not L.exists(),"herdr was called";print("reviewer-tests: ok")'`

The command works in the current tree and writes only to a temporary
directory. A fake herdr that logs its arguments and exits 1 heads PATH;
no controller, agent or terminal tab is started. It runs review_summary.py
as a process on a report closing seven of eight handed items and fails when a wrong
closure naming test _dev/explore/... passed is not admitted with its test
field; when a wrong closure by reasoning alone, with a test outside
_dev/explore/ or with a result other than passed is admitted; or when a
fixed, already resolved or out of scope closure is no longer admitted. It
composes the fixing reviewer brief in-process and fails when it does not say
spec mismatch and without a test (point 1); when it does not say bug or
the wrong shape, or still ends the run limit at "run only the checks the task
names." (point 2); when it does not say own search (point 3); when it does
not say _dev/explore/, its line in EVIDENCE.jsonl and regression guard
(point 4 and 7); when it does not require keeping a test that caught a real
defect under _dev/explore/kept-tests/ until the lane closes without deleting
or weakening it (point 5); when it does not name the pytest command over
_dev/explore/kept-tests, every kept test and a failing kept test as a
finding to fix (point 6); when it does not say a kept test goes with the
worktree and reaches main only as a regression guard (point 7); when git
does not ignore a file under _dev/explore/kept-tests/ (point 7); and when the
read-only reviewer brief says spec mismatch or kept-tests. It fails when
SKILL.md, readers-writers.md or recipe-writer.md, whitespace collapsed and
case ignored, does not say spec mismatch, without a test, the wrong shape,
_dev/explore/, own search, _dev/explore/kept-tests/, until the lane closes,
finding to fix, goes with the worktree and reaches main only as a regression
guard; when the skill's guard suite fails; or when the fake herdr was called.

## Non-goals

- The outside check prompt and the read-only reviewer brief. Labelling a
  finding's kind before it reaches the fixing reviewer.
- `review_summary.py` or `round.py` checking that the named test file exists,
  rerunning it, running the kept tests, or judging whether a test reproduces
  the claimed failure.
- Running tests in parallel.
- Changing `close_lane.py`, `round.py` or `.gitignore`.
- New permanent tests beyond updating the existing closure guard.

## Observations: why no lane or round code changes (at 758ee667)

- The lane worktree's `.gitignore` holds `/_dev/explore/`, so a kept test
  under `_dev/explore/kept-tests/` is never staged by a path commit and does
  not show in `git status --porcelain`.
- `skills/herdr-ops/scripts/round.py` judges the worktree clean with
  `git status --porcelain` (`clean_before_check` and `clean`), which omits
  ignored files, so a kept test does not make a round's worktree dirty. Round
  cleanup closes only that round's tabs, never the worktree; `cleanup.py`
  never touches a worktree; the writer and the reviewer of every round of a
  lane run in the same `--worktree`. So ignored files survive from round to
  round.
- `skills/herdr-ops/scripts/_worktree.py` links into a worktree only `data`,
  `.env`, `.venv` and `node_modules` (`LINKED`), not `_dev/`, so
  `_dev/explore/kept-tests/` is a real directory of that worktree, not a link
  into the main checkout.
- `harness/farm/close_lane.py` checks for uncommitted changes with
  `git status --porcelain --untracked-files=all`, which omits ignored files,
  then runs `git worktree remove`. A disposable probe (git 2.50.1) showed an
  ignored file leaves both status forms empty, and `git worktree remove`
  without `--force` succeeds and deletes it.

This section is kept outside Scope so that the files it names are not
derived as Owned paths; none of them changes.

## Open questions

### Settled by 「それ以外はOK」

- The reviewer tells the kinds apart: a finding that cites a Spec or contract
  passage the code disagrees with is a spec mismatch; any other claim of a
  failure is a bug. The reviewer decides; nothing checks it.
- A spec-mismatch finding that misquotes or misreads the Spec is still taken
  as correct and cannot be closed wrong.
- `review_summary.py` checks a wrong closure by shape only: the test path
  under `_dev/explore/` and `passed`; nothing proves the test ran.
- A fixed bug, or a bug left unfixed (outside the requirements, or needing the
  owner), need not name its test in the report.
- A bug claim that cannot be turned into a test (wording, timing, a race, a
  live service) gets no exception; it stays open unless fixed or closed by
  another disposition.

### Still open

The owner's words do not settle these. Each is stated with what this Spec does
until the owner answers.

1. When a kept test fails and the reviewer cannot fix it within the row, which
   label does its finding carry, if any (`left_behind`, `introduced`,
   `moved`)? This Spec: a plain finding; it names no label.
2. May a later fixing reviewer delete or change a kept test that turns out to
   be wrong, for example after a Spec change? This Spec: no; it does not
   delete or weaken one, and reports the conflict as a finding.
3. Should the report show that the kept tests ran (for example a token on the
   `checks:` line), or should `round.py` run them itself? This Spec: neither;
   nothing checks that the reviewer ran them.
4. A kept test must be a pytest `test_*.py` file. Is that enough, or must a
   bug in a shell script or a doc also be kept in another form? This Spec:
   pytest only.
5. A lane in a repository whose `.gitignore` does not ignore `_dev/explore/`
   would see kept tests as untracked, dirty files. This Spec covers only
   repositories that ignore it, as this one does.

## Execution notes

Reconciliation a71e7d15c062f9625bf0d706caa02d7bee7b64e1 t-ah-20261024-034149 DONE: Landed 034149-1 at 7b1c6b6a8d77b94bdc17698445e9b13dd2d3bcb8


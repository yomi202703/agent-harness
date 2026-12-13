# forbidden-stop

## Aim

A lane whose branch carries a change its round refuses (a path in the
contract's `forbidden_paths`, or a Spec edit outside Execution notes) stops
at every round before any worker runs. No answer to its ESCALATION item
can move it, but the item says the answer starts the next round. The aim is
that a change a worker makes and the round refuses is caught and undone
within the round. A stop that still comes at a round's start is told as
needing the lane branch corrected, naming what was found, and not as
something an answer resolves. Row
t-ah-25e678a0ecbf3df9b20059be18350058; failures f-ah-20261130-170454 and
f-ah-20261203-141229. The owner, 2026-12-13, in investigation no-failure:
「OK」.

## Scope

1. The round runs the check that `todo_v3.validate_lane` makes at its
   start also after the writer's turn and after the reviewer's turn. The
   check covers paths in `forbidden_paths`, and Spec edits outside
   Execution notes. What it finds after the writer is told to the reviewer
   with each path and the lane commits that touch it. The reviewer is told
   to restore each path with `git --literal-pathspecs restore --source=BASE --staged
   --worktree -- PATH`, BASE being the base the check used, and to commit the result
   as an ordinary commit on the current branch. The command restores a
   path that exists at BASE and removes a path the lane added. For the
   Spec, the content at the admitted or last amended commit is restored
   with the lane's Execution notes kept. The reviewer is told not to revert
   the named commits, since one of them can be a merge of main. This is how
   `writer_scan_text` hands on the publication scan's findings. The owner,
   2026-12-14, agreeing to catch it within the round: 「はい」. The owner,
   2026-12-14, agreeing that the reviewer, not the writer who made the
   change, undoes it: 「はい。良いと思います。」 The owner, 2026-12-14, on the review's six findings: 「はい、全部直して」. The owner, 2026-12-14, on the third review's two findings: 「はい」.

2. What the check still finds after the reviewer's turn is handed to the
   next round as a finding, with each path and the lane commits that touch
   it. The publication scan's findings after the reviewer are handed on the
   same way (`round.py` `acceptance_run`). As with those findings, a
   round with such a finding skips acceptance and does not pass, whatever
   the reviewer reports. The finding goes on to the next round. The owner,
   2026-12-14, on ChatGPT's point that a round must not pass while the
   change remains: 「はい」. At that round's start,
   `validate_lane` does not stop the round when everything it finds is
   already among the findings handed to it. A found path counts as handed
   only when both its path and its git object at head (or its absence)
   match those recorded in the handed finding. A path whose content
   changed since is a new finding and stops the round. The owner,
   2026-12-14, on ChatGPT's point that matching by path alone lets a later
   change to the same path through: 「はい」. That round's reviewer receives
   them through `handed_items`, as it receives every handed finding, and
   restores the paths as item 1 says. A round after a loop's first round
   runs only the reviewer unless the writer runs again (`round.py` line
   1018). The owner, 2026-12-14: 「はい」. The owner, 2026-12-14, on the review's six findings: 「はい、全部直して」.

3. When `validate_lane` stops a round for something not handed to it as a
   finding, whether at a new round's start or on the resume of a stopped
   round (`main` calls `assignment` again, and `run` rebuilds each brief
   through `task_text`), the round refuses with its own code, not
   `round_error`. The Supervisor's item for that stop names each path and
   the lane commits in base..head that touch it. It says that the lane
   branch's content fails the check, and that no answer moves the lane
   until the branch no longer carries what was found. It says to find out
   why the branch carries it and correct the branch. The item drops the
   sentence that the answer starts the next round and that its workers are
   told the stop and the answer. How the branch is corrected is left to
   whoever answers. An answer given while the branch still carries what
   was found meets the same stop again, as a new item. The owner,
   2026-12-14, on the stop being told as a call to find the cause rather
   than the farm restoring the paths: 「じゃあ文章を削るだけでいいんじゃない
   の？…原因を調査しろみたいなerror文であるべきなのかな。で解決が失敗したら
   mainはそれが違ったと認識できるはずだし」, then 「はい」. The owner, 2026-12-14, on the review's six findings: 「はい、全部直して」.

4. The check collects every path that fails before it reports, instead of
   stopping at the first, so items 1 to 3 name each failing path. The lane
   commits that touch a path are listed with `git --literal-pathspecs log
   --full-history base..head -- PATH`. Without `--full-history`, git's default history
   simplification can leave out commits on the far side of a merge of
   main. The owner, 2026-12-14, on the review's six findings: 「はい、全部直して」. Both
   git commands of items 1 and 4 run with `--literal-pathspecs`, so a path
   holding `*`, `?` or `[` is taken as written and not as a pattern. The
   owner, 2026-12-14, on the fourth review's finding: 「はい」.

5. When the stop of item 3 comes on the resume of a round stopped at a
   question, the item carries what resumes that round. Answering it once
   the branch is corrected resumes the stopped round, as `--resume` does
   for an answered question, and does not start a new round. Today such a
   refusal's item has `resume` None, so `farm.py` `resume` starts a new
   round through `next_round`. The stopped round's record still holds
   `stop_state` needs_decision, because `assignment` refuses before `drive`
   touches it, so the new round is refused as `round_incomplete`
   (`round.py` lines 993-995) at every answer. An answer given while
   the branch still fails meets the same stop again. The new item carries
   the same resume of the same stopped round, however many times this
   happens. The answer that resumes it keeps the stopped round's answer to
   its worker's original question, and the item's answer does not take
   its place. The owner, 2026-12-14, on ChatGPT's point about repeated
   refusals on resume: 「はい」. The owner, 2026-12-14, on the second review's finding: 「はい」.

## Verification

- Test: In a throwaway repository with a lane open, the writer commits a
  change to a path in the contract's `forbidden_paths`. The reviewer's task
  names that path and the commit. After the reviewer undoes it, the round
  ends without a stop. The reviewer restores the path's content rather
  than reverting the commit. (Scope 1)
- Test: As the first test, but the writer adds a new file under a path
  in `forbidden_paths`. The reviewer is told the restore command, and
  after its commit the file no longer exists on the lane branch. (Scope 1)
  The owner, 2026-12-14, on the third review's two findings: 「はい」.
- Test: As the first test, but the reviewer leaves the change in place. The round
  hands it to the next round as a finding. The next round's start does not
  stop, and that round's reviewer is handed it and restores the path.
  (Scope 2)
- Test: A commit that touches a path in `forbidden_paths` is put on the
  lane branch outside any round, and a round is started. The round refuses
  with its own code. The Supervisor's item names the path and the commit,
  says that no answer moves the lane until the branch is corrected and to
  find the cause. It does not say that the answer starts the next round.
  (Scope 3) The owner, 2026-12-14, on these three tests: 「はい」.
- Test: A writer commits a change to a path in `forbidden_paths` and then
  stops with a question. When the round resumes after the answer, the
  round refuses with the code of Scope 3, and its item says what Scope 3
  says. The path is then restored on the lane branch and the item is
  answered. The stopped round resumes and goes on past the stop, with no
  `round_incomplete` refusal. (Scope 3, Scope 5)
- Test: As above, but the first answer is given before the branch is
  corrected. A new item comes for the same stop. The path is then
  restored and the new item is answered. The stopped round resumes, and
  its worker is told the answer to its original question. (Scope 5) The owner, 2026-12-14, on the second review's finding: 「はい」.
- Test: The lane branch carries changes to two paths in `forbidden_paths`,
  one of them made in a commit on the far side of a merge of main into the
  lane. The item names both paths and that commit. (Scope 4) The owner, 2026-12-14, on the review's six findings: 「はい、全部直して」.
- Test: As the test where the reviewer leaves the change in place, but
  after the finding is handed, another
  commit changes the same path again before the next round starts. That
  round's start stops with the code of Scope 3. (Scope 2)
- Test: The reviewer commits a change to a path in `forbidden_paths` and
  reports the round as passed. The round runs no acceptance, does not
  pass, and hands the path to the next round. (Scope 2)
- Test: The writer commits a change to the lane's Spec both outside and
  inside Execution notes. The reviewer is told to restore the Spec. After
  its commit, the Spec outside Execution notes equals the admitted or last
  amended Spec, and the writer's change inside Execution notes remains.
  (Scope 1)
- Test: The writer changes only the Spec's Execution notes. No check
  after the writer's or the reviewer's turn finds anything, and the round
  is not stopped. (Scope 1) The owner, 2026-12-14, on these two Spec
  tests, from ChatGPT's review: 「はい」.

## Preconditions

Read on 2026-12-14 against agent-harness main 56fb30f80.

- `harness/workers/scripts/round.py` `main` calls `assignment` (line 1073),
  which calls `todo_v3.validate_lane` (line 159) before any worker runs.
  On the resume of a round stopped at a question, `main` calls
  `assignment` again at line 1073 before `drive`. A writer's refused
  commit made before its question is then refused there, before `run`
  starts, as `round_error`, and the round's record is left at
  `stop_state` needs_decision. `run` also calls it through `task_text`
  while building each brief (line 468), but that call is not reached in
  this case. No check runs after a worker's turn. The only other caller of `scope.check_scope` is
  `harness/farm/integrate.py` at landing. A worker that commits a refused
  change in a round is not told. The next round, or the resumed one,
  refuses.
- `scripts/todo_v3.py` `validate_lane` (lines 920-970) takes the net diff
  `git diff --name-only base..head`. When the lane has merged main, base
  moves to the merge base. Paths that are not the lane's own are checked
  in turn, and the first that fails raises `V3Error` (lines 961-970), so
  only one path is named. The Spec path fails unless it equals the admitted or amended
  Spec outside Execution notes. Other paths are checked against the
  contract's `forbidden_paths`. A path fails no longer once the net diff no
  longer touches it, whether by revert or by a merge that takes main's
  version.
- The resulting `V3Error` is a `ValueError`, so `round.py` line 1090 emits it
  as `round_error`, exit 2, stop_state terminal. `harness/supervisor/farm.py`
  `waiting_item` (lines 1004-1045) turns it into an item with condition
  `["refusal", "round_error"]` and `resume` None. It appends "the answer
  starts its next round in the same round directory, and that round's
  workers are told this stop and the answer", which does not hold for this
  stop.
- `harness/git-guard/git` allows `revert`, `commit` and `merge` in any linked
  worktree. Its refusal text says other work is committed in a lane or
  investigation worktree "by the session started there".
- Lane 104611-1: the worker asked (item 20261203-135920, key
  `contract-cite`) whether it might edit `contracts/chatgpt-cont-1.toml`,
  saying that "this lane may not edit contracts/**". The main session
  allowed it. The worker committed acc946df9. The next round refused with
  `contracts/chatgpt-cont-1.toml: touches forbidden_paths` (item
  20261203-141120). The lane moved after the owner merged main into
  lane/104611-1 (6f6d144fe), taking main's deletion of the file
  (915f05384). That was a hand merge, not a revert (answer
  20261203-141313).
- Lane 010535-1 in MSprimary: a worker's Spec edit outside Execution notes
  (4d3896b). The lane moved after the owner ran `git revert 4d3896b` on
  lane/010535-1 by hand.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- The farm does not restore or revert the lane branch itself. How a branch
  stopped at a round's start is corrected is left to whoever answers.
- The text of items for other stops before any worker runs (other causes
  of `round_error`) is not changed here, though `farm.py` `waiting_item`
  gives them the same sentence that the answer starts the next round. No
  idea row is made for it. The owner, 2026-12-14, on both: 「はい。 2まあ
  これはideaにする必要ないや」.

## Execution notes

- Done in `scripts/todo_v3.py`, `harness/workers/scripts/round.py` and `harness/supervisor/farm.py`. `todo_v3.lane_check` collects every failing path with its git object at head and its commits (`git --literal-pathspecs log --full-history base..head -- PATH`); `validate_lane(..., handed=)` raises `LaneBranchRefused` for what is not handed. `round.py` `assignment` turns that into the refusal code `lane_branch_refused` (the found paths ride in `error.found`), reads handed (path, object) pairs from the unclosed `lane-branch` items of the round directory, and `task_text` passes its `previous`. The check runs after the writer's turn (told to the reviewer next to `writer_scan_text`) and after the reviewer's turn (items of source `lane-branch` with `path` and `object`; such a round skips acceptance like the publication scan does). `farm.py` `waiting_item` drops the "answer starts its next round" sentence for this code, and on a refusal of a `--resume` run gives the item `resume` = `resume-round`; `resume` then runs `--resume` again and records no answer of its own.
- Measured on git 2.50.1: `git --literal-pathspecs restore --source=BASE --staged --worktree -- PATH` removes a path the lane added and restores one that exists at BASE, as Scope 1 says.
- Not settled by the Spec: a reviewer told to restore a path that stops with a question before restoring it. On the resume, the path is not among the findings handed from an earlier round, so Scope 3 refuses it with the same stop and the resume item. Left as the Spec words it.
- Tests are in `tests/test_forbidden_stop.py`. `tests/test_leak_early.py` `lane_of` gained the keyword parameters `forbidden` and `files`, with defaults that leave its tests as they were.

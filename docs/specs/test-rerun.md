# test-rerun

## Aim

A lane whose round passed review and acceptance lands without running the
full test suite again on code it has already passed on.

Owner's words, 2026-12-12, waiting for lane 1cdbac68-1 to land:
「おっそいな」, 「おわんねーじゃん」, 「違う絶対に終わらないぞこれ」; told that
the full suite ran again at the landing after acceptance had passed it,
「ideaにして」, then 「始めるか」.

The owner's words in this investigation, 2026-12-12:

- 「1a」 to dropping run 2 and keeping run 3 as a landing's one full run
  (item 1).
- To running the 2-second publication scan before the tests, and to
  leaving out the round's restart from review, the mutation tests' weight
  and running the suite in parallel: 「a」 (a former item 2, since left to
  leak-early; Non-goals).
- To the bare check's four findings (the scan of the lane's history, what
  only the PR commit holds, the `local` route's merge check, the fixture
  with no row) and the fixes proposed: 「ok、その3つ直して」 (item 1, the
  former item 2, Verification).
- Investigation landing-recheck was merged into this one on the owner's
  `/inv merge landing-recheck` (its draft held no Spec text). Its brief
  read a second landing run "at about 21:28 after records PRs moved main";
  the commits' times show the two landing runs were reconcile's and
  `run_common_check`'s within one `publish_ready`, and nothing reruns the
  suite because main moved.
- To leaving the early publication scan to investigation leak-early (its
  items 1 and 2): 「ok、item 2はleak-earlyに任せて外して」.

Read and measured on 2026-12-12 (agent-harness main 841d1b7fc; times JST;
lane 1cdbac68-1's round records under `_dev/farm/rounds/1cdbac68-1/`, and
the times its commits were written, read from the mtimes of their loose
objects):

- Round 6, after the reviewer's result at 20:52:
  - 20:52 to 21:06:48: acceptance (`round.py` `acceptance`, running
    `todo_v3.py acceptance --row`): ruff, `check_test_evidence.py`, and
    `pytest -q -p no:cacheprovider -rs tests`, "517 passed, 2 skipped in
    826.90s".
  - 21:06:48 to 21:19:31: the lane tests of investigation remain-skill
    (`lane_stage.end_of_round` -> `tested` -> `lane_tests.run`), 13 tests,
    two of them mutation tests of about 8.5 min a run (owner's amendment
    755097c5d at 22:17).
  - 21:19:31: `check_candidate` writes "Merge lane 1cdbac68-1"
    (`build_candidate`, `git merge-tree` only, no test run).
  - 21:19:31 to 21:34:11: full suite run 2. `record_commit` calls
    `spec.finish` -> `todo_v3.reconcile` with outcome DONE, which calls
    `run_acceptance` (`scripts/todo_v3.py` line 1109): the command of the
    tree's `.agent-harness-check`, in a detached tree of the judged head
    with main's newer record files and `docs/specs` written over it. Seen
    as pid 14189.
  - 21:34:11: the records commit "farm: records of lane 1cdbac68-1 at
    6f431aeed" is written.
  - 21:34:11 to 21:49:46: full suite run 3. `record_commit` calls
    `run_common_check` (`harness/farm/integrate.py` line 1455): the command
    of main's `.agent-harness-check`, in a tree of the records commit, whose
    only parent is the judged head (not merged with main). Seen as pid
    57104.
  - 21:49:46 to 21:49:50: `build_candidate`, the PR head, then
    `publication_scan`, which failed in about 2 s; the round stopped.
- Round 5 took the same path: acceptance written 19:53:52, "Merge lane"
  20:06:56, records commit 20:21:35, "Merge lane" 20:35:44, the scan's stop
  20:35:48. Each stop was answered by a new round from `wait_reviewer`:
  review, acceptance and lane tests again.
- The scan reads the PR commit alone: `_publish_ready` writes it with
  `commit-tree` from the tree of main merged with the records commit and
  main as its only parent (`integrate.py` line 1531), so the lane's own
  commits are not scanned and are never pushed (docs/specs/git-hooks.md).
  That commit also holds the lane's input items and answers, which
  `record_commit` copies in (`lane_input_files`), and the PR's title and
  body as its message. Round 5's PR commit 91b33c92f held the home path in
  `tests/EVIDENCE.jsonl`, a file of the lane; round 6's, 121a399a1, only in
  `docs/human-input/answers/20261212-203619.json`, the answer to round 5's
  stop, recorded at 20:36, before round 6's acceptance
  (f-ah-20261212-215121, f-ah-20261212-224515).
- Outside the record files (`records.ALL_DIRS`) and `docs/specs`, the trees
  of runs 1, 2 and 3 hold the same files: the judged head's. agent-harness
  has no `.github/workflows`, so the hosted PR runs no further check.
- The suite of run 3 against a records commit not merged with main is what
  the owner chose on 2026-12-04 (d-ah-20261204-235358): rejected was "run
  the common check again on the result of merging with the current main,
  as the local route does". The `local` route alone runs
  `check_merge_candidate` on the lane merged with main.
- Run 2 comes from `reconcile`, written 2026-10-16 (d9490510a) when a row
  was reconciled by hand; run 3 from `record_commit`'s own check, there
  since docs/specs/farm-any-repo.md item 5 ("`record_commit` runs the same
  command") and moved into `run_common_check` on 2026-11-20 (fb07d25a7).
- Of the round records of all 119 lanes under `_dev/farm/rounds/`, two
  rounds stopped at landing, rounds 5 and 6 of 1cdbac68-1, both at the
  publication scan; none holds a failure of run 2 or run 3.
- Several tests read record files of the repository (among them
  `tests/test_decisions_json.py` and `tests/test_failures_json.py`), so
  runs 2 and 3 are the only suite runs that see main's newer records beside
  the lane's code.
- The suite runs in one process: pytest-xdist is not installed
  (`harness/requirements.txt` pins pytest 9.1.0), and d-ah-20261009-144302
  chose to make suites faster before running them in parallel.

## Scope

1. **A landing does not run the row's acceptance again.** When
   `record_commit` reconciles the lane's row as DONE, `todo_v3.reconcile`
   does not run `run_acceptance`: the round's record already holds
   acceptance passed at the judged head, which `_publish_ready` requires
   before it goes on. `run_common_check` on the records commit stays and,
   in a repository whose `.agent-harness.json` names a hosting service, is
   the one full run of a landing; in a repository of service `local`,
   `check_merge_candidate` on the lane merged with main also still runs.
   `todo_v3.py reconcile` run outside a farm landing still runs acceptance
   before DONE.

## Verification

- Test: item 1, end to end: a hosted landing as `tests/test_test_kinds.py` builds one
  (a lane, a bare remote as `origin`), but with the lane bound to a v3 row:
  the contract names the row, the row is in `docs/rows/` and its Spec in
  `docs/specs/`, so `record_commit` reconciles it. The
  `.agent-harness-check` on main and on the lane appends one line to a file
  outside the repository. `_publish_ready` with a round record holding
  acceptance passed at the judged head opens the PR and leaves exactly one
  line in that file, written from the records commit's tree, and the row is
  `done` in the records commit. `todo_v3.py reconcile --outcome DONE` run by
  hand at the judged head writes one line and marks the row done; with a
  check that exits 1 it refuses and the row stays open.

## Preconditions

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

- A property test and mutation testing of item 1: item 1 states no rule
  over a kind of input beyond the cases its end-to-end test runs, and the
  owner cut the mutation tests of lane 1cdbac68-1 for their time
  (755097c5d).

- Scanning for a private home path before the long checks: investigation
  leak-early takes it up (its items 1 and 2), on the owner's word
  「ok、item 2はleak-earlyに任せて外して」.
- A round stopped at landing starting again from review: an answer to such
  a stop changes the lane's commits, so they are reviewed again.
- The time of the lane tests' mutation tests: the owner cut them from
  lane 1cdbac68-1 (755097c5d).
- Running the suite in parallel (d-ah-20261009-144302: make suites faster
  first).

## Execution notes

- Item 1 is in 1f6d7ef55: `todo_v3.reconcile` takes `accepted`, which only `spec.finish` (called from `record_commit`) passes. The CLI `reconcile` is unchanged.
- The guard in `tests/test_test_kinds.py` wrote two check lines per landing on the unchanged source and writes one with the change. No Spec premise turned out wrong.
- A landing now runs main's `.agent-harness-check` only; a lane's own change to that command is run by the round's acceptance.

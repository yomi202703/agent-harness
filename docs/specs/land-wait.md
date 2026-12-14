# land-wait

## Aim

A lane of agent-harness takes long to land after its tests have passed
(owner, 2026-12-14, looking at the lane list in the herdr sidebar:
「ここら辺、テストが通ってからが遅いのがすごく気になるな」). This work cuts the
time from the acceptance passing at a lane's judged head to the lane's PR
being opened.

Measured 2026-12-14 on lane aa6f3ae2-1 (inv-model), from its round files,
the inv-model exploration directory and the Supervisor's step 6544:

| JST | what |
| --- | --- |
| 15:03 → 15:40:59 | acceptance (`todo_v3.py acceptance`): ruff, `check_test_evidence.py` and `pytest tests`; 1411 passed in 2228 s |
| 15:41:03 | round 1 stops with `lane_stop` kind `lane-tests`: "the round is ready; make the lane tests" |
| 15:47 → 15:57 | the kept agent of inv-model writes `_dev/explore/inv-model/lane-tests/` (common.py 15:48, tests.json 15:57) |
| → 16:02:45 | the lane tests run: 10 of 10 passed |
| 16:02:55 | the Supervisor launches step 6544, `round.py --go-on` |
| 16:03 → 16:08 | publication scan (leak scan), passed |
| 16:09 → 17:03 | `record_commit` (`harness/farm/integrate.py`) runs the repository's common check (`.agent-harness-check`: ruff, `check_test_evidence.py`, `pytest tests`) a second time, on the records commit |
| 17:03:01 | PR #1140 opened; merged at 17:03:39 |

The 21 minutes from 15:41 to 16:02 were not idle: the request for lane
tests reached the kept agent, which wrote them from 15:47 to 15:57, and
they ran until 16:02:45. By the current rule lane tests are made only once
the round is ready (`kept.INTO_LINE`, d-ah-20261203-224914). Making them
earlier can take off the wait before the agent starts and its writing;
their run stays.

The records commit is the judged head with only the record directories
(`records.ALL_DIRS`) and `docs/specs/` changed. Its common check is the
second whole run of the suite on code the acceptance already passed. From
each landed lane's `docs/lanes/closed/` time (written by `registry.close`
inside `record_commit`, before the records commit is made and checked) to
its PR's creation on GitHub, which also holds building the candidate, the
publication scan, the push and opening the PR, over the 21 lane PRs from
#1022 (2026-12-11) to #1138 (2026-12-14): median 17.9 min, least 9.7, most
53.4; 25.1 to 53.4 min for the six lanes landed on 2026-12-13
from 23:22 and on 2026-12-14. From PR creation to merge took under one
minute for 21 of the 28 lane PRs.

The suite slows with what else runs: at 16:46 five whole `pytest tests`
runs were going at once (the trials of pr-close and inv-timeout, the
ui-tune worktree, the records checks of aa6f3ae2-1 and 0984d373-1) on 10
cores with a load average of 26; the acceptance of lane 38a37069-1 took
1550 s in round 1 (02:57) and 3096 s in round 2 (16:18). A whole run uses
about 1260 to 1560 CPU seconds (d-ah-20261213-182457,
d-ah-20261214-122429). Nothing limits how many run at once.

What the second run guards: the acceptance runs the check line of the
lane's own `.agent-harness-check` (`todo_v3.check_command(root)`), which a
lane may change (its contract forbids only `contracts/**` and
`registry.toml`), while `run_common_check` takes the line from main's
(`main_check_command`), so that a lane that weakens its own check is still
judged by main's (docs/specs/test-kinds.md Scope item 2, owner 2026-12-11).
When the lane leaves that line as main holds it, the two runs run the
same command, but not on the same files. The records commit's tree is a
fresh detached worktree of tracked files, holding also main's record files
newer than the lane's base, written over it by `record_commit`. The
acceptance runs in the lane's own worktree (`round.py` `acceptance`),
whose cleanness `worktree_clean` checks with `git status --porcelain`,
which lists no ignored file (git-status documentation: ignored files are
shown only with `--ignored`), so files `.gitignore` names (`.hypothesis/`,
`/data/`, `/.venv/`, `node_modules/`, `.leak-denylist`,
`local_defaults.json`) may lie beside the code it tests. In a repository
of service `github` the records commit's run is today the only run of the
suite on a fresh checkout before the PR; in one of service `local`,
`check_merge_candidate` also runs on one (review of this Spec,
2026-12-14).

docs/specs/test-rerun.md (adopted 2026-12-12, d-ah-20261212-225341) kept
this run as a landing's one full run (owner: 「1a」), because "several tests
read record files of the repository (among them
`tests/test_decisions_json.py` and `tests/test_failures_json.py`), so runs
2 and 3 are the only suite runs that see main's newer records beside the
lane's code". Both tests test-rerun named build their records in a
temporary repository. On 2026-12-14 in the trial worktree, a file that is
not valid JSON was put into each of the record directories and
`docs/specs/` (a broken `.md` beside it there), and the whole of `tests/`
ran: the only failures were the two a former draft of Scope item 1 made.
A search of `tests/` found no path built from the repository's root into
those directories. This shows no test failing on such a file; it does not
show that no test reads one record file of the repository by name. Of the four PR-readiness stops recorded as items
(docs/human-input and the farm's record store), none was the records
commit's check: a failed push, a failed acceptance, a refused `gh api`
call and a failed leak scan.

## Repository

~/harness/agent-harness

## Scope

1. Records-commit check. `record_commit` in `harness/farm/integrate.py`
   takes from `_publish_ready` the check line of the round's acceptance,
   given only when the acceptance record says it ran on a fresh checkout
   (item 3: `fresh` true and `check_line` set). It runs `run_common_check`
   on the records commit unless that line is given and equals the line
   `main_check_command` reads from the main the records commit is built on;
   when they are equal it runs no check of the repository and goes on to
   the PR. An acceptance record without `fresh`, as every record written
   before this work, keeps today's run. This holds for every service, since
   `_publish_ready` calls `record_commit` for each; in a repository of
   service `local`, `check_merge_candidate` on the lane merged with main is
   unchanged.
   - What is dropped is not only a repeat: the records commit's tree also
     holds the records `record_commit` writes and main's record files newer
     than the lane's base, beside the lane's code, and no full run sees
     that tree any more when the lines are equal (Aim).
   - This changes docs/specs/test-rerun.md Scope item 1 in part: the run on
     the records commit is no longer a hosted landing's one full run when
     the lines are equal; its dropping of the acceptance inside `reconcile`
     stands.
   - `tests/test_test_kinds.py::test_a_hosted_landing_runs_the_full_check_once_and_a_reconcile_by_hand_still_runs_acceptance`
     and `tests/test_leak_early.py::test_a_landing_scans_what_it_will_publish_before_it_tests_and_reads_no_history`
     stay as they are: their round records carry no `fresh`, so the check
     still runs there. A former draft, which compared the lines without
     the acceptance record, failed both (trial-check-0001.log). With
     items 1–3 as written here, the full check passes with no kept test
     changed: 1402 passed, 3 skipped (trial-check-0004.log).
   (owner, 2026-12-14: 「recordsコミットでテストする必要あるのか？」, then
   「OK.」 to dropping the run where it repeats the acceptance, and 「OK.」 to
   taking the line from the acceptance record)
2. Lane tests made from the adoption. The message `lane_agent.py` sends
   the kept agent when its lane opens also asks it to make the lane tests
   now, from the Spec's `Verification`, in the form and on the grounds the
   request for lane tests states (`kept.what_to_do` for `kept.TESTS`,
   `kept.TESTS_ASK`), and, once `tests.json` holds them all, to run
   `scripts/investigate.py lane-tests --name NAME --made`. That command
   checks `tests.json` with `lane_tests.load` and refuses with the problems
   it finds; otherwise, under the lane's kept lock, it sets `tests` from
   `none` to `made` and marks the tests as made early (`early` true), and
   when `tests` is not `none` it changes nothing and says the state. The
   lane tests are not run against the work at that time.
   - The state `tests` is `made` after `--made`, and also, as today, once
     a round runs the lane tests after the agent answered the request for
     them, or after an amendment (`tested`, `go_on`).
   - `end_of_round`, when it read `none`, asks for the lane tests only if
     `tests` is still `none` under the same lock `--made` takes; when
     `--made` came first it runs the lane tests at once (`tested`).
   - What no longer stops for the agent is the first request for lane
     tests alone. The stops for a correction of the Spec, for the owner's
     look and for a failed lane test the reviewer returned stay.
   - When lane tests made early fail on their first run, the lane stops
     for the agent with the request for lane tests and the results, and
     `early` is cleared: the agent sorts each failure, a test that assumed
     the work wrongly is corrected and a real bug stays; failures of later
     runs go to the fixing reviewer as today.
     (owner, 2026-12-14: 「3a」)
   - `kept.INTO_LINE` no longer says that no lane test is made before the
     request for lane tests comes.
   - This changes docs/specs/keep-investigate.md item 3 in part ("The
     agent changes them only while the lane is stopped at an item"): from
     the lane's opening until it runs `--made`, the agent writes the lane
     tests while the lane runs; after `--made` it changes them only while
     the lane is stopped at an item, as before.
   (owner, 2026-12-14: 「2aだな。 adoptあとに対応する感じか」, then
   「指摘1と3も直して」 to naming this change)
3. Acceptance on a fresh checkout. `acceptance` in
   `harness/workers/scripts/round.py` runs the acceptance command in a
   fresh detached worktree of the judged head, in place of the lane's
   worktree.
   - The worktree is made under a new temporary directory whose name
     begins `farm-acceptance-`. Its path is written to the file
     `acceptance-tree` in the lane's round directory (`--round-dir`,
     which holds `round.lock`) before it is added.
     When it is still listed after removal, the round is refused as a
     transient failure.
   - The main checkout's gitignored inputs are linked into it with
     `_worktree.link_untracked`, as docs/specs/worktree-env.md items 1–2
     link them into the lane's worktree and as `narrow_path.py` and
     `investigation_trial.py` link them into their fresh trees. So the
     acceptance sees what the lane's worktree sees but the lane's own
     untracked and ignored files. `run_common_check` and
     `check_merge_candidate` stay without links, as today.
     (owner, 2026-12-14: 「1a」, to the review's finding that tests which
     need those inputs would skip or fail there)
   - A worktree left by a killed run is removed by the lane's next
     acceptance: before it adds its own, it reads `acceptance-tree`, and
     when the path written there is listed or present it runs `git
     worktree remove --force --force` on it, deletes its temporary
     directory and runs `git worktree prune`. `git worktree prune` alone
     does not drop it, since git prunes only entries whose directory is
     missing; and a `git worktree add` killed before it ends leaves the
     entry locked with the reason `initializing`, which a single `--force`
     refuses to remove and `prune` skips even with the directory gone, as
     `narrow_path.remove_directories` already removes with `--force
     --force` (both checked on 2026-12-14 with git 2.50.1 in a scratch
     repository). The acceptance's own removal after its run uses the same
     `--force --force`.
     (owner, 2026-12-14: 「おk」, to the review's finding on the locked
     entry) A lane's acceptance
     runs only under its `round.lock`, so no other acceptance of the lane
     uses that path meanwhile; an acceptance of another lane is never
     touched. A lane that runs no further acceptance keeps the leftover.
     (owner, 2026-12-14: 「2a」)
   - The acceptance record gains `fresh` (true) and `check_line`, the
     first non-empty line of that worktree's `.agent-harness-check`
     (`todo_v3.check_command`).
   - `clean` is also false when the fresh worktree, after the run, has a
     change `git status --porcelain` lists or a HEAD other than the judged
     head.
   - `judged_commit`, `clean_before_check` and the refusal when the lane's
     head moves during the run are unchanged.
   (owner, 2026-12-14: 「受け入れ確認はきれいなワークツリーで」, to the
   review's finding that dropping the records commit's run drops the only
   fresh-checkout run)

## Verification

- Test: End to end, records commit: in a repository the farm drives with
  service `github` and a stand-in remote, a lane whose round is done with
  a passed acceptance recorded with `fresh` and its check line reaches an
  open PR through `publish_ready`, and the log of the commands run shows
  no run of main's check line in `record_commit`; the same lane with its
  `.agent-harness-check` line changed to another passing line shows main's
  line run once there; with main's line made to fail, that lane stops
  before the PR with `the check ... fails at`; and a record without
  `fresh` shows main's line run once, as today.
- Test: A property over the check lines: for generated acceptance records
  (with and without `fresh`, with and without `check_line`) and
  `.agent-harness-check` contents at main (absent, empty lines before the
  command, the same line, a different line), `record_commit` runs main's
  check exactly when the record lacks `fresh` or `check_line`, or the line
  differs from main's first non-empty line (`COMMON_CHECK` for an absent
  file).
- Test: End to end, lane tests: an investigation adopted into a lane gets
  the opened message asking for the lane tests; `investigate.py lane-tests
  --made` with a well-formed `tests.json` sets the state to `made` and
  with a broken one refuses and leaves `none`; a round that then becomes
  ready runs the lane tests with no `lane_stop` of kind `lane-tests`; a
  round ready while the state is `none` stops with it as today; and when
  the early tests fail on their first run the lane stops with kind
  `lane-tests` and opens no item for the writer, while after the agent's
  answer a failure opens one.
- Test: The order of `--made` and the end of a round: with a hook that
  holds `end_of_round` between reading the state and asking, `--made` run
  at that point is not lost, in either order the two are released: the
  round either runs the lane tests or, when it asked first, `--made`
  reports the state `asked` and leaves it.
- Test: End to end, fresh acceptance: a lane whose worktree holds an
  ignored file that its test needs and that the repository's link list
  does not match, at a judged head whose tracked files lack it, fails its
  round's acceptance through `round.py`; with the file tracked it passes
  and the record holds `fresh` and the check line; a test that reads a
  file under the main checkout's ignored `data/` passes there; after
  either run no `farm-acceptance-` worktree is in `git worktree list`; a
  run killed after `acceptance-tree` is written and its worktree added
  leaves that worktree, and so does one killed inside `git worktree add`
  with its entry locked `initializing`, and in each case the lane's next
  acceptance leaves none in the list or on disk, while a `farm-acceptance-` worktree another lane holds
  stays; an acceptance command that changes a tracked file records
  `clean` false; and the lane's worktree is unchanged.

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

- How many whole runs of the suite go at once on this machine, and making
  the suite itself faster (owner, 2026-12-14: 「3同時実行に関してはここでは扱わない」).
- Testing the judged head merged with the main it lands on, which no path
  of a `github` repository does today.

## Execution notes

Done in the commits `90635db1d` and the one after it on `lane/00feaa72-1`, and the one that holds this note.

- Item 1: `integrate.accepted_line(record)` gives the acceptance record's `check_line` only when `fresh` is true;
  `_publish_ready` passes it to `record_commit(..., accepted)`, which skips `run_common_check` when it equals
  `main_check_command(repo, main)`. A record without `fresh` or `check_line` keeps the run.
- Item 2: `kept.tests_form` holds the text of the request for lane tests that `kept.what_to_do` and the opened
  message (`kept.tests_now`, sent by `lane_agent.opened`) share. `lane_agent.tests_made` is
  `investigate.py lane-tests --made`; `lane_stage.stop` takes the already held kept lock (`held`), so
  `end_of_round` decides `none` and asks under the lock `--made` takes. `tested` clears `early` when it starts the
  first run and stops for the agent when that run fails. `kept.create` writes `early` false.
- Item 3: `round.fresh_acceptance` runs the acceptance command in a worktree under `farm-acceptance-*`, linked with
  `_worktree.link_untracked`; `round.remove_acceptance_tree` removes it with `--force --force` and prunes. The
  `clean` check of the fresh worktree is a plain `git status --porcelain` and a HEAD compare, without the
  `_dev/farm/` exclusion the lane worktree's check has.
- Round 2 merged main at `c897331e9`. Since test-prune, main keeps no test whose ground is a Spec, and its checker
  refuses a `contract` line or an import from a test module that a lane adds. The guards this lane had added in
  `tests/test_land_wait.py` were all `contract`, so they were removed with their lines. The Verification is left
  to the lane tests. Since comment-gate, `check_command` and `main_check_command` both end with the comment gate,
  so `check_line` holds it too and the two still compare equal when the lane keeps main's line. The docstrings
  this lane had added were removed because the gate refuses them.
- Not changed: `docs/specs/test-rerun.md` and `docs/specs/keep-investigate.md`, whose items the Scope changes in
  part; they stay as the adopted texts they are.
- Run while working: `ruff check` with the gate's rules, `tests/test_land_wait.py`, `test_leak_early.py`,
  `test_test_kinds.py`, `test_forbidden_stop.py`, `test_kept_wait_item.py`, `test_review_rethink.py`,
  `test_investigation.py`, `test_session_carry.py`, `test_closed_lanes.py`, `test_run_leftovers.py`: all passed.
  Two process tests of `test_run_leftovers.py` each failed once at a load average above 30 and passed on a rerun
  alone, so they are timing-bound, not changed by this work. The whole suite is the farm gate's run.
- The round 1 acceptance at `68f3e2475` failed 4 tests of `test_run_leftovers.py` (load average above 40). In a fresh
  `farm-acceptance-` worktree of that commit with main's inputs linked, the same tests passed: 5 passed. Main
  deleted that file in test-prune. After the merge, the repository check line passed (38 passed), and so did the
  comment gate.

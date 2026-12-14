# test-prune

## Aim

The repository check of agent-harness runs only the tests that reproduce a
defect someone found, and no lane can add a test whose only ground is a
Spec. The Spec-grounded tests now on main are deleted, and the path by which
lanes keep adding them is closed.

## Repository

~/harness/agent-harness

## Scope

The owner's words:

- 2026-12-14: 「でなんでtests/はこんなにも数が多いんだ。基本全部使い捨てだったはずだが」
  (why does tests/ hold so many; they were all meant to be disposable).
- 2026-12-14, on what this covers: 「削除、も対象にしましょう」 (deleting the
  tests already on main is part of this, not only stopping new ones).
- 2026-12-14, offered deleting the `contract` tests and keeping the
  `finding` ones (M5), a lane keeping from then on only the reproduction of
  a defect it found: chose that, over deleting every test or deleting all
  now and keeping later findings.
- 2026-12-14, told of the open lanes changing `tests/` (M7): this work lands
  when it is ready, and a lane landing after it drops its own Spec-grounded
  tests and resolves its conflicts, rather than this work waiting for them.
- 2026-12-14, after a bare check and an outside review by ChatGPT:
  「全部おすすめで」 (each recommended option). The refusal of `contract`
  lines holds in every repository whose check runs this checker (M9), and
  sonylife/demo's lines are later work (Non-goals). Helpers move out of test
  modules (M6b). No program checks a `finding` line's text; the worker's
  rules and the review stand against a Spec-grounded test labelled
  `finding`. Then: 「failureはすでに廃止したものです」, so a `finding` line
  cites no failure record (d-ah-20261213-193546 retired them).
- 2026-12-14, after a bare check found that deleting the `contract` tests
  also ends the tree-wide checks some of them ran (M10): 「おすすめで」, that
  is, the repository check runs those checks itself, rather than running
  the whole route of `scripts/check.py` or adding none. To the same check's
  other finding, that behaviour without a test is unguarded, the trade-off
  stands as d-ah-20261203-224916 chose it.
- 2026-12-14, after a bare check found that a landing judges a lane by the
  checker in the lane's own tree (M7a), that `contract` tests also check
  the repository's tree inline, and that pytest's `importlib` mode cannot
  import helpers from a test directory: 「全部おすすめで」. The check line
  runs the checker of the main checkout. The inline checks are not kept
  (Non-goals). `tests/` and `harness/workers/scripts/tests` stay in
  pytest's default import mode, and `harness/leak-check/tests` in the
  `importlib` mode it is run in (M3).
- 2026-12-14: 「これ、先にテストの削除だけはnarrowpathでやるべきだ。一生終わらない」
  (the deletion goes first, by the narrow path; otherwise this never ends).
  Told that the open lanes' tests import modules the deletion removes
  (M7), so that a lane landing after the deletion alone would break main:
  「ok」 to N1, N2 and N3 reaching main by the narrow path, the rest staying
  for the lane.
- 2026-12-14, after a bare check found that with N2 and N3 every lane opened
  before N1 would be refused at its landing for the `contract` lines it
  holds from main (M7a): 「おk」 to N3 refusing only the `contract` lines the
  judged tree added since its merge base with main, and to the trial being
  run again for it (M12, M12a).
- 2026-12-15, after a bare check found that a lane opened before N1 that
  adds a `finding` test importing from a test module what N1 moves or
  removes passes its landing and breaks main once merged (M7a):
  「おすすめで、test モジュールからの import も拒否して」 (N3 also refuses an
  import from a test module that the merge base did not hold).
- 2026-12-15, after a bare check found that `harness/leak-check/tests` is
  already run in pytest's `importlib` mode and that `README.md` gives two
  test files N1 removes as the Supervisor's acceptance (M13): 「おすすめで」,
  that is, the Spec says which suites stay in the default mode, and N1
  removes that paragraph of `README.md`.

What is there today, measured on 2026-12-14 on main at 9a8805504 unless a
line says otherwise:

- M1: decisions in force. d-ah-20261108-054540 deleted every kept test whose
  `ground` was `contract`; r-ah-20261205-005925 keeps of it that tests
  grounded on a Spec are not kept on main. d-ah-20261203-224916: a lane test
  never reaches main. d-ah-20261114-035219: a test leaves only by a change
  naming its removal, its line moving from `EVIDENCE.jsonl` to
  `DELETED.jsonl`. The one such ledger is `tests/DELETED.jsonl`; it holds
  432 lines, 140 of them removals from suites under `skills/` and
  `harness/`.
- M2: `tests/` holds 76 files with tests, 510 tests in all, and 10 other
  modules. `tests/EVIDENCE.jsonl` holds 476 lines with `ground` `contract`
  and 34 with `finding`; every test has a line. 65 files hold only
  `contract` tests.
- M3: the other suites `scripts/check_test_evidence.py` reads:
  `harness/workers/scripts/tests` 24 tests (9 `contract`, 15 `finding`),
  `harness/leak-check/tests` 2 tests (1 each), `skills/chatgpt-app/scripts/tests`
  none. The repository check runs only `tests/`; `scripts/check.py` runs
  `harness/workers/scripts/tests`. `harness/leak-check/tests/run_all.sh`
  runs `test_guards.py` with `--import-mode=importlib`; that suite imports
  from no other test module.
- M4: how Spec-grounded tests keep reaching main. The lane worker's rules
  (`SCOPE_RULE` and `SPEC_SCOPE_RULE` in `harness/workers/scripts/_common.py`)
  say "add a permanent test only as a guard tied to an owner-approved
  guarantee or an accepted real defect, with RED/GREEN evidence in
  EVIDENCE.jsonl"; an approved Spec is read as such a guarantee.
  `scripts/record_evidence.py`, the tool that writes an evidence line, writes
  only `"ground": "contract"`. `scripts/check_test_evidence.py` accepts both
  grounds. 28 test files reached main from lanes from 2026-12-10 to
  2026-12-14 (measured at b0149bb4c), their lines citing "Owner-approved
  docs/specs/... Scope item N".
- M5: the 34 `finding` tests in `tests/` each cite a defect a lane's review
  found before the lane landed (review rounds, outside findings, a lane test
  failure); none cites a failure met on main.
- M6: the repository check (Ruff, `check_test_evidence.py`, then
  `pytest tests/`, one after another; the comment gate is added to it, at
  `check_command` of `scripts/todo_v3.py`) took 50 min 20 s for lane
  0984d373-1 on 2026-12-14 (1445 passed); investigation trials took 54 to
  62 minutes.
- M6a: `pytest tests/ --durations=0` at b0149bb4c in this investigation's
  trial worktree: 1411 passed and 3 skipped in 69 min 56 s; of the summed
  test durations, 4081 s are `contract` tests and 96 s `finding` tests.
- M6b: `tests/test_harnessctl.py` holds no test; `tests/test_skill_lifecycle.py`
  loads it by path as a fixture. `tests/test_busy_wait.py`,
  `tests/test_local_pr_review.py` and `tests/test_model_choice.py` (holding
  `finding` tests) import from `tests/test_inv_toolkit.py`,
  `tests/test_supervisor.py` and `tests/test_pr_landing.py`;
  `tests/test_inv_toolkit.py` holds only `contract` tests.
- M6c: the trial of N1, N2 and N3, their scripts run as the narrow path
  runs them, in a copy of main outside git with its own home, and the
  repository check then run on the result (see the end of this list).
- M7: open lanes against main, with the files under `tests/` each changes
  and the `contract` lines each adds: 2f736ce9-1 (7 files, 15 lines),
  bc6266b0-1 (2, 31), 38a37069-1 (6, 11), cdd8555a-1 (2, 6), 00feaa72-1
  (1, 0). Tests these lanes add import `tests/test_inv_toolkit.py`,
  `tests/test_supervisor.py`, `tests/test_leak_early.py`,
  `tests/test_pr_landing.py`, `tests/test_test_kinds.py` and
  `tests/test_chat_page.py`.
- M7a: how a lane is checked. Each round of a lane runs the lane's own
  `.agent-harness-check` on the lane's head as its acceptance (`acceptance`
  in `harness/workers/scripts/round.py`). agent-harness's
  `.agent-harness.json` names the service `github`; for it, landing runs
  main's `.agent-harness-check` (`main_check_command` of
  `scripts/todo_v3.py`) on the lane's head with its records commit, not
  merged with main (`record_commit` and `run_common_check` in
  `harness/farm/integrate.py`); only the `local` service also checks the
  merge. The check line names `scripts/check_test_evidence.py` by a path
  inside the judged tree, so a lane is judged by its own copy of the
  checker. A check that fails there stops the lane's round at
  `landing_input` and puts an item before the owner; the answer starts the
  lane's next round, whose workers are told the stop and the answer
  (`waiting_item` of `harness/supervisor/farm.py`). A git conflict with main
  instead sends the lane to a round that takes main in.
- M8: 84 decision units in force name a test file in their `confirmation`
  (measured at b0149bb4c).
- M9: `CHECK_LINE` in `scripts/setup_repo.py` makes a repository it sets up
  run agent-harness main's checker as
  `python3 "$HOME/harness/agent-harness/scripts/check_test_evidence.py" --root .`.
  Of the other repositories in `_dev/farm/repositories`, SHAREBOARD and
  name-that-llm run it and hold no `contract` line. sonylife/demo holds
  382 `contract` lines and 2 `finding` lines, and its check does not run
  it. The rest hold no `EVIDENCE.jsonl` line.
- M10: some `contract` tests run a tree-wide check on the repository's
  own tree, and that is how a lane's acceptance and its landing run it
  today. The repository check does not run `scripts/check.py`'s route.
  - `tests/test_error_text.py` runs `scripts/check_error_text.py`.
  - `tests/test_main_skill.py` runs `scripts/render_harness.py --check`,
    `scripts/check_always_loaded.py harness/global/CLAUDE.md`,
    `scripts/check_doc_roles.py` and `scripts/check_doc_pointers.py`.
  - `tests/test_main_echo.py` and `tests/test_inv_toolkit.py` run
    `scripts/skill_shape/shape_gate.py` on `skills/main` and `skills/inv`,
    `scripts/check_skill_lifecycle.py` and `scripts/non_grill_inventory.py`.

  Each passes at b0149bb4c, in about 40 s together, 31 s of it
  `check_error_text.py`.
- M11: other `contract` tests check the repository's own tree inline,
  among them `tests/test_main_skill.py::test_the_skill_investigate_is_gone_and_no_file_names_it`,
  `tests/test_remain_skill.py::test_no_file_names_the_word_investigate_of_main`,
  `tests/test_comment_gate.py::test_no_other_script_of_agent_harness_runs_the_gate`
  and the `script_ownership.json` hash checks in `tests/test_main_echo.py`
  and `tests/test_inv_toolkit.py`.
- M12: the scripts of N1, N2 and N3 run on a copy of main at 9a8805504
  outside git, with a home of their own, exited 0. N1 deleted 476 + 9 + 1
  tests and added their 486 lines to `tests/DELETED.jsonl`, naming the
  revision of the remote main that held them. It moved the helpers of
  `tests/test_supervisor.py` and `tests/test_pr_landing.py` into
  `tests/supervisor_support.py` and `tests/pr_landing_support.py`, renamed
  `tests/test_inv_toolkit.py` and `tests/test_harnessctl.py` to
  `tests/inv_toolkit_support.py` and `tests/harnessctl_support.py`, and
  left 11 test files in `tests/`. The repository check on that result in
  the trial worktree passed: Ruff, the checker, each check M10 names, and
  37 passed in 1 min 43 s (`trial-check-0010.log`, with N1 removing the
  paragraph of M13 and the N3 of M12b; 1 min 42 s in `trial-check-0009.log`
  without that removal; 2 min 3 s in `trial-check-0008.log`, with the N3 of M12a; 3 min 40 s in
  `trial-check-0007.log`, with an N3 that refused every `contract` line).
  On the trial at 9a8805504, `harness/workers/scripts/tests` showed 16
  passed and `harness/leak-check/tests/run_all.sh` PASS, both again with
  the result of `trial-check-0010.log`. An earlier run of the trial
  check failed on two `# noqa` comments the trial had added, which the
  comment gate refuses (`trial-check-0006.log`); N1 adds no comment.
- M12a: the checker of N3 in a clone of agent-harness whose remote main was
  set to a commit holding N1's result on 9a8805504 (4e671f3d0): it passed
  that main; it passed a branch made from 9a8805504 with no change; on a
  branch made from 9a8805504 adding a test with a `contract` line it
  refused that line alone; on a branch made from 4e671f3d0 adding one it
  refused it. On the heads of the open lanes at that time it refused only
  the `contract` lines each added: 2f736ce9-1 14, bc6266b0-1 31, 38a37069-1
  11, cdd8555a-1 6, 00feaa72-1 9. Each of them stops at its landing as
  M7a says until it drops those tests.
- M12b: the checker of N3 with the refusal of imports from test modules, in
  the same clone. On branches made from 9a8805504 it refused, naming the
  file and line: a new test file importing `FakeFacts` from
  `test_supervisor` (a name N1 moves out of it); `FakeFacts` added to an
  existing `from test_supervisor import engine` in `tests/test_busy_wait.py`,
  that name alone; a new test file importing `commit` from
  `test_pr_landing` (a name that stays importable after N1). On a branch
  made from 4e671f3d0 it refused a new test file importing `engine` from
  `test_supervisor`, and passed one importing `FakeFacts` from
  `supervisor_support`. It passed the branch made from 9a8805504 with no
  change, in 13.9 s against 6.7 s on the N1 commit, reading the merge
  base's copy of each file that imports from a test module. On the open
  lanes' heads it refused, besides their `contract` lines, the imports
  from test modules each added: 2f736ce9-1 9 (`test_inv_toolkit`,
  `test_supervisor`), bc6266b0-1 4 (`test_pr_landing`), 38a37069-1 1
  (`test_chat_page`), cdd8555a-1 10 (`test_leak_early`, `test_pr_landing`,
  `test_test_kinds`), 00feaa72-1 10 (the same three). Of the other
  repositories whose check runs the checker (M9), SHAREBOARD and
  name-that-llm passed it.
- M13: of the files N1 removes, the only ones a tracked file outside the
  records (`docs/specs/`, `docs/decisions/`, `docs/rows/`, `docs/failures/`,
  `docs/human-input*`, `docs/archive/`, `contracts/`, `_dev/` and the
  ledgers) names are `tests/test_supervisor_integration.py` and
  `tests/test_supervisor_whoami.py`, at lines 518 and 519 of `README.md`,
  in a paragraph giving them, with `tests/test_supervisor.py`, as the
  Supervisor's acceptance. Every test of the two is `contract`; the three
  tests left in `tests/test_supervisor.py` are `finding` tests.

The finished behaviour:

1. No `EVIDENCE.jsonl` of `tests/`, `harness/workers/scripts/tests` or
   `harness/leak-check/tests` holds a `contract` line, and no test of those
   suites lacks a line. N1 deletes the tests main holds at the adoption;
   the lane deletes the same way any that a lane landed after it. Each
   deleted test's line is in `tests/DELETED.jsonl` with a revision that
   held it, the basis citing this Spec, and its decision.
2. What a remaining test uses from a test module is in a module of the same
   directory that is not a test module, and no test module holds no test.
   `conftest.py` files stay, with what they import. No file of those suites
   is left that no remaining test, `conftest.py` or helper reaches, and no
   code is left there that only deleted tests used. No file outside the
   records names a test file that is removed (M13).
3. `.agent-harness-check` of agent-harness, one line, runs the checker of
   the main checkout,
   `python3 "$HOME/harness/agent-harness/scripts/check_test_evidence.py" --root .`,
   as other repositories already do (M9), so that a lane opened before this
   work is judged by it at its landing (M7a). Before pytest it runs each
   check M10 names.
4. `scripts/check_test_evidence.py` refuses an `EVIDENCE.jsonl` line whose
   `ground` is `contract`, naming the line, in agent-harness and in every
   repository whose check runs it (M9), unless the same directory's
   `EVIDENCE.jsonl` at the merge base of the judged tree's `HEAD` with the
   repository's selected main holds a `contract` line for the same test.
   Where that merge base cannot be read, it refuses every `contract` line.
   It also refuses, naming the file and line, a name a file of those suites
   imports from a test module, unless that file at the same merge base
   imports that name from that module.
5. `scripts/record_evidence.py` writes a `finding` line: it takes the defect
   the test reproduces in place of a contract.
6. The worker's rules say:
   - a permanent test is added only as the reproduction of a defect found,
     with RED/GREEN evidence in `EVIDENCE.jsonl`;
   - a Spec's item is no ground for one;
   - a test failing because what a Spec asks for is not yet built is no
     finding;
   - a test deleted as Spec-grounded is not brought back under a `finding`
     line, including while resolving a conflict with this work.

## Verification

- Test: The repository check, run on main with this work, passes and runs no
  test whose ground is a Spec; how long it takes is reported beside M6.
  `harness/workers/scripts/tests` and `harness/leak-check/tests` pass too.
- Test: Every `contract` line an `EVIDENCE.jsonl` held before this work has
  exactly one line in `tests/DELETED.jsonl` and none in an `EVIDENCE.jsonl`,
  and every `finding` line it held is still there, with its test.
- Test: A lane-shaped change that adds a test with a `contract` line fails
  the repository check, the failure naming the line, also when the lane's
  own tree holds the checker of before this work.
- Test: A lane-shaped change made on main of before N1 that adds no
  `contract` line passes the repository check run as a landing runs it,
  and one that adds one fails it, naming that line alone.
- Test: A lane-shaped change made on main of before N1 that adds a test
  importing from a test module a name N1 moves out of it fails the
  repository check run as a landing runs it, naming the import; one made
  on main with this work that imports the name from the module N1 moved it
  to passes.
- Test: `scripts/record_evidence.py`, run on a test that fails before a fix
  and passes after it, appends a line with `ground` `finding` that the
  repository check accepts.
- Test: A lane-shaped change that breaks what one of the checks M10 names
  checks fails the repository check.
- Test: The prompt a lane worker is given, for a Spec task and for a row
  task, holds the four points of item 6.

## Preconditions

## Narrow path

### N1

- change: every test of `tests/`, `harness/workers/scripts/tests` and
  `harness/leak-check/tests` whose `EVIDENCE.jsonl` line has `ground`
  `contract` is deleted, its line moving to `tests/DELETED.jsonl` with the
  revision of the main checkout that holds that `EVIDENCE.jsonl`. A test
  module another remaining file uses becomes a module that is not a test
  module: one with no test left is renamed to its name without `test_`
  and with `_support`, and one with tests keeps them and imports what they
  use from such a module holding the rest. Every reference to it follows
  the name. A file of those suites that no remaining test or `conftest.py`
  reaches is removed. The paragraph of `README.md` that gives
  `tests/test_supervisor_integration.py` and
  `tests/test_supervisor_whoami.py` as the Supervisor's acceptance is
  removed (M13).
- reason: it removes tests and moves helpers without changing what any
  remaining test checks, and leaves no document in use naming a test file
  it removes (M13); the trial ran the script on a copy of main and the
  repository check passed on the result (M12), and the owner asked for the
  deletion to go first (Scope, the owner's words).
- script: _dev/explore/test-prune/n1_prune.py

### N2

- change: `.agent-harness-check` runs
  `python3 "$HOME/harness/agent-harness/scripts/check_test_evidence.py" --root .`
  in place of `python3 scripts/check_test_evidence.py`, and after it, before
  pytest, each check M10 names.
- reason: without it, N1 would end the tree-wide checks the deleted tests
  ran, and a lane opened before this work would still be judged by its own
  copy of the checker; every check it adds passes on main today (M10).
- script: _dev/explore/test-prune/n2_check_line.py

### N3

- change: `scripts/check_test_evidence.py` refuses a line whose `ground` is
  `contract`, naming the line and saying to delete the test or name the
  defect it reproduces, unless the same directory's `EVIDENCE.jsonl` at the
  merge base of the judged tree's `HEAD` with the repository's selected
  main holds a `contract` line for the same test; where that merge base
  cannot be read, it refuses every `contract` line. It also refuses,
  naming the file and line and saying to import it from a module that is
  not a test module, a name a file of the suites it reads imports from a
  test module, unless that file at the same merge base imports that name
  from that module.
- reason: with N2, a lane is judged at its landing by this checker (M7a).
  A lane opened before N1 is not refused for the lines and imports it
  holds from main. A lane that adds a `contract` line, or imports from a
  test module, among them the open lanes whose tests import what N1
  removes or moves (M7), stops at its landing until it drops them, so that
  no import of what N1 removes or moves reaches main (M12a, M12b); main
  holds no `contract` line and no import from a test module once N1 lands.
- script: _dev/explore/test-prune/n3_refuse_contract.py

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

- Rewriting the `confirmation` of earlier decision units that name a deleted
  test (M8); units are append-only.
- The lane tests the kept agent makes under the investigation's directory
  (d-ah-20261203-224916); they never reach main already.
- Running the check's tests in parallel.
- sonylife/demo's 382 `contract` lines (M9): they meet the refusal once
  its check runs this checker, which is the idea row
  t-ah-1f620f537dbb8c53690c01a5c1ce5f83 of that repository.
- Checking by program that a `finding` line's text names a real defect.
- Keeping as checks what `contract` tests checked inline on the tree (M11).
- Moving `tests/` and `harness/workers/scripts/tests` to pytest's
  `importlib` import mode.
- Judging a landing on the lane merged with main (M7a). A lane opened
  before N1 that, in a test module N1 keeps, uses a name N1 moves out of
  that module without importing it is not caught before it reaches main.

## Execution notes

- N1, N2 and N3 were already on main when this lane opened (merge of
  `narrow/test-prune`, e5ad1211a). This lane does items 5 and 6 of the
  finished behaviour and measures the rest.
- Item 5: `scripts/record_evidence.py` takes `--finding TEXT` in place of
  `--contract TEXT` and writes `"ground": "finding"` with a `finding` key.
  Run in a scratch repository on a test that fails before a fix and passes
  after it, it appended a `finding` line that `check_test_evidence.py`
  accepted; the same line with `ground` `contract` was refused, naming the
  line.
- Item 6: `harness/workers/scripts/_common.py` holds the four points once, as
  `TEST_RULE`, which `SCOPE_RULE` (row task) and `SPEC_SCOPE_RULE` (Spec task)
  both end with. The writer brief and the reviewer brief of each kind were
  composed and hold all four.
- Items 1 and 2, measured on this lane's tree: every one of the 486 `contract`
  lines that `tests/`, `harness/workers/scripts/tests` and
  `harness/leak-check/tests` held before N1 has exactly one line in
  `tests/DELETED.jsonl` (revision, basis citing this Spec, decision) and none in
  an `EVIDENCE.jsonl`; all 50 `finding` lines are still there with their tests.
- Item 4, in a worktree of a clone whose remote main is this tree, checked with
  the main checkout's checker: a lane-shaped change adding a `contract` line
  was refused naming the line; one adding none passed; a new test importing
  `engine` from `test_supervisor` was refused naming file and line; the same
  test importing from `supervisor_support` passed.
- Verification, the repository check (`.agent-harness-check`) on this tree:
  passed, 2 min 50 s in all, of which pytest `tests/` is 37 passed in 1 min 42 s
  (M6: 50 min 20 s before; M6a: 69 min 56 s of pytest). `harness/workers/scripts/tests`
  16 passed; `harness/leak-check/tests/run_all.sh` PASS.
- Not done by design: the Verification item that old-checker lanes are refused
  was not rerun against a lane tree holding the pre-work checker, since
  N2's check line runs the main checkout's checker whatever the tree holds
  (M7a); a change that breaks one of M10's checks was shown for
  `render_harness.py --check` only (STALE), the other checks being in the
  same line of `.agent-harness-check`.
- No premise of the Spec turned out wrong.

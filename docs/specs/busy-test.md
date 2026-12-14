# busy-test

## Aim

`tests/test_model_choice.py::test_a_codex_command_stopped_at_its_limit_keeps_the_login_it_refreshed`
gives its command a limit of 3 s (`.command("x", 3)`, line 78 on main
f4df6b8e5). Within it Python processes must start before the stub writes
its pid file: for `read-list` two, `providers.py` and the stub `codex`; for
`try` three, since `codex_client.exec_argv` first runs the stub with
`--version` (`check_version`, `harness/workers/scripts/codex_client.py`
line 286). When they are slower,
the stub is stopped first and the test fails on the missing pid file. It
failed the acceptance of lane 11dae930-1 at b9effa010, which does not touch
it, and failed once in three runs alone, the cold first run.

docs/specs/load-line.md (475ec7db3, landed 2026-12-13 07:34 JST) does not
cover this: its S1 counts the limit of a lane test run by `lane_tests.py`
in CPU time, while this test is a test of `tests/` run by acceptance's
pytest, and its 3 s is a wall-clock limit the test gives
`models_job.Job.command`, which waits with `asyncio.wait_for`. Lane
11dae930-1 landed at 21:00 the same day, after load-line.

This work raises that limit to 15 s and keeps every assertion of the test
(owner, 2026-12-13: the row's fix, chosen over making the test wait for the
stub to be ready).

## Scope

1. In `tests/test_model_choice.py`, the test above calls
   `.command("x", 15)` in place of `.command("x", 3)`. No other line of the
   test changes, and no other file changes.

## Verification

- Test: in the lane's worktree, the test is run 10 times by acceptance's
  interpreter, each pytest run with `PYTHONPYCACHEPREFIX` set to a new
  empty directory and `PYTHONDONTWRITEBYTECODE=1`, so that neither pytest
  nor the first case fills the cache for what follows, while 20 processes
  that only spin keep the 10 cores busy; every run passes both of its
  cases. The same 10 runs under the same conditions at the lane's base
  commit fail at least once on the missing pid file; if none does, the
  result is reported as inconclusive and the runs are repeated with more
  spinning processes. Runs before and after the change alternate. For
  each case of each run the report gives the 1-minute load average, the
  result, the assertion a failure stopped at, and the time, and it gives
  the pytest wall time of `tests/test_model_choice.py` before and after
  the change. These conditions are harsher than acceptance's
  (Preconditions): they are used because they make the 3 s limit fail at
  a load the lane can make, where acceptance's conditions at such a load
  did not.
- Test: the whole of `tests/test_model_choice.py` passes in the lane's
  worktree, run by acceptance's interpreter. The rest of the suite runs in
  the lane's acceptance; `scripts/check.py` used 1560 CPU seconds in the
  lane's worktree on 2026-12-14, over the 600 a lane test may use.

## Preconditions

- Measured 2026-12-14 on main 56fb30f80, the time from starting the
  command the test starts to the stub's pid file appearing, with the test's
  stub, `CODEX_HOME` and `TMPDIR`:
  - load 8.6, bytecode cached: 0.50 to 0.82 s for `read-list`, 0.72 to
    1.02 s for `try` (8 runs each).
  - 20 spinning processes added, bytecode cached: 0.89 to 1.43 s and 1.12
    to 1.46 s (6 runs each).
  - 20 spinning processes added, `PYTHONPYCACHEPREFIX` a new empty
    directory each run: 2.41 to 3.84 s and 2.83 to 4.08 s (4 runs each);
    6 of the 8 runs were over 3 s. With `PYTHONPYCACHEPREFIX` set, Python
    ignores every `__pycache__` directory, the installed standard
    library's included: `import asyncio, subprocess, json, tomllib` took
    0.60 to 0.67 s and wrote 93 `.pyc` files, against 0.13 to 0.16 s
    without it.
  - acceptance's conditions, below: `harness/` and `scripts/` of main
    56fb30f80 written out by `git archive` with no `__pycache__`,
    `PYTHONDONTWRITEBYTECODE=1`, run by acceptance's interpreter
    (`harness/agent_host/environment.py`, Python 3.14.7): at load 8.2,
    0.51 to 0.65 s and 0.60 to 0.80 s; with 20 spinning processes added
    (load 10.5 and rising), 1.16 to 1.73 s and 1.23 to 2.29 s (6 runs
    each); none over 3 s, and no `.pyc` written in the tree.
- Measured 2026-12-14 on main 56fb30f80, the test itself, unchanged (3 s),
  run by acceptance's interpreter with 20 spinning processes added, 3 runs
  each: with `PYTHONPYCACHEPREFIX` a new empty directory per pytest run
  alone, every run passed both cases, at 1-minute load averages of 27.95,
  33.68 and 62.62; with `PYTHONDONTWRITEBYTECODE=1` as well, at 70.20,
  71.42 and 58.68, the first run failed both cases and the second its
  `try` case on `assert pidfile.exists()`, and the third passed both.
- `.agent-harness-check`, which acceptance and the landing's
  `run_common_check` run, exports `PYTHONDONTWRITEBYTECODE=1`, and
  `providers.py` and the stub inherit it. No file under `__pycache__/` is
  tracked, so unless another run cached them first, every acceptance run in
  a lane worktree compiles `providers.py` and the harness modules it
  imports again, while it reads the standard library's cached `.pyc`
  files. The load at which the failed acceptance ran was not recorded; that
  it was heavier than the acceptance-condition measurements above is
  inferred from their passing, not observed. docs/specs/lane-load.md
  records the owner's word that the load average reaches 50 to 60 at
  times.
- The stub sleeps 60 s, so each of the test's two cases waits out the whole
  limit, about 24 s more for the two. `.agent-harness-check` runs the tests
  as one serial `pytest -q -p no:cacheprovider -rs tests` process, so every
  acceptance run and every landing run grows by about 24 s; acceptance's
  pytest of lane 1cdbac68-1 on 2026-12-12 took 826.90 s
  (docs/specs/test-rerun.md), against which that is about 3%.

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

- Making the test wait for the stub to be ready before the limit runs
  (owner, 2026-12-13: not chosen).
- Other tests that may fail on a busy machine.
- Ways this test could still fail under heavy load that the limit does not
  touch, none seen in the measurements above: `Job.stop` does not check
  whether either of its `asyncio.wait` calls saw the command end; its
  SIGTERM grace is a fixed 5 s (`STOP_GRACE_S`) for `providers.py`'s
  cleanup; and the test asserts its temporary directory is empty before
  its 0.2 s sleep. Changing them is outside item 1.

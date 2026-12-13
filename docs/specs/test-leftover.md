# test-leftover

## Aim

A test of agent-harness leaves nothing of itself behind on the machine. After
a test run ends, however it ends (passed, failed, stopped at a limit, or its
pytest process killed outright), no process that the run started is still
running (for a run killed outright: once the next test run has started),
and nothing outside the run's own temporary directories has been
written, the live Supervisor's state directory
(`~/.local/state/agent-harness/supervisor`) included, the live tests'
use of the owner's login aside (Scope 2). A lane's landing then
never stops on a test's process holding its worktree, and a test never puts
work into the live Supervisor.

Row: t-ah-3b330be1088725b03d85d7beedcf28d4. Failures this work realises:
f-ah-20261211-023547 and f-ah-20261211-033501.

## Scope

1. Processes. Every process a test run starts, directly or through what it
   starts, ends when the run ends. This holds for the processes that detach
   on purpose: a Supervisor started with `start_new_session=True`
   (`harness/supervisor/supervisor.py`) and an agent host started the same
   way (`harness/agent_host/agentdir.py`), which a kill of pytest's process
   group (as `harness/workers/scripts/lane_tests.py` does) does not reach.
   The test side alone does this; `supervisor.py` and the agent host are not
   changed (owner, 2026-12-13: 「1」).

   Ownership is told by a mark, one mechanism for test runs and for the
   runners of 4 (owner, 2026-12-13: 「OK」 to replacing the earlier rule
   by command line, working directory and pytest's `.lock` after the
   ChatGPT review). An owner (a pytest run when it starts, a runner when
   it starts a command) puts into the environment of what it starts one
   variable of its own, which no test sets or clears, whose value names
   the owner: its pid, its start time as read through the interface below
   (so that the sweep compares like with like) and an identifier drawn
   afresh for each run. An owner started under another,
   as a pytest run under a runner, adds its value and keeps those already
   there, so that both find the process. Descendants inherit it, the
   detached Supervisor and agent host of a test included (P14). A process
   belongs to an owner only when its environment holds that variable with
   that owner's value among its values, compared whole; a command line, a
   working directory or a path is
   never a reason to end a process and only helps name it in a report.

   An owner is over when no process has its pid with its start time. A
   sweep ends the processes whose mark names an owner that is over, and
   touches no process whose owner is alive or whose environment could not
   be read, reporting the latter as unread. Ending is: confirm the mark
   and the process's start time, send SIGTERM, wait a bounded time, list
   again and confirm again, send SIGKILL to what is left, confirm it is
   gone; a process that cannot be ended or is a zombie is reported, not
   counted as ended. Two sweeps at once end nothing twice nor a process
   that took a pid after its owner's process ended.

   A pytest run sweeps its own processes at its end, and at its start
   sweeps those of every owner that is over. A run killed outright, which
   runs no cleanup of its own (P11), leaves its processes to the runner
   that started it (4) or, when none did, to the start of the next test
   run on the machine.

   Reading another process's environment and start time is the only part
   that depends on the operating system. It lives behind one interface,
   and nothing else in this work names an operating system. `psutil`
   implements it (`Process.environ()`, `Process.create_time()`), added to
   `harness/requirements.txt` pinned with `==` like every other package
   there, after the lane has confirmed a wheel for the harness's Python
   (owner, 2026-12-13: 「1」). Where `psutil` raises that it may not read a
   process, the process is unread.
2. Machine state. Every test runs with each place the harness finds from
   the machine pointed into that test's own `tmp_path`, as `machine` in
   `tests/test_main_skill.py` does for its own file today (HOME,
   `AGENT_SUPERVISOR_STATE_DIR`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, the
   harness's state and cache, herdr's variables), per test and not per run
   (owner, 2026-12-13: 「1」), by an autouse fixture in the conftest of each
   test directory the tree tracks: `tests` (57 test files),
   `harness/workers/scripts/tests` (6) and `harness/leak-check/tests` (1).
   A test that relied on the real HOME's environment or caches is changed
   to get what it needs another way, as `tests/test_main_skill.py` does
   with `PYTHONUSERBASE`. One exception: the live tests
   (`tests/test_agent_host_live.py`, run only with `AGENT_HARNESS_LIVE=1`)
   keep HOME, `CLAUDE_CONFIG_DIR` and `CODEX_HOME` as the owner's
   environment has them, set or unset (P12), since those find the
   owner's Claude and Codex login, and so may write into `~/.claude` and
   `~/.codex`; every other place is pointed into their `tmp_path` too
   (owner, 2026-12-13: 「1」, then 「ok」 to the second review).
3. At its end every test run checks both rules: no process carrying its
   mark (1) is still running, and no queue, step or request of the live
   Supervisor's registry names the run's pytest temporary root, read by
   the registry's repository fields, through a read-only connection that
   cannot create the database, in one short read. Any process found is
   ended as in 1, and either finding makes the run fail, naming the
   process's command line and working directory or the registry entry,
   from which the test is read (owner, 2026-12-13: 「1」). The processes of
   earlier runs ended when a run starts are named
   in that run's output and do not make it fail, since the run that left
   them is already over.
4. Runners. For every repository set up by agent-harness, each place that
   runs a repository's check or tests through `load_gate.start_run`
   (`run_common_check` in `harness/farm/integrate.py`,
   `harness/farm/narrow_path.py`, `harness/workers/scripts/lane_tests.py`
   and the acceptance run, `run_in_group` in `scripts/todo_v3.py`), waits
   for the command's own process to end, not for its output pipes to
   close: `run_common_check` and `run_in_group` write the command's output
   to a file and wait on the process, as `lane_tests.py` and
   `narrow_path.py` do, so that a detached process holding the output
   cannot keep the runner from returning (P13; owner, 2026-12-13: 「ok」 to
   the second review). `start_run` gives the command the runner's mark
   (1), a variable other than `AGENT_HARNESS_LOAD_PASSED`, which
   `tests/conftest.py` resets to pytest's pid for every test (P8) and
   which keeps its one use of letting a run skip the load wait (owner,
   2026-12-13: 「ok」 to the review's finding). Once the command has ended
   however it ended, the runner ends every process carrying its mark as
   in 1, and names each in its output (owner, 2026-12-13: 「2」). One
   function does this for all four runners. Such a process does not make
   the check fail, and the runner reports what it found apart from the
   check's result: ended, could not be ended, or unread; when the message
   to the main session cannot be sent, it is kept in the runner's log. The
   runner tells the main session the repository, the runner and each
   process's command line and working directory, so that a row can be
   made for that repository's tests (owner, 2026-12-13: 「1」).
5. A Supervisor command that removes a named repository from the
   registry's `queues` together with its `queue` fault, and the steps and
   requests whose repository it is, with their files in the state
   directory, refusing a repository that is still on disk (owner,
   2026-12-13: 「1」). Once the lane has landed, it is run on the live
   Supervisor, on the owner's word,
   through the running Supervisor rather than by stopping it and editing
   its registry, for all 22 vanished repositories of P2 and for the
   repository of step 2366 and request 1203 of P3 (owner, 2026-12-13:
   「1」, three times).

## Verification

- Test: A property of the sweep's choice, over many reproducibly
  generated sets of processes given through a stand-in for the interface
  that reads processes (owners alive and over, pids taken again by later
  processes, nested owners' values, environments that cannot be read,
  marks' text in command lines only): the sweep chooses exactly the
  processes whose environment names an owner that is over, and no other;
  the result depends neither on chance nor on how fast the test runs.
- Test: A test run that starts a Supervisor and an agent host through
  `serving` in `tests/agent_host_fixtures.py` is ended three ways: it
  finishes; it is run by `harness/workers/scripts/lane_tests.py` and
  stopped at its limit, which kills its process group; and its pytest
  process alone is killed with SIGKILL outside any runner. Each process
  the test starts writes its own pid and start time to a file the test
  names, and that record, not the mark, is what the item checks against:
  none of those processes is running after the first once it has ended,
  after the second once `lane_tests.py` has ended, and after the third
  once the next test run has started.
- Test: No sweep ends what it must not: the processes of a second run
  still going at the same time; a process with the first run's temporary
  root in its command line and working directory but no mark; a process
  whose command line holds the mark's text but whose environment does
  not; a process that took a pid of an owner that is over; a process
  whose environment cannot be read; and the live Supervisor. Each is
  still running after the sweeps, and the unread one is reported as
  unread.
- Test: A process that ignores SIGTERM is ended by SIGKILL, a process
  that starts a child on SIGTERM has the child ended too, and two sweeps
  started together over the same over owner signal each process once at
  most; the item says what each sweep reported.
- Test: Each of the four runners of Scope 4 runs, on a repository of the
  test's own, a check command that starts a process with
  `start_new_session=True` which keeps the command's standard output and
  error open, and ends without stopping it, ended once normally and once
  by the runner's own limit where it has one. Each runner returns though
  that process still holds the output when the command ends; after each,
  that process, by its own record of pid and start time, is gone, the
  runner's output and its message to the main session name it, the
  check's result is what the command alone returned, and a marked process
  of another runner still going at the same time is still running. The
  same command run as pytest under the runner, which adds its own mark,
  is found by both.
- Test: A stand-in for the machine's live state (a registry with known
  queues, steps and requests, and HOME's harness and agent directories
  with known files) is put where the live places are looked up, and the
  whole of `scripts/check.py` runs once against it in the lane's worktree
  on the real machine, its entries shared among lane tests so that each
  keeps within a lane test's limit. Afterwards every known entry and file
  of the stand-in is as it was and nothing was added there, and no queue,
  step or request added to the live registry during the run names a
  pytest temporary root; the item also lists, as a survey and not a pass
  condition, the files under `~/.claude`, `~/.codex`,
  `~/.local/state/agent-harness` and `~/.cache/agent-harness` changed
  during the run that hold a path under one.

## Preconditions

Measured 2026-12-13 on this machine:

- P1: No process with a pytest temporary path in its command line is
  running; pid 76381 and its child 76403 (seen 03:05 JST) and pid 6108 are
  gone. The only Supervisor running is the live one (pid 83417).
- P2: The live registry's `queues` holds 31 repositories, 22 of them no
  longer on disk. 12 of the 22 are pytest temporary repositories under
  `test_new_sets_up_the_path_give0` (runs pytest-8251 to pytest-8738), each
  with an active `queue` fault that the Supervisor re-reads on every
  interval (`read_files` in `harness/supervisor/supervisor.py`). The others
  are a temporary repository under `/private/tmp`, one under a session
  scratchpad, farm round scratch repositories, two spec-link trial
  repositories, and four project paths no longer present.
- P3: Pytest test directories named in `work` (57 distinct) all lie in one
  entry's `writer` field, the text of a worker of round repo-shape-1, and
  are not a test's registration. Step 2366 and request 1203 name
  `test_approved_is_refused_sayin0`: an adopt request of 2026-12-05 for a
  repository under pytest-4090, run as step 2366 (adopt-worktree), exit 1,
  status escalated, with `step-2366` and `step-2366.err` in the state
  directory. No test of that name is in the tree or its history on any
  branch.
- P4: The Supervisor has no command that removes a queue from `queues`.
- P5: `tests/conftest.py` isolates git and sets `AGENT_HARNESS_LOAD_PASSED`
  only. `harness/workers/scripts/tests/conftest.py` points
  `AGENT_SUPERVISOR_STATE_DIR` at a temporary directory for its suite. In
  `tests/` (57 test files), by file name:
  - naming `AGENT_SUPERVISOR_STATE_DIR` (11): test_busy_wait,
    test_herdr_socket, test_landing_guard, test_main_skill (its `machine`
    fixture since 32e6c0514, 2026-12-11), test_session_carry,
    test_session_follow, test_status_view, test_supervisor_integration,
    test_supervisor_whoami and test_supervisor point it at a temporary
    directory; test_tool_approval removes it from an environment;
  - setting or naming HOME in an environment (9): test_agent_host_adapters,
    test_agent_host_environment, test_allowlist_setup, test_git_fixtures,
    test_herdr_socket, test_main_skill, test_model_choice, test_test_kinds,
    test_tool_approval;
  - naming `Popen`, `serving`, `Serve(` or `start_new_session` (13):
    test_agent_host_adapters, test_agent_host_environment,
    test_agent_host_live, test_agent_host_record,
    test_agent_host_supervisor, test_bare_zombie_launcher, test_chat_page,
    test_closed_lanes, test_failures_json, test_foreign_review_cleanup,
    test_inv_toolkit, test_supervisor_integration, test_supervisor.
- P6: `serving` in `tests/agent_host_fixtures.py` stops its Supervisor and
  kills hosts under the test's directory only in its `finally`, which a
  SIGKILL of pytest skips.
- P7: Eight repositories hold `.agent-harness.json`: TDF, MSprimary,
  jev-radar, ivy, investigate-field-news, lab_msad_damage, kotodane and
  newsdesk. Each one's check is the line in its `.agent-harness-check`;
  those of all but kotodane and newsdesk run pytest. Tracked test files
  starting processes or browsers: TDF 12, MSprimary 3,
  investigate-field-news 1.
- P8: The four runners of Scope 4 all call `load_gate.start_run`, which
  sets `AGENT_HARNESS_LOAD_PASSED` to the runner's pid in the command's
  environment; descendants inherit it, those started with
  `start_new_session=True` included. `ps -E` reads the environment of the
  user's own processes (read for the live Supervisor, pid 83417). In
  agent-harness itself the mark does not reach a test's processes:
  `no_wait_for_the_machines_load` in `tests/conftest.py` resets
  `AGENT_HARNESS_LOAD_PASSED` to pytest's own pid for every test.
- P9: macOS has no `PR_SET_PDEATHSIG`; a process can wait for another's exit
  with kqueue `EVFILT_PROC`/`NOTE_EXIT` (Python: `select.kqueue`,
  `KQ_NOTE_EXIT`), registered before checking that the other is still alive
  to avoid a reused pid.
- P10: pytest (9.1.0, in the harness's environment and the system
  Python) writes its pid into a `.lock` file in each numbered temporary
  root it makes (`create_cleanup_lock` in `_pytest/pathlib.py`) and
  removes it at a normal exit, but only when the retention count is not 0
  (`make_numbered_dir_with_cleanup`), which `tmp_path_retention_policy`
  "none" or a count of 0 makes it. No repository set up by agent-harness,
  nor agent-harness itself, sets either.
- P11: Python installs no SIGTERM handler, so a SIGTERM or SIGKILL ends
  pytest without running `finally` blocks or atexit handlers; pytest
  handles SIGINT only. `end_group` in `harness/workers/scripts/lane_tests.py`
  sends SIGTERM to the group, waits for the group's leader (a `/bin/sh`)
  for at most 5 s, and then sends SIGKILL to the group whether or not the
  leader has ended, so a member still in the group gets no further time.
- P12: In the owner's environment `CLAUDE_CONFIG_DIR` and `CODEX_HOME` are
  unset; the login Keychain holds `Claude Code-credentials` and two
  entries with a hashed suffix, and `~/.codex/auth.json` exists. Claude
  Code's docs key its Keychain entry to `CLAUDE_CONFIG_DIR` when it is
  set.
- P13: `run_common_check` runs the check with `subprocess.run(...,
  capture_output=True)` and `run_in_group` with `Popen.communicate()`,
  both of which read the output pipes to end of file, so a process left
  holding them keeps the runner waiting after the command has ended.
  `lane_tests.py` and `narrow_path.py` write the output to a file and wait
  on the process.
- P14: In a test, `Serve` in `tests/agent_host_fixtures.py` starts the
  Supervisor with a copy of pytest's environment, and an agent host gets
  its environment from the Supervisor's own (`claude.py` line 102,
  `codex.py` line 136), so a variable pytest sets reaches both. The
  Supervisor started in normal use takes only the names in `START_ENV`
  (`supervisor.py`).
- P15: The harness already runs on POSIX only (`fcntl`, Unix sockets,
  `start_new_session`) and keeps its operating-system branches in a few
  functions: `precise_start` reads a process's start time from
  `proc_pidinfo` on macOS and `/proc/PID/stat` with the boot id on Linux;
  `peer_pid` and the lock layout in `store.py` branch the same way.
  `psutil` is not in `harness/requirements.txt`.
- P16: A review of the Spec by ChatGPT (2026-12-13, conversation kept by
  the chatgpt-app skill) found the earlier ownership rule by path and
  `.lock` unsafe, `ps -E` text unfit for exact matching, and macOS
  `KERN_PROCARGS2` unable to read the environment of some code-signed or
  restricted processes.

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

- The load a test run puts on the machine (docs/specs/lane-load.md).
- Changes to the tests of repositories other than agent-harness; for them
  this work changes only the runners (Scope 4).
- A process whose environment was rebuilt without the mark, a test run
  started from an agent's own shell rather than a runner, and a runner
  itself killed outright: Scope 4 does not reach these.
- Processes an agent leaves running outside a test run, such as the
  prototype `server.py` (pid 6108) in kotodane's
  `_dev/explore/native-window/proto` that held lane 571aa993-1's follow-main
  step to exit 6; sent to the main session as an idea of its own (owner,
  2026-12-13: 「1」).

## Execution notes

- Built: `scripts/process_reader.py` (the one interface, `psutil==7.2.2`), `scripts/run_marks.py` (mark `AGENT_HARNESS_RUN_OWNERS`, sweep, the runners' one function), `tests/run_guard.py` (Scope 2 and 3, imported by the three conftests), the four runners, and `supervisor.py forget --repository` (Scope 5).
- Premise wrong (P8, Scope 1, last sentence): for Apple platform binaries (`/bin/sh`, `/bin/sleep`, `/usr/bin/tail` and the like) `psutil.Process.environ()` returns an empty mapping and does not raise, and `ps -E` shows none either. An empty environment is therefore taken as unread. A leftover made only of such a binary is named when the run or runner can relate it to itself, and is not ended.
- Scope 4 and the system Python, which lacks `psutil`: `process_reader` adds the harness environment's site-packages.
- `supervisor.py start` rebuilds the environment, so the mark does not reach its Supervisor by inheritance. The guard gives tests a harness environment whose `python` sets the mark and execs the real one.
- Found outside the Spec's list: the `supervisor.py start` test in `tests/test_agent_host_environment.py` had no stand-ins, so its Supervisor ran the production models job, which can run `brew upgrade --cask codex`. It now has the stand-ins the other two `start` tests use.
- The guard's look at the live registry opens it `immutable` when it has no `-wal`, because a plain read-only open of a WAL database adds `-wal` and `-shm` files.
- Mutation testing: 159 alterations of the ownership, sweep-choice and removal code, 146 noticed. Run with signals disabled and stand-in tests only, so the real-process sweep tests did not judge the mutants. Not noticed, all in `run_marks.py`: `owner_of` dropping its `return None`; `ancestry` `pid > 1` to 2; in `reap`, the parent comparison and the `waitpid`; in `wait_gone`, the sleep, the deadline sign, the `reap` call and the empty-list `not`; in `sweep`, the default reader, the early return when nothing is chosen, the `reap` call, the wait after SIGKILL and the `break`.
- Two sweeps together: one reported 3 ended (the SIGTERM-ignoring process, the one that bred on SIGTERM, its child), the other 0; neither reported a stuck process; 4 signals, none repeated.
- Stand-in live state, whole `scripts/check.py`: every known entry and file unchanged, nothing added. 72 of 74 passed; one failure was the evidence lines not yet recorded, the other the leftover check naming the `update-codex` process of the test above (fixed after).
- Real machine, whole `scripts/check.py`: 74 of 74; no registry queue, step or request added; the live Supervisor still running; no marked process left. Survey of changed files holding a pytest temporary path: this worker's own transcript, two `~/.claude/backups/.claude.json.backup.*` and the live registry with its `-wal`; the newest run number in the latter four is older than any run of this check.
- Premise changed by main (load-line, 285458f01): `scripts/load_gate.py` and `start_run` are gone, so Scope 4's "`start_run` gives the command the runner's mark" is met by each runner calling `run_marks.mark_command` itself, and `AGENT_HARNESS_LOAD_PASSED` (P8) no longer exists. The lane test runner and the narrow path's check now stop a command by its CPU time (`cpu_limit.wait`), and the sweep runs after that stop as before.
- Scope 5 on the live Supervisor is not done: it follows landing, on the owner's word, and needs a Supervisor started on the landed code.

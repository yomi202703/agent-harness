# test-debris

## Aim

When the machine is overloaded, the Supervisor keeps running. On macOS it
reads its process tables, its own and the command watch's, in its own
process, with no `ps` to wait for. A table that cannot be read ends one
pass's use of it, not the Supervisor. A lane test that leaves processes
running fails in its own lane, as any other lane-test failure does. It no longer turns
into a request to the main session for a row on the repository's tests.

Row: t-ah-094a53f78442f91359e68a88e02f8ade.

## Repository

~/harness/agent-harness

## Scope

The owner's words:

- 2026-12-15, on the Supervisor ending at load 223:
  「これはまあ負債だな.変なテストを追加したせいでstuckしている感じだわ。」,
  then 「ideaにしておいて」.
- 2026-12-15 night, on the lanes failing: 「テストが増えすぎてバグりまくってるな」.

1. An unreadable process table does not end the Supervisor.
   `process_table()` in `harness/supervisor/supervisor.py` runs `ps` with a
   5 s timeout and raises when `ps` does not answer in time
   (`subprocess.TimeoutExpired`), exits with an error, or cannot be started.
   `hold_table()` already catches this and sets `pass_table` to `None`. But
   `Supervisor.table()` treats `None` as "read it now" and calls `ps` again,
   outside any handler. On 2026-12-15 that second call raised from
   `attach_workers()` inside `read_files()` and ended the run loop (M1).
   After this change, every use of the table on the run loop, the
   subscription task and the request handlers works the same way when the
   table cannot be read: that use is skipped for this pass and recorded as
   an active fault, and the next pass reads the table again. When a later
   read succeeds, the fault is cleared. A session's liveness, a binding or a
   worker attachment is never changed because the table could not be read.
   This includes `fetch`: `herdr_snapshot()` reads the table itself, and
   `fetch` reads it again at the session update. Today `fetch`'s handler
   catches a failed table read together with a herdr failure and then sets
   every non-hosted session's liveness and response to `unknown`, raises the
   `herdr` `watch` fault and sets `watching` false. After this change, a
   failed table read in `fetch` is recorded as the table fault and changes
   none of these. Only a failure of herdr itself (its call, its reply or
   its timeout) keeps today's handling (owner, 2026-12-15: 「a」).
   `Supervisor.__init__` records the Supervisor's own start time with
   `precise_start(os.getpid())`, which runs no `ps`, instead of reading the
   whole table, so `supervisor.py stop` (which compares `precise_start(pid)`
   with the last recorded start) and `lock_watch.py --start` always have it
   (owner, 2026-12-15: 「はい」 to the review's findings).

   On macOS, `process_table()` no longer runs `ps`. It lists the pids with
   libproc's `proc_listallpids` and reads each one in the Supervisor's own
   process, through `harness/supervisor/darwin_process.py`: the parent and
   start time from `proc_pidinfo` (`PROC_PIDTBSDINFO`, as `bsd_info` does
   today) and the name as the last path part of the first word of the
   command line (`KERN_PROCARGS2`, as `arguments` does today), which is what
   `ps`'s `comm` gave. A process whose `proc_pidinfo` fails with `ESRCH`
   (it ended between the listing and the read) is left out of the table.
   A process whose `proc_pidinfo` fails otherwise (another user's, which
   fails with `EPERM`) stays in the table with no parent, no start time
   and no name, as today's `ps` read keeps it with no start time, so a
   session whose process it is reads as `unknown`, not `closed`, as
   agent-supervisor2 item 4 has it (owner, 2026-12-15: 「a」 to the fifth
   review's finding). A zombie is left out too: it can be read (with a
   nonzero argument, M7), but it has ended, so it reads as ended, where
   today the `ps` read lists it with no start time and its session's
   liveness becomes `unknown` (owner, 2026-12-15: 「はい」, and 「はい」
   again to this reason after the fourth review). A process whose `proc_pidinfo` can be read but
   whose command line cannot is kept, named by its short name in
   parentheses (`pbi_comm`), as Apple's `ps` names it. The listing is a
   failure when `proc_listallpids` returns 0 or less, since libproc returns
   0 when the listing fails; then the read raises and Scope 1's rule above
   applies. When the pids returned fill the buffer, the listing may have
   been cut short without an error, so it is read again into a larger
   buffer until they do not (owner, 2026-12-15: 「はい」 to the second
   review's findings). Every caller of `process_table()` gets the new read with no
   change of its own (`scripts/investigation_states.py`,
   `harness/workers/scripts/_reports.py`). On other systems the table is
   read with `ps` as today. The libproc short name (`pbi_comm`, 16
   characters) and the executable's path are not used, since the Claude
   CLI's executable is named by its version (M6) (owner, 2026-12-15:
   「直接読んでも良さそうだよね」, then 「ok」).
   There is no fallback to `ps` when libproc cannot be loaded or used.
   Apple's `libproc.h` calls these private interfaces that may change, but
   the Supervisor already depends on them (`precise_start` through
   `darwin_process.bsd_info`, and the command watch), as does `psutil`,
   which the test runs' sweep uses (owner, 2026-12-15: 「a」).
   The command watch (`harness/supervisor/command_watch.py`, on by default
   on macOS) no longer runs its own `ps` (`System.table()`, today
   `ps -axo pid=,ppid=,pgid=,stat=,ucomm=` with a 10 s timeout). It reads
   the same listing in-process, with the same rules for a failed or
   possibly cut listing as the Supervisor's table above, and
   `proc_pidinfo` with `PROC_PIDTBSDINFO` and a nonzero argument, which
   reads a zombie too (M7): the parent from `pbi_ppid`, the group from
   `pbi_pgid`, the zombie flag from `pbi_status` being `SZOMB`, and the
   name from `pbi_name` (`pbi_comm` when that is empty) cut to 16
   characters with surrounding spaces removed, which is what `ucomm` gave
   (owner, 2026-12-15: 「a」 to the fourth review's finding, which replaced
   keeping `ps` there). Its reads inside `read_once` already record a
   `command watch` `read` fault. The read in `Watch.act()` called from `Driver.step()` on the run
   loop has no handler today. After this change, a failure of that read
   follows the same rule: the due entries are left as they are for this
   pass, the fault is recorded, and the next pass tries again (owner,
   2026-12-15: 「a」 to the third review's finding).
2. A lane test that leaves processes fails. `lane_tests.run_one`
   (`harness/workers/scripts/lane_tests.py`) still sweeps the processes
   that carry the test's mark, as it does today: it ends those whose
   environment it can read, and names those it cannot (an Apple platform
   binary such as `/bin/sh` reads as an empty environment) without ending
   them. When any were left (ended, could not be ended, or unread and
   named), that test's result is
   `passed: false`. Its output names each process's command line and
   working directory, the way a worktree left unclean is named today. That
   failure goes where any other lane-test failure goes today
   (`lane_stage.tested`: to the kept investigate agent on the first run of
   tests made early or for a test the reviewer returned, otherwise to the
   fixing reviewer as an open item). The lane test runner no longer
   sends the main session the notice "Make a row for this repository's
   tests" for a lane test. The other three runners (`run_common_check`,
   `narrow_path.py`, the acceptance run) keep today's behaviour from
   test-leftover Scope 4. Lane tests are not given the per-test private
   machine or the end-of-run check of `tests/run_guard.py` (owner,
   2026-12-15: 「a」).

## Verification

- Test: Scope 1, as a property. Over reproducibly generated sequences of
  passes, an in-process `Supervisor` and run loop is driven with a stand-in
  process-table reader. In each pass the reader answers, raises
  `subprocess.TimeoutExpired`, raises `subprocess.CalledProcessError`, or
  raises `OSError`, chosen by the sequence, independently for the first and
  any later call in the same pass. Sessions, workers, steps and hook
  requests (`identify`, SessionStart) are interleaved, as are `fetch`
  passes against a stand-in herdr that answers, so that a failure there
  comes from the table alone. The loop never ends
  by an exception, and no request handler answers with an exception that
  ends the connection's task. A use of the table whose read failed changes
  no session's `pid`, `start`, `liveness` or `binding` and no worker's
  attachment. The fault is active after a pass in which a read failed and
  no later read in it succeeded, and it is cleared after the next pass whose
  read succeeded.
- Test: Scope 1, end to end. A Supervisor serving on a state directory of
  its own, whose process-table read is made to fail for a set number of
  calls from its start on by a stand-in loaded into its process, keeps
  answering `audit` across those calls, has recorded its own start time
  from its start, and is ended by `supervisor.py stop` while the read still
  fails.
- Test: Scope 1, the macOS read. On macOS, `process_table()` starts no
  subprocess, seen through a stand-in for the subprocess runner. For every
  process of the test's user that it lists and that
  `ps -axo pid=,ppid=,lstart=,comm=` read just before and just after also
  lists with the same start time, its parent, start time and name equal
  what today's `ps`-based read gives. The same holds for processes the test
  starts with a first command-line word whose last path part differs from
  its executable's name. With a stand-in for libproc: a listing that
  returns 0 makes the read raise; a listing that fills each buffer it is
  given, for a generated number of times, is read again until it does not,
  and the table then holds every pid of the last listing; a process whose
  command line cannot be read is in the table under its parenthesised short
  name; a pid whose `proc_pidinfo` fails with `ESRCH` is not in the table,
  and one whose `proc_pidinfo` fails with `EPERM` is in it with no parent,
  start time or name. An in-process `Supervisor` whose session's process is
  such an `EPERM` entry keeps that session's liveness `unknown`.
- Test: Scope 1, the command watch. A command watch driven on an
  in-process `Supervisor` with a stand-in `System` whose `table()` raises
  `subprocess.TimeoutExpired`, `subprocess.CalledProcessError` or
  `OSError` while an entry is due ends no run-loop step by an exception,
  leaves the due entry in place with the fault active, and acts on it at
  the first step whose read succeeds, clearing the fault.
- Test: Scope 1, the command watch's read. On macOS, `System.table()`
  starts no subprocess. For every process of the test's user listed with
  the same parent by `ps -axo pid=,ppid=,pgid=,stat=,ucomm=` read just
  before and just after, its parent, group, zombie flag and name equal what
  that `ps` read gives; this includes a zombie the test leaves unreaped and
  a process the test starts under a name longer than 16 characters.
- Test: Scope 2. `lane_tests.run_one` on a lane test whose command starts a
  detached process whose environment can be read (a Python process)
  carrying its mark and then exits 0 returns `passed: false` with that
  process's command line in its output. The process is no longer running, and no notice is handed to the Supervisor.
  The same test without the detached process returns `passed: true`.

## Preconditions

Measured 2026-12-15 on this machine:

- M1 (2026-12-15, `~/.local/state/agent-harness/supervisor/serve.err`,
  the log's only `TimeoutExpired`): the traceback runs
  `passes` → `read_files` → `attach_workers` → `Supervisor.table()` →
  `self.processes()` → `process_table` → `subprocess.run(..., timeout=5)`
  → `TimeoutExpired`. `stalls.jsonl` shows a 27.2 s `fetch` hold at
  02:26:05 and a 9.3 s `read_files` hold at 02:26:41 JST. The next record is
  a `reconcile` at 02:28:02, after the restart. The main session saw a
  1-minute load of 223, a 15-minute load of 99 and fseventsd at 242% CPU.
- M2 (2026-12-15 12:36 JST, 1-minute load about 10, 851 processes):
  `process_table()` took 0.11 s, and `ps -axo pid=,ppid=,lstart=,comm=`
  alone took 0.12 to 0.18 s. On main at 969b6cf59, the calls of
  `Supervisor.table()` outside `hold_table()`'s handler are at lines 606
  (`identify`), 634 (SessionStart), 885 (`attach_workers`), 934
  (`unfiled_held`), 947 (observation) and 2431 (`fetch`), and
  `herdr_snapshot()` calls `process_table()` itself (line 1629). The last
  two sit inside `fetch`'s handler (line 2472), which turns a failed read
  into liveness `unknown` for every non-hosted session. Line 2240 already
  catches the error, and line 533 (`Supervisor.__init__`) calls `processes()`
  directly.
- M3 (2026-12-15 12:37 JST, main checkout at 100fb88c2, 10 cores):
  `scripts/check.py` (up to 8 jobs) took 41.5 s wall clock, 63.0 s user and
  36.2 s system time. Every pytest suite passed, and no leftover process
  was reported. The 1-minute load went from about 10 to 17.8 during the run.
  `check_records.py` and `check_repo_shape.py` failed on the main checkout's
  local state (104 `RECORDS-FAIL` lines on human-input withdrawals that name
  no existing item; `_dev/plan/` still present). That is not a test
  failure.
- M4 (transcripts of the main sessions): the lane test runner's leftover
  notices came on 2026-12-15 at 11:41, 11:44 and 12:08 JST, all from the
  lane tests of lane 2f736ce9-1. The processes were `host.py` and
  `stand_in_claude.py` under the pytest directories
  `test_the_supervisors_queues_ar0/repos/north` and
  `test_the_supervisors_queues_ar1/repos/south` (`ar` is where pytest cuts a
  directory name at 30 characters). One came on 2026-12-13 at 17:42 JST,
  from a test under `test_stopped_at_the_lane_runne0`. No test in git
  history has a name beginning `test_the_supervisors_queues`. The test was a
  lane test in `_dev/explore/inv-timeout/lane-tests/`, which `kept.end`
  removed when the lane closed (PR #1167, landed 12:15 JST). Lane tests run
  from `_dev/explore/lane-tests/` in the worktree. `tests/conftest.py`
  (with `tests/run_guard.py`'s per-test private machine and its end-of-run
  leftover failure) is not on their path.
- M5: no part of the farm limits how many checks, lane-test runs or
  acceptance runs go at once. Each `scripts/check.py` runs up to
  `min(8, cpu_count)` commands in parallel.
- M6 (2026-12-15 12:57 JST, 1-minute load about 11): an in-process read
  through libproc (`proc_listallpids`, `proc_pidinfo` with
  `PROC_PIDTBSDINFO`, `KERN_PROCARGS2`) listed 583 processes in 0.082 to
  0.091 s. `process_table()` listed 872 in 0.097 s. All 582 processes in
  both had the same parent, start time and name. The 271 that only the
  `ps` read listed belong to other users (root among them), which libproc
  does not read for this user: `proc_pidinfo` fails for them with `EPERM`
  (pid 1 tried), and for a pid that is gone with `ESRCH`. With the name taken from
  `proc_pidpath`, 37 of 603 differed: login shells (`ps` gives `-zsh`)
  and the Claude CLI, whose executable is named by its version
  (`2.1.346`, where `ps` gives `claude`). Without the command line read,
  the listing took 0.01 s.
- M7 (2026-12-15): a child left unreaped is listed by `proc_listallpids`
  and shown by `ps` with state `Z`, but `proc_pidinfo` with
  `PROC_PIDTBSDINFO` reads it only when its argument is nonzero (XNU sets
  `findzomb` then); with a nonzero argument it gives `pbi_status` 5
  (`SZOMB`), the parent, start time, group and short name. Read that way
  and named by `pbi_name` cut to 16 characters and stripped, all 530
  processes listed by both agreed with the command watch's `ps` table in
  parent, group, zombie flag and name; the read took 0.002 s, the `ps`
  table 0.021 to 0.025 s. `Watch.act()` calls
  `System.table()` at `command_watch.py:320` with no handler, from
  `Driver.step()` (`supervisor.py:2842`); `read_once` catches the errors
  of the reads at lines 138 (`read`) and 288 (`observe`) (main at
  969b6cf59).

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

- A limit on the machine's load or on how many checks, lane-test runs or
  acceptance runs go at once (M5; load-line removed the earlier load gate)
  (owner, 2026-12-15: 「A」, to leaving load alone since Scope 1 keeps the
  Supervisor running under it).
- Changes to the tests now on `tests/`. A full check on main at 100fb88c2
  left no process (M3).

## Execution notes

- Scope 1, Supervisor: `Supervisor.table()` now raises `TableUnreadable` (a `RuntimeError`, so no existing
  `except ValueError` swallows it) when the table cannot be read. `hold_table()` keeps the failure for the pass
  (`pass_failure`), so no second read runs in the same pass; a read outside a held pass records the fault itself.
  The fault is `process table` / `read`, set on a failed read and cleared on a successful one. Uses skip as follows:
  `attach_workers` returns, `read_work`'s process check is left as it was, `observe` raises to its callers
  (`status_event` stops that event, the attempt-finish path goes on without the observation), an inbox event is left
  in place for the next pass, a farm `submit` request is held by the Resident and served again in the next
  `read_files` pass, and `fetch` returns before any
  session update when the held read failed or `herdr_snapshot()`'s own read failed. Only a failure of herdr itself
  reaches the `unknown`/`herdr watch` handling. `Supervisor.__init__` records `precise_start(os.getpid())`.
  `read_work` no longer sets the per-work `process` fault `process table unreadable`; the table fault replaces it.
- Scope 1, macOS read: `darwin_process.process_ids()` (buffer starts at 4096 pids and doubles while the listing
  fills it; a result of 0 or less raises `OSError`), `read_bsd_info()` (nonzero argument, so a zombie reads),
  `process_table()` and `command_table()`. The Supervisor's table leaves out ESRCH and zombies, keeps other failures
  with `parent`, `start` and `name` set to `None`, and names a process whose command line cannot be read `(pbi_comm)`.
  `pane_process` now treats a `None` name as empty. The command watch's table leaves out every process that
  `proc_pidinfo` cannot read, and `System.table` keeps no `ps` read, since every user of `System` is macOS-only. Measured here: 859 pids listed, `process_table()` 0.12 s, `command_table()` 0.004 s.
  Against `ps` read before and after: 585 processes of this user, 0 differences in parent, start time and name; the
  command watch's table had 1 difference in 590, a process that changed its name by `exec` between the two reads.
- Scope 1, command watch: `Driver.step()` catches a failed read of `Watch.act()`, records `command watch` / `read`,
  leaves the due entries, and clears the fault when a later `act()` read succeeds.
- Scope 2: `run_marks.end_command()` and `after_command()` return the sweep's `Outcome` (new field `named`, the
  unread processes named) and take `notify`; `lane_tests.run_one` passes `notify=False`, so nothing is printed or
  handed to the Supervisor, and fails the test with each process's command line and working directory. The other
  runners keep `notify=True`. `lane_tests.main_session` and `run_one`'s `session` argument are removed, as nothing
  uses them.
- Verified with disposable scripts, not permanent tests, as the brief bars Spec-grounded permanent tests: a seeded
  property run of 80 sequences of register, identify, work, read_files and fetch passes under TimeoutExpired,
  CalledProcessError and OSError (no exception out, no session or worker change on a failed read, fault active iff
  the last read of the pass failed); a Supervisor served in its own state directory with failing reads (kept
  answering `audit`, recorded its start, ended by `supervisor.py stop` while the read still failed, and the fault
  cleared once reads succeeded); stand-ins for libproc (0 listing, buffer filled 1 and 3 times, ESRCH, EPERM,
  unreadable command line); an EPERM entry keeping a session `unknown`; the command watch under the three errors;
  `lane_tests.run_one` with a Python leftover (`passed: false`, command line named, process ended, no notice), with
  a `/bin/sh` leftover (named, left running, `passed: false`) and with none (`passed: true`). The existing 41 tests
  of `tests/`, `check_test_evidence.py` and the gate's `ruff check` pass.
- No premise of the Spec turned out wrong. No defect was found that calls for a permanent test.
- Processes of the `investigate-inv-timeout` worktree (`host.py`, `stand_in_claude.py` under pytest directories
  `test_the_supervisors_queues_ar0` and `_ar1`) were running during this work; they are not from this lane and were left
  alone.
- Fixing review: a farm `submit` request whose table read failed was left in the store as taken, and the farm
  re-serves taken submit requests only at its own start, so it stayed unserved until a restart. Reproduced with a
  Supervisor served in its own state directory whose table read failed while one `register` request was served:
  at the lane's head the session was never registered after reads recovered and the request stayed; after the fix
  it was registered and the request removed. Measured with disposable scripts, not a permanent test. The acceptance
  run also failed on `comment_gate.py` (two docstrings the lane added); both were removed.

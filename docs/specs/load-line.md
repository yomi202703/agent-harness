# load-line

## Aim

A lane test fails only because of its own work, not because the machine is
busy: its time limit counts the CPU time its processes use, not wall-clock
time, and a test that hangs is still stopped. The load gate of lane-load,
which made every agent wait at a low load (f-ah-20261212-223322,
f-ah-20261213-032907), is taken out.

## Scope

The owner's words:

- 2026-12-12, on seeing every agent stop at "running PreToolUse hooks… 6/7":
  「でみんな止まってるんだけどなんで？」 ("everyone has stopped, why?"),
  「君も止まった」 ("you stopped too"); on the cause: 「これ作った理由何だっけ？」
  ("why did we make this again?"), 「なんで20とかなんだろ。低くね」 ("why 20?
  isn't that low?"); on recording it: 「ideaにしておいて」 (idea row
  t-ah-40c6dba7f6ce6b12f43e2a3523dea324). 「1」 to setting the spacing to 0 in
  the main checkout, and 「2ok」 to ending the waiting hook processes
  (failure f-ah-20261212-223322).
- 2026-12-13: 「意外とまだ進めそうだって感じたので別のideaやりましょう」,
  starting this investigation.
- 2026-12-13, asked whether an agent's shell commands should still wait for
  the load (keeping the hook, since agents start browser tests from their own
  shells) or only the harness's own runs should (removing it): 「1」, keep it.
- 2026-12-13, asked how the line is let go once the load falls (all at once,
  a command waiting only while the load is at or over the threshold, or
  spacing only the commands that arrived while it was over): 「a」, all at
  once. This replaces the spacing of lane-load S1.
- 2026-12-13, asked whether the threshold should be set from measurement
  under 27: 「50くらいは？」; told that the lane tests of lane-load L3 passed
  their limits at 27 to 50, so 50 would not have held them:
  「じゃあ負荷じゃないのかなんか。負荷自体を起点にする以外があるのか」 (so maybe
  it is not the load; is there a way that does not start from the load
  itself?). Offered counting a lane test's time limit in the CPU time its
  processes use rather than in wall-clock time (with a larger wall-clock
  limit kept for a test that hangs), capping how many heavy runs go at once,
  or running tests at a lower priority: 「1」, the CPU-time limit.
- 2026-12-13, asked whether the load gate (the hook and the harness's own
  waits) then goes, since a test no longer fails only for the machine being
  busy, or stays as a guard at about 50: 「1」, it goes. This replaces the
  answer above that an agent's shell commands still wait for the load, and
  lane-load S1 and S2.
- 2026-12-13, asked how the wall-clock limit kept for a hung test is set:
  「一般的に負荷はpcのどのくらいだとpcが耐えられなくなるかを調べるべき」 (find out
  at what load a PC can no longer bear it), then 「1」 to raising the load in
  steps to measure it (M10); then 「1」 to the wall-clock limit being 12 times
  the test's own limit, over the largest slowdown seen (11.5, M10).
- 2026-12-13, asked whether the narrow path's run of the gate, limited to
  3600 wall-clock seconds, takes the same rule: 「1」.
- 2026-12-13, told by the bare check that macOS offers no ready way to read,
  during a run, the CPU time of a test's processes that have already ended
  (M13): 「1」 to counting what is seen, each process at the last CPU time read
  from it once a second, the wall-clock limit stopping what escapes.
- 2026-12-13, told by the second bare check that agents the agent host starts
  still take the hook from the template (M11), that the `git grep` of the
  Verification would find unrelated names, that deleting `load_wait.py` would
  make running agents' shell calls refused (M15), and that reaped children's
  CPU time can be read while their parent runs (M14): 「ok」 to correcting
  M11, narrowing the `git grep`, keeping `load_wait.py` as a script that
  exits 0, and counting reaped children in S1 with no time counted twice.
- 2026-12-13, told by the third bare check that Playwright starts its
  browser in a process group of its own (M16), so S1 read by process group
  would not count a running browser: 「1」 to reading every descendant of the
  test's own process, followed by parent links, instead.
- 2026-12-13, after a second opinion from ChatGPT (`/chatgpt-app 相談`;
  conversation 6b1d9b00-ea98-83ee-a8c5-4d79b4337088), told that keeping an
  ended process's last reading while also adding its parent's reaped
  children counts the same time twice: 「ok」 to summing only the descendants
  running at a reading and taking the largest sum so far, which may fall
  short but never runs over.
- 2026-12-13, told that a CPU-time limit sums every core, so a test running
  work in parallel uses more CPU time than wall-clock time, and shown that
  serial runs here use 0.6 to 0.8 of it (M17): 「1」 to keeping
  `limit_seconds` as it is, as CPU seconds, the instructions for lane tests
  saying that a parallel test needs a limit of the CPU time it uses in all.

The work, as settled:

- S1: `lane_tests.py` stops a lane test, and reports that it did and which
  limit it passed, when the CPU time (user and system) of the test's
  processes passes its `limit_seconds`, or when its wall-clock time passes 12
  times its `limit_seconds`. The CPU time is read once a second with
  `proc_pid_rusage` from every descendant of the test's own process, found by
  following parent links at each reading, those that have left its process
  group included (M16). Each reading sums, over the descendants running at
  that reading, each one's own time and that of the children it has reaped
  (M14); the test's CPU time is the largest such sum read so far. An ended
  process is not added on its own, so no time is counted twice; what it used
  is counted only once a descendant still running has reaped it, and what a
  process orphaned to launchd used is not counted. The count may so fall
  short and never runs over; a test that escapes the CPU limit stops at the
  wall-clock one. Read once a second, the CPU limit may be passed by up to
  what the test uses in a second before it is stopped. `limit_seconds` keeps
  its value and now means CPU seconds summed over the test's processes; the
  text that asks an agent for lane tests (`harness/farm/kept.py`, "a limit is
  at most 600 seconds") says so, and that a test running work in parallel
  needs a limit of the CPU time it uses in all (M17). The
  bounds on `limit_seconds` (each at most 600, all at most 1800) stay as they
  are.
- S2: the load gate goes: the entries of `harness/hooks/load_wait.py` in
  `harness/config/claude-settings.json` and `harness/config/codex-hooks.json`,
  `scripts/load_gate.py`, `harness/config/load-gate.toml`, the waits in
  `todo_v3.py`, `integrate.py`, `narrow_path.py` and `lane_tests.py`,
  `AGENT_HARNESS_LOAD_PASSED` in `tests/conftest.py`, `tests/test_load_gate.py`
  and README's section on waiting for the machine's load. This replaces
  lane-load S1 to S3. `harness/hooks/load_wait.py` itself stays, reading its
  input and exiting 0 at once, since agents already running hold its absolute
  path in their settings, and a missing script makes `python` exit 2, which
  Claude Code and Codex take as refusing the call (M15).
- S3: the narrow path's run of the gate (`run_landing` in
  `harness/farm/narrow_path.py`) is stopped by the rule of S1 with
  `CHECK_SECONDS` (3600) in place of `limit_seconds`: CPU time of its
  processes past 3600 s, or wall-clock time past 12 times 3600 s.

Measured:

- M1: the line cannot drain while calls arrive faster than one per spacing.
  `Gate.arrive` puts a call behind any live waiter whatever the reading
  (lane-load S1 as amended, 「２」), and `Gate.turn` lets the first in line go
  only once the spacing has passed since the last let-go, also when the load is
  far under the threshold. A Claude Code agent runs its shell calls one after
  another, so each agent has about one call in the line, and with N agents the
  line lets each agent's next call go about every N × 30 s. Once a line forms
  (any call arriving at or over the threshold), it keeps itself formed while the
  arrivals outpace it. At about 22:27 JST 2026-12-12: load 3.7, eight
  `load_wait.py` waiters aged 6 s to 2 min 24 s.
- M2: each waiter reads `harness/config/load-gate.toml` once, at its start
  (`machine_gate()` in `wait()`), so setting the spacing to 0 did not reach the
  waiters already in line; only ending them did.
- M3: every checkout's waiters share one line under
  `~/.local/state/agent-harness/load-gate`, each judged by its own checkout's
  `load-gate.toml` (lane-load Execution notes: an orphaned waiter of a scratch
  clone with the threshold at 0 headed the machine's line and held every
  command behind it at load 3).
- M4: the main checkout's `harness/config/load-gate.toml` holds `seconds = 0`
  under `[spacing]`, uncommitted, as of 2026-12-13 03:02 JST; the committed value
  and every lane worktree's is 30. The hook in `~/.claude/settings.json` runs the
  main checkout's `harness/hooks/load_wait.py`, so it reads the 0.
- M5: why the gate was made: lane-load L3 (2026-12-11, TDF lane 39e249bd-1:
  three lane tests stopped at their time limits, no assertion failed, at load
  27 to 50) and f-ah-20261211-024752 (a test failed in acceptance at load 40 to
  68). The latter turned out to be a race in the test itself, at any load,
  fixed in commit 10e0409b6 (lane-load Execution notes). No failure record from
  2026-12-11 to 2026-12-13 03:05 JST other than these two and
  f-ah-20261212-223322 names a load or a time limit.
- M6: why 20: 10 CPUs (Apple M5, 4 performance and 6 efficiency cores); a quiet
  machine read 4.7 to 6.2; 20 + two unseen check runs of about 3 each (the
  lag of the 1-minute average behind runs let go every 30 s) = 26, under 27,
  the lowest load at which a check was seen stopped (`load-gate.toml`,
  lane-load Execution notes). That margin exists only because of the spacing.
- M7: macOS's load average counts runnable threads, not CPU time used: at
  03:02 to 03:04 JST 2026-12-13, with several agents and their pytest runs at
  work, the 1-minute load read 13.3 to 21.1 while `top` showed 15 to 32 % of
  the CPUs idle and the processes' summed %CPU was 194 to 385 of 1000. Samples
  every 5 s: `_dev/explore/load-line/measure/load-20261213.tsv` (epoch,
  1/5/15-minute load, waiters, summed %CPU, headless browsers, pytest
  processes), recording until about 07:03 JST.
- M8: of the harness's runs, only `harness/workers/scripts/lane_tests.py`
  `run_one` limits a test by time: `process.wait(timeout=limit_seconds)` on
  wall-clock seconds from its start (each at most 600, all at most 1800), then
  `end_group` ends the test's process group. The narrow path's gate run has a
  wall-clock limit of 3600 s (`CHECK_SECONDS`, `harness/farm/narrow_path.py`);
  the farm's gate and the acceptance run have none (lane-load L2).
- M9: CPU time of a fixed piece of work holds while its wall-clock time does
  not. 03:10 JST 2026-12-13, 3 000 000 SHA-256 rounds in one Python process,
  three times normally and three times under `taskpolicy -b` (background, the
  efficiency cores), at a 1-minute load of 12.3 to 15.2: CPU time 1.85 to 1.95
  s, wall clock 1.89 to 3.89 s.
- M10: what a raised load does to this machine. 03:16:52 to 03:26:53 JST
  2026-12-13 (`_dev/explore/load-line/measure/stress.py`, output
  `stress-20261213.txt`; the main checkout's threshold set to 1000 for the run
  on the owner's word and set back to 20 after), with 0, 15, 30 and 45
  processes that only spin the CPU beside the agents' own work, a probe every
  10 to 13 s (600 000 SHA-256 rounds, wall over CPU time; worst wake-up delay
  of 20 sleeps of 10 ms):

  | spinners | 1-minute load | wall / CPU | worst wake-up, ms |
  | --- | --- | --- | --- |
  | 0 | 10.5 to 14.6 | 1.02 to 2.29 | 3.0 to 22.2 |
  | 15 | 12.0 to 52.3 | 4.27 to 7.55 | 3.9 to 61.8 |
  | 30 | 49.0 to 55.6 | 5.33 to 11.53 | 5.0 to 34.5 |
  | 45 | 54.9 to 86.4 | 7.35 to 10.36 | 3.2 to 85.1 |

  The probe's CPU time stayed 0.301 to 0.338 s in every phase. Above about 10
  (the CPU count) the wall-clock slowdown follows the load over 10. Nothing
  failed: `tests/test_load_gate.py` passed at every step, wall clock and CPU
  time (user + sys) 14.9 s and 8.0 s at load 12.8 alone (03:16), 63.6 s and
  16.9 s (sys 12.9) at 49.2, 42.8 s and 6.7 s at 52.6, 62.2 s and 6.9 s at
  64.7. With the threshold back at 20 at a load of 83.6, the agents' shell
  calls waited until the 1-minute load fell under 20, about 03:28.
- M11: the owner removed the `load_wait.py` hook from `~/.claude/settings.json`
  by hand (2026-12-13, file changed 03:29 JST: 「私がhookを外したため対応できました」);
  from then a Claude session started from it, as herdr starts them, does not
  wait for the load. Agents the agent host starts still do:
  `ClaudeAdapter.declare` (`harness/agent_host/claude.py`) builds their
  settings from the template, which still declares it (`harness/config/claude-settings.json`,
  `harness/config/codex-hooks.json`), so `harnessctl install` would write it
  back; the harness's own waits (`load_gate.start_run` in `todo_v3.py`,
  `integrate.py`, `narrow_path.py`, `lane_tests.py`) are still in place.
- M12: the gate stopped every agent a second time, 03:20 to 03:28 JST
  2026-12-13 (f-ah-20261213-032907), during M10's raised load: the head of the
  line was a pytest run of an agent's shell (pid 90616, not M10's), which
  judged by its own checkout's threshold (M3) while the main checkout's read
  1000, and seven hooks waited behind it.
- M13: on macOS a parent's CPU time does not take in its ended children while
  it runs. 03:45 JST 2026-12-13: a Python process that ran three children of 1
  s of spinning each, all waited for, read 0:00.05 under both `ps -o time` and
  `ps -S -o time` afterwards. The bare check (2026-12-13) found the same from
  documentation: `getrusage(RUSAGE_CHILDREN)` covers only ended children that
  were waited for and only in the process that waited, psutil's children
  times are 0 on macOS, and a process orphaned to launchd takes its
  accounting with it.
- M14: a parent's reaped children's CPU time can be read from another process
  while the parent runs: `proc_pid_rusage` (libproc, flavor
  `RUSAGE_INFO_V2`) gives `ri_child_user_time` and `ri_child_system_time`, in
  Mach time units (`mach_timebase_info`). 03:55 JST 2026-12-13, the same
  three-children process of M13 read 0.056 s of its own and 0.866 s of reaped
  children (the children spun 1 s each in wall-clock time on a busy machine).
- M15: `python3` given a script path that does not exist exits 2 (03:55 JST
  2026-12-13); a PreToolUse hook exiting 2 blocks the call in Claude Code and
  Codex (second bare check, 2026-12-13).
- M17: serial test runs here use less CPU time than wall-clock time, browsers
  included. 04:15 to 04:20 JST 2026-12-13, TDF 75efd05 cloned to the
  scratchpad, measured by `_dev/explore/load-line/measure/cpu_of.py` (every
  0.5 s, the largest sum over running descendants of own plus reaped
  children's CPU time; and `wait4` of the whole tree at its end), at a load of
  16.7 to 18.0: `structured/verify/tests/test_agency_search.py` 19.4 s wall,
  11.7 s sampled, 13.7 s by `wait4`; `structured/verify/tests` (440 passed)
  110.2 s wall, 81.9 s sampled, 91.0 s by `wait4`. The common checks of
  agent-harness, TDF, MSprimary and jev-radar (`.agent-harness-check`) all run
  pytest without parallel workers. A test that runs work in parallel (TDF's
  `mutate.py` ran a pool of six, lane-load L5) can use more CPU time than
  wall-clock time.
- M16: Playwright's browser runs in a process group of its own, not the
  test's. 04:05 JST 2026-12-13, Playwright for Python (`/opt/homebrew`,
  Python 3.14) launching headless Chromium: browser process group 98948, the
  launching process's 98666 (the third bare check: playwright-core's process
  launcher starts the browser with `detached` on every platform but Windows).
  Its parent chain still leads back to the test: the browser's parent is
  Playwright's driver, a child of the test's process.

## Verification

- Test: End to end, a lane-tests run. In a lane worktree, `lane_tests.py` is
  run for real over a `tests.json` of four tests while processes that only
  spin the CPU hold the 1-minute load at 50 or more: a test whose own CPU time
  stays under its limit while its wall-clock time passes it passes; a test
  whose CPU time goes into a Playwright Chromium it keeps open is stopped near
  its limit in CPU time; a test
  that spins one CPU past its limit is stopped near its limit in CPU time and
  reported as past its CPU limit; a test whose CPU time is spent in child
  processes that each start and end between two readings and are reaped by a
  parent in the test is stopped the same way; a test that sleeps is stopped at 12 times its limit in wall-clock
  time and reported as past that. The item says the load readings, each
  test's CPU and wall-clock time and what was reported, and every spinner is
  ended before the item ends; while spinners run no agent's shell call waits
  (S2).
- Test: End to end, the narrow path's gate run, with `CHECK_SECONDS` set low
  in the lane's copy: a gate command that spins past it in CPU time is
  stopped and refused with a message naming the CPU limit; one that sleeps is
  stopped at 12 times it.
- Test: End to end, the gate gone. `harnessctl install` into a temporary home
  writes no `load_wait.py` hook for Claude or Codex; with the 1-minute load
  held over 20 by spinners, an acceptance run and a lane-tests run start at
  once. `git grep -w` finds no `load_gate`, `load-gate` or
  `AGENT_HARNESS_LOAD_PASSED` outside `docs/`, `_dev/` and
  `tests/EVIDENCE.jsonl`, and an agent whose settings still name
  `harness/hooks/load_wait.py` runs its shell calls with no wait and no
  refusal.
- Test: A property of the stop. For many reproducibly generated sequences of
  readings of a test's processes (processes appearing, using CPU, ending and
  being reaped by their parents at set times, with a clock the test sets), the
  run is stopped at the first reading at which the largest sum so far, over
  the test's descendants running at a reading (those in other process groups
  included), of each one's own and its reaped children's CPU time, passes the
  limit, or when the clock passes 12 times it, whichever comes first, and the
  report names which; the sum never exceeds the CPU time the processes
  used. The result depends on no real clock.
- Test: Mutation testing of the stop: the CPU-time sum, the taking of
  the largest sum, the factor of 12 and the choice of which limit to report
  are altered one small change at a time, only the fast tests that reach
  them run, one run at a time, and the item says which alterations no test
  noticed.

## Preconditions

- The main checkout's uncommitted change to `harness/config/load-gate.toml`
  (M4) is discarded before the lane's PR lands, since S2 deletes the file
  (owner's act). Until then it keeps the harness's own waits at spacing 0.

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

- Limits a test sets inside itself (a wait for a process or a file within
  some seconds): only the limits the harness puts on a run are changed.
- The farm's gate and the acceptance run get no limit; they have none now
  (M8).

## Execution notes

Built: `scripts/cpu_limit.py` holds the stop of S1, used by `lane_tests.run_one` and the narrow path's gate run; the gate is gone (S2). Choices left open here: an ended process not yet reaped still shows as a child and can be read, so it is left out by `ri_proc_exit_abstime`; CPU time past the limit and the wall clock reaching 12 times it at one reading is reported as the CPU limit.

Measured 2026-12-13, 48 spinners, 1-minute load 53 to 68 (41 samples while the tests ran, 54.8 to 67.9); all spinners ended.

| lane test (limit) | CPU read | wall | reported |
| --- | --- | --- | --- |
| own CPU under the limit (10) | 5.98 s | 42.4 s | passed |
| CPU in a Playwright Chromium kept open (10) | 10.46 s | 12.1 s | past its CPU-time limit |
| one CPU spinning (10) | 10.05 s | 74.3 s | past its CPU-time limit |
| 155 ended children, each at most 0.22 s of wall clock (8) | 8.20 s | 19.1 s | past its CPU-time limit |
| sleep (5) | 0.01 s | 60.0 s | past its wall-clock limit of 60 s |

- Chromium's 7 processes, in 2 process groups, were all gone after that test.
- At load 53 an acceptance run, a lane test and the gate each began 0.04 to 0.05 s after the call; a headless Claude agent whose settings named `harness/hooks/load_wait.py` ran its shell call, the hook exiting 0.
- Narrow path, `CHECK_SECONDS` 3 (load about 7): a spinning command refused at 3.90 s of CPU read ("passed its CPU-time limit of 3 seconds"), a sleeping one at 36.0 s of wall clock.
- `harnessctl install` into a temporary home wrote no `load_wait.py` hook and dropped one planted there. The `git grep -w` finds nothing.
- Mutation: 25 alterations of `scripts/cpu_limit.py`, 24 noticed. Unnoticed: the last wait not shortened to the wall-clock limit, which stops up to a second late.

Premises that turned out wrong, or not covered:

- Preconditions name one uncommitted change in the main checkout. There are two: `harness/hooks/load_wait.py` also holds an added `return 0` (seen 04:32 JST), and this lane rewrites that file. Discarding either before the merged code is in place turns the wait back on for agents already running.
- M11: `~/.claude/settings.json` names the hook again (file changed 03:33 JST).
- Verification 1 says four tests and lists five cases; five were run.
- "While spinners run no agent's shell call waits" did not hold: an agent of another session, running a scratch clone of the harness with its own old hook, had a call held from about 04:59:40 until the load fell under 20 (failure record). S2 does not reach copies of the harness made before it.
- The stop ends the test's process group, as before. A process a test starts in another group is counted but not ended by it; Chromium ended by itself.

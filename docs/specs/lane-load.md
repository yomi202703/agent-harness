# lane-load

## Aim

A check run on this machine fails only because of its own work, not because
other checks running at the same time load the machine. agent-harness holds
as standard, for every repository it works in, that while the machine's
load average is over a threshold nothing the harness or an agent it starts
runs begins: it waits, telling no kind of command from another, and when
the load falls the waiting ones are let go one at a time, a set time apart.

## Scope

The owner's words:

- 2026-12-11, on lane tests timing out: 「懸念は負荷なのかもねぇ。」, then
  「はい」 to recording it as an idea.
- 2026-12-11, in investigation test-kinds: the load average reaches 50 to
  60 at times (「一時負荷が50~60くらいに言って」), and
  「e2eを結構回していることがあってそれが原因に直接繋がっています」. The
  machine-wide limit was split off from test-kinds (owner: 「1」).
- 2026-12-12: 「agentharnessのideaをどんどん解決していきたい」, starting this
  investigation (idea row t-ah-870d10832895b4cbfc974544354c55f9).
- 2026-12-12, asked whether to limit browser tests at once, stretch the
  limits with the load, or both: 「数なのか負荷で数えるのか。」 (by count or by
  load); then, of the two together: 「緩めの数とちゃんとしたロード数で絞るみたいな感じ？」
  (a loose count and a proper load figure), and 「OK」 to the reading that
  the load average is the gate a start waits on, the count a loose cap that
  bounds how many start together on one low reading, and a spacing after
  each start lets the load average take in the run just started. The
  threshold, the cap and the spacing are set from measurement.
- 2026-12-12, asked where the limit is taken (at a browser's launch, around
  the harness's commands, or in each repository's conftest):
  「起動する場所って重要なの？というか負荷だけを測ればいいんじゃないの.というかこのテストってagentharnessのためのスクリプト、というわけではなくagentharnessに標準装備するための機能、だよ」
  (where a browser starts does not matter, the load alone may be what is
  measured, and this is a feature agent-harness holds as standard, not a
  script for agent-harness's own tests).
- 2026-12-12: 「ok」 to the limit judging by load alone, with no knowledge
  of browsers; the harness's own runs (farm gate, acceptance, lane tests)
  waiting at their start; and an agent's own run going through one standard
  command that waits for the load, a hook refusing an agent's test run that
  does not.
- 2026-12-12, told that a hook sees only a command's text, so a script
  that runs tests inside it (the `mutate.py` of L5) passes unseen, and
  offered telling test runs by their text, a stand-in `pytest` on `PATH`, or
  telling nothing apart: 「じゃあもう負荷だけでよくね.めんどくせえ」 (just the
  load, then); then 「OK」 to every command of an agent and every run of the
  harness waiting alike while the load is over the threshold, the waiting
  ones let go one at a time a set time apart when it falls, and no cap on
  how many run at once and no telling of commands apart. This replaces the
  loose cap and the standard command of the two entries above.
- 2026-12-12, of the three failures the row holds: 「1」 to taking up
  f-ah-20261211-024752 (the gzip test failing under load) here, and
  splitting f-ah-20261211-023547 and f-ah-20261211-033501 off as test
  isolation (Follow-ups).
- 2026-12-12, told by the lane that only commands that waited were spaced,
  so a command arriving under the threshold began at once even while
  others still waited, and that spacing every command would hold the
  machine to one command per spacing, the dropped cap: 「２」 to a command
  arriving while others still wait in the line taking its place behind
  them, with no wait once the line is empty; and, put to the owner with
  it, the end-to-end item from an agent checking the spacing on commands
  that waited together, not on one agent's commands sent one after another
  once the load has fallen.

The way the limit works, as settled:

- S1: while the 1-minute load average is over a threshold, a command does
  not begin: it waits until the average is under it. When it falls under,
  the waiting commands are let go one at a time, a set time apart, so they
  do not all begin on one low reading. A command that arrives while others
  still wait takes its place behind them in the line, whatever the reading;
  one that arrives when the line is empty and the average is under the
  threshold begins at once. A command already running is never
  stopped or paused. The wait knows nothing of what a command does: not
  whether it runs tests or drives a browser, nor which repository it is in.
- S2: the waits are in two places. The runs the harness starts (the farm's
  gate, the acceptance run and lane tests) wait in the harness's own code.
  Every command an agent the harness starts runs through its shell tool
  waits in a hook before it begins.
- S3: the threshold and the spacing are set from measurement on this
  machine: the load one check run adds and how long the load average takes
  to show it (L10, L11). The work writes each value with the measurement
  it was set from.
- S4: f-ah-20261211-024752 is this work's: its test failed under load,
  and the work shows it does not fail so once the waits of S2 are in
  place.

Measured (L1 to L9 on 2026-12-12 unless dated otherwise):

- L1: the machine has 10 CPUs (`sysctl -n hw.ncpu`).
- L2: four places run a repository's tests, and only one has a time limit.
  `harness/workers/scripts/lane_tests.py` runs each lane test of an
  investigation's `lane-tests/tests.json` with its own `limit_seconds`
  (at most 600, at most 1800 for all) in wall-clock seconds, and kills the
  test's process group when it passes the limit. The farm's gate
  (`run_common_check` in `harness/farm/integrate.py`), the acceptance run
  (`run_acceptance` in `scripts/todo_v3.py`) and agent-harness's route
  (`scripts/check.py`, a pool of `min(8, cpu_count)`) run with no limit.
  Nothing in any of them waits for, or counts, a run of another lane.
- L3: on 2026-12-11 TDF lane 39e249bd-1's first lane-tests run stopped three
  tests at their limits (210, 600 and 270 s) with no assertion failed, at
  load averages of 27 to 50 measured by its agent; its second run, after the
  agent made the tests faster, passed 11 of 11, its main-side test taking
  about 135 s of its 150 s limit at a load near 48. At 02:15 JST the load
  averages read 68.8, 41.5 and 40.1, the top processes headless Chromium.
- L4: the gates of TDF and MSprimary run pytest over test files that drive
  Playwright's Chromium; jev-radar's gate does too. Browser launch sites in
  tracked Python: TDF 23 in 18 files, MSprimary 2, jev-radar 3. They start
  the browser in the tests' own code and fixtures, not through one shared
  place. Installed browsers under `~/Library/Caches/ms-playwright`:
  `chromium-1234`, `chromium-1255`, `chromium_headless_shell-1234`,
  `chromium_headless_shell-1255`.
- L5: E2E runs also start outside any harness command. At 14:25 on
  2026-12-11 an agent's own `mutate.py` ran TDF's `structured/verify/tests`
  on a pool of six, 17 Chromium processes in all (test-kinds M13). At 00:51
  on 2026-12-12 an agent session cloned lane `lane/7cf8abc4-1` of
  `investigate-tgroup-land` into its scratchpad and ran TDF's whole gate
  command there from its own shell.
- L6: nothing on the machine records the load over time (test-kinds M12).
  Load averages at 00:51 to 00:52 on 2026-12-12 read 6.35 to 9.56 with no
  Playwright browser running.
- L7: the failures this row holds. f-ah-20261211-024752: an agent-host test
  failed alone in an acceptance round of a comments-only change, at load 40
  to 68; its sets of names before and after `agent_close` differed by a
  transient `cursor.json.PID.tmp`. f-ah-20261211-023547: a test's own
  Supervisor (`tests/agent_host_fixtures.py`, `serving`, stopped only in its
  `finally`) was left running 2 h 11 min under parent pid 1 in a lane's
  worktree, and the landing ended with exit 6. The fixture starts it in
  pytest's own process group, so a kill of that group (as `lane_tests.py`
  does) ends it, and a kill of the pytest process alone does not.
  f-ah-20261211-033501: a test of `scripts/setup_repo.py` registered a step
  in the live Supervisor's registry, whose launch after the temporary
  repository was gone ended the Supervisor.
- L8: the live registry (`~/.local/state/agent-harness/supervisor/registry.sqlite3`)
  still holds `appeared` queue events under 50 distinct test directory
  names in pytest's temporary root, 45 of the events under
  `test_new_sets_up_the_path_give0`, the latest at 04:59 on 2026-12-11.
- L9: a counting semaphore made of N files each held by an exclusive
  `flock` is released by the operating system when its holder exits, kill -9
  included, so a crashed run leaves no slot taken. macOS ships no `flock`
  command; GNU parallel's `sem --id NAME -j N` keeps its counter under
  `~/.parallel/semaphores/`, per user, and its `--semaphore-timeout` takes
  the slot anyway after a wait.
- L10: TDF at 3afb3ca, cloned to `_dev/explore/lane-load/measure/tdf`,
  `structured/verify/tests/test_agency_search.py` run alone at 01:00 on
  2026-12-12: 13 passed, 1 skipped (no linked structured DB), 13.8 s wall
  clock, 6.8 s user. Sampled every 5 s: 4 Playwright browser processes at
  85 to 106 % CPU in all while it ran; the 1-minute load average went from
  5.32 to 5.76, within its swing of 5.15 to 6.34 in the minute before.
  Samples: `_dev/explore/lane-load/measure/one-20261212-005927.load`.
- L11: the same clone's `structured/verify/tests` run at 01:03:54 to
  01:05:19 on 2026-12-12: 401 passed, 48 skipped, 85.1 s wall clock, 46.0 s
  user and 11.9 s system, so under one core on average. The machine was not
  quiet: Playwright browser processes of other runs were up from 01:03:04,
  before it started, and after it ended, and the 1-minute load average had
  risen from 5.4 to 13.8 by its start. During it the average went from 13.8
  to a peak of 22.1 at 01:04:28 and was 12.6 at its end; what part was its
  own cannot be told apart from these samples. Samples beside L10's.

## Verification

- Test: End to end, from an agent. In an agent session the harness starts
  in a worktree of the lane, processes that only spin the CPU are started
  until the 1-minute load average is over the threshold; then several
  shell commands are sent at once, from subagents of the agent running at
  the same time, each writing its start time to a file. While the average
  stays over the threshold no start time is written; once the spinning
  processes are ended and the average falls under it, every command
  begins, no two of these start times closer than the spacing. A command
  sent while those still wait begins after them, and a command sent once
  none waits begins at once. A command begun before the load rose runs to
  its end without a pause. The item says the readings, the start times and
  the spacing seen, and every spinning process is ended before the item
  ends.
- Test: End to end, from the harness. The same raised load is made, then a
  lane-tests run, an acceptance run and the farm's gate command are started
  for the lane; none begins its command while the average is over the
  threshold, each begins after it falls, a set time apart, and a lane
  test's time limit is counted from its command's beginning, not from the
  wait. The item says the times seen.
- Test: A property of the release. For many reproducibly generated
  sequences of load readings and arrivals of commands, given to the release
  with a clock the test sets: no command is let go at a reading over the
  threshold, no two that waited in the line are let go closer than the
  spacing, no command that arrived while others waited is let go before
  them, a command that arrives when the line is empty under the threshold
  begins at once, and every waiting command is let go once the readings
  stay under the threshold long enough for each to take its turn. The
  result depends on no real clock.
- Test: The failure of S4. `tests/test_agent_host_record.py`
  `test_a_closed_agents_record_is_gzipped_and_nothing_is_removed`, run
  through the wait twenty times while TDF's `structured/verify/tests` is
  started through the wait over and over beside it, passes every time; the
  item says the load readings over the runs.
- Test: Mutation testing of the release: the threshold comparison, the
  spacing and the letting go one at a time are altered one small change at
  a time, only the fast tests that reach them run, one run at a time, and
  the item says which alterations no test noticed.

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

- A test that leaves a process behind or writes outside its temporary
  directory (f-ah-20261211-023547, f-ah-20261211-033501): split off as test
  isolation (Follow-ups).

## Follow-ups

- t-ah-3b330be1088725b03d85d7beedcf28d4: Keep a test inside what it was given: a test leaves no process running after it ends, however its run ends, and writes nothing outside its own temporary directory, the live Supervisor's registry (~/.local/state/agent-harness/supervisor) included. From investigation lane-load, which split these off as test isolation rather than load (owner, 2026-12-12: 「1」). Failures: f-ah-20261211-023547 (a test's own supervisor.py serve, started by tests/agent_host_fixtures.py serving in pytest's process group and stopped only in its finally, left running 2 h 11 min under parent pid 1 in a lane's worktree, so the landing ended with exit 6) and f-ah-20261211-033501 (a test of scripts/setup_repo.py registered step 5589 in the live Supervisor's registry, whose launch after the temporary repository was gone ended the Supervisor). Measured 2026-12-12: the live registry still holds appeared queue events under 50 distinct test directory names in pytest's temporary root, 45 of the events under test_new_sets_up_the_path_give0, the latest at 04:59 on 2026-12-11.

## Execution notes

Built (commits af8519fba, ddcdf9f4c, ee0ec3411):

- `scripts/load_gate.py` is the release. `harness/hooks/load_wait.py` is the hook: it is declared for the shell tool in both templates (`Bash|Monitor` in `claude-settings.json`, `Bash` in `codex-hooks.json`, timeout 2147483 s so the vendor never times out first).
- The harness waits in `todo_v3.run_acceptance`, `integrate.run_common_check`, `lane_tests.run_one` (once per lane test, before its process starts, so `limit_seconds` counts from the command's beginning) and the narrow path's run of the gate (`narrow_path.run_landing`, reached from `narrow_path.land`).
- `harness/config/load-gate.toml` holds the threshold (20) and the spacing (30 s), each with the measurement it was set from (S3). One check run of TDF `structured/verify/tests` alone took the 1-minute average from 5.5 to 6.9 on average and 8.8 at most; the average is a 60 s exponential average renewed every 5 s (201 renewals: the 1- and 5-minute figures give the same running count, median difference 0.18), so it trails runs let go every s seconds by about 60/s runs. 20 + 2 x 3 = 26 stays under 27, the lowest load at which a check was seen stopped (L3). The 8-spinner step I measured was not clean (other lanes' tests ran at the same time, load 28), so the rise curve comes from the kernel's formula, which the renewals confirm.
- Choices the Spec leaves open: waiting ones go in order of arrival (a ticket file each, held with `flock`, so a killed waiter leaves no place taken); a command that arrives on an empty line under the threshold begins at once, and since the amendment of S1 (332762819) one that arrives while a live waiter is in the line takes its place behind it whatever the reading (`Gate.arrive`; places whose holder has exited are cleared first); a run started inside a run that already waited (`AGENT_HARNESS_LOAD_PASSED` holds the pid of the waiter, honoured only while that pid lives) does not wait again, and the hook never skips. The tests set that variable so they do not wait on the real load.

Premises that turned out wrong:

- Verification 1 expects an agent's several commands to be waiting together. A Claude Code agent runs its commands one at a time (a reply of four Bash calls reached the hook one by one), so only one waited, and when it was let go at load 18.8 the next three arrived under the threshold and began 0.2 s apart. Spacing those too is not possible without the chain above. With four commands that did wait together (four parallel subagents of one session) the result is below. Put to the owner, who amended S1 and Verification 1 (332762819, 「２」): a command arriving while others wait queues behind them, and the item checks the spacing on commands that waited together.
- A lane's agents get the hook from the Supervisor's main checkout, and herdr-started Claude sessions from `~/.claude/settings.json`, so the hook reaches them only once this is on main and `harnessctl install` has been run (not run here; `install` into a temporary home shows the hook written). Codex agents started through the host also need the kept schema updated: the installed codex 0.177.1 differs from `harness/agent_host/codex_schema.json` and the host refuses it (unrelated to this work).
- S4 is not shown at the load it failed at. The gzip test passed 20 of 20 with TDF `structured/verify/tests` looping through the wait beside it, but the load stayed at 9.3 to 11.9, so the wait held nothing back. The test also had a race of its own, at any load: its `before` snapshot of the agent directory could catch `cursor.json.PID.tmp`, which the Supervisor writes and renames while the test lists the directory. The review fixed it (commit 10e0409b6): both snapshots leave out names of that `NAME.PID.tmp` form. With the gap between write and rename widened to 0.2 s in a scratch clone, the old test failed 5 of 5 on that very difference and the fixed one passed 10 of 10; unwidened, the fixed one passed 20 of 20 in the lane at load 5 to 10.
- A process that keeps the load over the threshold and can only be ended by an agent's command cannot be ended by that agent: its commands wait too.

Observed (2026-12-12, machine of 10 CPUs, spinners ended before each item ended, none left):

- Agent: a private Supervisor of a clone of this branch started a Claude Code agent in this worktree. A command begun at 01:55:19 and 02:00:39 ran its 240 ticks with a longest gap of 1.01 s through the rise. With 30 spinning processes, load 22.5 to 39.0 for 76 s, four commands waiting in the line: none began. Spinners ended 02:02:45; the commands began 02:03:50 (load 19.84), 02:04:20 (15.41), 02:04:51 (12.69), 02:05:21 (11.03): gaps 30.1, 30.3, 30.8 s. A Codex agent (`gpt-6-luna`) ran its command in 5 s at load 8.8 and, with the threshold set to 0.5 in the scratch clone only, was held 46 s with one place in the line.
- Harness: on a throwaway copy of this lane, a lane-tests run, an acceptance run and the gate command were started at load 22.8 (02:09:11). None began for 75 s (load to 44.7). After the spinners ended (02:10:26) they began 02:11:35 (19.84), 02:12:05 (13.96), 02:12:36 (11.49): gaps 30.2, 30.3 s. The lane test had a 45 s limit and ran 20 s, after waiting 205 s, and passed.
- Mutation testing of `load_gate.py` (29 alterations, `tests/test_load_gate.py` -k release / each_run / looks_until, one run at a time): the first run missed 10 (arrival order, begin-at-once, `wait()` itself); after the tests were strengthened 3 are not noticed: leaving the let-go place in line (equivalent, `wait()` removes it in `finally`), dropping the `0 <=` bound of the spacing (only differs when the clock is set back), and removing the file lock (only matters between processes at the same instant; the tests are single-threaded, and the one-at-a-time order is also held by the line and by writing the time before leaving it).

Review (2026-12-12, commits 10e0409b6 and f04a1aabe):

- `python3 scripts/check.py` passed 68 of 68 on f55981f96, and `tests/test_load_gate.py` 8 of 8.
- The fixture that sets `AGENT_HARNESS_LOAD_PASSED` in `harness/workers/scripts/tests/conftest.py` was reached by nothing: with the threshold set so the gate never opens and the fixture removed, all 27 tests there passed in 5 s. It is removed. The one in `tests/conftest.py` is needed: without it `tests/test_local_pr_review.py` and `tests/test_test_kinds.py` hang on the closed gate.
- After the amendment of S1 (commits ae9003bc6, e086e69fe): `Gate.arrive` puts a command behind any live waiter whatever the reading. The property test, tightened to the amended item, failed on 332762819 (a command began at once under the threshold while four waited) and passes on ae9003bc6; removing the clearing of exited holders' places from `arrive` fails it too.
- Amended Verification 1, run through the hook script itself (`harness/hooks/load_wait.py`, the machine's gate under `~/.local/state/agent-harness/load-gate`) from a driver, not from an agent's subagents: the agent-to-hook path is unchanged by the amendment and was observed above. A command begun at 10:17:02 ticked 920 times through the rise, longest gap 0.29 s for a 0.25 s tick. 25 spinning processes; load at or over 20 from 10:17:24 to 10:18:53, at most 52.16. Four commands sent at once at 10:17:23 (23.08): no start written in that time. Spinners ended 10:17:49. Starts: 10:18:54.2 (19.75), 10:19:24.4 (13.07), 10:19:54.6 (8.78), 10:20:24.8 (6.70): gaps 30.2, 30.2, 30.2 s. A command sent at 10:18:54 (19.75) while three still waited began 10:20:55.7, 31.0 s after the fourth. A command sent once the line was empty, at 4.76, began 0.1 s later. No spinner was left.
- My first try of that run found the machine's line headed since 02:47 by an orphaned `open_pr.py merge` that a test had started in my scratch clone while that clone's threshold was set to 0 (the fixture experiment above): a place that could never be let go, so under the amended S1 every command arriving behind it waited at load 3. I ended it (it was mine), and the line cleared at the next arrival. Every checkout's waiters share the one line in `~/.local/state/agent-harness/load-gate`, each judged by its own checkout's `load-gate.toml`.

Review round 2 (2026-12-12):

- Main 6a8ec93fb was merged in (a28ba2ceb); `tests/EVIDENCE.jsonl` conflicted only in lines both sides appended, and all of both were kept. After it, `python3 scripts/todo_v3.py acceptance --row t-ah-870d10832895b4cbfc974544354c55f9` passed at load 5.5 (475 passed, 2 skipped).
- The amendment of S1 (332762819) is met on this branch by `Gate.arrive` (ae9003bc6): `tests/test_load_gate.py` passes 7 of 7, its property item checking each clause of the amended Verification item.

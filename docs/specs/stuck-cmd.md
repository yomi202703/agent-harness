# stuck-cmd

## Aim

A shell command an agent runs does not wait without end on input that will
not come, and when one waits so all the same, someone is told before a
person happens to look. On 2026-12-12 three commands of Claude Code agents
waited so, for 1 h 18 min, 6 h 15 min and about 2 h 20 min, and nothing in
the harness noticed (f-ah-20261212-195352, f-ah-20261212-195406,
f-ah-20261212-195421).

Read and measured on 2026-12-12 (Claude Code 2.1.346 unless named):

- Lane workers run with `CLAUDE_WORKER_ENV` of
  harness/workers/scripts/flags.py: background tasks off and Bash limits of
  24 h (docs/specs/escalation.md), so a foreground command may wait 24 h. A
  background command of a local interactive session has no limit.
- `main merge` ran in the main session's background shell, whose standard
  input under Claude Code 2.1.335 was a unix socket that never closed;
  scripts/main reads standard input whenever it is not a terminal. Under 2.1.346 a Bash command's standard input is
  `/dev/null`, and its standard output and error a regular file under
  Claude Code's `tasks/`.
- `claude -p "reply with exactly: ok"` with the user settings printed
  nothing and still ran after 60 s, the Stop waiter
  (harness/hooks/supervisor_waiter.py, `asyncRewake`, timeout 2147483 s) its
  child and waiting for it to end; with the waiter returning at once it
  ended in 3.0 s. Claude Code's hooks page says `-p` ends async hooks at
  teardown; the measurement contradicts it, so a later version may end the
  hang by itself. The harness's own `claude -p` runs and the host's agents
  load no user hook.
- The agent host's named pipe `in.fifo` stays in each agent's directory
  after the agent closes. `head -c 3000` on a
  pipe held open as the host holds it (`O_RDWR`) still waited after 3 s; on
  a unix socket file it ended at once (`Operation not supported on
  socket`). agent-host chose the pipe for macOS's 104-byte socket address
  limit (f-ah-20261120-151345); `control.sock` already binds and connects by
  its short name from inside its directory (`socket_directory` of
  harness/supervisor/supervisor.py).
- macOS `ps` gives no wait channel, so what a process waits in is not read
  from outside; a process waiting on input uses no processor time.
- A message sent while a foreground command waits: with Claude Code's
  defaults the command was moved to the background and the agent answered;
  with `CLAUDE_WORKER_ENV` the message stayed `Queued` while the command
  waited.
- With `CLAUDE_WORKER_ENV`, a line appended to the command's output file and
  then SIGTERM to its shell's process group (each Bash shell leads a group
  of its own; `claude` and its hooks are in others) gave the agent `Exit
  code 144`, the output and the line, and the agent went on.
- Of 27,568 foreground Bash calls in the transcripts on this machine, 27
  ran past 10 min and 2 past 30 min.

The owner's words, 2026-12-12, in this investigation:

- 「ok」 to item 1, and 「oK」 to item 2 as first put.
- To replacing the host's pipe with a unix socket: 「a」; on the 104-byte
  limit: 「深いとwindowsが耐えられないよね」; then, on the host being Unix-only
  already (away-mode: 「Windows には対応しない。macOS と Linux だけでよい。」)
  and on binding by the short name as `control.sock` does: 「OK」 (item 3).
- To having a watcher judged by processor time, which does not see the
  waiter's polling loop: 「1」; to a notice, then the command stopped after
  a further span: 「2」 (item 4).
- 「止まっているagent本人って、laneだよねinvestigateが固まることってあるっけ？
  それを考慮するならmainに送る方が良いよね」, then 「ok」; then 「知らせはagent
  自身に確認させるのか？そしてagentがみて、これは解決しなさそうだと思ったなら
  そいつがkill判断エスカレーションでも良さそうだけど。」, and, on the measured
  `Queued`, 「OK」 to the main session and an investigate agent being told
  of their own commands and judging them, and the main session being told
  of a lane worker's (item 4).
- 「1」 to 10 min; 「3」 to stopping 5 min after the notice; 「2」 to nothing
  keeping it from being stopped; 「1」 to stopping the whole command with a
  line saying why written first; 「1」 to watching Claude Code agents alone
  (item 4).
- To the bare check's findings (the load gate's waiters; Mach ticks): 「ok」
  (item 4).
- To the ChatGPT app's review (2026-12-12): 「1」 to output that grows
  meaning not idle; on a command that goes on within the 5 min,
  「そんなことあり得るのか？agentが止まっていると判定したのに動くって」,
  「それlaneが並列時にどうなるんだ？ちゃんと正確に判定できるのか？」 and, on a
  contended command still getting about 87 s of processor time in 10 min at
  the highest load recorded (68.8 on 10 cores, computed) and no case of one
  going on found, 「動き出すってのが想像できないが、」, then 「1」 to stopping
  it whatever it does in those 5 min; 「ok」 to the change-over of item 3;
  「ok」 to the review's smaller points as now written; and 「いや、
  mutationtestingはいらないや」.
- To the second bare check's finding that `claude -cp` is print mode with
  no `-p` argument: 「ok」 to a `claude` without a controlling terminal, or
  with a print flag alone or in a cluster of short flags, being print mode
  (item 1). On Linux: 「3」, macOS alone (`## Non-goals`). On Claude Code's
  undocumented `shell-snapshots/` and `tasks/`: 「1」 to checking them at
  each new version (item 4). To no report in print mode and a test that
  does not need the hang reproduced: 「OK」 (item 1, `## Verification`).
- 2026-12-13, on the 600 s limit of a lane test: 「1」 to tests setting the
  10 min and 5 min shorter (item 4).
- 2026-12-13, on main having removed `scripts/main`'s `merge` and `split`
  (`investigate` now `inv`, remain-skill) and the load gate (load-line):
  「1」 to item 2 naming `idea` and `inv` and the load gate's clause of
  item 4 and its Verification parts going.

## Scope

1. **The Stop waiter does not wait in a print-mode session.** When the
   `claude` process the waiter runs under (its parent, measured) was
   started in print mode, `main` of harness/hooks/supervisor_waiter.py
   returns 0 at once: no background report (it serves a kept agent's item,
   and its `submit` can take more than 4 s), no waiter lock, no notice file.
   The session is in print mode when that `claude` has no controlling
   terminal (a Bash command's has none, an interactive session's always
   has one, measured), or when its argument vector as the kernel holds it
   (`KERN_PROCARGS2`) has, before any `--`, an argument that is `-p` or
   `--print`, begins with `--print=`, or is a cluster of short flags with
   `p` before the first flag that takes a value (`claude -cp` ran in print
   mode, measured). A prompt's text is never such an argument. In any other
   session, and on any system but macOS, it waits as today.
2. **`scripts/main` does not read a socket or a device as a text.**
   `Argv.rest` (the text of `idea` and of any word whose text may come on
   standard input) and `word_inv` read standard input only when it is a
   pipe or a regular file; anything else is no text. A word whose text is
   optional goes on with none. A pipe whose writer never closes is still
   waited on.
3. **An agent's input is a unix socket, which no reader can wait on.** The
   host takes the Supervisor's lines through a stream socket (`AF_UNIX`,
   `SOCK_STREAM`) `in.sock`, mode 0600, in the agent's directory in place of
   `in.fifo`. Host and `serve` bind and connect by that short name from
   inside the directory as `socket_directory` does (under its lock, no
   `await` meanwhile); the vendor's working directory is not changed.
   - Only `serve` writes, under its `flock` on `writer.lock`. It connects
     and writes without blocking and sends a bounded amount per turn of its
     loop, so a vendor that stops reading holds back only its own lines.
   - A connection with no host fails at once.
   - A connection's end is not the end of the vendor's input; the host
     closes that only on its own end or the Supervisor's word to close.
   - The host takes a new connection only after reading the previous one to
     its end and relaying its whole lines in order; the bytes after its last
     newline are dropped and their count recorded for that connection.
     `serve` sends nothing on a new connection until the host has recorded
     taking it. This replaces the SIGUSR1 exchange.
   - Holding its `host.pid` lock, the host removes an `in.sock` an earlier
     host left, then binds. `create` makes no pipe.
   No Supervisor speaks both ways: one that finds a live host with
   `in.fifo` and no `in.sock` shows on the page that the agent must be
   resumed and leaves it until closed. From each directory whose host is
   not alive the Supervisor removes `in.fifo` alone, holding its `host.pid`
   lock: the one exception to agent-host's 「終了時にgzip、削除はowner」.
   This replaces, in docs/specs/agent-host.md, item 2's pipe, SIGUSR1
   exchange and `ENXIO`, item 3's FIFO and its mode, item 5's `Transport`
   through the pipe, and the Verification items on those.
4. **A command that waits idle is noticed.** Every 30 s the Supervisor
   reads the commands of each Claude Code agent it knows, foreground or
   background: each child of the agent's `claude` that is a shell Claude
   Code started for its Bash tool (sourcing a file under `shell-snapshots/`),
   with its descendants. Hooks, MCP servers and other children are not
   commands. A command is idle when, over 10 min of readings no two more
   than 60 s apart on the monotonic clock, its processes stayed the same,
   together used less than 1 s of processor time, and its output file did
   not grow. A longer gap (sleep, restart) starts the 10 min again.
   The 10 min and the 5 min below are 600 s and 300 s unless the
   Supervisor starts with `AGENT_HARNESS_IDLE_SECONDS` or
   `AGENT_HARNESS_STOP_SECONDS`, which tests alone set.
   - A process is known by pid and start time (`PROC_PIDTBSDINFO`).
     Processor time is user plus system from `PROC_PIDTASKINFO`, Mach ticks
     converted to seconds with `mach_timebase_info`.
   - A reading where a live process could not be read is no evidence of
     idleness; a zombie is no live process.
   - The output file is the regular file under Claude Code's `tasks/` that
     the command's shell holds as standard output, never a file a
     descendant redirected to.
   These two forms (the `shell-snapshots/` shell, the `tasks/` output file)
   are Claude Code's own, not documented. Each time the models job
   (harness/supervisor/models_job.py) reads a new Claude Code version, it
   runs one `claude -p` with claude-haiku-5-5 and no user settings in a
   scratch directory, has it run one Bash command, and checks both forms on
   that command's shell. If either fails, the Supervisor judges no command
   idle and stops none until a later version passes, shows that on the
   page, and tells the main session.
   An idle command is shown on the page on its agent's line (command line,
   time idle, processes) and told once per idle span through the route the
   Supervisor uses for that agent (`wake_kind`):
   - of the main session or an investigate agent, to that agent, which
     judges whether to stop it, let it wait or take it to the main session;
     it is no longer idle once it uses processor time, writes or ends;
   - of a lane worker, which cannot read a message while its command waits,
     to the main session; 5 min later it is stopped unless it has ended,
     whatever it does meanwhile, and nothing keeps it from being stopped.
     The notice time and deadline are kept in the registry across restarts.
     Stopping it: each process is checked again by pid and start time; a
     line saying the harness stopped the command and after how long idle is
     appended to the output file; SIGTERM goes to the shell's process group
     and each descendant seen outside it; 5 s later SIGKILL to those alive;
     any still alive is shown on the page.

## Verification

- Test: the waiter run under a stand-in parent with no controlling
  terminal, or with `-p`, `--print`, `--print=` or `-cp` in its arguments,
  returns at once and reports nothing; under one with a terminal and a
  prompt holding `-p` as text it waits. `claude -p` with a prompt under the
  user settings ends and prints its reply, and an interactive Claude Code
  session in herdr still receives a notice written to its waiter's file.
- Test: `scripts/main idea` and `scripts/main inv`, in a repository the
  test makes, each with standard input one end of a socket that stays open,
  end without reading it; given a text on a pipe and in a file, each reads
  it.
- Test: for an agent the host starts in a directory whose path is longer
  than 104 bytes, `head` on every entry of its directory ends within a bound
  (an error on the socket counts as ending) while it runs and after it
  closes; it takes the lines `serve` sends before and after a Supervisor
  restart and a resume, its input stays open across them, and a line a
  killed `serve` left in part is dropped and recorded. A live host with a
  pipe is left running and shown; a closed directory loses `in.fifo` alone.
- Test: the idle rule over an injected process table and clock: processor
  time just under, at and over 1 s, spread over processes; a pid reused
  with another start time; a process that could not be read; a zombie; a
  growing output file; a reading gap over 60 s; and a
  Supervisor restart within the 10 min and within the 5 min. A version
  check that fails (a shell without `shell-snapshots/`, an output file not
  under `tasks/`) leaves no command judged idle and tells the main session.
- Test: a real Claude Code agent with `CLAUDE_WORKER_ENV`, as a worker of a
  lane the test makes, runs in the foreground a command whose shell starts
  a child and a grandchild that ignores SIGTERM, then opens a pipe no one
  writes; with the two spans set to 60 s and 30 s, the main session the
  test stands in for is told within 2 min of the command's first reading,
  every process of the command is gone within 3 min while `claude` and its
  hooks live, and the agent's result holds the
  harness's line. A real agent with Claude Code's defaults, as an
  investigate agent, running the same in the background, is itself told and
  the command is not stopped. A command using processor time and one whose
  processes change are first seen read by the watcher, then not found idle.
  The test starts no Supervisor against
  the owner's running herdr (herdr-socket's rule).
- Test: over many argument vectors generated from fixed seeds (print flags
  alone, in clusters, after `--`, inside a prompt's text, beside flags that
  take a value), the waiter's rule finds print mode exactly when item 1
  says; and over many sequences of readings generated from fixed seeds
  (processor time, process sets, output sizes, gaps, restarts) on an
  injected clock, a lane worker's command is stopped
  exactly when it had 10 min of idle readings and 5 min more passed
  without its end, and no other command is ever stopped.

## Preconditions

- Measured 2026-12-12: `claude -p` under the user settings does not end
  while the Stop waiter runs, and ends in 3.0 s when it returns at once.
- Measured 2026-12-12: no agent host was alive (12 directories under
  outputs/agents).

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

- The 24 h limit of a lane worker's foreground command stays.
- Items 1 and 4 are for macOS alone (owner, 2026-12-12: 「3」), though
  code-audit keeps the harness's Linux branches: on Linux the waiter waits
  as today and no command is watched. No Linux machine is at hand to test
  them on.
- The agent host is not made to run on Windows.
- A Codex agent's commands are not watched: the ledgers kept from
  2026-11-27 hold 2 writers and 6 reviewers, all Claude; they are added when
  a Codex agent works a lane or an investigation.
- Item 4 is no general finder of commands that will never end: one that
  waits while polling (as the Stop waiter), writing or starting processes
  is not found idle, nor work by children that start and end between
  readings. Item 1 removes the one such case known.
- No mutation testing (owner, 2026-12-12).

## Execution notes

Premises found wrong:

- The herdr route refused any agent that was not idle or done, so it could not
  carry item 4's notice to an agent in a turn. `herdr agent prompt` (0.9.0)
  itself refuses only a blocked agent; this notice alone is now sent to a
  working one.
- A test run has no controlling terminal, so item 1 counts a waiter it starts
  as print mode. The two existing tests of a waiting waiter now run it under
  tests/stand_in_parent.py.
- herdr investigate agents are registered as work of kind `worker` too; a lane
  worker is the one whose work has a role of writer or reviewer, or a lane.
- `claude -p --no-session-persistence` still writes a Bash command's output
  under `tasks/`, so the version check runs with it.
- main (e86d789c3, merged into this lane) took out what items 2 and 4 name:
  remain-skill removed the words `merge` and `split` of `scripts/main` and
  renamed `investigate` to `inv`, and load-line removed `scripts/load_gate.py`
  and with it every place in the load gate's line. On the owner's 「1」 the
  Spec was amended (8493ef572): tests/test_main_stdin.py runs `idea` and
  `inv`, and the watch reads no gate, nor any process's open files.

Choices the Spec leaves open:

- A lane worker's 5 min run from the notice time even when no main session can
  be told; telling is tried again at each reading. The main session is the one
  that started the lane, else the latest open one of its repository.
- A Supervisor started with a config watches commands only when the config has
  `command_watch`.
- A main session in herdr had no row on the page; it gets one while it has an
  idle command.
- kept-wait (main b794d0492) made the waiter read and hand on a notice without
  importing the harness. Item 1's check still reads the parent through
  darwin_process; if that fails, the waiter waits as in any session not in
  print mode. kept-wait's test of a failed restart runs the waiter under
  tests/stand_in_parent.py with a terminal.

Measured (Claude Code 2.1.346):

- tests/test_command_watch_live.py, with a test Supervisor and a stand-in
  herdr: the main session was told 631 s after the command was first seen,
  every process of the command was gone after 938 s with `claude` and its
  waiter running, and the agent's result held the harness's line. The
  investigate agent was told and its command not stopped. The commands that
  use processor time, change processes or (before main removed the gate)
  wait in the load gate's line were read with `command_watch.read` by the
  test and never found idle.
- With `AGENT_HARNESS_IDLE_SECONDS=60` and `AGENT_HARNESS_STOP_SECONDS=30`,
  tests/test_command_watch_live.py: the main session was told 82 s after the
  command was first seen and every process of the command was gone after
  117 s, `claude` and its waiter running; the investigate agent alone was
  prompted about its own command. The lane test live-watch passed the same
  way (84 s, 120 s), again with no gate at d5cf36093 (80 s, 115 s), and
  again after merging main b794d0492 (84 s, 119 s).
- The version check passed against the real `claude` in 12.6 s.
- `claude -p` with the user settings' hooks pointed at this tree (the herdr
  state hook left out) ended in 4 s and printed its reply. The user settings
  themselves point at the main checkout until this lands.
- In a separate herdr session, an interactive `claude` received a notice
  written to its waiter's file.

Not measured: a hosted agent as a lane worker is recognised from its harness
role in code that no test or live run exercises.

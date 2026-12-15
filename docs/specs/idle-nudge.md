# idle-nudge

## Aim

An agent that has sat with no change for a set time is asked by the
Supervisor to check its own work and say where it stands, before the owner
has to come and ask; and lane tests and the narrow path's runs keep no time
limit, the Supervisor's periodic notice taking its place.

The owner's words, 2026-12-15:

- 「確かに、これは全般に言える話だが、何も変化なしで一定時間止まっているagentに関してはsupervisorから進捗報告を促す対応をさせるべきかもしれないな。」,
  then `/main inv idle-nudge`.
- In investigation score-loop, sent here by the main session on the board:
  「laneのテスト上限を撤廃し、その分定期確認を促す設計をinvestigate全体に適用した方が良いと思いました。」,
  and 「A」 to taking it together with this investigation.
- To taking lane tests' limits into this Spec, to the kept agent (the main
  session when there is none) being told of a lane test that runs long,
  to no limit at all, and to the other time limits: 「全部OK. 6完全撤廃でいい。他の時間上限もいらないだろう」
  (items 5 to 7).
- 「OK」 to: Claude Code agents alone; an agent with no background work
  nudged too; an agent shown `working` not nudged; 30 min, then doubling
  spans (no longer, below); the answer in the agent's pane alone, the page showing the time
  of the nudge; a `limit_seconds` left in a `tests.json` read past; a
  Supervisor subcommand given the run's id to stop it; lane workers' 24 h
  Bash limit gone, a worker's command told to the main session as a long
  run is (items 1 to 8).
- To the six findings of the bare check, as shown with the fixes proposed:
  「OK」 (items 2, 7 to 10 and the facts on Claude Code's Bash limits).
- To the second bare check's five findings: on widening the span,
  「3開ける必要ってあるの？」 and 「でも本来30分の段階で動くんじゃないのかい？」,
  then 「はい」 to nudging each 30 min counted from the last turn's end,
  whatever started it, with no widening; and 「はい」 to the host's
  `BASH_MAX_TIMEOUT_MS` alone at the largest, the text-trim form, no nudge
  for an agent moved away, and the facts on the `-p` default (items 2, 3,
  7 to 9).
- To the third bare check's three findings: 「はい」 to leaving host-run
  agents with no Bash variable and their 30 min / 2 h background limit
  kept, to recording that Claude Code's own background check-ins were not
  seen on this machine, and to keeping the 30 min nudge with no cap
  (item 9, facts).
- 2026-12-16, in the lane, on making the real run with a real Claude Code
  in herdr a lane test (costly and not the same result each run):
  「はい」 to the owner checking it after landing (`## Verification`).

Read on 2026-12-15:

- The owner typed a bare progress question (「どう」, 「進捗は？」 and the like,
  under 40 characters) 57 times in the Claude Code transcripts on this
  machine from 2026-11-11 to 2026-12-15, 28 of them from 2026-12-13 on. On
  2026-12-14 at 10:00 it went to three sessions in the same minute and at
  16:34 to four. The time from the agent's last turn end to the question
  ran from 0 to 519 min, half of the 28 at 53 min or more.
- In all 28 since 2026-12-13 the agent's last words before the question
  said it was waiting: on runs or checks it had started itself
  (ef535b61, 05fe75b7, 4951ac0a, 02bdec0c, 78d92727, 5c04821d, d33cd844), or
  on a `[lane]` message, a landing or an outside reply (51f994f5, 5c04821d,
  a2fdd04d, 78d92727, e45c743d).
- Session d33cd844 (investigation agent-forum), 2026-12-15 UTC: its
  background subagent a64f0886 started, as background commands,
  `until … ! pgrep -f "board_moved" …; do sleep 3; done`, ended its turn at
  08:24:20 with "Waiting for the runs to finish.", and the parent ended its
  turn at 08:24:37 saying the subagent was running. `pgrep -f` matches the
  loop's own shell, so the loop never ended. Nothing reached either agent
  until the owner typed 「どう」 at 12:26:58, 4 h 2 min later.
- harness/supervisor/command_watch.py did not see that loop: a new
  `pgrep` and `sleep` every 3 s change the command's processes, and a
  change of processes resets its 10 min window (`Watch.judge`).
- The Supervisor already keeps, per agent: herdr's or the host's
  `response` (`waiting`, `working`, `blocked`), and from busy-wait the last
  Stop of a Claude Code agent with the ids and types of its background work
  still running (`stops` in the registry, written by `report_background`).
  At 23:10 JST session ef535b61 (name-that-llm) was `waiting`, its last Stop
  41 min old with four shells running.
- Claude Code tells the model, when a Bash command goes to the background,
  "do not poll that file or sleep while waiting. Read the file only if the
  user asks for progress" (tool results in d33cd844). An agent waiting on
  background work by design checks nothing until something wakes it.
- In the transcripts on this machine Claude Code moved a Bash command to
  the background "after running for 180s" 22 times, each a command of a
  subagent. Claude Code's tools reference: a foreground command of an
  interactive session goes to the background at its own timeout, 120 s by
  default (`BASH_DEFAULT_TIMEOUT_MS`) and at most 600 s
  (`BASH_MAX_TIMEOUT_MS`); neither is set in this machine's settings.
  With `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` a command that reaches its
  timeout is stopped instead. In an unattended session (`-p`, an Agent SDK
  application) a background command gets 30 min, or the `timeout` the
  model passes with `run_in_background`, at most 2 h; one moved from the
  foreground gets 30 min from the move. In a `-p` run whose prompt is
  passed as text both defaults are 10 min. `BASH_DEFAULT_TIMEOUT_MS` above
  1800000 (above 600000 for such a `-p` run) replaces the default, and
  `BASH_MAX_TIMEOUT_MS` above 7200000 raises the 2 h; both also raise the
  foreground timeout and its ceiling. Claude Code has no setting for no
  limit
  (https://code.claude.com/docs/en/tools-reference,
  https://code.claude.com/docs/en/env-vars, read 2026-12-15).
- Measured on Claude Code 2.1.347 (2026-12-15): `claude -p` with
  claude-haiku-5-5, `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` and both Bash
  variables at 2147483647, and again at 2147483648, ran
  `sleep 5; echo slept-ok` with no timeout given and returned `slept-ok`
  after 5 s each time.
- The agent host (harness/agent_host) sets neither Bash variable for the
  Claude Code it runs through the Agent SDK; at 23:10 JST no session of the
  Supervisor was host-run.
- Measured on Claude Code 2.1.347 (2026-12-15): `claude -p` with
  claude-haiku-5-5, `--input-format stream-json` and both Bash variables at
  2147483647 ran `perl -e 'sleep 90; print qq(slept-90)'` in the
  foreground; a second user message sent 30 s in was answered only after
  the command ended at 90 s, the command never moved to the background.
  In an interactive session with the defaults such a message moves the
  command to the background (stuck-cmd).
- Claude Code's cost page (https://code.claude.com/docs/en/costs, read
  2026-12-16): "on some accounts, Claude checks on a background command
  that stops producing output while you're away from the terminal", each
  check-in a turn sending the full context, shown as `Background command
  "<description>" is still running`; it names no account, version or span.
  In the transcripts on this machine since 2026-12-01 no such check-in was
  found, and none reached d33cd844 in its 4 h wait.
- Claude Code's own idle check-in of `/goal`
  (https://code.claude.com/docs/en/goal, read 2026-12-15) asks the model,
  once background work has kept an active goal waiting 30 min, to read the
  tasks' output, keep waiting if they progress and fix or stop any that are
  stuck; it then waits twice as long, at most four times the first, and
  makes at most three check-ins between the user's prompts, in interactive
  sessions alone. In the transcripts on this machine since 2026-11-01
  `/goal` was run once.
- docs/specs/text-trim.md item 3 (adopted): a message the harness types
  into a session's tab beginning `[agent-harness] ` is one sentence, what
  it carries as data after that sentence. docs/specs/agent-forum.md item 7
  and docs/specs/session-carry.md item 5 (adopted): nothing is typed into
  the pane of a Claude agent that `moved_away` judges moved to a
  background session.
- Claude Code's hooks reference: the `idle_prompt` Notification fires about
  60 s after Claude stops responding only when no background agent is
  running, and Notification hooks can block nothing
  (https://code.claude.com/docs/en/hooks, read 2026-12-15).
- Time limits on runs today:
  - Lane tests: harness/workers/scripts/lane_tests.py `LIMIT_EACH_S` 600 and
    `LIMIT_ALL_S` 1800; a `tests.json` whose `limit_seconds` passes them is
    refused before any test runs (`load`); a test is stopped when its CPU
    time passes its `limit_seconds` or its wall-clock time 12 times that
    (scripts/cpu_limit.py `wait`, `WALL_FACTOR`). Set by load-line S1
    (d-ah-20261213-042837), the bounds kept from lane-load. The text that
    asks an agent for lane tests says so (harness/farm/kept.py).
  - The narrow path (harness/farm/narrow_path.py, run by
    harness/farm/adopt.py): each item's script `SCRIPT_SECONDS` 600 and the
    run of the gate `CHECK_SECONDS` 3600, by the same rule (load-line S3).
  - Lane workers: `BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS`
    86400000 (24 h) in `CLAUDE_WORKER_ENV`
    (harness/workers/scripts/flags.py).
- Lane tests are run by the round's `lane_stage.py`, not by an agent; a
  test that never ends holds that lane's round. The owner's reason for the
  per-test limit (docs/specs/acceptance-rules.md):
  「終わらないテストが鍵を持ち続ける心配は、1 件ごとの上限で止めて失敗として記録すれば防げる」.
- In investigation baseline of ~/Projects/name-that-llm one run of the
  score command took from 113 s to 91 minutes.

## Repository

~/harness/agent-harness

## Scope

1. **Who is watched.** Each Claude Code agent the Supervisor knows,
   confirmed and not closed, that is the main session or an investigation's
   agent (kept or not). A lane worker is not (item 8 covers its commands),
   nor a Codex agent.
2. **What "no change" is.** An agent has sat with no change when, over
   30 min of readings no two more than 60 s apart on the monotonic clock
   (a longer gap, a sleep or a restart, starts the 30 min again, as in
   command_watch), its `response` stayed `waiting`, no turn of it started
   and the Supervisor delivered nothing to it. Whether its last Stop report
   listed background work running or not does not matter: an agent waiting
   on the owner, a `[lane]` message or a landing is nudged too. An agent
   shown `working` is not: its foreground Bash command goes to the
   background at its timeout, at most 600 s here, where this item sees it.
   The 30 min count from the end of its last turn, whatever started that
   turn, a nudge included; so an agent that keeps waiting is nudged each
   30 min. An agent with an active `/goal` is nudged as any other.
   An agent that `moved_away` judges moved to a background session is not
   nudged, nor is anything else sent for it.
   The 30 min is 1800 s unless the Supervisor starts with
   `AGENT_HARNESS_NUDGE_SECONDS`, which tests alone set.
3. **The nudge.** The Supervisor sends the agent, through the route it uses
   for that agent (`wake_kind`), a text beginning `[agent-harness] ` whose
   one sentence, in the form of text-trim item 3, says how long it has sat
   since its last turn ended and asks it to check what it waits on and
   write where it stands: what runs or what it waits for, how far it got,
   when it expects it to end, and whether anything looks stuck. When its
   last Stop report listed background work running, the id and type of
   each follow the sentence, one per line. The agent's answer is a turn in
   its own pane and goes nowhere else.
4. **Shown on the page.** An agent nudged and the time of its last nudge
   are shown on its line of the Supervisor's page until its next turn.
5. **Lane tests keep no time limit.** `lane_tests.py` runs each lane test
   until it ends: no CPU-time or wall-clock stop, no bound on each test or
   on all together. A `limit_seconds` in a `tests.json` is read past and
   never refused, and the text of harness/farm/kept.py no longer asks for
   one. This replaces load-line S1's stop and its bounds.
6. **The narrow path keeps no time limit.** Its item scripts and its run of
   the gate run until they end (`SCRIPT_SECONDS`, `CHECK_SECONDS` go). This
   replaces load-line S3. scripts/cpu_limit.py goes with its last caller.
7. **A long run is told, not stopped.** While a lane test of a round, or an
   item script or the gate run of the narrow path, runs, the Supervisor
   tells of it once it has run 30 min, and again each 30 min, in the form
   of text-trim item 3, with: what runs (the lane and test id, or the investigation and
   item or gate), since when, its CPU time so far, and whether its output
   grew since the last notice. A round's lane test is told to the lane's
   kept agent, or the main session when it has none; the kept agent's own
   run of the lane tests (`inv NAME lane-tests`, keep-investigate item 3),
   to that kept agent; a narrow-path run, to the agent of its
   investigation, or the main session when it has none.
   The notice names the run's id and the command that stops it: a new
   subcommand of harness/supervisor/supervisor.py given that id. The one
   told judges whether to stop it. A run stopped so ends as a lane test or
   a step that failed today, its process group sent SIGTERM and 5 s later
   SIGKILL, and its result says it was stopped on that command, by which
   session, after how long.
8. **Lane workers' Bash limit is the largest.** `BASH_DEFAULT_TIMEOUT_MS`
   and `BASH_MAX_TIMEOUT_MS` in `CLAUDE_WORKER_ENV`
   (harness/workers/scripts/flags.py) go from 86400000 to 2147483647, the
   largest a Node timer holds as it is; Claude Code has no setting for no
   limit, and without the variables a worker's command would be stopped at
   120 s. A command of a lane worker that has run 30 min is told to the
   main session as item 7 tells a run, each 30 min, and may be
   stopped by the same subcommand. A worker cannot read a message while its
   foreground command waits (stuck-cmd), so the worker itself is told
   nothing. command_watch still stops an idle command of a worker 5 min
   after telling the main session: a stop for idleness, not a time limit.
9. **Host-run agents are left as they are.** The agent host sets no Bash
   variable for the Claude Code it runs. `BASH_MAX_TIMEOUT_MS` is also the
   ceiling of the timeout the model may ask for a foreground command, so
   raising it would let such an agent hold a foreground command, shown
   `working`, that no nudge or message reaches in an Agent SDK session
   (measured). Their background commands so keep the 30 min default and
   2 h maximum of Claude Code: the one time limit this Spec keeps.
10. **A nudged turn is not a kept agent's turn end.** A turn that a nudge
   of item 3 started does not count as a turn end for a lane item the agent
   holds (docs/specs/keep-investigate.md rows T61 and T67, as kept-wait
   amended them): the item's state is unchanged and nothing is delivered
   again. The next turn end not started by a nudge counts as today.

## Verification

- Test: with `AGENT_HARNESS_NUDGE_SECONDS` short, a stand-in Claude Code
  agent the Supervisor knows as an investigation's agent, `waiting`, its
  last Stop report listing a shell running, is sent one `[agent-harness] `
  text, one sentence with the shell's id and type on a line after it, once
  the span has passed since its last turn ended, and the next once the span
  has passed again since the turn that nudge started ended. The same agent
  with no background work in its last Stop report is nudged likewise. A
  gap of over 60 s between readings starts the span again. An agent
  `working`, one that `moved_away` judges moved, a lane worker and a Codex
  agent are sent nothing. The page shows the time of the last
  nudge on the agent's line.
- Test: a `tests.json` with a `limit_seconds` above 600 and limits adding
  up to above 1800 is accepted; a lane test with `limit_seconds` 1 that
  uses over 3 s of CPU time and runs over 12 s ends by itself and passes.
- Test: a narrow-path item script that uses over 3 s of CPU time and runs
  over 12 s with `SCRIPT_SECONDS` gone ends by itself and the item lands;
  nothing imports scripts/cpu_limit.py and the file is gone.
- Test: with the span short, a round's lane test that keeps running is told
  to the lane's kept agent (and, with no kept agent, to the main session)
  with its id, CPU time and output growth, again after the span; the
  stop subcommand given its id ends it, and its result names the
  subcommand, the session and the time it ran. A narrow-path gate run is
  told to its investigation's agent likewise.
- Test: `CLAUDE_WORKER_ENV` holds both Bash variables at 2147483647, and
  the agent host starts Claude Code with neither; a stand-in
  lane worker's command running past the short span is told to the main
  session and is stopped by the subcommand.
- Test: a kept agent's own `inv NAME lane-tests` run that keeps running is
  told to that agent after the span and is stopped by the subcommand,
  after which the item leaves `testing` as a failed run does today.
- Test: a kept agent holding a lane item in `delivered` and one in
  `asked`, each nudged, start and end a turn; the item's state is
  unchanged and it is not delivered again; the next turn end not started
  by a nudge counts as today.
- Owner: a real run, on this machine once the lane has landed: a Claude
  Code session in herdr that starts a background command which keeps
  running and ends its turn is nudged after the span, answers in its pane,
  and is nudged again once the span has passed after that answer.

## Preconditions

- Measured on Claude Code 2.1.347 (2026-12-15), in a `claude -p` session
  with claude-haiku-5-5, `--setting-sources project,local` and a
  `--settings` holding one Stop and one SubagentStop hook that kept their
  input: the agent started a background subagent, which started
  `sleep 100; echo done-sleeping` with `run_in_background` and ended its
  turn. The parent's first Stop listed the subagent (`type` `subagent`,
  `status` `running`); the subagent's SubagentStop listed the subagent and
  its shell; the parent's next Stop, after the subagent's turn ended,
  listed the subagent's shell alone (`type` `shell`, `status` `running`).
  So the parent's Stop report carries the leftover shell of a subagent
  whose turn has ended, as in the d33cd844 case, and item 2 sees it.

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

- Judging from the text of a pane or a transcript why an agent sits.
- Stopping a run on time; only the one told stops it (items 7 and 8), and
  command_watch stops idle commands as today.
- Codex agents (item 1).

## Execution notes

Built (lane 586a5f86-1):

- Items 5 and 6: `lane_tests.py` has no `LIMIT_EACH_S`, `LIMIT_ALL_S`, CPU or wall-clock stop; `load` reads past `limit_seconds`; the text of `kept.py` no longer names a limit. `narrow_path.py` has no `SCRIPT_SECONDS`, `CHECK_SECONDS`; `scripts/cpu_limit.py` is deleted and nothing imports it.
- Items 7 and 8: a run that has no limit leaves a record under `_dev/farm/controller/runs/` of the main checkout while it lives (`scripts/run_records.py`: id, process, which leads its own group, start, investigation, lane, output file, notices told). `harness/supervisor/run_watch.py` (`Runs`, driven by `command_watch.Driver`) reads those records and the lane workers' command readings, and tells the run once it has run one span and again each span. Its CPU time is that of each live process of the run, with the time of the descendants each has reaped (`proc_pid_rusage`), so the time told includes children that have ended. Recipients: a round's lane test goes to the investigation's agent when the lane has an open kept record, else to the main session; the kept agent's own run and a narrow-path run go to the investigation's agent, else the main session; a lane worker's command goes to the main session. The stop is `supervisor.py stop-run ID` (op `stop_run`): the Supervisor writes `stopped` (command, calling session, seconds) into the record first, sends the group SIGTERM, and SIGKILL 5 s later; `run_one` and `narrow_path.run_group` read the mark and put it in the result. A lane test's output now goes to a named file beside its record, so the notice can say whether it grew.
- Item 8: `CLAUDE_WORKER_ENV` holds both variables at 2147483647.
- Items 1 to 4: `harness/supervisor/idle_nudge.py` (`Nudges`, stepped each pass of the Supervisor's loop). Watched: Claude sessions, confirmed, open, not a lane worker (a `work` record with a lane or a writer/reviewer role, or a hosted writer/reviewer), reachable by a wake route, not `moved_away`; a session spawned as a worker is watched only when it is the agent its investigation's `status.json` names (same ledger and attempt id), since every investigation agent carries a `worker` link. The span restarts when a reading is missing for over 60 s, the `response_epoch` changes, `response` is not `waiting`, or the Supervisor delivered anything since (`sent_at`, or a dispatched attempt). After a nudge the span counts again from the send, so an agent whose turn ends is nudged 30 min after that turn's end. `AGENT_HARNESS_NUDGE_SECONDS` sets the span for both the nudge and the run notices.
- Item 4: the session record keeps `nudge` (time, progress of the turn it started) until the agent's turn after the nudge's own turn begins; the page shows it in the sidebar tooltip and at the end of the conversation (`nudged_at` on the agent's row).
- Item 10: the session record counts `nudges`; `lane_agent.Carrier` stores `nudges_seen` when it delivers, and a turn end seen while the count is higher is taken as the nudge's turn: the item is unchanged, nothing is delivered, and the turn is watched again from there.

Choices left open here: both new Supervisor parts are opt-out like command_watch (a config that does not name `idle_nudge`, or `command_watch` for the run notices, runs without them; no config runs both). A run record whose process is gone is left for 24 h before the Supervisor removes it, so a stop mark is not lost to a runner that has yet to read it.

Premise to note: `roles.start_of` gives a hosted lane worker the settings `env` of `CLAUDE_WORKER_ENV`, so a host-run writer or reviewer carries the two Bash variables at 2147483647 although `harness/agent_host` itself sets none; hosted main and investigation agents carry none, as item 9 asks.

Checked by disposable runs (not kept as tests): a `tests.json` with `limit_seconds` 700 on four tests loads; a `limit_seconds` 1 test that spins 4 s of CPU passes; a narrow-path script that spins 4 s lands its change; a stand-in Supervisor stepped by a fake clock nudges a waiting agent each span with the shell's id and type on the line after the sentence, restarts on a 100 s gap, and sends nothing to a working agent, a lane worker, a Codex agent or a moved one; a lane test and a worker command were told after the span and stopped by the subcommand through a running Supervisor, with the result naming the command, the session and the seconds. The lane tests in `_dev/explore/idle-nudge/lane-tests/` cover each `Test:` item, among them the stand-in worker's command read by the running Supervisor's command watch, the kept agent's own `inv NAME lane-tests` run end to end, and the carrier's nudged turn against a running Supervisor and a stand-in herdr. The real run with a Claude Code session in herdr is the `Owner:` item, checked by the owner after landing.

# stray-proc

## Aim

A process that an agent starts while it works on an investigation or a
lane, outside a test run, and whose environment shows the work's mark,
does not outlive that work. When the harness ends the work, it ends
such processes before it removes the work's material, and it does not
remove the material while one of them is left. A process whose mark
cannot be read is handled as today, so a step can still stop on one,
as lane 571aa993-1's follow-main step did on 2026-12-13 on a process
that, under this work, would carry a readable mark (owner, 2026-12-14:
「はい」).

## Scope

1. Mark at launch. Each launch of an agent for an investigation or a
   lane puts one environment variable into the agent's environment. Each
   process the agent starts inherits the variable, except the Codex
   process itself and the shared processes below (owner, 2026-12-14:
   「ok」, after the second ChatGPT review). The value is one per
   work, the same for every launch of it: its kind (investigation or
   lane) and, for an investigation, its name and the `started_at` of its
   `status.json`; for a lane, its lane id. An investigation's value is
   fixed once, when the investigation begins, and recorded in its
   `status.json`; every launch reads it from there. The hosted path
   records it before it starts the agent: today `hosted.py`
   `_start_role` calls `service.start_agent` first, and only then
   `record_investigator`, which writes `started_at` when there is none
   (owner, 2026-12-14: 「ok」, after the fourth check). A tab started again, a
   resume, and a writer and a reviewer of the same lane all carry the
   same value, so a process an earlier launch left is swept at the
   work's end as well. A per-launch identifier would let it survive:
   the tab is started again under a new value, and the sweep at the
   end looks only for that one. An investigation made again under the
   same name has a new `started_at`, and a readmitted row gets a new
   lane id (its suffix counts up, as `190743-1` and `190743-2`), so a
   new life of a work gets a new value. No launch's attempt id is part
   of the value, which the hosted path does not have when it builds the
   launch's environment anyway (`harness/agent_host/service.py`
   `start_agent` calls `adapter.launch` before `agentdir.new_agent_id`)
   (owner, 2026-12-14: 「まあいいかはい」, then, after the ChatGPT
   review, 「はい」 to one value per work).
   The agent is launched on these paths (owner, 2026-12-14: 「ok」,
   after the second ChatGPT review):
   - the herdr path: `harness/workers/scripts/deliver.py` writes the
     start script through `_start.write_script`, as `exec PROVIDER ...`;
   - the Supervisor's hosted roles `investigate`, `writer` and
     `reviewer`: `harness/supervisor/hosted.py` `_start_role`, then
     `harness/agent_host/agentdir.py` `spawn_host`.
   The Supervisor also starts a hosted agent again from what its first
   start saved, the environment included, without passing `_start_role`:
   `harness/agent_host/service.py` `resume`, and
   `harness/supervisor/hosted.py` `continue_as`. On the herdr path,
   `scripts/investigation_resume.py` starts an investigation's Claude
   agent again in its own pane without `deliver.py`: it rewrites the
   saved start script into `resume-<attempt>.sh`, and refuses unless the
   script's body is a single `exec` line, so however the mark goes into
   the herdr start script, the script keeps that single `exec` line
   (owner, 2026-12-14: 「ok」, after the fifth check). A start again for the
   same work keeps the variable: `resume`, and `continue_as` with
   `replace`. `continue_as` without `replace` drops the investigation,
   lane and round, and turns a workflow role into `main`; that start
   drops the variable too, so that no main session carries a work's mark
   (owner, 2026-12-14: 「はい、それで書き足して」). It drops it wherever
   the saved start holds it: in the environment, and for Codex in the
   saved launch arguments that set it for Codex's shell commands
   (owner, 2026-12-14: 「はい」, after the ChatGPT review).
   These shared processes of the whole machine, which an agent may
   happen to start, do not carry the variable, so that no work's sweep
   ends them (owner, 2026-12-14: 「はい」); that another shared process
   may carry it is an accepted risk (Non-goals) (owner, 2026-12-14:
   「ok」, after the second ChatGPT review):
   - Codex: the variable goes only into the environment Codex gives its
     shell commands (`shell_environment_policy.set`), not into the
     environment of the Codex process. The Codex process starts the
     shared `codex app-server --managed-daemon`, which then runs with
     parent pid 1. On 2026-12-14 one such daemon (pid 31996) carried
     the `HERDR_PANE_ID` of the Codex agent's tab that started it.
   - The ChatGPT skill's reaper: `skills/chatgpt-app/scripts/ask.py`
     `start_reaper` starts the one machine-wide reaper detached
     (`start_new_session=True`) with its caller's environment. It
     removes the variable from that environment. Otherwise a sweep
     could stop it in the middle of stopping another work's instance,
     which would leave that instance's helper processes running
     (docs/specs/chatgpt-app-helper-orphans.md).
   The variable is not `AGENT_HARNESS_RUN_OWNERS`. Every agent-harness
   pytest run sweeps that one for owners that are over
   (`tests/run_guard.py`), and an agent's processes are not a test's.
2. Sweep at the work's end. A process belongs to a work only when its
   environment holds that work's value, compared whole. A command line,
   a working directory or an open path never ends a process; it only
   helps name one in a report (the rule of docs/specs/test-leftover.md
   Scope 1). Ending is `scripts/run_marks.py` `sweep`: confirm, SIGTERM,
   wait, then a bounded number of rounds that list the processes again
   and SIGKILL every marked one, those started since the SIGTERM too,
   then confirm gone; one still there after the last round is reported
   as not ended (owner, 2026-12-14: 「ok」, after the second ChatGPT
   review). A process whose environment cannot be read is not ended.
   A sweep runs right before the harness checks a work's path for a
   process that holds it, in this order: the work's agents are ended,
   the work's processes are swept, the list of open files is read again,
   the path is checked, and then it is removed. The list is read again
   because `Removal.held` reads it once and keeps it
   (`harness/farm/row_material.py` `self._held`), so a process the sweep
   ended would otherwise still count as holding the path. The order
   holds at every check of an investigation's directory or a lane's
   worktree that precedes its removal (owner, 2026-12-14: 「はい」):
   - `harness/farm/row_material.py` `Removal`, before it removes an
     investigation's directory under `_dev/explore`, on every route to
     it (row end through `follow_remote`, `remove`, `retry`; the
     `stop-investigation` subcommand is gone since agent-review) (owner,
     2026-12-14: 「ok」, after the fifth check);
   - `row_material.py` `remove_completed_lane` (`follow_remote`, before
     it calls `close_lane.py --after-merge`), `Removal.close_open`
     (before `close_lane.py --row-ended`) and `Removal.lane_material`
     (which runs `git worktree remove --force` itself);
   - `harness/farm/close_lane.py`, before its `git worktree remove`, in
     every mode that runs it (the plain close, `--keep-branch`,
     `--readmit` called from `todo_v3.close_for_readmission`,
     `--abandon`, `--row-ended`, `--after-merge`). Where a check above
     already swept, this sweep finds nothing left, which costs only a
     second look (owner, 2026-12-14: 「ok」, after the fourth check).
     `close_lane.py` checks for a holding process today only on the
     lane's Claude temporary tree (`remove_claude_temp`, `lsof -t +D`,
     which keeps the tree when a process holds it), and checks nothing
     on the worktree before its `git worktree remove` (owner,
     2026-12-14: 「ok」, after the sixth check), so for the worktree the
     steps there are the sweep only: if a marked
     process is left after it, the worktree is kept and the step says
     so. No open-file check is added to `close_lane.py`; reading the
     list again and checking the path apply where such a check already
     stands (owner, 2026-12-14: 「ok」, after the fifth check).
   The work's agents are ended first, in the way that does not bring
   them back. A Claude agent and its host carry the work's value
   themselves, so a sweep would otherwise end them as an unplanned
   death; a Codex agent does not carry it (Scope 1), so only its tab's
   closing or `agent_close` ends it, never the sweep (owner,
   2026-12-14: 「はい」, after the ChatGPT review):
   - a herdr agent ends when its tab is closed. `Removal` closes them
     before these checks today (`stop_lane`, `discard_tabs`).
     `close_lane.py` today closes the lane's herdr runs after
     `git worktree remove` (`close_herdr_runs`) in every mode (owner,
     2026-12-14: 「ok」, after the seventh check). In every mode that removes the worktree it ends
     the lane's agents before the sweep instead: it closes the herdr
     runs and the hosted ones through `agent_close` (owner, 2026-12-14:
     「ok」, after the second ChatGPT review);
   - a hosted agent of the work (role `investigate` for the
     investigation, `writer` or `reviewer` for the lane) is closed
     through the Supervisor's `agent_close`, which marks it closing.
     Otherwise the agent host would take the sweep for an unplanned
     death and start it again from `start.json`
     (docs/specs/agent-host.md Scope 8) (owner, 2026-12-14: 「1」).
   A close asked for is not taken as an end: the sweep comes only after
   the agents' processes are seen gone, since a Codex agent carries no
   mark and the sweep would not end it. An agent not seen gone keeps
   the path, and the step says so (owner, 2026-12-14: 「ok」, after the
   second ChatGPT review).
   From the closing of the work's agents until its path is removed or
   kept, no agent of the work is started. The harness puts an ending
   marker on the work before it closes the work's agents, and leaves it
   there until the path is removed or kept; every launch path refuses
   the start while the marker is there, so neither a new start nor a
   start again comes between the sweep and the removal (owner,
   2026-12-14: 「はい」, after the ChatGPT review; the marker in place of
   a lock held through the span, 「ok」, after the sixth check). The
   marker is put under the work's lock, taken only for that moment, and
   a launch path looks at it under the same lock, so the two do not
   cross. A launch path looks at the marker and records its agent where
   the removal finds the work's agents (the herdr ledger, the
   Supervisor's record of the hosted agent) within one hold of the
   lock, or refuses the start; otherwise a removal that begins between
   the look and the record would miss the new agent. The hosted path
   today starts the agent before it records it, so it changes; how is
   the lane's to choose (owner, 2026-12-14: 「ok」, after the second
   ChatGPT review). The marker stays when the path is kept and when a
   removal stops partway, as by a crash, so no agent of that work is
   started again. A removal can be run again with the marker already
   there (`row_material.py retry` and the other routes go on). The
   marker goes only with the work's path; it is not taken off for its
   age, and no route takes an ended work back to work. Today a kept
   investigation keeps `bare-ending` among what it retains
   (`Removal.investigation_material`; `Removal.remove_material` only
   touches it) (owner, 2026-12-14: 「ok」, after the seventh check), and
   nothing removes it otherwise
   (owner, 2026-12-14: 「ok」, after the second ChatGPT review).
   Nothing today keeps two removals of the same work from running at
   once, and none is added: neither takes the marker off, their sweeps
   may overlap and send a process the same signal twice, and a path
   that is already gone when a removal comes to it counts as removed,
   not as a failure. `close_lane.py` called from `Removal` is part of
   that same ending (owner, 2026-12-14: 「ok」, after the second ChatGPT
   review). No lock is held through the span: `investigation_lock` is a
   waiting `LOCK_EX` flock that ordinary steps also take for a moment
   (`investigate.py` `accepting`, `record_investigator`, the
   Supervisor's `investigation_waits`, `kept.end_investigation`), so a
   launch path that tried it without waiting would refuse an ordinary
   `service.py` `resume` after an agent died, and calls inside
   `Removal` that take it again (`kept.end_investigation`,
   `investigation_material`) would wait on the Removal's own lock,
   since flock locks on separate file descriptions conflict within one
   process (owner, 2026-12-14: 「ok」, after the sixth check).
   The launch paths are the herdr launch, `investigation_resume.py`,
   `hosted.py` `_start_role`, `service.py` `resume` and `continue_as`
   with `replace` (owner, 2026-12-14: 「ok」, after the fifth check).
   For an investigation the marker is the `bare-ending` file
   (`investigation_lock.ENDING`), which `Removal.remove_material`
   already touches under the lock before it closes the tabs; today
   `scripts/investigation_resume.py` refuses to bring the agent back and
   `investigate.py` `accepting` refuses its operations while it exists,
   but the herdr launch and `hosted.py` `_start_role` do not look at
   it. `agent_close` today keeps only that one agent from being started
   again, and `hosted.py` `check_investigation_free` refuses a hosted
   start while `status.json` records a herdr ledger or a hosted agent
   of the investigation is running. A lane has no such marker or lock
   today; the lane that does this work makes one for a lane, and says
   where it is in its Execution notes (owner, 2026-12-14: 「ok」, after
   the fifth and sixth checks). A lane's marker is outside its
   worktree, so it stays while the worktree is being removed and when
   it is kept; the file its lock is taken on is not made anew while
   the work is ending, since a lock on a replaced file locks nothing. A
   start for a work whose path is gone is refused even with no marker
   left, as when a request to start an agent again comes late (owner,
   2026-12-14: 「ok」, after the second ChatGPT review).
   The end of an agent's session ends none of them. A tab that is closed
   or started again leaves a prototype running while the investigation
   or lane goes on (owner, 2026-12-14: 「1」).
   A process that carries the work's value and is still there after the
   sweep keeps the work's path from removal, whether or not it holds the
   path: the path is kept as one held is today, and the step that called
   the removal fails as it does on a held path. A process serving only a
   listening socket holds no path in the directory, and would otherwise
   outlive the work. A process whose environment cannot be read does
   not count as a marked one left; where a check of open files stands,
   one that holds a path in it still keeps the path as today (owner,
   2026-12-14: 「はい」, after the ChatGPT review; 「ok」, after the
   second ChatGPT review).
   A sweep whose own environment holds the work's value neither sweeps
   nor removes: it keeps the path and fails, naming that. This happens
   when an agent of the work runs the removal itself; sparing only the
   sweeping process and those above it, as `run_marks.sweep` does,
   would hide that the mark reached it. The Supervisor does not carry
   the mark, since `supervisor.py start` builds its environment anew
   (docs/specs/test-leftover.md, Execution notes) (owner, 2026-12-14:
   「はい」, after the ChatGPT review).
3. Report. Each sweep names what it ended and what it could not end, in
   its own output only. It does not tell the main session: follow-main
   runs as a Supervisor step with no main session in its environment,
   and a process that was not ended keeps the path (item 2), so the step
   stops as it does today and the main session sees that (owner,
   2026-12-14: 「はい」).
   `Removal`'s reason for keeping a held path is unchanged (owner,
   2026-12-14: 「1. 出さなくて良さそうだ」).

## Verification

- Test: over many reproducibly generated sets of processes, with
  results that depend neither on chance nor on how fast the test runs,
  a sweep for a work ends exactly the processes whose environment holds
  that work's value whole, and none that holds another work's value,
  a value that matches it only in part, no mark, or an environment
  that cannot be read (owner, 2026-12-14: 「ok」, at adoption).
- Test: a `python3` detached as in the incident, `( ... &)` from a
  marked agent's shell with its working directory and log in the
  work's directory, is ended at the work's end, and the directory is
  removed.
- Test: a process started under one launch of a work survives the
  agent's tab being started again, and is ended at the work's end
  together with those started under the later launch.
- Test: a marked process of another investigation or lane running at
  the same time is not ended.
- Test: an unmarked process holding a path in the work's directory is
  not ended, and on a route with a check of open files (`Removal`) the
  removal keeps the path (owner, 2026-12-14: 「ok」, after the second
  ChatGPT review).
- Test: a marked process that ignores SIGTERM, and one that starts a
  child on SIGTERM, are both gone after the sweep. A marked process
  that cannot be ended keeps the path, held or not.
- Test: after `continue_as` turns a work's agent into `main`, neither
  the agent nor a process it starts carries the work's mark. For a
  Codex agent, a shell command run after the same thread is resumed
  does not carry it either, so no shell snapshot brings it back (owner,
  2026-12-14: 「ok」, after the fifth check).
- Test: a Codex agent's first start of `codex app-server
  --managed-daemon`, and a first start of the ChatGPT reaper from a
  marked shell, leave a daemon and a reaper without the mark.
- Test: on the real machine, the mark is read from a process started
  from an agent's shell for Claude and for Codex, each on the herdr
  path and on the hosted path (owner, 2026-12-14: 「はい」, after the
  ChatGPT review, for this item and the ones from the incident's
  `python3` on).
- Test: a launch that comes as the ending marker is put, at points set
  by the test and not by timing, either has its agent found and ended
  by the removal or is refused.
- Test: a removal stopped right after the marker is put leaves the
  work's agents not started again, and a removal run again finishes it.
- Test: two removals of the same work at once both succeed, and the
  path is gone.
- Test: a request to start a work's agent again that comes after its
  path is gone is refused.
- Test: while the marker is there, each launch path refuses: the herdr
  launch, `investigation_resume.py`, `_start_role`, `resume` and
  `continue_as` with `replace`.
- Test: `investigation_resume.py` brings an agent back from a herdr
  start script that carries the mark, as the launch writes it (owner,
  2026-12-14: 「ok」, after the second ChatGPT review, for this item and
  the five before it).

## Preconditions

Measured 2026-12-14 on agent-harness main f4df6b8e5:

- How pid 6108 was started: the agent of investigation native-window ran
  `cd .../_dev/explore/native-window/proto && (python3 server.py >
  run/server.log 2>&1 &)` on 2026-12-08 (kotodane transcript
  `3e63d6b9-9331-442d-b084-8e551d9486c6`). The subshell exits at once, so
  the server's parent is pid 1 from the start. The same agent also wrote
  `electron.sh`, which starts Electron under `nohup ... &`.
- A process started this way inherits the agent's environment: a
  detached `python3` started from this investigation's agent carried its
  `HERDR_PANE_ID`. `scripts/process_reader.py` read its environment for
  both `/opt/homebrew/bin/python3` and `/usr/bin/python3` (the Command
  Line Tools Python). test-leftover found it unreadable for Apple
  platform binaries such as `/bin/sh` and `/bin/sleep`.
  psutil does not promise this: its documentation says `environ()` on
  macOS since Big Sur gives something meaningful only for the current
  process or in particular cases, and may not show changes made after
  the process started. The work rests on the measurement above. Where a
  later macOS stops showing the environment, those processes are
  unread: none is ended, and a path one holds stops the removal as it
  does today (owner, 2026-12-14: 「はい」).
- `HERDR_PANE_ID` alone cannot be the mark. The owner's own pane id is
  carried by desktop processes started from it (AeroSpace,
  `wezterm-mux-server`). Pane ids are short counters, with nothing to
  show they are never reused.
- Codex runs its shell commands with the parent's whole environment by
  default: its configuration reference gives
  `shell_environment_policy.ignore_default_excludes` the default true, so
  names holding `KEY`, `SECRET` or `TOKEN` are kept too.
  The same reference calls `exclude` and `include_only` legacy and adds
  `filters`, whose include entries form an allowlist that can drop
  variables, `set` ones too. `~/.codex/config.toml` sets
  `[shell_environment_policy.set]` and none of `inherit`, `exclude`,
  `include_only`, `filters` or `ignore_default_excludes` (owner,
  2026-12-14: 「はい」).
- Codex keeps shell snapshots in `~/.codex/shell_snapshots`
  (`features.shell_snapshot`, on by default in its configuration
  reference). The two found there, of Dec 11, export the environment of
  the process that started Codex (`CLAUDE_PID` among it) and neither of
  the two `[shell_environment_policy.set]` variables, so a mark given
  only through `set` is not kept in a snapshot. This was measured here
  only, not confirmed in Codex's documentation (owner, 2026-12-14:
  「ok」, after the fifth check).
- No orphan process (parent pid 1) had its working directory in an
  `_dev/explore` or lane directory. The orphans running belong to the
  owner (the aerospace switcher daemon, the codex app-server daemon).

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

- Changes to how test runs and runners mark and sweep what they start
  (docs/specs/test-leftover.md). A test run that an agent starts gives
  its processes both marks. Its own sweep ends them when the run ends,
  as today. One still left at the work's end, as when the runner was
  killed outright, carries the work's mark and is swept with the rest.
  Two sweeps at once may both signal the same process: `run_marks.sweep`
  confirms the mark and the start time before each signal and takes a
  lock shared by all sweeps, but goes on without it when it cannot take
  it in time, so a second signal or a process gone before its signal is
  taken as it comes (owner, 2026-12-14: 「ok」, after the second ChatGPT
  review). The work's
  mark is not taken off where a test mark is added (owner, 2026-12-14:
  「はい」, after the ChatGPT review).
- Processes the owner starts, and those of a main session.
- Telling in general whether a marked process is shared by the whole
  machine. An agent that is the first to start a shared daemon (a build
  or compiler daemon, a key agent, a terminal multiplexer's server)
  passes the mark on to it, and a sweep then ends it. So does a Codex
  started from an agent's shell command, which carries the mark into
  the Codex process and into the daemon it starts. No mark,
  command line or other trait read from a process tells this
  generally. The risk is accepted. Each shared process found ended this
  way gets its own change at the place that starts it, as Codex and the
  ChatGPT reaper get in Scope 1. No survey of the machine is made for
  them now (owner, 2026-12-14: 「はい」, after the ChatGPT review).
- A process whose environment was rebuilt without the mark, or that
  cannot be read: it is neither ended nor named, and a path it holds
  stops the removal as today. Of the processes seen, the one known case
  (pid 6108, `python3`) carried a readable environment, and no Apple
  platform binary has been seen left holding such a directory (owner,
  2026-12-14: 「1」).

## Execution notes

- Built: `scripts/work_marks.py` (the variable `AGENT_HARNESS_WORK`, the value, the ending marker and the lock it is put and looked at under, the launch argv, `without_mark`, the sweep, the check that agents are gone), and its use in `scripts/investigate.py` (records `work_mark` in `status.json` when the investigation begins), `harness/workers/scripts/spawn.py` and `deliver.py`, `scripts/investigation_resume.py`, `harness/supervisor/hosted.py` and `roles.py`, `harness/agent_host/service.py`, `harness/farm/row_material.py`, `harness/farm/close_lane.py` and `skills/chatgpt-app/scripts/ask.py`. Tests: the Verification items were written as 31 tests in `tests/test_stray_proc.py` with `ground` `contract` and passed (182 cases at 09a5bac0a). Main's test-prune (N3, `scripts/check_test_evidence.py`) refuses a `contract` line a lane adds, so they were deleted with their `tests/EVIDENCE.jsonl` lines; the file keeps only the guard of the round 1 finding (a reused pid taken for a herdr agent).
- Value: `investigation:NAME:STARTED_AT` and `lane:LANE`, compared whole. An investigation's value is recorded as `work_mark` in its `status.json`: by `investigate.py launch` when it writes the file, by `hosted.begin_investigation` (before the agent starts, under the lock), and for one that has `started_at` and no record by `work_marks.record_investigation` at its next launch. One with neither gets no mark, so an agent started before this work, which carries none, is not swept.
- Where the mark goes. Claude: herdr `exec env AGENT_HARNESS_WORK=VALUE claude ...` (still one `exec` line, so `investigation_resume.py` rewrites it as before); hosted, `start.env`. Codex: `-c shell_environment_policy.set.AGENT_HARNESS_WORK="VALUE"` in the herdr script, and for the hosted path the same argument is added to the argv `roles.start_of` turns into `codex_config` and keeps in `herdr_argv`; neither puts it in the Codex process's environment. `spawn.py` with `--start-now` (no deferred script) exports it into the pane for Claude and adds the argument for Codex. The ChatGPT reaper's environment is built without it.
- The lane's marker is `<git common dir>/agent-harness-work/LANE.ending`, its lock file `LANE.lock` beside it, both outside the worktree. Neither is removed with the worktree or after it: a lane's id is not reused, a start for a lane whose worktree is gone is refused by the missing path, and `LANE.lock` is never replaced. `Removal.stop_lane` puts the marker first, and so does `close_lane.py` when it is to remove the worktree (not with `--keep-worktree`, which leaves the lane working).
- Launch paths and the lock. `spawn.py` takes the work's lock before it creates the tab and releases it after the ledger write that lets a removal find the tab; `deliver.py` takes it before the check of the pane and releases it after the pane run that starts the agent; `investigation_resume.py` takes it around its pane run. The hosted path cannot hold a flock across the `await` of `start_agent` (the Supervisor's loop is single and other steps take the same lock synchronously), so `_start_role` looks at the marker (`admit_work`) in the same synchronous stretch as `service.start_agent` up to the registration of the runtime in `service.runtimes`, and a removal asks the Supervisor for the work's agents (`agent_list`, by `harness.investigation` or `harness.lane` and repository) only after it has put the marker. `resume` calls `service.admit` (set to `Hosted.admit_start`) before it launches, and `continue_as` with `replace` calls it first.
- Ending the agents. `Removal` already closed herdr tabs (`discard_tabs`); it now also closes hosted agents through `agent_close`, then checks that the agents are gone: herdr entries by their ledger's `start_pid` (a process with that pid that started before the entry was submitted, or whose command line is read and does not hold the entry's `launch_line`, is not the agent), hosted ones by `agent_list` showing the agent closed with no live host, each for up to 15 s. A Supervisor that cannot be reached is taken to know no hosted agent. Only then is the sweep run, the open-file list read again (`Removal._held = None`) and the path checked. `Removal.end_work` is called for an investigation before its trial worktree or directory is touched, and for a lane in `close_open`, `lane_material` and `remove_completed_lane` (after `stop_lane`); `close_lane.end_lane_work` runs before `git worktree remove` in every mode that runs it and, when it leaves something, prints it and returns 1 with no close record; in those modes the herdr runs are closed there only, not again after the removal.
- `Removal.remove_path` counts a path that is gone when `rmtree` or `unlink` fails as removed (two removals of the same work at once).
- `close_lane.py` takes a worktree that another removal of the same lane removed while it ran as removed: a refusal that only a vanished worktree caused, and a failed `git worktree remove` with the worktree gone, go on; a lane branch already gone when an abandonment deletes it counts as deleted; the close record is written under the lane's lock (`LANE.lock`), and one already written by the other removal is taken as the close, so two removals at once write one record.
- Premise not confirmed: `codex debug --help` of 0.177.4 calls `-c` "Deprecated. Override a legacy configuration key". Whether `-c shell_environment_policy.set.NAME=...` still reaches the shell commands of that version is not measured here (see below), and the herdr and hosted Codex starts depend on it.
- Not measured, and why: the Verification item that reads the mark from a process started from a real agent's shell, for Claude and for Codex, on the herdr path and on the hosted path, and the item on a Codex shell snapshot after a resumed thread. Launching a real agent from this worker (`codex exec` with the approvals and sandbox bypassed, started in the background to hold a detached `python3`) was refused by the permission classifier, so no real agent was started. `codex sandbox` runs a command under seatbelt without the shell-environment policy and tells nothing about it. What is covered instead: the argv, the start scripts, `start.json` fields and the hosted launch's `codex_config` are asserted, and real detached processes carry the value through `sh -c '(python3 ... &)'`.
- Removal now needs psutil (`process_reader`) to read the marks: where the running Python lacks it and the harness's environment cannot be made, `row_material.py` stops with "removal stopped: No module named 'psutil'" and keeps the path, which is the safe side. Under the system Python of this worker, `tests/test_agent_review.py::test_a_trial_worktree_left_by_a_dropped_rows_investigation_is_removed_with_its_material` fails for that reason (it passes on the base tree, which read no process, and passes on the harness's Python, `harness/agent_host/environment.py`, which the gate uses).
- Tests that fail in this worker's environment, on the base commit's tree too: the hosted Claude cases of `tests/test_agent_host_supervisor.py` and `tests/test_agent_host_adapters.py` (`ModuleNotFoundError: No module named 'claude_agent_sdk'` in the system Python that runs them) and `tests/test_run_leftovers.py` (the stand-in command's `sitecustomize` cannot import `psutil`). 27 tests in all, none of them touched by this change.

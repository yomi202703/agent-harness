# codex-parity

## Aim

What the harness does for an agent running on Claude Code it also does for
one running on Codex. On 2026-12-14 the investigation load-cause, the first
started on Codex (`--model gpt-6.3-astra`, after inv-model landed in
836e953), had its `scripts/inv load-cause tool discussed` refused: "the
agent's session of investigation load-cause is not recorded yet". Asked
whether to recover it by hand-filling its ledger or by fixing the tool, the
owner chose the tool (「B」), then widened it: 「それならもう今claude限定のもの
を全部codex対応可にするべきだろうん」.

This changes d-ah-20261213-231703 (resume-tab) and d-ah-20261214-145636
(inv-model) in part: both left a Codex investigate agent to be resumed by
hand with `codex resume`, and `/main resume` refusing it. The decision this
work records carries `- supersedes: d-ah-20261213-231703 partial` and
`- supersedes: d-ah-20261214-145636 partial`, saying that `/main resume`
brings back a Codex investigate agent (owner, 2026-12-14: 「対応する」).
It also changes d-ah-20261210-183721 (tool-approval) in part: its item 4
left `~/.codex/hooks.json` holding no guard. The decision carries
`- supersedes: d-ah-20261210-183721 partial`, saying that the install puts
the harness's guards into `~/.codex/hooks.json` as into
`~/.claude/settings.json` (owner, 2026-12-14: 「はい」).

## Repository

~/harness/agent-harness

## Scope

Completion condition: an investigation started on Codex answers its `/inv`
tools, is listed and followed by the Supervisor, and is told what a Claude
investigate agent is told, as one started on Claude is; and each other path
this Scope names behaves for a Codex session as it does for a Claude one.

1. A Codex agent's session in a herdr ledger entry is its `codex_thread`,
   as N1 makes `scripts/investigation_tools.py` `agent_session` read it.
   One function, beside `session_identity` in
   `harness/workers/scripts/_reports.py`, gives an entry's session: its
   `agent_session` when recorded, and otherwise, for an entry of kind
   `codex` holding `codex_thread`, that thread as a session of agent
   `codex`. Every other reader of `agent_session` named in Preconditions
   reads it through that function, so an entry already written,
   load-cause's among them, is read with nothing in its ledger changed.
2. The Supervisor's `open_investigation_sessions` (lineage kept for an open
   investigation) and the page's row of a herdr investigation
   (`harness/supervisor/page_view.py`) take the session of item 1, so a
   Codex investigation's lineage is kept and its page row shows its
   session's state.
3. `harness/hooks/spec_guard.py` `investigate_agent` finds the
   investigation of a Codex session by the session of item 1 as it finds a
   Claude one's.
4. `/main resume` brings back a Codex investigate agent whose ledger entry
   holds `codex_thread`, as it brings back a Claude one, where
   `investigation_resume.lacking` refuses it today (owner, 2026-12-14:
   「対応する」):
   - the resume script beside the launch script runs `codex resume` with
     every argument of the launch script's `codex` command but its prompt
     and its `hooks.state`, with `-C` and the entry's directory, and with
     the thread, so the resumed agent runs on the model, effort, hooks,
     `onFailure` and `-c` keys it was started with, and does not stop to
     ask which directory to resume in;
   - the `hooks.state` of the resume is taken again, as
     `providers.guarded_codex_args` takes it at a start, from the hashes
     Codex lists for the guards at the resume, so a guard whose file
     changed since the start runs, or the resume is refused naming it,
     where replaying the start's hashes would leave it untrusted and not
     run;
   - the checks `lacking` makes of a Claude entry it makes of a Codex one,
     except that the session is the one of item 1 and the session's
     process is the one the Supervisor's
     registry binds to `codex:THREAD`, where Claude Code's
     `sessions/PID.json` names it for a Claude entry;
   - `confirm` takes the agent as back when the Supervisor's registry binds
     `codex:THREAD` to a live process in the entry's pane and herdr shows
     the pane's agent `codex` in a status it recognises, and otherwise
     reports, as for a Claude entry, what it did not see in time;
   - `harness/workers/scripts/_reports.py` `resumed`, which `binding`
     falls back to when the pane's process no longer holds the launch line,
     takes a Codex entry as bound when the Supervisor's registry binds the
     session of item 1 to a live process in the entry's pane, where it
     reads Claude Code's pane file for a Claude entry; so `confirm`,
     `cleanup.owned_tab`, `deliver.py`, `wait_any.py` and `round.py` judge
     a resumed Codex agent bound as they judge a resumed Claude one;
   - an entry of kind `codex` without `codex_thread` is refused, naming
     that;
5. The Supervisor wakes a Codex session that is not a worker, in herdr (a
   main session or an investigate agent), as it wakes a Codex worker
   (owner, 2026-12-14: 「はい」):
   - `wake_kind` gives the route `codex` for such a session, where it gives
     `unsupported` today, and both routes that wake a session, the
     dispatch's `Resident.target` and `wake` and the direct `send_notice`,
     queue the notice by `wake_codex.py` to the thread that is the
     session's own id when it holds no worker's `codex_thread`, where
     `target` gives no thread today, so the session is no longer marked
     `cannot_wake` with a route fault;
   - the restarter tells each `codex:` origin that the Supervisor's restart
     failed by queueing the same text to that origin's thread, as it tells
     a `claude:` origin through the notice file the Stop waiter reads.
6. A Codex session the owner starts runs the harness's guards, as a Claude
   Code session the owner starts does (owner, 2026-12-14: 「はい」):
   - `scripts/render_harness.py` renders `codex-hooks.json` with the guards
     of `harness/config/codex-hooks.json`, filled, beside the herdr
     integration's Codex hooks, and `scripts/harnessctl.py install` merges
     them into `~/.codex/hooks.json` by the marker merge it uses today,
     keeping every hook of the owner's own; `harnessctl` reports a
     `~/.codex/hooks.json` without them as it reports a
     `~/.claude/settings.json` without its guards;
   - the install writes no `hooks.state`: Codex runs the new hooks once the
     owner trusts them in Codex, as tool-approval item 4 leaves it;
   - a Codex agent the harness starts with guards of its own (`-c hooks.*`
     from `guards.codex_hooks`) runs each guard once per tool call, not once
     from its arguments and again from `~/.codex/hooks.json`: the guards of
     `~/.codex/hooks.json` are turned off for its thread;
   - a Codex agent the Supervisor hosts, whose guards come as its thread's
     `config` (`harness/agent_host/codex.py` `guarded_thread`), runs each
     guard once per tool call as well: `guarded_thread` turns off the
     guards of `~/.codex/hooks.json` for the thread, as it turns off the
     herdr hooks today;
7. The other Claude-only paths take a Codex session as they take a Claude
   one (owner, 2026-12-14: 「はい」):
   - `harness/supervisor/command_watch.py` watches the commands of a
     confirmed Codex session that is not closed, found below its `codex`
     process as a Claude session's are found below `claude`, and the check
     of the command forms that gates the watch (`look_for_forms`) has a
     Codex counterpart that judges how a Codex shell command runs below
     `codex` on the version the Supervisor lists. A Codex shell command
     writes no output file under Claude Code's `tasks/`, so `Watch.judge`
     and `Watch.moved` judge it from its processor time and its set of
     processes alone, where for a Claude command they also take the growth
     of that file (owner, 2026-12-14: 「A」). On a Codex version where that
     forms check fails, as on Codex 0.177.4, which runs a single command as
     a direct child of `codex` beside its long-lived helpers with nothing in
     its argv telling it apart, the Codex watch stays off and the owner is
     told, while the Claude watch goes on (owner, 2026-12-15: 「A」);
   - `scripts/status_view.py` takes the current session from
     `CODEX_THREAD_ID`, as the bare thread id that rows and human-input
     items record, when `CLAUDE_CODE_SESSION_ID` is not set;
   - `harness/workers/scripts/_turn.py` `turn_failure` with provider
     `codex` reads the last turn of the session's rollout under
     `~/.codex/sessions/` and gives `interrupted` when that turn ended
     `turn_aborted` with reason `interrupted`, `None` when it ended
     `task_complete` or `turn_complete` (the name Codex's protocol accepts
     for it in its v2 interop), and `usage_limit` as today;
   - lane cleanup (`harness/farm/close_lane.py`,
     `harness/farm/row_material.py`, `harness/farm/integrate.py`) refuses to
     remove a worktree while a Codex session the Supervisor's registry
     holds runs with that worktree as its directory, as it refuses for a
     Claude session.

## Verification

- Test: a Codex investigation started by `/main inv NAME --model` with a
  model of the Codex list answers the owner's `/inv narrow` typed in its
  tab, refuses the same line from another session, and its ledger entry is
  the one its start wrote.
- Test: for every ledger entry, generated over kind `claude` and `codex`,
  with and without `agent_session`, with and without `codex_thread`, the
  function of item 1 gives `agent_session` when it is recorded, the thread
  for a `codex` entry that records none, and nothing otherwise; every reader
  of item 1 given a `claude` entry gives what it gives on the base commit.
- Test: with a Codex investigation open, the Supervisor's lineage keeps its
  session and the page's row shows the state its registry holds for it;
  `spec_guard.py` given that session's `session_id` and a write outside
  `_dev/explore/NAME/` blocks it.
- Test: `/main resume NAME` for a Codex investigation whose agent was ended
  runs in its pane a `codex resume` whose arguments are the launch
  script's but its prompt, with `-C` and the entry's directory and the
  thread, and whose `hooks.state` holds the hashes Codex lists at the
  resume; with a guard's file changed between the start and the resume,
  the resumed agent still has a write of a Spec under `docs/specs/`
  blocked; the agent answers in its tab,
  `codex:THREAD` is bound in the registry to the pane's process, and its
  rollout records the model, effort and hooks its start recorded; after its
  first process has ended, `_reports.binding` judges the resumed agent
  bound to its entry. An entry
  without `codex_thread` and one whose session still runs are refused,
  naming why.
- Test: a notice addressed to a Codex main session in herdr, through the
  Supervisor's dispatch and through `send_notice`, reaches its thread
  through `codex queue` and the session holds no `cannot_wake`; a
  restarter given a `codex:` origin whose restart fails queues the failure
  text to that origin's thread.
- Test: after `harnessctl.py install`, `~/.codex/hooks.json` of a test home
  holds the guards of `codex-hooks.json`, filled, beside the herdr Codex
  hooks and a hook of the owner's own the test wrote, and holds no
  `hooks.state`; a Codex session started on it, its hooks trusted, has a
  write of a Spec under `docs/specs/` blocked; a Codex agent started with
  `guards.codex_hooks` runs each guard once per tool call, judged from the
  hooks' own runs, and so does a Codex agent the Supervisor hosts through
  `guarded_thread`.
- Test: with the forms check passed on a Codex version (a stand-in
  `codex`), a Codex session's shell command left waiting idle past the
  watch's time is reported by `command_watch.py`, and one that uses
  processor time or starts a process within that time is not; with the
  forms check failed on a Codex version, the Codex watch reports nothing,
  the owner is told, and Claude commands are still watched; a Claude
  command is judged as on the base commit.
- Test: `status_view.py` run with `CODEX_THREAD_ID` set and
  `CLAUDE_CODE_SESSION_ID` unset counts as its own the items whose
  `session` is that thread id.
- Test: `turn_failure` with provider `codex` gives `interrupted` for a
  rollout whose last turn ended `turn_aborted` with reason `interrupted`,
  `None` for one that ended `task_complete` and for one that ended
  `turn_complete`, and `usage_limit` when the
  provider's usage reader says so.
- Test: lane cleanup refuses to remove a worktree in which a Codex session
  the registry holds still runs, naming that session, and removes it once
  the session has ended.

## Preconditions

Read on 2026-12-14.

- `herdr agent get w24:p52` (load-cause's pane) shows agent `codex` and no
  `agent_session`; for this investigation's Claude pane it shows
  `agent_session` with source `herdr:claude`.
- load-cause's ledger entry holds kind `codex`, `agent_session` null and
  `codex_thread` `01a2739e-2cc3-7b51-b50d-6f1b84cb6c52`, the session the
  Supervisor's `whoami` gives that agent. `deliver.py` records
  `codex_thread` by finding the rollout that holds the brief's path
  (`_start.find_codex_thread`); the Supervisor's `attach_workers`
  (`supervisor.py` 867-870) already falls back to it for a Codex worker.
- Readers of a ledger entry's `agent_session`:
  `scripts/investigation_tools.py` `agent_session`;
  `scripts/investigation_resume.py` `lacking`, `resume_script`, `confirm`;
  `scripts/investigate.py` `bind_session`; `harness/hooks/spec_guard.py`
  `investigate_agent`; `harness/workers/scripts/_turn.py`
  `background_work`, `moved`, `observe`, `transcript_ending`;
  `harness/workers/scripts/_reports.py` `remember_session`, `resumed`;
  `harness/supervisor/supervisor.py` `open_investigation_sessions`;
  `harness/supervisor/page_view.py`.
- Why herdr names no Codex session: herdr's Codex integration script
  `~/.codex/herdr-agent-state.sh` (version 6, dated 2026-07-23) reports a
  SessionStart's `session_id` to herdr, but no hook in `~/.codex/hooks.json`
  runs it, while `~/.claude/settings.json` runs Claude's. On 2026-09-30
  `harnessctl install --replace` re-rendered `~/.codex/hooks.json` empty
  (d-ah-20260930-192810). `herdr integration status` says the Codex
  integration is outdated (v6 < v8). herdr 0.9.0's bundled version 8
  script skips a SessionStart whose `CODEX_THREAD_ID` is another session's,
  so a `codex exec` started from a Codex agent's shell is not reported as
  the pane's; one started from a Claude agent's shell in a pane would be,
  the fault f-ah-20261211-001934 records for Claude. Codex runs a hook of
  `~/.codex/hooks.json` only once trusted in `hooks.state`, which
  tool-approval leaves to the owner.
- Claude-only today, besides the above: `supervisor.py` `wake_kind`
  (non-worker sessions wake only on Claude); `start_restarter` (notices for
  `claude:` origins only); `command_watch.py` `agents` (Claude sessions
  only); `status_view.py` (`CLAUDE_CODE_SESSION_ID` only);
  `_turn.transcript_ending` (Claude transcripts only);
  `investigation_resume.lacking` (refuses a Codex entry);
  `render_harness.render_hooks` (guards into `~/.claude/settings.json`
  only); lane cleanup's live-session check (`claude_live_session`).
- `harness/agent_host/guards.py` `matching` counts only hooks Codex lists
  with source `sessionFlags`, so `hashes_of` and `problems` already leave
  out a copy of a guard that `~/.codex/hooks.json` lists, and putting the
  guards there refuses no start.
- test-prune's narrow path landed on main at e5ad1211a: the tests whose
  `EVIDENCE.jsonl` ground is `contract` are deleted, among them
  `tests/test_inv_toolkit.py`, `tests/test_resume_tab.py`,
  `tests/test_tool_approval.py` and `tests/test_command_watch.py`; their
  helpers moved to modules such as `tests/inv_toolkit_support.py`, and
  `scripts/check_test_evidence.py` refuses a new `contract` line.
- Already at parity: `harness/agent_host` (both adapters resume, interrupt
  and compact; `investigation_tools.agent_session` reads a hosted agent's
  vendor and session from `start.json`), `deliver.py`'s queue to a Codex
  thread, `supervisor_signal`, `human_input_stale`, the bare check
  (`investigation_bare.py`), `providers.py` and `roles.py` (every role may
  be Codex; `models.toml` names Claude for each).
- The leave-herdr switch (idea row t-ah-a9c21aa1c32af73c7eb0ae9cf0f8156d)
  replaces every herdr command and herdr state the tree reads, and takes the
  harness's hooks out of `~/.claude/settings.json` and
  `~/.codex/hooks.json`; agent-host, leave-herdr and tool-approval have
  landed and the switch has not.

## Narrow path

### N1

- change: `scripts/investigation_tools.py` `agent_session`, reading a herdr
  ledger entry that records no `agent_session`, of kind `codex` and holding
  a non-empty `codex_thread`, gives `codex:THREAD` where it gives nothing
  today, so the `/inv` tools of a Codex investigate agent answer that
  agent's own session and keep refusing every other; an entry that records
  `agent_session` gives what it gives today. A new
  `tests/test_inv_codex_session.py`, using `tests/inv_toolkit_support.py`,
  holds the test of this, and `tests/EVIDENCE.jsonl` its `finding` line:
  the refusal of load-cause's `/inv discussed` on 2026-12-14, which the
  test reproduces.
- reason: it frees load-cause, which waits with its ledger unchanged for
  this fix before its `/inv discussed`, without waiting for the lane; the
  change is one branch of one function and its test, and the Supervisor's
  common check judges it.
- script: _dev/explore/codex-parity/narrow_n1.py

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

- `harness/config/models.toml` is not changed: which provider each role
  runs on stays the owner's choice there.
- `harness/hooks/clean_fork.py` gets no Codex counterpart: it guards
  Claude Code's `Agent` and `Task` tools, and a Codex agent the harness
  starts runs with sub-agents turned off (owner, 2026-12-14: 「はい」).
- herdr's Codex integration is not wired into `~/.codex/hooks.json` and
  not updated: a Codex session is named by its `codex_thread` instead.
- Telling a Codex shell command's process apart from `codex`'s long-lived
  helpers (`node_repl`, `codex-code-mode-host`), by its process group, an
  environment variable Codex sets for a command or otherwise, so that the
  Codex command watch runs on Codex 0.177.4, is later work, not this
  lane's (owner, 2026-12-15: 「A」).

## Execution notes

- Premise not confirmed: the shape of a Codex shell command in the process
  table. The measurement (`codex exec` running a shell command, then reading
  the process tree) was refused by the session's permission classifier, which
  would not allow a live `codex exec` that bypasses approvals and the sandbox,
  and was not retried or done another way. The Codex form in
  `command_watch.py` is therefore an assumption: the command's shell is a
  direct child of `codex` run with `-c` or `-lc` (`is_codex_command_shell`), and
  it has no output file under `tasks/` and no `shell-snapshots/` source. It
  is checked, not trusted: at the Supervisor's models pass `check_forms`
  runs `codex exec` with a marked command (`look_for_codex_forms`), records
  `codex_command_forms`, and when that fails turns off only the Codex watch
  and raises the owner notice. The owner can run that measurement to confirm
  the form.
- Fixing review, round 1 (2026-12-15): the live `codex exec` measurement
  was refused again by the permission classifier. Measured instead:
  `zsh -lc` given one command runs it by exec, so no shell is left (the
  command's process has no `zsh` parent), and given the same command
  followed by `; :` the `zsh` stays as its parent. The forms check had
  appended `; :`, so on a Codex that runs commands in `zsh -lc` it passed
  while no single command could be seen; it now runs the plain marked
  command that the Claude check runs. Also seen: Codex 0.177.4 keeps a
  per-thread snapshot at `~/.codex/shell_snapshots/THREAD.TIMESTAMP.sh`
  (load-cause's thread has one), and `codex` and `codex resume` take
  `--no-daemon` ("Run without the shared background server"). So a Codex
  command may be run with that snapshot sourced, or under another process
  than the agent's `codex`; neither is confirmed. load-cause's `codex`
  process (pid 45893) had `node_repl` and `codex-code-mode-host` as its
  children while idle.
- Measured with the owner's leave (2026-12-15, Codex 0.177.4, `codex exec`
  with approvals and the sandbox bypassed, asked to run
  `perl -e 'sleep 25' harness-forms-probe1`): Codex ran
  `/bin/zsh -lc "perl -e 'sleep 25' harness-forms-probe1"` with no snapshot
  sourced, and while it ran the `perl` process was a direct child of
  `codex exec` with no shell above it, beside `codex exec`'s other
  children: two `node_repl` processes of the ChatGPT app and
  `codex-code-mode-host --listen grpc+stdio://`. So the form
  `is_codex_command_shell` reads is not the form a single command takes:
  the forms check, which now runs that single command, fails on this
  version, and the Codex watch stays off with the owner notice. The `; :`
  form the lane first checked would have passed here while the watch saw
  no single command. A command's process is told from those long-lived
  children by nothing in its argv; telling them apart is not yet done.
- Verification items that name a real Codex run were judged with the
  repository's stand-in `codex` (`tests/stand_in_codex.py`,
  `tests/stand_in_codex_args.py`) and not a live Codex: a write of a Spec
  blocked in a Codex session started on the installed hooks; the resumed
  agent answering in its tab with its rollout recording its model, effort and
  hooks; "each guard once" is judged from the `hooks.state` and the hook list
  the stand-in serves (the guards of `~/.codex/hooks.json` are `enabled=false`
  for a harness-started and a hosted agent's thread), not from the hooks' own
  runs; the forms check on a listed Codex version. None of these has run
  against a real `codex`.
- The Codex hooks' trust in `~/.codex/hooks.json` is not set by the install
  (it writes no `hooks.state`, as Scope item 6 says): a Codex session the owner
  starts runs the harness guards only after the owner has trusted them in
  Codex.
- Lane cleanup: `integrate.py` needed no change, because it removes a lane's
  worktree by running `close_lane.py --after-merge`, which now refuses. The
  refusal is by the Supervisor's registry (a Codex session not closed, whose
  repository is inside the worktree, whose recorded pid still has its recorded
  start). It is registry-based because Codex keeps no per-project record on
  disk that does for a Codex session what `~/.claude/projects` does for a
  Claude one. A registry that cannot be read refuses, naming it.
- A resumed Codex process is bound in the registry by the Supervisor's own
  rebinding of the pane's process to `codex:THREAD`; `confirm` only waits for
  that and for herdr to list the agent as `codex`, and names what was not seen.
  `_reports.resumed` for Codex requires the registry's binding of the thread
  to a process in the entry's pane.
- Fixing review, round 2 (2026-12-15): on Codex 0.177.4 the marked
  `/bin/zsh -lc` is a child of `codex` for about 50 ms, until the owner's
  login files have run and it execs into the command, so the forms check,
  polling every 0.2 s, could see it and pass. `look_for_codex_forms` now
  passes only when the marked command runs below that shell, so on this
  version the check fails every time.

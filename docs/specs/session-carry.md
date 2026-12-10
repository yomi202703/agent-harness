# session-carry

## Aim

An investigate agent's conversation may go on in another session than the
one its investigation recorded: within its process (Claude Code `/clear`,
`/branch`, `/resume`; a Codex chat switch or `/fork`), or in another process
when Claude Code moves it to a background session (`←` on an empty prompt,
`/background`). The Supervisor keeps, apart from the sessions it forgets,
which session each one went on as, and from that answers the owner's `/inv`
line in whatever session the conversation has reached; spec-guard knows the
agent by how it was started; and no message is typed into the agent's pane
once its conversation was moved to the background.

The owner's words (2026-12-10):

- In the main session, on a TDF investigate agent's report that the owner's
  `/inv discussed` was refused because its session was not the
  investigation's agent: 「何これversionupにより不整合/」; on being told that
  Claude Code had moved the conversation into a new session recorded as a
  fork: 「forkなんだこれって.forkなのかこれ俺が作ったんだっけ?」; on being
  told the owner typed nothing then and Claude Code moved it by itself:
  「あらま。ideaにしておいて」, then 「今やろうかな」.
- In this investigation, told how the move came about:
  「これなんで起こったのかがよくわかっていないんですが.」, then, told a `←` and
  an Enter leave the same records: 「あ。すみませんでした私の誤入力です」.
- Offered turning background sessions off for every Claude role:
  「いや、移動をしたとしても対応できるようにする,が正しいかも。」; asked about
  Codex: 「codexの場合どするんだ.」, and to measuring a Codex chat switch:
  「はい」.
- To this agent's proposal (keep a lineage the Supervisor does not forget;
  `/inv` and spec-guard follow it; link a Claude background move through
  `~/.claude/sessions/PID.json`'s `parkedJobId` and bind the moved session
  to `CLAUDE_PID`'s process; leave the herdr ledger's session as herdr
  shows it), whether the Supervisor may read `~/.claude/sessions/PID.json`,
  and whether to drop the item that turned background sessions off:
  「ok」.
- After the first review, asked whether whoami prints the lineage, whether
  the moved session's side is read from `claude agents --json`, whether to
  measure now if a restarted background session keeps its id, and whether
  the review's other points go into the Spec as this agent proposed:
  「1 出す 2 読まない 3 測らない 4 ok」.
- Told of an outside review (ChatGPT): 「supervisorがそれぞれのsessionを認識
  することってできないのか」; to measuring a hook given at launch: 「ok」; to
  spec-guard knowing the agent by that hook, `/inv` keeping the
  `parkedJobId` link, no delivery to a pane after a background move, and
  the review's points this agent proposed (lineage kept while its
  investigation is open, no link from two candidates, more tests): 「ok」
  (2026-12-11). After the second review, to leaving `onFailure` out and to
  filling the guard through tool-approval's code: 「ok」, 「ok」.

What stands today:

- On 2026-12-10 the agent of TDF investigation lit-row-click, session
  `claude:0a4311a0-7777-43bc-bbc0-80da4b14743e` in pid 1395 (pane w24:p1Z,
  Claude Code 2.1.341), after a turn ended at 17:53:11 JST, went on as
  `01287fe0-5ce2-4623-8a4c-a1c1d8047ea0` (its record's `continued-in`).
- Claude Code's docs (code.claude.com/docs/en/agent-view, read 2026-12-10)
  name these as moving an open terminal session to a background session:
  `/background` or `/bg`; `←` on an empty prompt, which also opens agent
  view; `Move to background and exit` in the exit dialog; switching into a
  `/fork` copy; and `/resume` of a running background session. Since 2.1.337
  one press of `←` does it (changelog). The hooks reference lists a
  conversation moved to the background as a SessionStart with `source`
  `fork`, a new session.
- Measured 2026-12-10 on 2.1.341, in a session started by `claude` with no
  `--settings`: after one turn ended, one press of `←` on the empty prompt
  showed "Your session moved to the background" over the agents list, and
  `roster.json` gained a worker with `dispatch.source` `slash` and `launch`
  `{"mode": "resume", "fork": true}` naming that session's record, the same
  as 01287fe0's; Enter on its row attached the terminal to the new session,
  `attach-journal` recording `surface` `fleet` with the terminal's pid. So
  `←` then Enter leave the records 0a4311a0 and 01287fe0 left. With
  `CLAUDE_CODE_DISABLE_AGENT_VIEW` `1` in `--settings` `env` the same `←` did
  nothing.
- Measured 2026-12-10 on 2.1.341 with a SessionStart hook that kept its
  input and its `CLAUDE*` environment: the session a `←` move made got
  `source` `fork` with its own `session_id`, `session_title`,
  `seconds_since_last_response`, `context_tokens`,
  `prompt_cache_likely_expired` and `estimated_cache_write_usd`, and no field
  naming the session it was moved from; its environment held `CLAUDE_PID`,
  the pid of the process running it, and `CLAUDE_JOB_DIR`, and no variable
  naming the earlier session. The daemon's pre-started spare session also
  ran SessionStart, with `source` `startup` and `agent_type` `claude`.
- After that move, `~/.claude/sessions/PID.json` of the terminal's process
  still named the earlier session, `kind` `interactive`, and had gained
  `parkedJobId`, the first eight hex digits of the new session's id;
  `~/.claude/sessions/PID.json` of the process running the new session
  named it in full, `kind` `bg`, with `jobId` equal to that `parkedJobId`.
  Claude Code's docs describe neither file.
- Measured 2026-12-11 on 2.1.341, in a session started in tmux with
  `--settings` registering a SessionStart and a UserPromptSubmit hook with a
  fixed argument: that hook ran, with its argument, at the start; after
  `/resume` of another conversation in the same process (`resume`); in the
  session a `←` move made (`fork`); in the daemon's spare session
  (`startup`); and in a new session started by a task typed into the agents
  list's prompt "describe a task for a new session" (`startup`). The hooks
  of `~/.claude/settings.json` ran too. So after a move the terminal's
  prompt takes a task for a new session: a line and Enter typed there start
  one. The terminal's `sessions/PID.json` held the same `parkedJobId` in the
  list and after Esc returned it to a conversation.
- `~/.claude/settings.json` registers `spec_guard.py` with no argument;
  `claude_args` of `harness/workers/scripts/flags.py` gives an investigate
  agent's Claude a `--settings` holding env and models, no hook.
- Codex. Measured 2026-12-10 on codex-cli 0.175.0, in a TUI started with
  `DEPTH0_ARGS` of `harness/workers/scripts/codex_client.py`: `←` on the
  empty prompt opened the agent command center beside the chat, and a shell
  command of the chat ran as a child of the TUI process before and after.
  Codex's docs (learn.chatgpt.com/codex/hooks, read 2026-12-10): `/fork`
  makes a chat with a fresh ID; SessionStart `source` is `startup`,
  `resume`, `clear`, `compact` or `fork`, naming no earlier session; no
  move of a running TUI chat into the daemon is named.
- Measured 2026-12-10 18:55 JST on codex-cli 0.175.0: in a TUI started as
  above (pid 15924), after one turn of chat `01a25f60-…` the Supervisor's
  registry held `codex:01a25f60-8227-7602-a3a5-f3188cdb7354` on pid 15924;
  choosing another chat, `01a25f5d-…`, in the command center kept the TUI
  pid, and a shell command of the chosen chat ran as a child of pid 15924.
  The registry then held `codex:01a25f5d-3ea7-7a71-a59b-a6e66442ca8c` on pid
  15924, registered 18:55:46, and no entry for 01a25f60, whose key was left
  only in `fault_history`.
- `forget_closed_sessions` of `harness/supervisor/supervisor.py`, run at
  the end of each pass, deletes every closed session that no delivery, no
  notice's origin and no lane's origin names; `end_other_bindings` closes
  the session it ends. `holds_session` walks `ended_instance.by` from the
  agent's own entry, so once that entry is deleted the walk ends at it: a
  session the agent's process moved to within the process (`/clear`,
  `/branch`, `/resume`, a Codex chat switch) is answered only until the
  pass after the move. Run on the class itself with a closed A ended by an
  open B: `holds_session('A', 'B')` True, then `forget_closed_sessions`,
  then False (failure f-ah-20261210-185730).
- `harness/hooks/spec_guard.py` knows a Claude investigate agent in a herdr
  pane by a herdr ledger entry whose `agent_session.value` is the session
  its hook runs in (docs/specs/keep-investigate.md item 14), and in a Claude
  session no ledger names it does not apply the agent's limits. It knows a
  Codex agent by the `--investigation` and `--main` its hook is registered
  with, whatever the session (docs/specs/stay-in-main.md item 2), and a
  hosted agent by its `start.json` (docs/specs/leave-herdr.md item 8).
- The Supervisor's registry holds 0a4311a0 bound to pid 1395, observed by
  herdr in pane w24:p1Z with `status` `done`, and 01287fe0 bound to pid
  27552, the daemon, `observation` `agent_not_found or unobservable`, with
  no `ended_instance` between them: `register` binds a session to the
  nearest ancestor whose `ps` `comm` ends in `claude` or `claude-*`, which
  27614 (`claude bg-spare`) is not and 27552 is.
- `holds_session` of `harness/supervisor/supervisor.py` accepts the
  investigation's `agent_session.value`, in whatever process now holds it,
  or a session reached from it through `ended_instance.by`, which
  `end_other_bindings` sets only when a new session registers on the same
  process; docs/specs/inv-toolkit.md item 2 refuses any other session, "as
  one of another process that `/resume` attached the tab to".
  So the owner's `/inv discussed` in that tab at 18:05:47 was refused,
  while the agent's `follow-up` from 01287fe0 at 17:54 had landed:
  `follow_up` of `scripts/investigation_states.py` does not tell its caller
  (failures f-ah-20261210-181046 and f-ah-20261210-181234,
  the second the agent's own).
- After the lit-row-click agent, on the owner's word, rewrote its ledger's
  `agent_session.value` to 01287fe0 by hand, herdr still showed pane
  w24:p1Z with 0a4311a0, and `observe` of `harness/workers/scripts/_turn.py`
  returned `UNSHOWN` for lane f95774d6-1's `opened` message, which ended
  `unsent` (failure f-ah-20261210-184150).
- The owner, told of the measurement below: 「あ。すみませんでした私の誤入力です」.
  The move was the owner's `←` and Enter, not Claude Code acting alone
  (failure f-ah-20261210-184249).
- docs/specs/agent-supervisor2.md item 9 and docs/specs/inv-toolkit.md
  item 3: no transcript or other conversation record is opened by the
  Supervisor, a wake part or a hook.

## Scope

1. **Lineage.** The Supervisor's registry holds a lineage: for a session,
   the session it went on as, how (`process`: a new session registered on
   the same process; `background`: item 3), and when. `end_other_bindings`
   adds an entry for each session it ends. `forget_closed_sessions` does not
   delete lineage entries; a chain of entries is deleted once every session
   it names has left `sessions` and none of them is `agent_session.value` of
   a herdr ledger entry of an investigation whose `status.json` `agent_state`
   is not `ended`, so a background session Claude Code stopped and started
   again is still reached. A chain that goes back to a session it named
   (a Codex switch back to the first chat) adds an entry and is walked once.
   The lineage is kept with the registry, so
   it outlives a restart of the Supervisor. This changes
   docs/specs/supervisor-stall.md item 17: a forgotten session's key stays
   in its chain's entries until the chain is deleted; a pass that adds or
   deletes no entry writes nothing for the lineage (item 15 there).
2. **`/inv` follows the lineage.** `holds_session` accepts the caller when
   it is the agent's session, `agent_session.value` of the ledger entry, or
   a session the lineage reaches from it at any remove, whether or not the
   earlier sessions are still in `sessions`. When the caller is a Claude
   session whose `sessions/PID.json` (item 3) says `kind` `bg` and no
   lineage reaches it from the agent's session, the refusal says that this
   conversation was moved to a background session the Supervisor could not
   link to the agent's. This changes docs/specs/inv-toolkit.md item 2, which
   refuses every session of another process: a session of another process
   the lineage reaches is answered.
3. **A Claude background move.** `harness/hooks/supervisor_signal.py`
   also sends, with `register`, the values of `CLAUDE_PID` and of
   `CLAUDE_CONFIG_DIR` it runs under (Claude Code's docs: `CLAUDE_PID` is
   set "to its own process ID in the subprocesses it spawns", hook commands
   among them, from v2.1.214). This changes docs/specs/agent-supervisor2.md
   item 3, under which the hook reports only runtime, session id, `source`,
   `agent_id`, order and time; as that item asks of a value from the
   environment, `CLAUDE_PID` is used only when it names a process in the
   hook's ancestry. The Supervisor:
   - binds a Claude session to the process `CLAUDE_PID` names when that
     process is in the hook's ancestry, and otherwise as today; so a
     session Claude Code runs under its daemon is bound to its own process,
     never to the daemon, and two such sessions do not end each other;
   - for a Claude session whose `sessions/PID.json` under Claude Code's
     config directory (`CLAUDE_CONFIG_DIR`, else `~/.claude`), PID being its
     process, names it with `kind` `bg` and a `jobId`, finds the file of
     that directory whose `parkedJobId` equals that `jobId`, whose `pid`
     and `procStart` are those of a process a registered Claude session is
     bound to, and adds to the lineage that session going on as this one,
     `background`; with no such file, or more than one, it adds nothing. It
     tries at the registration and again at each pass
     while the session is open and unlinked, and a try that finds no link
     writes nothing;
   - reads from these files only `pid`, `procStart`, `sessionId`, `kind`,
     `jobId` and `parkedJobId`.
4. **spec-guard knows the agent by its launch.** An investigate agent's
   Claude in a herdr pane gets in its launch `--settings` the `spec-guard`
   hook with `--investigation NAME --main PATH`, filled by tool-approval's
   `harness/agent_host/guards.py` as it fills a Codex investigate agent's,
   and the guard so registered applies that investigation's limits in
   every session of that launch, with no question to the Supervisor. It
   reads a call as Codex's only under tool-approval's `--codex`, so a
   Claude call stays read as Claude's. A session started from that terminal's
   agents list, and the daemon's spare, so get the same limits. The ledger
   check stays for an agent started before. This changes
   docs/specs/keep-investigate.md item 14, under which the guard knows a
   Claude agent by the ledger's session id alone.
5. **The ledger stays as herdr shows it; no typing after a move.** Nothing
   changes `agent_session` of a herdr ledger entry to another session than
   the one it records; docs/specs/deliver-pane.md items 1 and 2 still
   record it and rebind the entry to a pane showing that same session.
   `observe` of `harness/workers/scripts/_turn.py` returns `UNSHOWN`, as for
   a pane showing another session, while the `sessions/PID.json` of the
   process the pane's session is bound to has `parkedJobId`, so the message
   ends `unsent` and its notice to the owner says the conversation was moved
   to a background session. This stays after the owner returns the terminal
   to a conversation, which that file does not show.
6. **whoami shows the lineage.** `supervisor.py whoami` prints, among the
   links of docs/specs/agent-whoami.md item 3, each lineage entry that
   names the caller's session: the session it went on from and the session
   it went on as, with how and when.
7. Tests in `tests/`, recorded in `tests/EVIDENCE.jsonl`, check items 1 to
   6, each RED before its item: `holds_session` after a `process` move and
   a `forget_closed_sessions` pass, after a switch back to the first
   session, and after every session left `sessions` while the
   investigation is open; a `background` link made from `sessions/PID.json`
   files the test writes, and none from two candidate files; the binding to
   `CLAUDE_PID`'s process and two moved sessions under one daemon process
   both staying bound; the refusal text of item 2; spec-guard's limits under
   the launch registration in a session no ledger names; `UNSHOWN` for a
   pane whose process file has `parkedJobId`; and whoami's lineage lines.
   They use a process table and files they make themselves.

## Verification

- Test: the tests of item 7 pass in `tests/`.
- Test: on the Claude Code installed when the lane runs, in a session
  started in a tmux pane with the harness's hooks: after one turn, `←` on
  the empty prompt and Enter on the session's row, the Supervisor's
  registry binds the new session to the process its `CLAUDE_PID` named and
  holds a `background` lineage entry from the earlier session to it, and
  `holds_session` from the earlier session accepts the new one after the
  next pass. In an investigate agent so started and moved, spec-guard
  refuses a write outside `_dev/explore/NAME/`, and a message to the agent
  ends `unsent` with no keys sent to the pane.
- Test: on the codex-cli installed when the lane runs, in a TUI started with
  `tui_args`: after one turn, a switch to another chat in the command
  center and one turn there, the registry holds a `process` lineage entry
  from the first chat's session to the second after the next pass, and
  `holds_session` from the first accepts the second.

## Preconditions

- Claude Code writes `sessions/PID.json` with `parkedJobId` in the file of
  the process a conversation was moved from and `jobId` in the file of the
  process it went on in, as measured on 2.1.341 above; Claude Code's docs
  describe neither. Where it no longer does, item 2's refusal says so.
  Claude Code's agent-view docs call the files under `~/.claude/jobs/` "not
  a stable interface" and point to `claude agents --json`, which lists a
  background session with `pid`, `id`, `sessionId` and `kind` but names
  neither the session it was moved from nor the terminal's process; the
  owner chose `sessions/PID.json` for both sides (「2 読まない」).
- A background session Claude Code stops (unattached and idle for about an
  hour, low memory, an auto-update) and starts again goes on under the
  same session id and runs SessionStart, so the hook registers it and the
  lineage still reaches it; Claude Code's docs do not say so, and it is not
  measured (「3 測らない」). Where it does not, item 2's refusal says so.
- A hook registered by `--settings` at launch runs in every session of
  that launch, as measured on 2.1.341 above.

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

- Turning agent view or background sessions off for any role.
- Delivering to a conversation the agent's pane no longer shows, or to a
  pane after a background move.
- Guarding against a same-user process that forges the hook's values; the
  limits guard against mistakes.
- Checking the caller of `follow-up` or of any mode but `tool`.
- Changing what herdr shows for a pane.

## Follow-ups

## Execution notes

### 2026-12-11, attempt b1fd155b39184576835aca9a27032dc1

Done (11a1b8d7b): items 1, 2, 3, 5 and 6, with item 7's tests for them in
`tests/test_session_carry.py`, each RED at 8bc07915c (2f7ddc837). One
assertion of `tests/test_inv_toolkit.py` is turned round, as item 2 now
answers a session the lineage reaches.

Item 4 waited, as the lane's base did not hold tool-approval's
`harness/agent_host/guards.py` and `--codex`. Once lane cd1fc37b-1 had
merged, main was brought into this lane (51e301a9a, on the controller's
answer) and item 4 done (d8c0befb2), its test RED at 51e301a9a (48f53d7c8).
The Codex calls of `tests/test_spec_draft_limit.py` now give `--codex`.

As the guard now reads a call as Codex's only under `--codex`, a Codex
investigate agent started before tool-approval, whose guard command has
`--investigation` without it, no longer has its `apply_patch` calls judged.
`ps` showed no process with such a command on 2026-12-11.

Measured live, each against a Supervisor of its own run from this worktree,
with a throwaway investigation ledger naming the earlier session:

- Claude Code 2.1.341, `←` and Enter: the new session was bound to the
  process its `CLAUDE_PID` named, with a `background` entry from the
  earlier one; `inv_tool` from it was answered; whoami printed the entry; a
  message ended `unsent`, its notice said the move, the pane was unchanged
  and the only herdr call was `agent list`. The daemon was a child of the
  terminal's Claude, so the hook's ancestry holds both: `CLAUDE_PID` has to
  be taken first.
- Claude Code 2.1.341 again, started with the investigate agent's launch
  arguments (this worktree's guard, and `acceptEdits` in place of
  `bypassPermissions`), then moved: spec-guard refused a Write outside
  `_dev/explore/NAME/` in the moved session, and a message ended `unsent`
  with the pane unchanged.
- codex-cli 0.175.0, `tui_args`, a switch in the command center and one
  turn: a `process` entry from the first chat's session to the second;
  `inv_tool` from the second was answered.

Choices the Scope leaves open:

- `investigate.py tell` and the Supervisor's wake part also type nothing into
  a moved pane, for the Aim's "no message is typed into the agent's pane";
  a lane agent's notice says the move too.
- A session is linked only once it has registered with the new hook, which
  sends `CLAUDE_CONFIG_DIR`.
- A background session registered before this change and bound to the
  daemon, if it registers again while the daemon lives, is held ambiguous,
  as any session claimed by two live processes is.

### 2026-12-11, attempt 0459758ddb484c67b0824fe60e20e2c7

Main 3ba3c3613 (bare-discussed) was merged in (e2d9fc4c7): in
`tests/test_inv_toolkit.py` main's `adopt` for the calls that had been
`discussed`, now a bare check's start, and this lane's answered session of
another process are both kept. `claude_worker_args` gives the launch guard
with no unreached branch (346bf61e1).

The lane test claude-background-move failed 4 times in 7 runs on
"the pane changed while the message was handled". Each time, the difference
was dim text after the `❯` (`ESC[2m` in `capture-pane -e`), such as "retry
the outside.txt write". That is Claude Code's own suggestion after the
refused write. herdr was asked nothing, and the message ended `unsent`. The
test compares the screen before Claude Code has finished drawing it, so it
fails on its own drawing. codex-chat-switch and item-7-tests passed.

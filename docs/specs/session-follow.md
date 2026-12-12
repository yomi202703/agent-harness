# session-follow

## Aim

An investigate agent's `/inv` line, `supervisor.py whoami` and the messages
the harness delivers to its pane keep working when another Claude Code
session, started from the agent's own shell, inherits the agent's
`HERDR_PANE_ID` and reports itself to herdr as the session of the agent's
pane. The move of an agent's own conversation into another session, which
the idea row t-ah-16acfe37df9b71e8b70124c3b2ae8cae asked for, is already
followed since docs/specs/session-carry.md landed.

The owner's words:

- 2026-12-10, told that Claude Code had moved the TDF investigation
  lit-row-click's agent into a new session id: 「あらま。ideaにしておいて」.
- 2026-12-10, told by the measuring agent that one press of `←` on an
  empty prompt had moved it: 「あ。すみませんでした私の誤入力です」.
- 2026-12-12, in the main session: 「agentharnessのideaをどんどん解決して
  いきたい」, and this row was taken up as the next.
- 2026-12-12, in this investigation, told that session-carry already follows
  the agent's own conversation and that a nested session's report to herdr
  is what still breaks `/inv`, `whoami` and delivery, to narrowing this work
  to that case and resolving the row with it, to the Supervisor setting
  aside herdr's session of a pane that the pane's process's own
  `sessions/PID.json` contradicts, to delivery taking that file as showing
  the agent's session, and to leaving herdr and its hook file as they are,
  as against also wrapping herdr's hook registration or correcting herdr
  through `pane report-agent-session`: 「ok」.
- 2026-12-12, after the first review, to item 2 also covering `deliver.py`'s
  `restored()`, to the Preconditions saying why a stale `sessions/PID.json`
  does no harm and a test of it, and to reading that file rather than
  `claude agents --json`: 「ok」.
- 2026-12-12, after the second review, to listing the versions each issue
  was reported on rather than a range, as the issues set no version from
  which the file is kept current (「versionの上限を決めていいの？」), and to
  the stale case being a session change within the process with `/clear`
  first: 「ok」.
- 2026-12-12, after the third review, which found #36213 also reporting a
  launch with `--resume` leaving the file stale: 「さっきからずっと考えている
  ことはなんだ？　古いと動かない、ならアップデートをしないと動かない、でいいん
  じゃないのかい」.
- 2026-12-12, after an outside review (ChatGPT) of the Spec, to herdr's
  report not moving a session its hook bound to a live process when no file
  is counted, to `bind_session` not rebinding an entry to a pane whose
  process's file names another session, to items 1 and 2 both asking for
  the pane's single foreground `claude` process, to this work not mending a
  binding made before it, to RED only for new behaviour, to a narrower
  property, and to the end-to-end check watching herdr stay wrong over
  several passes and after the nested session exits: 「ok」.
- 2026-12-12, after the fourth review, which found the agent-view docs
  naming `claude agents --json` as the supported interface, offered keeping
  the file with the Preconditions saying how the work fails if the file
  breaks, or reading `sessionId` from `claude agents --json`: 「1」.

What stands today:

- docs/specs/session-carry.md landed on main on 2026-12-11 (4e5a5d4c7, lane
  a5f71cd7-1), after the row and its three failures were written. Its items
  1 to 3 keep a lineage the Supervisor does not forget, answer `/inv` from a
  session the lineage reaches, and link a Claude background move through
  `sessions/PID.json`'s `parkedJobId` and `jobId`. The lit-row-click case
  (failure f-ah-20261210-184249, a `←` and Enter) and the forgotten closed
  session (f-ah-20261210-185730) are what those items answer; its Execution
  notes record both measured live on Claude Code 2.1.341 and codex-cli
  0.175.0.
- Measured 2026-12-12 on Claude Code 2.1.345, in a Claude Code session
  started in a separate tmux session with every `HERDR_*` and `CLAUDE*`
  variable removed from its environment: `~/.claude/sessions/PID.json` of
  its process named its first session, then, within seconds of `/clear`,
  the new session, then, after `/resume` of the first, the first again;
  `kind` stayed `interactive`. The Supervisor's registry held the first
  session bound to that process and lineage entries `process` from the
  first to the second and from the second back to the first, while the
  second had already left `sessions`. herdr kept showing this agent's own
  session for pane w24:p3A throughout.
- f-ah-20261211-001934, 2026-12-11: a Claude Code session the session-carry
  agent started from its own Bash, in a separate tmux session, inherited
  `HERDR_PANE_ID=w24:p10`. After its `/resume`, `herdr agent get w24:p10`
  named the resumed session as the pane's while the pane's process 93446 ran
  another (its `sessions/93446.json`); the registry bound both sessions to
  pid 93446, and the owner's `/inv discussed` and `supervisor.py whoami`
  were refused: "binding ambiguous or identity_pending".
- `~/.claude/hooks/herdr-agent-state.sh` (herdr integration version 7,
  "managed by herdr") is registered in `~/.claude/settings.json` for
  SessionStart only. It reports the hook's `session_id` to herdr as the
  session of the pane `HERDR_PANE_ID` names, with no check that the
  reporting process runs in that pane. herdr's docs (Add Herdr support,
  0.9.5): "Every process in a Herdr pane inherits these environment
  variables", `HERDR_PANE_ID` among them. herdr's changelog: 0.7.0 "Claude
  Code session restore now accepts real `/clear`, `/resume`, and compacted
  session identity changes while still ignoring nested `claude -p` startup
  sessions that inherit the pane environment" (#620); nothing up to 0.9.5
  narrows that for a nested interactive session's `/resume`. herdr 0.9.0 is
  installed.
- As SessionStart is the herdr hook's only event, herdr goes on naming the
  nested session for the pane until the agent's own process starts another
  session.
- `fetch` of `harness/supervisor/supervisor.py` takes herdr's session of a
  pane, with the pane's single foreground `claude` process, as that
  session's binding: a session already bound to another live process is set
  `ambiguous`, and later in the same pass, as herdr names one process for
  it, rebound to the pane's process and set `confirmed`. `bound_session`
  then finds two open sessions on the agent's process and refuses
  ("binding ambiguous or identity_pending"), which `whoami` and
  `holds_session`'s caller lookup both go through.
- `observe` of `harness/workers/scripts/_turn.py` returns `UNSHOWN` when
  herdr's session of the pane differs from the ledger entry's
  `agent_session`, so a message to the agent ends `unsent` while herdr names
  the nested session.
- `harness/supervisor/claude_sessions.py` (session-carry item 3) reads
  `sessions/PID.json` under the session's config directory, and checks
  `pid` and `procStart` against the bound process.
- `restored()` of `harness/workers/scripts/deliver.py` refuses with
  `reboot_recovery` ("the restored pane no longer holds this worker's
  session; no further prompt sent") when the ledger entry has
  `restored_session` and herdr's session of the pane differs from it
  (`binding` of `harness/workers/scripts/_reports.py`, through
  `matches_agent`). `bind_session` of `scripts/investigate.py` rebinds an
  entry to another pane when herdr names the entry's `agent_session` in
  exactly one live pane and that pane is not the entry's, and sets
  `restored_session` as it does; so a nested session that `/resume`s an
  agent's conversation, while that agent's own pane is gone, has the agent's
  ledger rebound to the pane the nested session inherited.
- Claude Code issues #36213 (2.1.79), #37737 (2.1.81), #56766 (2.1.101) and
  #53037 (2.1.119) report `sessions/PID.json` not following `/clear`,
  `/resume` or a launch with `--resume`. Measured 2026-12-12 on 2.1.345 in a
  second such throwaway session: half a second after `/clear`, both the
  file and `claude agents --json` named the new session. Measured the same
  day on 2.1.346, in a throwaway session launched with `claude --resume` of
  an earlier conversation: from the start and after a turn, both named the
  resumed session, and the registry held it `confirmed` on that process.
- `claude agents --json` (Claude Code's agent-view docs) listed, on
  2026-12-12 on 2.1.345, every live interactive session with `pid`, `kind`
  and the full `sessionId`, in 0.14 seconds.

## Scope

1. **The Supervisor sets aside a pane's session that the pane's process
   contradicts.** In `fetch` of `harness/supervisor/supervisor.py`, for a
   Claude observation herdr gives with a session and with the pane's single
   foreground `claude` process, the Supervisor reads that process's
   `sessions/PID.json` as `harness/supervisor/claude_sessions.py` does, under
   the config directory recorded for a session bound to that process, else
   `~/.claude`. It counts the file only when it is that process's (`pid` and
   `procStart`) and holds a `sessionId`.
   - When the file names another session than herdr's, the observation
     registers no session, rebinds none, sets none `ambiguous` and confirms
     none, here and in the pass's later check of sessions herdr names in
     more than one pane, and herdr's session stays bound as its own hook
     registered it.
   - When the file names herdr's session, the observation is used as today.
   - When no file is counted, the observation does not move herdr's session
     from a live process it is bound to, sets it neither `ambiguous` nor
     `confirmed` on the pane's process, and registers no session on a
     process another open, `confirmed` session is bound to; otherwise it is
     used as today. The next pass looks again.
   In every case the observation still counts for the sessions bound to that
   process, as today.
2. **Delivery takes the pane's process as showing the agent's session.**
   `observe` of `harness/workers/scripts/_turn.py`, where herdr's session of
   the agent's pane is not the ledger entry's `agent_session`, answers with
   herdr's status for the pane, as when the two agree, when the Supervisor's
   registry holds the ledger's session `confirmed` and bound to the pane's
   single foreground `claude` process in `herdr pane process-info`, and that
   process's `sessions/PID.json`, counted as item 1 counts it, names the
   ledger's session and has no `parkedJobId`. Otherwise it returns
   `UNSHOWN`, as today. `restored()` of `harness/workers/scripts/deliver.py`
   takes the pane as holding the worker's session on the same test where
   herdr's session of the pane is not the entry's `restored_session`, and
   refuses with `reboot_recovery` otherwise, as today.
3. **A ledger entry is not rebound to a pane another conversation took.**
   `bind_session` of `scripts/investigate.py` rebinds a Claude agent's ledger
   entry to the one other pane herdr names with its `agent_session` only
   when that pane's single foreground `claude` process's `sessions/PID.json`,
   counted as item 1 counts it, names that session; otherwise it leaves the
   entry as it is. A Codex entry is rebound as today.
4. This work keeps a wrong binding from being made; it does not mend one a
   herdr report made before it. On 2026-12-12 the registry held no process
   with two open sessions and no `ambiguous` session.
5. Tests in `tests/`, recorded in `tests/EVIDENCE.jsonl`, with a process
   table, herdr answers and `sessions/PID.json` files they make themselves.
   Each test of a new behaviour is RED before its item; a test of a
   behaviour kept as today passes before and after.
   - New, item 1: a pane whose process runs the agent's session by its file,
     herdr naming a session its hook bound to another live process: after
     `fetch`, each session is bound to its own process, `confirmed`, and the
     agent's process chain gives the agent's session to `whoami` and to
     `holds_session`'s caller lookup; the same with herdr naming a session
     not registered: no entry is made for it; the same two with no file:
     no binding changes.
   - New, item 1: after the nested process exits, with herdr still naming
     its session for the pane, later passes, `whoami` and `holds_session`
     go on giving the agent's session.
   - Kept, item 1: the file naming herdr's session (a `/clear` in the pane's
     process): the new session is bound to the process and the earlier one
     ended with a `process` lineage entry; no file and no session on the
     process: herdr's session is registered on it.
   - New, item 2: `observe` and `restored()` with herdr naming another
     session: the pane is taken as showing the ledger's session when the
     file names it, and not when the file names another, has `parkedJobId`,
     when the registry holds the session `ambiguous` or `identity_pending`,
     when it is bound to another process, or when the pane has more than one
     foreground `claude` process; where it is not, no keys are sent to the
     pane.
   - New, item 3: herdr naming the entry's session in one other pane whose
     process's file names another session: the entry is not rebound; kept:
     the file naming the entry's session: it is rebound.
   - A property, over generated sequences of hook registrations, `/clear`
     and `/resume` in a process (its file following), herdr reports from
     processes inheriting another's pane, files missing at times, and
     `fetch` passes: a herdr report the reported process's file contradicts
     changes no binding; a session bound by its hook to a live process stays
     bound to it; and item 2 takes a pane as showing a session only when all
     its conditions hold.

## Verification

- Test: the tests of item 5 pass in `tests/`.
- Test: on the Claude Code and herdr installed when the lane runs, against
  a Supervisor run from the lane's worktree: a throwaway herdr tab runs a
  Claude Code session; from that session's Bash, a second Claude Code
  session started in a separate tmux session with the tab's pane's
  `HERDR_PANE_ID` runs one turn and `/resume`s another conversation; herdr
  then names that session for the pane, and is seen still naming it at each
  check below. Over at least three passes, and again after the second
  session has exited, the registry binds the tab's session alone to the
  pane's process, `supervisor.py whoami` run from the tab's session prints
  that session, `holds_session` from a throwaway investigation ledger naming
  it accepts it, and a message to it through `_turn.py` is typed into the
  pane and answered in the tab's conversation. The tab and the tmux session
  are closed after.
- Test: mutation testing of the conditions items 1 to 3 add, in `fetch` of
  `harness/supervisor/supervisor.py`, in `harness/supervisor/claude_sessions.py`
  where it changes, in `observe` of `harness/workers/scripts/_turn.py`, in
  `restored()` of `harness/workers/scripts/deliver.py` and in `bind_session`
  of `scripts/investigate.py`: each altered one small change at a time, with
  only the fast tests of item 5 that reach it run, one run at a time; the
  item says which alterations no test noticed.

## Preconditions

- Claude Code writes in `sessions/PID.json` of its process the session that
  process runs, following `/clear`, `/resume` and a launch with `--resume`
  within seconds, as measured on 2.1.345 and 2.1.346 above; Claude Code's
  docs do not describe the file. A Claude Code that does not, as the issues
  above report of earlier versions, is updated; this work does not handle
  it. `claude agents --json`, which Claude Code's agent-view docs call "the
  supported way to read session state from outside Claude Code", lists the
  same `pid` and `sessionId`; the file is read, as
  `harness/supervisor/claude_sessions.py` already reads it, without starting
  a process at each pass. Should a later Claude Code stop writing the file
  or leave it naming an earlier session, items 1 to 3 refuse rather than
  bind or deliver wrongly: with no file counted, item 1 moves no binding and
  items 2 and 3 take no pane; with a file naming an earlier session, item 1
  only sets aside herdr's report while the hook binds the new session to
  the process `CLAUDE_PID` names, item 2 needs the earlier session
  `confirmed`, which it no longer is, and item 3 rebinds nothing.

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

- Changing herdr, its managed hook file, or the registration of that hook in
  `~/.claude/settings.json`.
- Telling herdr which session a pane runs (`pane report-agent-session`).
- Keeping a nested session from inheriting `HERDR_PANE_ID`.
- Codex panes.

## Follow-ups

## Execution notes

### 2026-12-12, attempt c627b4f41eca49d496bd8d8fad2abc4d

Done: items 1 to 5, in `harness/supervisor/supervisor.py` (`fetch`, with
`process_verdict` and `unfiled_held`), `harness/supervisor/claude_sessions.py`
(`of_process`, `config_of`, `counted`), `harness/workers/scripts/_reports.py`
(`pane_shows`, `pane_names`, `held_by_process`), `_turn.py` (`observe`),
`deliver.py` (`restored()`) and `scripts/investigate.py` (`bind_session`). Tests
are in `tests/test_session_follow.py`, ten guards in `tests/EVIDENCE.jsonl`,
each RED at 03346d314. A test of a kept behaviour is not a test of its own,
as the evidence check wants a RED line for every test added: each one is a
step of a test that is RED for the new behaviour. Ruff (the gate's
`--select` list) passes, and the 426 tests of the files that reach the changed
modules passed before the last test additions.

Readings taken:

- With no file counted, item 1's "registers no session on a process another
  open, `confirmed` session is bound to" is applied to rebinding a session
  too (a session whose own process has gone is not moved onto a process that
  another open, `confirmed` session holds), and an observation held that way
  is also left out of the later check of sessions herdr names in more than
  one pane. "Open" is a session whose liveness is not `closed`.
- Item 3 reads the config directory from the registry (a session bound to
  the pane's process), as item 1 does, and from `~/.claude` only where none is.
- The pane's single foreground `claude` process is found by one function,
  `pane_process` of `supervisor.py`, which `herdr_snapshot` now uses too, on
  the name `ps` gives the process, not the name herdr's `process-info` gives.

Live check (Verification, first test), on Claude Code 2.1.346 and herdr 0.9.0,
a Supervisor run from this worktree (`serve` with an empty `queues` config
and its own state directory), a throwaway tab started with that state
directory in its environment: the tab's session b4b2b5c3 ran in process
32570; a second session was started from the tab's own Bash in a separate
tmux session (inheriting `HERDR_PANE_ID` and the herdr variables), ran one
turn and `/resume`d another conversation, 0c35a7b4. herdr then named
0c35a7b4 for the pane, and was seen naming it at each check below.
Over eight passes of the Supervisor (about a minute), the registry bound b4b2b5c3
alone to process 32570 and 0c35a7b4 to the nested process 14736 that
its file names; after the nested session exited the registry and herdr's
naming stayed so. `supervisor.py whoami`, and an `/inv` answered
through `holds_session` for a throwaway investigation whose ledger names
b4b2b5c3, run by the tab's session through its own Bash, gave b4b2b5c3 and
`refused: false` both with the nested session running and after it had
exited, while the same `/inv` from another session was refused. A message
through `_turn.py` (`observe` answered `done`, `send` `started`) was
typed into the pane twice, once with the nested session running and
once after it exited, and was answered in b4b2b5c3's transcript. The owner's
own Supervisor, which runs main's code and sees the same herdr, bound 0c35a7b4
to process 32570 and ended b4b2b5c3 with a `process` lineage entry in that
time: the failure this work answers, seen live. Two parts differ from the
Spec's wording: the tab's session was not started with a permission bypass
(the auto-mode classifier refused that), so its Bash ran in the session's own
auto mode; and the throwaway sessions have left the owner's registry
entries (the two sessions and a lineage entry) that the owner's Supervisor
drops once nothing names them. The tab, the tmux server and the lane
Supervisor were closed afterwards.

Mutation testing (39 alterations, one at a time, in the conditions items 1
to 3 add, with `tests/test_session_follow.py` run each time): the first
run left 12 surviving, 9 of which tests were added for (a pane named
with no file where only the other process holds the session, an ambiguous
session named for a contradicting pane, a closed session holding nothing, a
not-ready observation, a session herdr registered with no config directory, a
pane of another tab, a failing `process-info`, an empty `sessionId`); all 9 are
then killed. Three survive, as no observation tells them from the original:
the `not facts.get('start')` condition of `process_verdict` (a pid always
comes with a start), `if not pid` of `of_process` (a missing pid reads
`None.json`, which is no file) and `not process` before the registry check in
`pane_shows` (a missing process raises into the `except`, which refuses).

Premises that turned out otherwise: none against the Spec's. The `/inv` and
`whoami` of the tab's session needed the config directory of the pane's
process to be known to read its file; the hook gives it, so a session
registered by herdr's observation alone is read under `~/.claude`.

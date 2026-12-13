# resume-tab

## Aim

When an investigate agent's process ends while its herdr tab stays open, the
harness brings the agent back in its own pane with one command, and the
harness still owns that tab afterwards: `cleanup.py --discard-unfinished`,
as `close_tab` of `harness/farm/kept.py` and the landing's row-material run
it, closes it without the owner's word, whether the
agent came back through that command or through a `claude --resume` typed in
the pane.

The owner's words:

- 2026-12-13, after a mass stop had ended nearly every agent process:
  「あと前agent復活させてほしい」.
- 2026-12-13, when kept-wait's landing could not close the resumed agent's
  tab and the main session asked to close it: 「ok」.
- 2026-12-13, choosing this as the next investigation: 「1」.
- 2026-12-03, in the main session, on the model-choice refusal:
  「resumeコマンドに耐えられるようにする、をideamergeするか。」 (kept in row
  t-ah-20261203-002707).
- 2026-12-13, in this investigation, asking whether the Supervisor had not
  kept what the check needs: 「supervisorがその情報保持していなかったの？
  落ちたとしても残っていないとおかしい気がするんだけど」; told that it had,
  and offered judging ownership by the entry's own session as the
  Supervisor holds it, as against the revive command writing the new
  process into the ledger: 「a」.
- 2026-12-13, offered one command that, with no name, brings back every
  ended investigate agent in every repository the farm lists, and with
  names those named, as against only the named ones in the current
  repository: 「resumeかあ。これもっと広い話になりそうかな？ inv resumeでaかな」.
- 2026-12-13, told that the stop's other agents were lane round workers,
  whose lanes went on in new rounds, and sessions no ledger names, and that
  `/inv` is read by the agent of its own tab while `/main inv NAME` starts
  an investigation, offered `/main resume [NAME...]` in the main session, as
  against `/main inv resume [NAME...]` with `resume` set apart from the
  names an investigation may take: 「a」.
- 2026-12-13, told that no investigation runs Codex today and that item 1
  rests on Claude Code's `sessions/PID.json`, offered Claude agents only,
  with a Codex entry refused and named, as against also resuming Codex with
  a check of its own: 「a」.
- 2026-12-13, offered one message from the harness to the agent once it is
  back, saying its process ended and work cut short is to be checked, as
  against sending nothing: 「a」.
- 2026-12-13, after the first review, which found item 3 tied to
  `harness/hooks/main_command.py` while lane 6d27e04c-1 (main-echo) removes
  that hook and `scripts/main`'s `--line` mode, offered item 3 holding by
  whichever path runs `scripts/main`'s words, as against writing it for
  main after main-echo lands: 「a」.
- 2026-12-13, after the first review, which found item 1 naming `exited`
  among the callers that get the new answer while `exited` judges an entry
  with a `launch_line` by `launch_held` alone, offered taking `exited` out
  of that list and keeping it as today, as against changing `exited` too:
  「a」.
- 2026-12-13, after the first review, which found that the Supervisor
  closes a session whose process ended and `forget_closed_sessions` deletes
  it and its faults unless a delivery, notice or lane waits on it, offered
  a message naming no time, as against the time the conversation's file
  was last written, or the Supervisor keeping the time: 「a」.
- 2026-12-13, after the second review, which found that `status.json`'s
  `state` stays `running` after an investigation ends, offered taking only
  investigations not over by `investigation_states.over` and not `failed`,
  a named one that is over refused, as against setting ended ones aside
  only with no name: 「a」; and the Aim was corrected to the tab close
  `kept.close_tab` and row-material run, `adopt.py close-tab` being gone.

What stands today:

- 2026-12-13 17:38:44 JST: a test process sent SIGTERM to the owner's apps;
  the investigate agents' `claude` processes ended, and their herdr tabs and
  panes stayed with a shell in each. No harness command brings such an agent
  back. The main session brought seven back, in agent-harness, TDF,
  jev-radar and kotodane, with one script each, run as
  `herdr pane run PANE sh SCRIPT`: the ledger entry's `launch_script` with
  its trailing launch prompt dropped and `--resume` with the value of the
  entry's `agent_session` added.
- `binding` of `harness/workers/scripts/_reports.py` confirms an entry that
  has a `launch_line` only through the pane's process whose argv holds that
  line and whose pid is the entry's `start_pid`; an entry with
  `restored_session` is confirmed through herdr's session of the pane alone.
  `bind_session` of `scripts/investigate.py` sets `restored_session` only
  when it rebinds the entry to another pane, never for the entry's own pane.
  So an agent resumed in its own pane is refused: `owned_tab` of
  `harness/workers/scripts/cleanup.py` answers False and cleanup reports
  "ownership unconfirmed" (TERMINAL_REFUSAL).
- That refusal stopped the adoption's tab close (then `adopt.py close-tab`,
  since removed) for model-choice on 2026-12-03
  (f-ah-20261203-002135) and the landing of lane 11dae930-1 (kept-wait) on
  2026-12-13, where follow-main exited 6 and row-material kept
  `_dev/explore/kept-wait/herdr/ledger.json` until the owner's 「ok」 let the
  main session run `herdr tab close w24:t3D`.
- Measured 2026-12-13 on the six agents revived that day whose lanes have
  not landed (main-echo, stuck-cmd and no-failure in agent-harness,
  pipeline-deploy in TDF, field-news in jev-radar, ui-tune in kotodane), with
  Claude Code 2.1.346 and herdr 0.9.0: `binding` answered False for each;
  `herdr agent get` named the entry's own `agent_session` for each pane; and
  `pane_shows` of `_reports.py` with that session answered True for each,
  that is, the Supervisor's registry held the session `confirmed` on the
  pane's single foreground `claude` process (pid and start) and that
  process's `sessions/PID.json` named the session with no `parkedJobId`.
- The Supervisor kept main-echo's session through the stop: the registry
  recorded an observation fault for it at 17:42:32 JST and, after the
  resume, held the same session `confirmed` and `open` on the new process
  with its pane and tab. `binding` does not consult the registry.
- `pane_shows` answers False on its first call in a process that has not put
  the tree's root on `sys.path`: it imports `harness.supervisor.supervisor`
  before `registry_state` appends the root, and the `ModuleNotFoundError` is
  caught as a refusal. Measured 2026-12-13 for main-echo: False from a fresh
  process, True once the root was on the path.
- Claude Code's CLI reference: `--fork-session` "creates a new session ID
  when resuming"; without it `--resume` keeps the original session id, as
  herdr's answer for the six panes showed.
- `_start.py` launches an agent with `herdr pane run PANE "/bin/sh SCRIPT"`
  after `shell_idle` finds the pane's shell in the foreground with no agent
  process, and confirms the launch by the process whose argv holds the
  launch line.
- The other agents the stop ended (Supervisor registry, observation faults
  from 17:38 JST): lane round workers, whose lanes went on in rounds the
  farm started after the stop (6d27e04c-1 round 6, f2a75df1-1 round 2,
  80644992-1 round 3 in jev-radar, all started between 22:17 and 22:35 JST);
  and sessions no harness ledger names (main sessions and the owner's own),
  which the owner resumes with Claude Code or Codex as before.
- `scripts/inv NAME WORD` runs a mode of `investigate.py` for one
  investigation, and the skill `inv` runs it for the owner's `/inv` line in
  that investigation's own tab, where a dead agent cannot read it. In the
  main session, `/main inv NAME` starts an investigation named NAME.
- `codex resume [SESSION_ID] [PROMPT]` resumes a Codex session (codex-cli
  installed 2026-12-13). Every investigation in agent-harness on 2026-12-13
  ran Claude.

## Scope

1. **Ownership by the entry's own session.** `binding` of
   `harness/workers/scripts/_reports.py`, for a Claude entry with a
   `launch_line` whose launched process is not in the pane, confirms the
   entry when herdr's agent for the pane is placed as the entry, names the
   entry's `agent_session`, and `pane_shows` holds for that session and pane.
   A launched process still in the pane confirms as today. `owned_tab` of
   `cleanup.py` and `matches_agent`, with `complete` through it, get this
   answer. `exited` stays as today: it is reached only when herdr answers
   that no agent is in the pane, and judges an entry with a `launch_line`
   by `launch_held` alone.
2. **`pane_shows` works from a fresh process.** It puts the tree's root on
   `sys.path` before importing from `harness.supervisor`.
3. **A command brings an ended agent back in its own pane.** The owner
   types `/main resume [NAME...]` in the main session: `resume` is a word of
   `scripts/main`, listed in the skill `main`'s table and run by the same
   path as its other words, whichever that path is when the lane runs.
   - It looks at investigations that are not over by `over` of
     `scripts/investigation_states.py` (`agent_state` `ended`, the ENDING
     file, or the idea row over) and whose `status.json` `state` is not
     `failed`, kept agents of open lanes among them; a named investigation
     that is over or failed is refused with that reason. With names, it takes those named in
     the repository of the main session. With no name, it takes, in every
     repository `_dev/farm/repositories` lists, each one whose ledger entry's
     pane herdr still lists with no agent process in it, and names the
     others it passed over and why.
   - For an entry it takes, it needs an `agent_session`, a `launch_script`,
     `kind` `claude` and a pane herdr lists with no agent process in it, and
     refuses, naming the reason, an entry that lacks one of these. It waits
     for the pane's shell as `shell_idle` of `harness/workers/scripts/_start.py`
     does, runs in the pane the launch script's command with the launch
     prompt dropped and `--resume` with the session id added, and confirms
     that herdr names the entry's session for the pane and that item 1
     confirms the entry. It changes nothing in the ledger.
   - It prints, for each investigation, its repository and name and whether
     it was brought back, passed over or refused, with the reason.
4. **The agent is told it was brought back.** Once item 3 has confirmed an
   agent, it sends the agent one message through `investigate.py tell`'s
   path, prefixed `[main session] `: that its process ended, that it has
   been resumed, and that work cut short is to be checked and carried on.
   The message names no time.
5. Tests in `tests/`, recorded in `tests/EVIDENCE.jsonl`, with herdr
   answers, a process table, registry state and `sessions/PID.json` files
   they make themselves. Each test of a new behaviour is RED before its
   item; a test of a behaviour kept as today passes before and after.
   - New, item 1: an entry whose launched process is gone and whose pane's
     single `claude` process runs the entry's session, `confirmed` in the
     registry and named by its file: `binding` is True and `owned_tab`
     answers True; not when the file names another session, has
     `parkedJobId`, when the registry holds the session `ambiguous`,
     `identity_pending` or on another process, when herdr names another
     session, or when the pane has more than one foreground `claude`
     process. Kept: the launched process in the pane confirms; a
     `restored_session` entry is judged as today.
   - New, item 2: `pane_shows` from a process with only the scripts
     directory on `sys.path` answers as with the root on it.
   - New, items 3 and 4: the command run on panes with an idle shell, on a
     pane holding an agent, a pane gone, an entry without `agent_session`
     and a Codex entry: it runs the resume line in the first only, sends the
     message there only, refuses or passes over the others with their
     reasons, and leaves every ledger byte for byte as it was.
   - A property, over generated entries, herdr answers, registry states and
     files: item 1 answers True only when every condition it names holds,
     and never where today's `binding` answers False for a reason other
     than the launched process being gone.

## Verification

- Test: the tests of item 5 pass in `tests/`.
- Test: on the Claude Code and herdr installed when the lane runs, against
  a Supervisor run from the lane's worktree: a throwaway investigation's
  agent is started as investigations start, its `claude` process is sent
  SIGTERM, and with its tab open `scripts/main resume NAME` brings it back;
  herdr names the ledger's session for its pane, the message of item 4 is
  seen in its conversation, a `[main session] ` message through
  `investigate.py tell` is answered, and `cleanup.py --discard-unfinished`
  on its ledger, as `harness/farm/row_material.py` runs it at a landing,
  closes its tab with no "ownership unconfirmed". The same
  with the agent resumed by `claude --resume` typed into the pane instead
  of the command. The item says what is seen.
- Test: mutation testing of the conditions items 1 to 4 add, in `binding`
  and `pane_shows` of `harness/workers/scripts/_reports.py` and in the
  command of item 3: each altered one small change at a time, with only the
  fast tests of item 5 that reach it run, one run at a time; the item says
  which alterations no test noticed.

## Preconditions

- Claude Code keeps the session id on `--resume` without `--fork-session`
  and writes the resumed session in `sessions/PID.json` of its process, as
  measured on 2.1.346 above (the precondition docs/specs/session-follow.md
  already states).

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

- Bringing back an agent whose pane or tab is gone (a reboot's restored
  pane is `bind_session`'s, as today).
- Bringing agents back without a command, on noticing a process ended.
- Resuming a Codex agent, and judging a resumed Codex agent's tab.

## Execution notes

- Skill review recorded: `skills/main/SKILL.md` gained the `resume` row,
  which names the word and the script it runs, so `reviewed_sha256` in
  `skills/main/scripts/script_ownership.json` holds the hash of the reviewed
  file and its status stays `reviewed-clear`. After main-echo landed, the
  skill's description, which lists what the owner may ask for in plain words,
  names bringing back ended investigate agents too, and the hash is that of
  the file reviewed with it.
- Live, Claude Code 2.1.346 and herdr 0.9.0: an isolated herdr session, a
  Supervisor served from the lane's worktree (farm, page and agent hosting
  off; the models job's update and try commands replaced by
  `/usr/bin/true`), and a throwaway local repository.
  - `scripts/main resume NAME` after SIGTERM, run again on the final code:
    "brought back", exit 0; herdr named the ledger's session; the
    `[main session] ` message of item 4 was in the conversation and answered;
    the ledger's bytes were unchanged; main's `cleanup.py --dry-run
    --discard-unfinished` answered "ownership unconfirmed" and the lane's
    `cleanup.py --discard-unfinished` closed the tab. On the first run a later
    `investigate.py tell` was also answered.
  - `claude --resume ID` typed into the pane (on commit 7049dd325; the one
    later change to `binding` removes redundant conditions): herdr named the
    same session, `tell` was answered, the ledger was unchanged, and the two
    cleanups answered as above.
  - herdr gives the resumed agent no name, by either path. Delivery goes by
    the ledger's pane, so `tell` reached it.
  - The first start stopped at Claude Code's folder trust dialog, which the
    lane accepted for its throwaway repository; `~/.claude.json` keeps that
    entry.
- Refusals beyond those item 3 lists: a process of the entry's session still
  runs; the entry predates a reboot; its pane is in another tab.
- Not observed, not handled: a dialog that Claude Code might show on resuming
  a large or old session. It would be reported as not confirmed, with no
  message sent.
- Mutation, final code: 47 alterations of the conditions in `binding`,
  `pane_shows` and `investigation_resume.py`, one at a time against the fast
  tests of item 5 that reach them; none went unnoticed. On the first code 20
  of 51 went unnoticed: redundant conditions among them were removed and tests
  were added for the rest.
- Evidence: the two tests of kept or refused behaviour pass before the change,
  so their RED runs are on the final code with the guarded condition altered,
  as their lines say.

# busy-wait

## Aim

A lane item delivered to a kept investigate agent goes to the main session
only when the agent has in fact stopped working on it. Today the Supervisor
counts every end of the agent's turn as a turn without an answer
(docs/specs/keep-investigate.md rows T61 and T67; `turn_ended` of
harness/farm/lane_agent.py, which reads herdr's `idle` and `done` through
`Turn.poll` of harness/workers/scripts/_turn.py). Seven items were handed over
as `silent` up to 2026-12-11, in the kept-agent records of agent-harness,
~/Projects/TDF and ~/Projects/kotodane. In four, the agent was waiting on
background runs it had started when the turn that handed the item over
ended:

| lane | first turn end | second turn end, handed over |
| --- | --- | --- |
| 202812-1, spec-form, 2026-12-04 | API error: the computer slept | API error: the API host was not found |
| 233948-1, automerge, 2026-12-05 | waiting on background runs | waiting on background runs |
| 002604-1 of ~/Projects/TDF, tdf-refactor, 2026-12-05 | API error: the response stopped arriving | API error: the response stopped arriving |
| 571aa993-1 of ~/Projects/kotodane, native-window, 2026-12-09 and 10 | the agent held the item unanswered, as it had decided with the owner | the same |
| 4fa73dde-1, agent-host, 2026-12-10 | API error: the computer slept | waiting on background runs |
| 6d80bcf5-1, leave-herdr, 2026-12-10 | API error: the connection was lost | waiting on background runs |
| 39e249bd-1 of ~/Projects/TDF, adv-search-12months, 2026-12-11 | waiting on background runs | waiting on background runs |

Read from each agent's Claude Code transcript (f-ah-20261210-153905).

The owner's words, all of 2026-12-11:

- 「流石に今から対処始めるか」 and 「原因調査からだな.」
- 「ok」 to item 1.
- Of a turn an API error stopped: 「これは普通にただの問題なのでmainに送られてしかるべきものだ」
  (`## Non-goals`).
- Of background work that does not end: 「ok」 to no bound (`## Non-goals`).
- Of a subagent run in the background: 「おすすめで」, it is background work
  (item 1).
- After the check, to seeing the background work through `background_tasks`
  of the Stop hook's input in place of files and transcripts: 「ok」; to the
  waiter on Stop reporting it, adding no hook: 「1」 (item 1).

## Scope

1. **A turn that ends while background work runs does not count.** When a
   turn of the kept agent ends while work it started in the background is
   still running, the item's state is unchanged and nothing is sent: the turn
   is neither a turn without an answer (rows T61 and T67) nor a delivery
   again. The agent's vendor wakes it when that work ends; the first turn that
   then ends with no background work running counts as a turn end does today.
   The Supervisor sees the background work itself, without the agent saying
   so and without opening a transcript or a task's output:
   - For a Claude Code agent, from the `asyncRewake` waiter on Stop
     (`harness/hooks/supervisor_waiter.py`). At each Stop it reports to the
     Supervisor, beside waiting as today, the session id and the entries of
     `background_tasks` of its Stop input whose `status` is `running`, each
     with `id` and `type`, a subagent's among them; it reads no other field
     of the input for this. It reports before it takes its lock, so a Stop
     whose waiter finds the lock held and exits at once still reports. The
     turn end the Supervisor judges counts as today when no such report of
     that Stop has reached it. This changes docs/specs/agent-supervisor2.md
     item 3, under which the waiter reports nothing, and item 11, under which
     it only waits for a file addressed to its session; it still decides
     nothing. No hook is added, and the hooks stay the SessionStart
     registration, the waiter and the backup hook.
   - For an agent the host runs, from the host's `background` event
     (harness/agent_host/adapter.py), which this work adds to the host's
     `agent_list` row.
   - A turn of an agent whose background work the Supervisor cannot see in
     either way counts as today.

## Verification

- Test: a real Claude Code agent in herdr, kept for a lane the test makes and
  driven by the Supervisor's lane-agent step, is delivered a lane item and
  told to start a shell command in the background that runs past the end of
  its turn, then end its turn. While the command runs the item is delivered
  no second time and does not go to the main session, its state unchanged;
  once the command has ended and the agent has been woken, two turns that end
  with no background work running hand the item to the main session as
  `silent`, as row T67 does today.
- Test: over many sequences of turn ends generated from fixed seeds, each
  turn end with or without background work running, with or without an
  `escalation` set in it, with or without a run of the lane tests going, and
  with or without a usage limit or another API error stopping it, the
  Supervisor's judgment of an item leaves the state unchanged and sends
  nothing at every turn end with background work running, and for the
  sequence with those turn ends taken out it gives the states and actions of
  rows T58 to T67.

## Preconditions

- Measured on Claude Code 2.1.341 (2026-12-11), in a `claude -p` session
  started with `--setting-sources project,local` and a `--settings` holding
  one Stop hook that kept its input: after the model started a shell command
  with `run_in_background` and ended its turn, the Stop hook's input held
  `background_tasks`, one entry with `id`, `type` `shell`, `status`
  `running`, `description` and `command`, beside `session_id`,
  `transcript_path`, `last_assistant_message`, `session_crons` and the other
  fields. Claude Code's hooks reference (code.claude.com/docs/en/hooks, read
  2026-12-11) gives Stop and SubagentStop this array, one entry per task in
  flight, empty when none is, with `type` among `shell`, `subagent`,
  `monitor`, `workflow`, `teammate`, `cloud session` and `MCP task`, and
  names no hook event that fires when such a task ends. With the user's
  settings loaded the same run did not end: the harness's `asyncRewake`
  waiter on Stop (`harness/hooks/supervisor_waiter.py`) kept it waiting.
- Measured the same day: herdr's `agent get` record of an agent holds no
  field for its background work, and the Supervisor's `agent_list` row of an
  agent the host runs holds none either, though the host keeps it
  (`background` of harness/agent_host/claude.py and codex.py).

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

- A turn that an API error other than a usage limit stopped is counted as
  today (rows T61 and T67): it is a problem, and one that goes on reaches the
  main session.
- No bound on how long background work may hold the item: the agent's
  pane and the page show it.

## Follow-ups

## Execution notes

Built as item 1 says. The waiter reports with the op `background`; the
Supervisor keeps each session's latest report in `stops`; the host's
`agent_list` row holds `background` and, as it was when the last turn ended,
`ended_background`. `Carrier` of `harness/farm/lane_agent.py` drops a turn end
with background work before rows T58 to T67 see it.

Choices the Spec leaves open:

- A report is of a turn only when its Stop is later than the last sending or
  the last turn end seen. The carrier waits up to 10 s for it, since the hook
  runs beside the turn's end.
- An `escalation` set in a turn with background work counts for no later turn
  (row T50). An agent that asks the owner while such work runs is sent the item
  again if the turn that follows the work ends without `discussing`.
- A delivery of row T61 that had to wait is not sent when the turn the agent was
  busy with left background work running. When the agent is by then in the turn
  its vendor woke, that turn's end is the one judged. herdr can still show the
  busy turn working after its Stop report is in (2026-12-11: report in at
  7.51 s, `done` at 7.56 s), so while herdr's sequence is still what it was
  when the delivery had to wait, the carrier looks again later.
- A Stop report's event id is not kept: the later report replaces the earlier.

Seen live on 2026-12-11 (Claude Code 2.1.341, herdr 0.9.0, Haiku):

- A kept agent in herdr whose turn ended with `sleep 75` in the background got
  nothing for the 73 s it ran; the two turn ends after it handed the item over
  as `silent`.
- With a background subagent herdr showed `working` from before the Stop until
  the subagent had handed back, so no turn end was seen meanwhile.
- A hosted Claude Code agent's row listed the shell task at the end of its turn
  and none at the end of the turn its end started.

Premise that was wrong: `harness/agent_host/codex.py` does not keep the
background work. It only removes entries from a list nothing fills, and no
`background` event comes from it, so a Codex agent's turns count as today.

Not covered: when the agent's process ends together with its background work and
the agent is resumed while herdr runs on, nothing wakes it, and the item stays
until a turn of it ends.

The running Supervisor must be restarted after the landing: until then it
refuses the report, and every turn counts as today, up to 10 s later.

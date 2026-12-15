# nudge-hold

## Aim

An agent whose wait has no background work of its own running is nudged
once for that wait, not each 30 min with no end; the Supervisor tells this
from what it observes, not from anything the agent declares, so no agent
can stop its own nudges.

The owner's words, 2026-12-16:

- On why the pipeline-deploy agent woke at 03:07: 「こいつなんで起きたの?」
- On being told that idle-nudge nudges an agent waiting only on the owner
  every 30 min with no end:
  「ん？そうなの？でも、私の指示ではstatusみたいなのがあって,あるstatusにしたらそれ以降は通知がこないみたいな設定だった記憶があるが」
- On being told no such status is in the landed Spec or code:
  「あらま。困るね ideaにして」
- On a `hold` command an agent would run to stop its nudges:
  「それはよくないかもしれないな。たとえば通知が来るのが嫌なagentがいたら,あえてそのコマンドをうつものもいるだろう.」
- On nudging again only while the agent's background tasks run, with work
  started outside Claude Code's background tasks left to one nudge a wait:
  「バックグラウンドタスク、ってこと？それさえ解決できれば今の悩みは大抵問題ないのかい？」,
  then 「はあこれでいいか一応。」
- To the bare check's two findings, with the fixes proposed (a hosted
  agent's background work read from the host; no reading since the nudge
  taken as unknown and nudged as today): 「はい、両方おすすめの直し方で」

Read on 2026-12-16:

- docs/specs/idle-nudge.md item 2 (adopted, d-ah-20261216-001243, amended
  d-ah-20261216-010357; landed in merge e542b1024): an agent `waiting` with
  no turn and nothing delivered for 30 min is nudged, whether it waits on
  background work, the owner, a `[lane]` message or a landing; the 30 min
  count from the end of its last turn, a nudge's turn included, so an agent
  that keeps waiting is nudged each 30 min with no end. Only an agent shown
  `working`, or judged moved away by `moved_away`, is left out. Its
  Non-goals hold "Judging from the text of a pane or a transcript why an
  agent sits."
- harness/supervisor/idle_nudge.py `Nudges.step` restarts the 30 min when
  `response_epoch` changes (it grows by one each time a turn ends, the
  response going from `working` or `blocked` to `waiting`, in
  harness/supervisor/supervisor.py), when `response` is not `waiting`, or
  when the Supervisor delivered anything; nothing an agent sets is read.
  An agent shown `blocked` (an open question dialog among them) is not
  nudged.
- In the idle-nudge investigation (session 892f654b, 2026-12-15) the agent
  told the owner, before the owner's 「はい」 to nudging each 30 min with no
  widening, that an agent waiting on the owner would write the same "still
  waiting on your reply" in its pane each time, 16 times in 8 hours, each
  nudge reading the whole conversation again (130,000 to 190,000 tokens in
  the long investigations measured). No word of the owner there, and none
  in any Claude Code transcript on this machine since 2026-12-05, asks for
  a status that stops the nudge; the owner's words with "status" in that
  span concern other work (investigation states, a Notion board, idea row
  `candidate`).
- What exists that is near it: a kept agent runs `scripts/inv NAME
  discussing` in a turn that ends with a question about a lane item
  (harness/farm/kept.py), which stops the lane typing that item again and
  does not touch idle-nudge; the Stop hook ~/.claude/hooks/await-confirm.sh
  wakes, 10 min after a turn whose last message holds `[確認待ち]`, an agent
  the owner has not answered, to go on with its recommended option. The
  owner said of that rule, 2026-12-16, that it was meant for the baseline
  work for a while (candidate row 20261216-020734).
- Nudges sent since idle-nudge landed (transcripts, up to 2026-12-15 18:16
  UTC): one, at 18:07:24 UTC to session 7989fad5 (pipeline-deploy,
  ~/Projects/TDF), whose last turn had ended at 05:36 UTC on 2026-12-15
  asking the owner to turn Pipelines off in Bitbucket and paste a failed
  run's log. It came through the waiter route, shown in the pane as Stop
  hook feedback, and the agent answered that nothing runs and it waits on
  a reply from someone outside the harness and the owner.
- The Stop hook harness/hooks/supervisor_waiter.py reports, at each turn
  end of a Claude Code agent, the ids and types of its background tasks
  whose `status` is `running`, from Claude Code's own Stop payload
  (`background_tasks`); the Supervisor keeps the latest as `stops`
  (`report_background`). At 2026-12-15 18:18 UTC the registry held seven
  `stops`: of the open sessions, 7989fad5 (pipeline-deploy, `waiting`,
  nudged once, its nudge's turn answered) with none running, ef535b61
  (`waiting`) with two, three others with none.
- An agent run through the agent host registers no hook (agent-host item
  5), so no Stop report is recorded for it; the host keeps its running
  background tasks from Claude Code's `background_tasks_changed` events
  (harness/agent_host/claude.py) and gives them as `background` in
  `agent_list` (harness/agent_host/service.py).
- Claude Code runs no Stop hook for a turn the user interrupts (Interrupt
  fires) or that ends on an API error (StopFailure fires), and its Stop
  payload carries `background_tasks` only when its task registry is
  reachable (hooks reference, as kept-wait records for turn ends); so the
  latest Stop report may be of an earlier turn or lack the list.
- A process an agent starts outside Claude Code's background tasks
  (`nohup`, `setsid`, `disown` or a trailing `&` in a foreground command)
  is not in the Stop payload's `background_tasks`. In the Claude Code
  transcripts on this machine modified since 2026-12-10, Bash calls with
  `run_in_background` numbered 668 and such detached starts 52.
- Lane tests and narrow-path runs are not an agent's background tasks;
  idle-nudge items 7 and 8 tell of them each 30 min apart from the nudge,
  and this work leaves that as it is.
- Related idea rows, not merged here: "idle-nudge is redundant"
  (20261216-023911) and a lane worker that only waits raising the same
  "rests" escalation again after each answer (20261216-023835).

## Repository

~/harness/agent-harness

## Scope

1. **A wait.** A wait of an agent idle-nudge watches starts when a turn of
   it ends that no nudge started, and ends when its next turn starts that
   no nudge started (the owner's words, a `[lane]` or board text, a
   background task's end, a hook's wake, anything the Supervisor delivers).
2. **Nudged again only while its own work runs.** The first nudge of a
   wait comes as idle-nudge item 2 says, whatever the agent waits on. A
   further nudge in the same wait comes, each 30 min from the end of the
   last nudge's turn, unless the Supervisor's reading of the agent's
   background work, taken since the last nudge was sent, lists none
   running; then nothing more is sent in that wait. That reading is, for
   an agent run through the agent host, the host's `background` for it,
   and for any other agent a Stop report recorded after the nudge was sent
   that carries the list. With no such reading (no Stop report since the
   nudge, or one without the list) it is nudged again as today. This
   replaces, in part, idle-nudge item 2's nudging of every waiting agent
   each 30 min with no end.
3. **Nothing the agent declares.** No command, status, marker or text of
   the agent changes when it is nudged; only the Supervisor's own readings
   (`response`, `response_epoch`, deliveries, Stop reports, the host's
   `background`) do.
4. **Shown on the page.** An agent whose wait will get no further nudge
   shows so on its line of the Supervisor's page, with the time of the
   wait's nudge, until the wait ends.

## Verification

- Test: with `AGENT_HARNESS_NUDGE_SECONDS` short, a stand-in Claude Code
  agent the Supervisor knows as an investigation's agent, `waiting`, its
  last Stop report listing no background work, is nudged once after the
  span; its nudge's turn ends with a Stop report listing none, and it is
  sent nothing more over several spans while the page shows it will get no
  further nudge. When a turn not started by a nudge then starts and ends,
  it is nudged once again after the span.
- Test: the same agent whose nudge's turn ends with a Stop report listing a
  shell running is nudged again after each span, as idle-nudge's test asks.
- Test: an agent whose nudge's turn ends with no Stop report after the
  nudge (its latest report older than the nudge and listing none), and one
  whose report after the nudge lacks the list, are nudged again after each
  span.
- Test: a stand-in hosted investigation agent, nudged once, is nudged
  again after each span while the host's `background` for it lists a task
  running, and sent nothing more once it lists none.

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

- Judging from the text of a pane, a transcript or a marker in an agent's
  last message whether it waits on a person (idle-nudge's Non-goal).
- A status or command by which an agent stops its own nudges.
- An agent waiting on a process it detached outside Claude Code's
  background tasks: it is nudged once a wait, as one with none running.
- The other ways the harness prompts a quiet agent (lane re-sends, a lane
  worker's "rests" escalation, command_watch, the `[確認待ち]` hook), and
  idle-nudge's run notices.

## Execution notes

- The wait is the lifetime of the session's `nudge` record in the registry: `Nudges.nudge` replaces it at each nudge and `Nudges.mark` drops it when a turn starts after the nudge's turn was answered (harness/supervisor/idle_nudge.py). Its `at` is now taken before the send, and is the instant a Stop report must reach to count as "since the nudge".
- `idle_nudge.held` is the one test of "no further nudge in this wait", used by `Nudges.step` and by the page (`place_nudges` in harness/supervisor/page_view.py sets `nudge_held` on the agent's row; harness/page/static/sidebar.js words it beside the nudge's time). A hosted agent is read from the runtime's `state['background']`, any other from `stops` when its `at` is not before the nudge's and its list is present.
- A Stop report without the list is never recorded: harness/hooks/supervisor_waiter.py, the only sender of op `background`, sends nothing when the Stop payload's `background_tasks` is not a list. Such a turn leaves no report since the nudge, which is read as no reading; `report_background` is left as it was.
- `Nudges.mark` takes a nudge's turn from the response transitions (`working` then `waiting`), read each `herdr_seconds` (5 s), and also from a Stop report recorded since the nudge while the agent reads `waiting`: a nudge's turn that starts and ends between two readings is never seen `working` (583 of 6107 Claude Code turns on this machine in the 7 days to 2026-12-16 ended within 5 s), and without the Stop report the next turn was taken for the nudge's own, leaving the wait after it with no first nudge. A hosted agent has no Stop report; its turn is read from the host's events at each pass of the loop.
- Checked by a disposable test run (not kept, per the work order) over the stand-in of tests/test_idle_nudge.py: a wait whose nudge's turn ends with a Stop report listing none is nudged once and held over several spans, the page row showing `nudge_held`, and nudged once again after a turn not started by a nudge; a listed shell, a report older than the nudge and a report without the list are each nudged again at every span; a stand-in hosted agent is nudged each span while the host lists a task and sent nothing more once it lists none. tests/test_idle_nudge.py, test_supervisor.py, test_busy_wait.py and test_kept_wait_item.py pass; the gate's `ruff check` passes.

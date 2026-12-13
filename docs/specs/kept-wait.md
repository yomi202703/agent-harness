# kept-wait

## Aim

A lane item and the result of its lane tests stay with the kept investigate
agent and never go to the main session. busy-wait (docs/specs/busy-wait.md,
landed 2026-12-11 07:08 JST in lane 1313785f-1) meant a kept agent waiting on
background work it started to keep its item, yet on 2026-12-12 the item and
then its result reached the main session as "the agent ended its turns
without answering it" (f-ah-20261212-100931).

What happened, read on 2026-12-12 from the transcript of remain-skill's agent
(session 586e2d76-4b77-4dfc-947e-398635d725aa) and the Supervisor's registry:

- 03:18:19 JST the item 99d8c60de37413c07893 reached the agent; 03:29:38 it
  started a shell in the background, which ended at 03:39:52. 03:36:51 a
  turn ended with that shell running and the item was delivered again (row
  T61); 03:37:19 the next turn ended likewise and the item went to the main
  session as `silent` (row T67). Both turn ends counted.
- The Supervisor serving then was started 2026-12-11 04:59:13 JST, before
  busy-wait landed; the next start was 2026-12-12 09:47:06. It answered the
  op `background` with `unsupported operation`, which the Stop waiter
  swallows, so no report reached `stops`; the kept-item step, running
  busy-wait's code, waited 10 s for one and counted the turn end. busy-wait's
  Execution notes asked for a restart after the landing; nothing did it.

The kotodane lane 571aa993-1 item 1022f43d462967578779 had gone to the main
session before busy-wait. On 2026-12-12 the main session had its agent run
the lane tests, and the result reached the main session, which still held
the item (`lane_tests` of harness/farm/lane_agent.py).

The owner's words, 2026-12-12, in this investigation:

- 「着地後に自動で再起動」 (item 1); for a new Supervisor that does not come
  up, 「mainに報告」 (item 1).
- 「mainにそれを送る必要はあるのだろうか？　多分ない気がするな。多分keptが
  死んでいる時はmainも死んでいる」, then 「a」 to sending a kept item to the
  main session in no case (item 2). This replaces the owner's words of
  2026-12-11 in busy-wait's Non-goals.
- Bare check 1: 「OK」 to `on_kept_item` restarting the step in place of
  handing over (item 2); 「a」 to reporting a failed restart only through
  the Stop waiter (item 1, `## Non-goals`); 「a」 to the two tests with a
  stand-in herdr (`## Verification`); 「a」 to restarting on any `.py` under
  `harness/` or `scripts/` (item 1).
- Bare check 2: 「OK」 to a lane test driving the lane-agent step with a real
  agent and to changing tests/test_busy_wait.py (`## Verification`).
- To a turn an API error ended: 「mainが生きているかいないかの判定ってできる
  の？もしmainも死んでるならそれは完全待機でいいと思うんだけど。」,
  「いや、私が目視で確認してはいる。」, 「あ、resumeは私が打ったものも一部
  ある」, then 「a」 to sending nothing and waiting for the agent's next turn,
  the main session's state not read (item 2). Bare check 3: 「OK」 to the
  page's guidance (item 2). Bare check 4: 「OK」 to not starting the agent
  with `CLAUDE_CODE_RETRY_WATCHDOG`, which bare check 3's 「OK」 had added
  (item 2). To a usage limit's delivery again meeting Claude Code's
  automatic continue: 「なぜ使用量をみているんだ？errorはerrorじゃないのか？
  それ以降はどうでも良くない?」, then 「含め、とかではなく全て、と書いた方が
  良くない」 to every turn that ends on an error being handled one way
  (item 2). To the transcript lagging the turn: 「a」 to reading it only
  after the wait for a Stop report (item 2).
- ChatGPT review 1: 「ok」 to keeping every result until it is sent; 「a」 to
  a result that ends during an API-error wait waiting for the next turn's
  end; 「a」 to a turn end with no Stop report counting as today; 「OK」 to
  comparing HEAD after each landing or follow-main step whatever its exit
  status (items 1, 2, `## Non-goals`).
- 「supervisorが動いていないわけがないね」, then 「OK」 to the real-agent test
  reporting to the resident Supervisor (`## Verification`).
- 「transcriptもstofailurehookもどちらもclaude限定のものなのか。あんまり好き
  じゃない（汎用性が低い）けど」, then 「a」 to the host's provider-neutral
  turn outcome, the transcript for agents in herdr until they leave it, and
  no hook (item 2, `## Non-goals`).
- ChatGPT review 2: 「OK」 to the Supervisor replacing older kept-item steps at
  each start; 「OK」 to the restart's guarantees, and after 「そんな再起動時間
  かかるっけな？普段数秒とかな気がするんだけど」 and a measurement, to 30 s;
  「OK」 to the failure report using the standard library alone; 「ok」 to a
  replaced step changing nothing seen; 「OK」 to the latest API error keeping
  a result unsent and the result standing for the delivery again; 「a」 to
  one delivery again per message the lane sends (items 1, 2).
- 「ok」 to how each way a turn ends is handled, a turn the owner stopped
  being neither counted nor answered, and the page's words naming no
  provider (item 2).

## Scope

1. **The Supervisor runs the code that landed.** The Supervisor keeps the
   commit its checkout (agent-harness's main checkout) was at when it
   started. Each time a landing or follow-main step of that repository
   ends, whatever its exit status, it compares HEAD with that commit; when
   the difference between the two trees adds, changes, deletes or renames a
   `.py` file under `harness/` or `scripts/`, the Supervisor is stopped and
   started again as `scripts/main restart` does, by a process the stop does
   not end. Running steps go on across it as d-ah-20261205-163628 has it. A
   landing that changes no such file restarts nothing. The rule is not
   narrowed to the files `serve` has loaded, as it imports some modules only
   when first needed; of the 897 first-parent commits on main from
   2026-11-12 to 2026-12-12, 99 changed such a file. This replaces the
   Non-goal of docs/specs/farm-rebuild.md under which the Supervisor does
   not restart itself.
   When the new Supervisor ends before it serves, the process that ran the
   restart writes the failure and the tail of `serve.err` to the file the
   Stop waiter (harness/hooks/supervisor_waiter.py) of the main session the
   landed lane's request came from watches; that waiter runs only in a
   Claude Code session in herdr (`wake_kind` route `waiter`). That writer,
   and the part of the waiter that reads the file and hands it on, import
   nothing of the harness and use Python's standard library alone, so a
   landing that breaks the Supervisor's module does not silence the report.
   The restart holds these, whatever mechanism carries them:
   - Once the Supervisor decides to restart, it starts no new step. The new
     Supervisor keeps the HEAD it starts at, so one change restarts it once.
   - While an automatic restart runs, `scripts/main restart` is refused, and
     the reverse.
   - `start` waits at most 30 s for the `serving` line (`--ready-fd`), not
     counting making the Python environment; past that, the process is ended
     and the restart has failed. Of 500 starts in `starts` on 2026-12-12, the
     time to the start record had a median of 0.23 s and a maximum of 1.13 s.
   When a Supervisor starts, by this restart, by `scripts/main restart` or
   after a crash, it stops every kept-item step started before it and
   starts each again with its own code, the item's state kept in the
   kept-agent record. Such a stop is not an item ended and hands nothing to
   the main session. The Supervisor running when this work lands holds none
   of this, so the main session runs `scripts/main restart` once after it
   lands.
2. **A kept item never goes to the main session.** Neither the lane-agent
   step of harness/farm/lane_agent.py nor `on_kept_item` of
   harness/supervisor/farm.py hands an item to the main session in any case
   they do today. Instead:
   - A step carrying an item that exits non-zero leaves the item with the
     agent, and the farm starts the step again after
     `CARRIER_RESTART_SECONDS`.
   - A turn that ends without an answer after the item was delivered again
     (row T67) leaves the item with the agent, and nothing more is sent.
     The item is delivered again (row T61) at most once for each message
     the lane sends the agent: the item, and each result of the lane tests;
     states `asked` and `testing` gain no further delivery again.
   - The step judges a turn's end by how it ended, in the words the agent
     host gives every provider (harness/agent_host/), which `turn_failure`
     of harness/workers/scripts/_turn.py already reads for an agent the host
     runs. For an agent in herdr it reads them from the Claude Code
     transcript until the agents leave herdr (docs/specs/leave-herdr.md).
     No hook is added: Claude Code's `StopFailure` and `Interrupt` hooks
     would add a Claude-only part to the herdr side that is to go. The
     transcript is read only after the wait for a Stop report has ended, as
     `turn_ended` does today: Claude Code writes it asynchronously, so it may
     lack a turn's last records when the turn ends
     (code.claude.com/docs/en/hooks, read 2026-12-12), and a turn that ends
     on an error or is stopped brings no Stop report, so it is read at least
     the whole wait after such a turn's end. A record still missing then
     makes the turn count as one without an answer: one more delivery at
     most, and nothing to the main session.
     - `completed` is judged as today; a turn with `background` work
       running is not counted (busy-wait).
     - `interrupted`, a turn the owner stopped in the agent's tab, is not
       counted and nothing is sent for it: the item waits for the agent's
       next turn. For a Claude Code agent in herdr, whose Stop hook does not
       run for it, the transcript tells it: the last record of the main
       conversation is the user record whose text begins
       `[Request interrupted by user`.
     - Every turn that ends on an error, whatever the error (`failed` and
       `usage_limit` alike; `error` and `limit` of `turn_failure`), is
       handled one way: it is not counted and nothing is sent for it; the
       item waits with the agent, and the next turn the agent starts is
       judged as any turn. State `held` and its delivery again at the
       limit's reset are removed. A result of the lane tests that ends
       during such a wait is kept, and sent once a later turn has ended
       other than on an error; when that turn ended without an answer, the
       result alone is sent and stands for its delivery again, its message
       carrying the item's request (`give_result`). While it waits, the page
       shows that the item waits on an agent an error stopped and that
       sending a message in the agent's tab starts it again, in words that
       name no provider. The main session's state is not read for this.
       Claude Code in an interactive session goes on by itself after a usage
       limit, by its automatic continue, which does not always run
       (code.claude.com/docs/en/interactive-mode), and not after other
       errors (code.claude.com/docs/en/errors; both read 2026-12-12); on
       this machine the 12 `resume` prompts after a `server_error` were the
       owner's as far as can be told.
   - The investigate agent is not started with `CLAUDE_CODE_RETRY_WATCHDOG`:
     it keeps retrying 429 and 529 but leaves a server error, a dropped
     connection or a stall after the answer has started unretried, and it
     holds a request open until a plan's usage limit resets, so no turn
     would end on `usage_limit` (code.claude.com/docs/en/errors, read
     2026-12-12).
   - An item that cannot reach the agent, because it is gone, its
     conversation moved, or the sending failed, waits, and is delivered when
     the step next sees the agent free to take it.
   - The result of a run of the lane tests reaches the agent by the same
     rule. It stays in the kept-agent record until a sending of it has
     started, and is removed then or when the item ends, and at no other
     time. A result of a later run that ends before an earlier one is
     delivered does not replace it; both are delivered. Today the record
     holds one `result` per item, and a `deliver` that returns true without
     sending must not let it be removed.
   - What the item waits on is shown where the lane is shown on the page,
     and on the agent's tab when the item is delivered.
   - The item ends as today: when it is answered, or the lane closes or no
     longer stops at it.
   - Replacing a kept-item step, at a start of the Supervisor or after it
     exits non-zero, changes nothing that is seen: a turn already judged is
     not judged again, a wait after an error goes on, a used redelivery stays
     used, an unsent result stays, and a turn that started and ended while
     no step ran is judged. All of it is in the kept-agent record; today
     part of it is only in the step's memory (`Carrier.turn`).
   The kept agent's lane items in the records of 2026-12-04 to 2026-12-12
   reached the main session nine times in agent-harness, ~/Projects/TDF and
   ~/Projects/kotodane: eight as `silent` (API errors, waits on background
   work, one held as decided with the owner), one as `gone`
   (f-ah-20261210-181046). This replaces rows T61 and T67 of
   docs/specs/keep-investigate.md where they hand the item to the main
   session, and busy-wait's first Non-goal.

## Verification

- Test: a Supervisor started from a checkout the test makes, with a
  stand-in herdr as herdr-socket's Verification requires, whose farm lands
  a lane that changes a file item 1 names, is followed by a new start in
  `starts` whose process serves the landed code. A landing that changes no
  such file leaves the same start.
- Test: the same, with landed code that makes
  `harness/supervisor/supervisor.py` fail to import, and again with landed
  code under which the new Supervisor never writes `serving`: a Stop waiter
  run from that checkout for the main session reads the failure and the
  tail of `serve.err` and hands them on, and no Supervisor is left running.
- Test: a real Claude Code agent in herdr, kept for a lane the test makes in
  a repository the test makes and driven by the lane-agent step of the
  lane's code run directly, is delivered a lane item and told to start a
  shell command in the background that runs past the end of its turn, then
  end its turn. While the command runs the item is delivered no second time
  and nothing reaches the main session; after the command has ended and two
  turns have ended without an answer, the item is still with the agent and
  nothing has reached the main session. The test starts no Supervisor
  (herdr-socket's rule): the Stop waiter reports to the resident one
  (`## Preconditions`), leaving the session's entry in `stops`, which
  `forget_closed_sessions` removes once the session has closed.
- Test: a kept-item step is replaced while its item waits after an error,
  after its redelivery has been used, while a result waits unsent,
  and while a turn starts and ends with no step running; in each, nothing
  is sent that the step would not have sent unreplaced, and the item's
  record is as it would have been.
- Test: `test_a_turn_end_with_background_work_leaves_the_item_and_sends_nothing`
  of tests/test_busy_wait.py, which today expects state `main` with case
  `silent`, expects the item to stay with the agent and nothing handed to
  the main session.
- Test: over many sequences generated from fixed seeds of turn ends (each
  way a turn ends in item 2, with or without background work, an
  `escalation`, a run of the lane tests) and of the agent being gone, moved
  or unsendable, the lane-agent step hands nothing to the main session; each
  item ends answered or with the lane, or still waits with the agent; a
  result of the lane tests is delivered to the agent and to no other session;
  nothing is sent after a turn that ended on an error until the agent starts
  a turn again, nor the item after a turn the owner stopped; and the item is
  delivered again at most once for each message the lane sends the agent.
- Test: mutation testing of the code item 2 changes in
  harness/farm/lane_agent.py and harness/workers/scripts/_turn.py: it is
  altered on purpose, one small change at a time, only the fast tests that
  reach it run, one run at a time, and the item says which alterations no
  test noticed.

## Preconditions

- Read 2026-12-12: before busy-wait (`b49052c7f^`), `handle` of
  harness/supervisor/supervisor.py raised `unsupported operation` for an op
  it did not know, and `report` of harness/hooks/supervisor_waiter.py
  swallows every exception.
- Read 2026-12-12: the `starts` of the Supervisor's registry from
  2026-12-10 12:04 to 2026-12-12 09:47 JST; no start between 2026-12-11
  04:59 and 2026-12-12 09:47.
- Read 2026-12-12: nothing in harness/farm/, harness/supervisor/farm.py,
  scripts/investigate.py or scripts/harnessctl.py restarts the Supervisor;
  `word_restart` of scripts/main does it on the main session's word.
- Measured 2026-12-12 17:30 JST, on the owner's 「ok」: this investigation's
  agent (session claude:76e67cef-03fc-46ef-ae8a-a77991a0c12e) ended its turn
  with a shell running in the background, and the resident Supervisor,
  started 09:47, held in `stops` the report of that Stop at 17:30:46 with
  that task, `type` `shell`.
- Read 2026-12-12: in the Claude Code transcripts on this machine, a turn
  the user stopped is followed by a user record whose text is
  `[Request interrupted by user]` or `[Request interrupted by user for tool
  use]`.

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

- A failed restart is not reported to a main session the Stop waiter does
  not run in: one the host runs, a Codex session, or a Claude Code session
  outside herdr. None was a main session on 2026-12-12.
- A turn end for which no Stop report reaches the Supervisor (the report is
  refused, or the Supervisor is restarting) counts as today, as a turn end
  with no background work running; the most it causes is one more delivery
  for each message the lane sends, which remain-skill's agent took on
  2026-12-12 as "The same request has arrived again".
- For a Codex agent in herdr, an API error and a turn the owner stopped are
  not told apart from a turn without an answer: in herdr only a usage limit
  is seen for Codex (`turn_failure`). Once the agents run in the host, its
  `failed` and `interrupted` outcomes tell them.
- When the process carrying a restart dies after the stop and before the
  start, no Supervisor runs until one is started, as after a crash today
  (launchd's agents were retired, `launch_agents_retired_at`).

## Execution notes

Built as items 1 and 2 say. The restart is carried by
`harness/supervisor/restarter.py`, standard library only, run with `-I`.
`supervisor.py start` waits 30 s for the `serving` line. A kept-item step runs
its command in a process group of its own (`step_launch.py --finish-on-term`),
so a replacing Supervisor's SIGTERM asks only the step to end between two of
its passes. A step started before this work has no such group and the whole of
it is ended.

Choices the Spec leaves open:

- A turn the owner stopped ends a wait for an error ("other than on an
  error"), so a result kept through the wait is sent after it.
- A sending that failed as `unsent` or `unstarted` is tried again after 15 s,
  doubling to 600 s. An agent gone, moved or not to be read is tried at each
  pass.
- A failed restart is written for every Claude Code session the landed lanes'
  rows were asked by; only a waiter in herdr reads it. A `follow-main` that
  brings no closed lane into main has no session to tell.
- The restart is armed only when the farm's checkout is the tree the
  Supervisor's code runs from.
- `scripts/main restart` and the automatic restart hold
  `<state>/restart.lock`. A landing that ends while another restart holds it
  starts none; the next `landing` or `follow-main` end compares again.
- Only a turn that completed is passed over for background work. When two
  turns end between two passes of the step, one that completed leaving
  background work running and a later one an error ended or the owner stopped,
  the Stop report read is the earlier turn's, and the later turn is judged by
  how it ended (the lane test never-to-main, seeds 142 and 263, round 3).
- "On the agent's tab when the item is delivered" is taken as the delivered
  message itself. Nothing else is written to the tab.
- Records from before this work: `held` becomes a delivered item waiting on an
  error. An item already in `main` stays there, and the results of its lane
  tests go to the agent. No repository here held a live kept item on
  2026-12-12.
- The `show` text for a notice of a kept item, with its `case` clauses, is left
  as it is: it still renders for a notice that reaches the main session once
  its lane closes, and for those older records.

Seen live on 2026-12-12 (Claude Code 2.1.346, herdr 0.9.0,
claude-haiku-5-5), the step run directly from this work and no Supervisor
started:

- A turn that ended with `ping -c 75 127.0.0.1` in the background got no second
  delivery while it ran. After the command ended, two turns ended unanswered;
  the item stayed with the agent (`again`, `silent`) and nothing was handed to
  the main session.
- A turn stopped with Escape was read as `interrupted` from the transcript, and
  nothing was sent.
- The harness's idle-wait guard refuses `sleep`, also in the background, so the
  check used `ping`.
- A repository made under a trusted home directory raised Claude Code's trust
  dialog on one of two tries. The check was run in a folder already trusted.

Mutation testing (2026-12-12 and 13). `Carrier` and `results_of` of
`harness/farm/lane_agent.py`, and `Turn`, `texts_of`, `transcript_ending` and
`turn_failure` of `harness/workers/scripts/_turn.py`, were altered one small
change at a time on a copy of the tree (a comparison or `and`/`or` swapped, an
operand, statement or keyword dropped, a condition negated, a boolean flipped,
an integer raised by one). tests/test_kept_wait_item.py (120 seeds there),
tests/test_busy_wait.py and tests/test_review_rethink.py ran for each, one run
at a time. Of 591 alterations of the final code, no test noticed 193. The
guards for no delivery again after `asked` or `testing` and for what stopped the
agent came last and were run against `turn_ended` and `again` only, so the count
for the other functions may be high. What no test noticed:

- the value `step` returns, by which the running step ends or goes on, and
  early returns of `step` and `deliver` that cost only another pass;
- a delivery again while the agent is busy with background work: the `busy`
  comparison and the passing over in `again`, and in `turn_ended` the sending of
  a waiting result and the remembering of `busy`; what `left_running` and
  `pass_over` record;
- single fields written or cleared with a sending or a judged turn (`since`,
  `background`, `stopped`, `silent`, `blocked`, `failures`, `retry_at`,
  `stands`, `watch`);
- the state an item returns to when a result is sent, so that a result sent
  from `testing` leaving the item there would pass;
- either of the two marks of a used delivery again (`redelivered`, state
  `again`) alone, each being enough in the tested sequences;
- the count of questions to the owner across a sending that fails or a turn
  passed over;
- the retry delays of 15 s doubling to 600 s: the simulated clock moves 700 s;
- the records from before this work (`held`, `main`);
- each condition that ends an item taken singly, `set` refusing to write an
  ended item, and `queue_item`, which the tests replace;
- the sequence-number rules of `Turn` and of `taken_over`, and an agent the
  host runs in `agent`;
- `transcript_ending`'s handling of a missing or unsafe session id, the
  default configuration directory, a transcript over 1 MB and a user record
  without text;
- `turn_failure` for a Codex agent in herdr (usage limit), and a hosted row
  that cannot be read.

`send` of `_turn.py` was not altered: the tests replace it. `run_tests` was not
either; its changed line has a guard of its own.

After the amendment of b50a8b2865f3 (2026-12-13), the sequence test also checks,
after each event, that nothing is sent after a turn an error ended and the item
is not sent after a turn the owner stopped until the agent starts a turn again,
and that between two messages the lane sends the item is delivered again at
most once. The mutation counts above are from before this check. `give_result`
altered to send during a wait for an error failed 55 of its 400 seeds, and
`turn_ended` altered to count a turn the owner stopped failed 50; the test
before the check passed both.

After the landing, run `scripts/main restart` once, as item 1 says.

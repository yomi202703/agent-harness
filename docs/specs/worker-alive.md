# worker-alive

## Scope

### The owner's words

- 2026-12-04, choosing what to work on: 「failureから見ていくか」, then
  `/investigate worker-alive` for the six failures of F1 and F3.
- 2026-12-04, shown the eight stops of F1 and asked how a worker that has
  stopped alive is treated: 「1a」. Choice a, as it was put to the owner: the
  same worker is kept; it is `died` only when its process or pane is really
  gone; when it is idle, done or `blocked` without a report, the main session is
  told with the saved screen and the worker goes on being watched; when it goes
  on by itself the notice is withdrawn and the round continues; otherwise the
  main session's answer is sent to the same worker; the cause is not judged.
- 2026-12-04, on a proposal that the main session close a worker's tab to give it
  up: 「タブを閉じる、という行為自体が間違っていると思うんですよね。supervisor経由で会話が進むようにするべきだ。」
- 2026-12-04, on leaving to idea row t-ah-20261203-094227 the telling of a sleep
  or a usage limit once for all sessions: 「2残していい」.
- 2026-11-16, on telling an API error by the text on a worker's screen:
  「そもそもapierrorであるかどうか、という判定方法自体筋がわるい。」
- 2026-11-10, on a worker's deadline: 「なんだ時間切れって.」,
  「それ廃止して良さそうだね. だってsupervisorが管理するべき対象だから.」
  (d-ah-20261110-120551).

### Facts this Spec relies on

- F1. `docs/specs/escalation.md` item 7 ends a worker as `died` once herdr has
  shown it `idle` or `done` for 10 s with no published report. From its landing
  on 2026-11-17 to 2026-12-04 it stopped eight rounds of agent-harness:
  152936-1 rounds 7 and 9, 160409-1 round 4, 012131-1 rounds 5 and 6, 235739-1
  round 1, 002752-1 round 1 and 142818-1 round 1. herdr still showed an agent in
  the pane in all eight. The workers of 152936-1 rounds 7 and 9, 002752-1 round 1
  and 142818-1 round 1 were seen going on after the stop
  (f-ah-20261120-204643, f-ah-20261203-034258, f-ah-20261203-231108, the answer
  to ESCALATION eee4ac846b857497160a).
- F2. The answer to such a stop starts the lane's next round, which first closes
  the stopped worker's tab (`round.py` `drive`, `cleanup.py
  --discard-unfinished`), so a worker that is alive is thrown away with its
  conversation.
- F3. A worker herdr shows `blocked` stops its round as `blocked`, exit 12. On
  2026-11-13 and 2026-11-15 three such workers went on with no input from
  anyone while their lanes waited (f-ah-20261114-001214, f-ah-20261114-003601,
  f-ah-20261114-003734, ESCALATION 8a4f012bc44577fbaba2).
- F4. A worker's own `blocked:` status line stops its round as `died`. The
  reviewer of 045852-1 round 7 wrote one at a usage limit, went on by itself
  after the reset and committed 68b63486f (the answer to ESCALATION
  d7fe70f887688db59b40).
- F5. Claude Code, stopped by a usage limit in an interactive session of a claude.ai
  subscription, by default waits and continues by itself in the same session after
  the reset. By its documentation (https://code.claude.com/docs/en/interactive-mode,
  "Wait for a usage limit to reset", read on 2026-12-04) it does not do so, among
  other cases, when the reset is more than 24 hours away, where it opens a menu
  instead, after three automatic continuations, or when the computer slept for more
  than about 30 minutes and the limit reset meanwhile; a prompt sent during the wait
  is sent at once and, when it hits the limit too, the wait starts again. After
  an answer broken off by sleep or a lost connection, the surviving transcripts of
  2026-11-25 to 2026-12-03 show no session that went on by itself.
- F6. `herdr pane read` of herdr 0.9.0 prints the pane's text, not JSON.
  `harness/workers/scripts/_common.py` `read_screen` takes the text from a JSON
  answer, so it returns nothing for every pane: all eight stops of F1 hold
  `'screen': None`, and a run against a live pane on 2026-12-04 gave the same.
  `harness/workers/scripts/spawn.py` `export_environment` reads the pane the same
  way.
- F7. The 10 s of F1 are counted by the wall clock. The stops of 152936-1 round 9
  and 012131-1 round 5 were recorded in the same second the Mac woke from a
  sleep.
- F8. herdr's own description: `idle` and `done` both mean that the agent is
  ready for input; `blocked`, that herdr recognised an approval or question UI;
  `unknown`, that an agent is present and herdr cannot classify it. `herdr agent
  prompt` refuses a `blocked` agent before it sends anything.
- F9. Nothing writes a withdrawal of a human-input item today. `scripts/records.py`
  and the Supervisor already read one, and the Supervisor drops the notice of an
  item withdrawn.
- F10. On 2026-12-04 no pending item of agent-harness, MSprimary, TDF,
  sonylife/demo or ivy has `resume` `blocked` in its evidence.
- F11. On 2026-12-04, with herdr 0.9.0 and Claude Code 2.1.336, herdr showed a
  session `blocked` at a permission prompt, at an `AskUserQuestion` dialog and at the
  usage-limit menu of F5, opened with `/rate-limit-options`. Each time it became ready
  for input after `herdr agent send-keys PANE esc`: the command asked about was not
  run, the question counted as declined, no row of the menu was chosen, and the next
  `herdr agent prompt` was answered in the same conversation.
- F12. A round starts every worker by a launch that `deliver.py` submits to a pane
  holding an idle shell, with the brief on the launch's own command line. When a
  round is resumed after an answered question, `deliver.py` can also be run to send
  the worker a recorded answer or what was amended in the Spec, and a failure of it
  that sent nothing stops the round today.

### Finished behaviour

"Worker" is the writer or the fixing reviewer of a lane's round, and "the round"
is its `harness/workers/scripts/round.py`. A round has "accepted" a worker's report
when `wait_any.py` gives it as that worker's `result`; a report that is written but
that the round cannot yet bind to the worker's finished turn is not accepted.

1. **Gone.** A worker that the round waits for ends as `died` only when its pane
   or its process is gone, as `scan` of `harness/workers/scripts/wait_any.py`
   establishes it today from herdr and the pane's processes. No status herdr
   shows for a live agent, no time without a report and no failed read of the
   pane ends a worker or stops its round. A launch that never started a process
   (`failed`), a worker found gone after a recorded outage and a round that crossed
   a reboot (both `infrastructure_hold`) stop the round as today.
2. **Resting.** A worker rests when, for 10 s on end (`DEFAULT_GRACE_MS`) of time
   the Mac was awake, no observation has shown it `working`, while it is not gone,
   the round has not accepted its report and it has no open `needs-decision`
   question. Its status may be `idle`, `done`, `blocked` or `unknown`, or its pane
   may not be readable.
   Two cases are not resting and stay as they are today: a launched process that
   herdr has not registered, and a failed read that overlaps a recorded sleep or
   network outage.
3. **The round keeps waiting, and the main session is told.** When a worker
   rests, its round goes on running and watching it, and the Supervisor raises one
   ESCALATION for it, addressed as the ESCALATION of a `blocked` worker is today:
   to the main session, with a kept agent in the lane or without. Its
   text names the lane, the round, the worker's role, pane and status, and the
   path of the saved screen (item 7), or says that the screen could not be read;
   it quotes the worker's last status line when there is one. It says that the
   round is still waiting for this worker, that the item is withdrawn by itself
   when the worker goes on, and that an answer is sent to this same worker; for a
   `blocked` one it adds that the answer first declines what the screen asks for
   (item 5).
   No text on the screen and no transcript is read to find the cause. While this
   item is pending, `scripts/status_view.py` lists the lane under Stopped, as it
   lists a lane with a `blocked` worker today.
4. **Withdrawn by itself.** When a worker whose item of item 3 is pending is seen
   `working`, or the round's wait for a worker with a pending item of item 3 or 8
   ends, the Supervisor withdraws the item with a withdrawal record under
   `docs/human-input/withdrawals/`, and its notice leaves as that of an answered item
   does. Of an answer and a withdrawal of one item only the one recorded first stands,
   whenever the round observed what the withdrawal rests on: both are written under
   the queue's lock. An answer to a withdrawn item is refused, sends nothing, and the
   session that gave it is told that the item was withdrawn.
5. **The answer goes to the same worker.** `supervisor.py answer --id ID --text W`
   on an item of item 3 or 8 has W sent into the worker's session through
   `harness/workers/scripts/deliver.py`; no round starts and no tab closes. Answers to
   two items of one worker are sent one after the other, in the order recorded. A
   worker that herdr shows `blocked` right before the sending is first sent the one
   key `esc`, which declines what its screen asks for (F11), and W once it is no
   longer `blocked`; one that stays `blocked` is not sent W, and the sending has
   failed (item 8). Only herdr's status decides this: a worker herdr shows
   otherwise is sent W and no key, whatever its screen holds. No other key is sent, so
   no permission is given this way. The same holds for every text that `deliver.py`
   sends a worker already launched. W is not sent when the round's wait for the worker
   has ended by then, a `needs-decision` question the worker has asked included; the
   session that gave the answer is told that it was not sent and why. W is not added
   to the brief of a later round.
6. **A worker's `blocked:` line.** In a round, a `blocked:` line in the worker's
   status file is a status line like any other: it opens no question and stops
   nothing. A worker that wrote one and ended its turn rests (item 2), and the item
   quotes the line (item 3). What the worker's brief says about the line stays, and
   so does `wait_report.py`, which waits for the agents of an investigation.
7. **The screen is saved.** `read_screen` takes the pane's text as herdr 0.9.0
   prints it, so a worker that rests, and a tab closed with
   `--discard-unfinished`, leave their last screen in a file under the round's
   `screens/` directory. `export_environment` of `spawn.py` reads the pane through
   the same function.
8. **A failed `deliver.py` does not end a live worker.** When `deliver.py` fails on a
   worker's brief after the launch was submitted to the pane, or on a text of F12 for
   a worker already launched, the round does not stop: it goes on to wait for that
   worker, and items 1 and 2 judge it. For texts of F12 that failed at one
   resume, and for each answer of item 5 that failed, the Supervisor raises one
   ESCALATION, addressed as that of item 3, whether the worker rests or not and beside
   any item of item 3. It holds each text and the reason, and says of each whether
   nothing was sent or whether it may have arrived, which is so unless `deliver.py`
   reported that it sent nothing. It says that an answer is sent to this same worker,
   that none is needed when the text has arrived, and that the item stays, also when
   the worker goes on, until it is answered or the round's wait for the worker ends.
   A failure before the launch was submitted leaves no worker and stops the round as
   today.
9. **What is removed.** The end of a settled worker as `died` in `scan`; the
   `worker_error` and `blocked` stops of a waiting round; the stop state `blocked`
   with its exit 12, its `--resume` in `round.py` and its resume kind in
   `harness/supervisor/farm.py`; the `died` stop on a worker's `blocked:` line;
   and the stops that item 8 ends.
   `--resume` remains for an answered `needs_decision`.
   A round record stored with stop state `blocked` is read as any other stopped
   round: the answer to its item starts the lane's next round. `round.py --resume`,
   which a Supervisor with the old code runs for such an answer, starts the next round
   too; the workers of that round are not told the answer, which the old code does not
   hand on.
   A round that is running when this work lands keeps the `round.py` it started with
   and starts every further script from the new tree, and a running Supervisor keeps
   its old code until it is started again. The wait such a round is in at the landing
   ends by the old rules. In its later waits, and in every round that a Supervisor
   with the old code starts, a worker that rests either stops the round as today, or is
   told as item 3 says, at the latest when a Supervisor with the new code starts: what
   the old one was given of the rest and could not act on is kept for it. The same
   holds for a text that failed (item 8). The Supervisor's new start is in
   `## Follow-ups`.
   Also removed is the rule in the docstring of `deliver.py` that an agent is never
   sent keys; that no permission is approved by a key stays.
   The work is in `wait_any.py`, `round.py`, `deliver.py`, `spawn.py`, `_common.py`
   and `_worker_failure.py` of `harness/workers/scripts/`, in `farm.py` and
   `supervisor.py` of `harness/supervisor/`, and in `scripts/todo_v3.py`,
   `scripts/records.py` and `scripts/status_view.py`.
   Rewritten to describe items 1 to 8: the part on lane notices in `README.md`
   ("Every other item, such as a `blocked` worker"), the part on failures of a
   round and on a `blocked` worker in `harness/config/infrastructure-monitor.md`,
   and the docstrings and comments of the files this work changes that describe
   what this item removes.
10. **The decision.** The lane writes one decision unit that holds items 1, 2, 3
    and 5 as its choice, with the owner's 「1a」 and
    「supervisor経由で会話が進むようにするべきだ」 as its basis, and two relations of
    it: a partial `supersedes` of d-ah-20261117-163326, for item 7 of
    `docs/specs/escalation.md` as far as it ends a live worker, and a
    `constrained-by` of d-ah-20261110-120551. What else item 7 sets, how a
    Claude Code worker is started among it, stands.

### A resting worker's item

One machine for each worker attempt a round waits for. It starts when the round
begins to wait for the worker, and again when the round is resumed after an
answered question. "Rests" is item 2; "ends" is each end of the wait: the report
accepted, a `needs-decision` question, the worker gone, or the round's process
ended or removed. Items 4 and 5 mean the same ends. "Returns" is an observation
that shows the worker `working`. "The sending is over" when `deliver.py` has sent
the answer, or has failed or ended without an exit status, which raises the item of
item 8.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T1 | watched | rests | — | told | the screen is saved and the item of item 3 is raised |
| T2 | watched | answered | — | watched | the answer is refused (item 4) |
| T3 | watched | ends | — | ended | what that end does today |
| T4 | watched | * | — | watched | none |
| T5 | told | returns | — | watched | the item is withdrawn (item 4) |
| T6 | told | ends | — | ended | the item is withdrawn; then what that end does today |
| T7 | told | answered | — | sending | the answer is sent to the worker (item 5) |
| T8 | told | * | — | told | none |
| T9 | sending | the sending is over | — | watched | the 10 s of item 2 start again |
| T10 | sending | ends | — | ended | what that end does today; an answer not yet sent is not sent (item 5), and how the sending ends changes nothing more |
| T11 | sending | * | — | sending | none |
| T12 | ended | answered | — | ended | the answer is refused (item 4) |
| T13 | ended | * | — | ended | none |

The round observes the worker; the Supervisor raises and withdraws the item and
sends the answer. What the round tells the Supervisor is kept while no Supervisor
runs, and the next one acts on it; an item is not raised for a rest that is already
over by then. While an item is pending, "returns" and "ends" happen when the
Supervisor records the withdrawal, and "answered" when it records the answer
(item 4). A Supervisor that starts again finds each machine in the state it was left
in. This paragraph holds for the next table too.

### The item of a text that failed

One machine for each item of item 8. It starts when the item is raised, and "ends" is
that of the table above.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T14 | pending | answered | — | answered | the answer is sent to the worker (item 5); when that fails before the round's wait for the worker has ended, a new item of item 8 is raised |
| T15 | pending | ends | — | withdrawn | the item is withdrawn (item 4) |
| T16 | pending | * | — | pending | none |
| T17 | answered | * | — | answered | none |
| T18 | withdrawn | answered | — | withdrawn | the answer is refused (item 4) |
| T19 | withdrawn | * | — | withdrawn | none |

### Other designs considered

- Keeping the stop and only repairing the saved screen (choice b): the main
  session would see the cause, and the live worker would still be thrown away (F2).
- Telling a usage limit or an API error from the transcript, as
  `harness/workers/scripts/_turn.py` does for the agent of an investigation, and
  treating each cause in its own way: the owner chose one treatment for every cause.
- Having the main session act in the worker's pane, to answer what a `blocked`
  worker's screen asks for or to close the tab: the owner wants the conversation to
  go on through the Supervisor.
- A longer time before a resting worker ends: the usage limits of F1 lasted hours,
  and a longer time only delays the notice to the main session.

### What shows that it works in use

No round record stops as `died` for a worker that later commits, publishes its
report or writes a status line. The items of resting workers end
with the same worker going on, whether withdrawn or answered.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing. What the Spec rests on is not an
  example: a real path, observed output, the owner's words, the id of a record.

## Non-goals

- A sleep, a network outage or a usage limit is not told once for all sessions;
  idea row t-ah-20261203-094227 holds that.
- The Supervisor makes up no words for a worker: after the brief, a worker is sent
  only answers and the texts of F12.
- There is no way to replace a live worker by another one, in `supervisor.py answer`
  or elsewhere (owner, 2026-12-04: 「a」, shown that a lane then waits out a limit that
  lasts for days).
- The Supervisor approves no permission a worker's screen asks for.
- The waits of an investigation's agents and reviews, the stop on a worker's
  `needs-decision` question, and what follows a worker that is gone do not change.

## Follow-ups

- t-ah-20261204-140439: As soon as the work that keeps a farm round waiting for a live worker and raises an ESCALATION for a resting one has landed and the local main of agent-harness holds it, the main session starts the Supervisor again with `supervisor.py stop` and then `supervisor.py start`: until then the running Supervisor keeps its old code, cannot raise that ESCALATION, and a round whose worker rests can wait with nobody told.

## Execution notes

2026-12-04, lane 123518-1 round 1.

- How the round tells the Supervisor: `wait_any.py` records a rest in the run's
  wait state and `round.py` writes failed texts under the run's `failed-texts/`;
  the Supervisor reads both every 2 s while a round runs. No new request kind is
  used, because a Supervisor with the old code deletes a request it does not
  know. Its own state is the new registry table `workers`, and an answer is sent
  by a `send-text` step running `deliver.py --while-waited`.
- Whether a round still waits for a worker is read from the lane's `round.lock`,
  the round record and the run state. Awake time is `time.monotonic()`.
- `esc` is sent only to ledger entries with role writer or reviewer, so an
  investigation's agent is never declined. `scratch.py` likewise stops counting
  such a worker's `blocked:` line as an open question.
- Limit of item 9's `round.py --resume` on a stored `blocked` record: the next
  round starts, but a Supervisor with the old code expects the outcome under the
  old round number and would read that run as a refusal. F10 found no such
  pending item.
- F9 was wrong: `serve_stop` already wrote withdrawals, without the queue lock
  (f-ah-20261204-143614). It now writes them under it.
- Checked with a disposable drive of `wait_any.scan`, the farm thread and the
  real `deliver.py` against a stand-in herdr: raise, withdraw, refused late
  answer, `esc` then answer, a failed send, a worker that stays blocked, a
  Supervisor restart, failed round texts and the `needs-decision` end. Against
  herdr 0.9.0, `read_screen` returned a live pane's text and nothing for a
  missing one. `round.py` `run` was driven with its child calls stubbed through
  a failed brief and a failed answer and amendment. Not run: a farm round with
  real workers.
- Decision d-ah-20261204-143621, relations r-ah-20261204-143626 and
  r-ah-20261204-143627.

2026-12-04, round 2.

- A round still on the old `round.py` stops `blocked` with exit 12. The new
  Supervisor read that exit as a worker's question, so the answer could start
  no round; `waiting_item` of `farm.py` now takes only a `needs_decision`
  record as a question, and a `blocked` one as any other stop (item 9).

2026-12-04, round 5.

- Merged main e61b6c9c2 (docs/specs/notice-route.md). Both lanes had `deliver.py`
  judge whether a text may have arrived; main's `given` is now the one judgment
  and `nothing_sent`, which `round.py` and `farm.py` read, is its opposite. A
  worker that stays `blocked` after `esc` is reported `held` as `dialog`.

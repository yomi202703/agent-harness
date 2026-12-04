# notice-route

## Scope

### The owner's words

All of 2026-12-04, unless another date is given. In the first two, said to the
main session, "you" is the main session.

- 「あなたに連絡来るんだ。」, after the main session reported that an
  investigation was adopted and its lane open, and again after it reported a
  review result marked as not delivered.
- 「よくないな。色々変な誤報が来るのは。あなたに来るべきものとinvestigateに来るべきものってのを切り分けきれていない。」
- 「herdrに聞くのか。herdrがいいのか。 supervisorではなく」, on how it is judged that
  a message did not arrive. On 2026-11-12 the owner had said
  「supervisor介して送るような設計にすることできないのかな？」
  (idea row t-ah-20261202-231905).
- 「0a 1a 2a 33a」, to four choices: the Supervisor sends the messages and judges
  whether they arrived (items 2 and 3); when one cannot be delivered, the main
  session gets a short notice and the place of the text, not the text (item 4);
  that a row is admitted and its lane open goes to the agent alone, and to the
  main session only when the agent cannot be told (item 5); and a lane's item
  still goes to the main session when the agent is gone (item 6).

### Aim

A message for an investigation's agent reaches that agent and no one else. The
main session hears of it only when it did not arrive, and what it then hears is
true. The owner judges from use whether the work has reached this (`##
Non-goals`). It has when two things hold: each notice in a main session's
transcript that a message did not arrive, other than one after a sending that was
cut off (row T12) or during which herdr stopped answering (item 3), matches an agent whose transcript does not hold that message;
and each message whose file the investigation's directory holds is in the agent's
transcript, has such a notice, still waits for an agent that is not free, was
ended by row T4, T6 or T9, or had a notice that the Supervisor sent and the main
session did not get (item 4).

### Facts this Spec relies on

Measured on this Mac on 2026-12-04 with herdr 0.9.0 and Claude Code agents,
unless a fact says that it was read in the code.

- F1. herdr shows a resting agent as `done` until its tab has been looked at, and
  as `idle` after that. Its `state_change_seq` stayed the same each of the 13 times
  this was seen.
- F2. After it has sent a prompt, `harness/workers/scripts/deliver.py` waits with
  `herdr agent wait --until working --until done`. On a pane that is `done`
  already this returns in 9 ms; with `--until working` alone it waits. So a
  message to an agent that was `done` is judged before the agent can have
  started on it, and not after the 15 s of `--timeout-ms`.
- F3. For the last review of investigation unused-code, herdr had sent the prompt
  at 12:46:45.117, the agent's transcript holds it as its input at 12:46:45.130,
  and the failed delivery was logged at 12:46:45.162.
- F4. Of the 9 review results delivered that day by 13:18, 4 ended as
  `delivery_unconfirmed`. The transcripts of the agents hold all 9.
- F5. From 2026-12-02 to 13:18 on 2026-12-04 the main sessions' transcripts hold 13
  notices that a row is admitted and its lane open, and 4 that an agent did not get
  a message, which are those of F4.
- F6. The lane's item 465a47891b8a33b9a3ef went to the main session, to be
  answered in the agent's place, with the same error, while the agent worked on
  it (f-ah-20261204-132359).
- F7. Read every 0.1 s, herdr showed `working` at most 0.31 s after it had finished
  sending a prompt, for 7 prompts to resting agents, 4 of them `done`.
- F8. `herdr agent prompt` refuses an agent that waits at an approval or question
  dialog (`agent_blocked`) before it sends anything. Its success says that the
  text and Enter were written, and not that a turn started (`herdr --skill`).
- F9. With no server at its socket, `herdr agent get` and `herdr agent prompt` end
  with the error `server_not_running`, and nothing is sent. When a server takes the
  connection and closes it without an answer, `herdr agent prompt` ends with another
  error (`EmptyResponse`).
- F10. Read in the code: the review's own process delivers the result of a review
  that ended without the owner's approval. Every other message to an
  investigation's agent is delivered by a step the Supervisor runs
  (`investigate.py watch`, `opened` and `item`), except that of
  `investigate.py tell`. All of them send through `deliver.py`.
- F11. Read in the code: the Supervisor's registry holds each agent's session,
  process and pane. It judges that a session has ended from the process table
  (`observe` of `harness/supervisor/supervisor.py`), and whether one is working
  or resting from herdr.
- F12. Read in the code: a Supervisor refuses and deletes a request of a kind it
  does not know, and serves a `watch` request by running the tree's
  `investigate.py watch`.

### Finished behaviour

"The agent" is the investigate agent of an investigation, before its adoption or
as the kept agent of its lane. "The main session" is the session that started
the investigation. Rows T25 to T72 are those of `docs/specs/keep-investigate.md`;
T1 to T14 are those of this Spec.

1. **An agent that was `done` is given time to start.** When `deliver.py` has sent
   a prompt to an agent that herdr showed as `done`, that `done` ends no wait. The
   agent has started when herdr shows it `working` or with a higher
   `state_change_seq`, or when fresh report files show it as today; a `done` that
   has become `idle` with the same `state_change_seq` was only looked at (F1). The
   agent has not started, and the delivery is unconfirmed, only when none of these
   is seen within `--timeout-ms`. An agent that was already `working` when the prompt was sent
   takes it in after its turn and counts as started, as today. An agent that was `idle` is judged as today. A prompt
   to an agent that was `done` is still never sent twice by one run. This holds for
   every caller of `deliver.py`, the rounds of a lane among them.

2. **The Supervisor sends the messages.** The result of a review that ended
   without the owner's approval (row T28), that of a review that failed under it
   (row T35) and the message that the lane is open (row T48) are *kept messages*:
   each is written to a file of its own in the investigation's directory and
   handed to the Supervisor, which sends it as `### States of a kept message`
   says. No review process runs `deliver.py` any more, and `bare-message.md` is no
   longer written.
   - A review's result becomes a kept message in the same locked write that sets
     the state its end leads to, so an `approved` that comes next sees it
     (row T4). Whether the Spec has changed since the review read it is judged when
     the message is sent.
   - The hand-over is the `watch` request of F12, so that a Supervisor still
     running the code from before this work sends the message too. For a review it
     is made before the review starts, so that nothing the review's process does or
     fails to do after its result is recorded can hold the result back. When the
     request cannot be written, no review starts, and the `checking` or `approved`
     that would have started it is refused with the reason and changes nothing. A
     review that follows another under the owner's approval (rows T36 and T39) has
     its `watch` step already.
   - A `watch` step goes on, or is run again, while the investigation is in
     *checking*, while it has a kept message that is not *ended*, one in *sending*
     included, and under the owner's approval as today.
   - A review whose process is gone without a result has failed. The `watch` step
     records that as its result, without the owner's approval (row T28) as under it
     (row T35).
   - The message that the lane is open is recorded in the same locked write that
     sets *adopted*, by the Supervisor's step `investigate-opened`, which then makes
     the hand-over. That step is run again when it was cut off, and then hands over
     the message already recorded and writes no second one. When the request cannot be
     written the step fails, and the main session is asked as for any failed step.
   - While no Supervisor runs, the request is kept and the message waits. A
     Supervisor that starts also runs a `watch` step for each investigation of its
     repositories that is in *checking* or has a kept message that is not *ended*.
   - The messages under the owner's approval (rows T32, T37, T40 and T47) and a
     lane's items and test results (rows T57 to T66) are sent by the Supervisor's
     steps as today. Item 3 holds for all of them, item 4 for those under the
     approval and item 6 for those of a lane.
   - `investigate.py tell` goes on sending by itself and does not wait for the agent
     to be free: a working agent is sent the text at once, and an agent that is gone or
     at a dialog, or a herdr that does not answer, makes the command fail at once, as
     today. The main session that runs it
     sees how it ended, so no notice follows.
   - From the look whether the agent is free to the judgment of what came of it,
     one sending to an agent excludes every other, `tell` included: a second one
     waits until the first has been judged, and then looks at the agent itself.

3. **What is judged about the agent.**
   - It is *gone* when the Supervisor's registry shows that its session's process
     has ended and no other process has taken the session up. When the registry
     holds no process for the session or cannot be read, the agent is gone when herdr
     answers and shows the session in no pane.
   - It is *free* when it is not gone and herdr shows it `idle` or `done`. A message
     other than that of `tell` is sent only to a free agent. For one that works, waits
     at a dialog, is shown as `unknown` or cannot be read because herdr does not answer,
     the message waits without a limit of time, and nobody is told. The limit of one
     hour in `opened` of `harness/farm/lane_agent.py` is removed.
   - A sending is *held back* when it ended before the text was given to herdr or
     herdr refused the text unsent, for one of two reasons: the agent has come to a
     dialog (F8), or herdr does not answer or is not running (F9). Nothing was sent
     and nothing has failed: the message goes on waiting, except that of `tell`
     (item 2) and a review's result when `approved` was taken during the sending
     (row T9). No key is sent to answer or close the dialog.
   - When herdr stops answering after the text was given to it, it cannot be told
     whether the agent got the text. The message then counts as sent to an agent that
     was not seen to start on it, and is not sent again.
   - A message *did not arrive* in three cases: the agent is gone; it was sent and
     the agent was not seen to start on it (item 1); or it could not be sent and was
     not held back, such as to a live session that herdr, answering, shows in no pane. In rows T42 and T68 and in the definition of "the agent is gone" before
     row T57, a delivery fails in these cases and no other.

4. **What the main session is told.** For a message that did not arrive it gets one
   notice, or a second one when a step was cut off as said below. The notice names
   the investigation, says what the message is (a review's result, with the number
   of findings or that the review failed; the open lane; or a message under the
   owner's approval), which of the three cases of
   item 3 holds, and the path of the file with the message. Of a message
   that was sent it says that the agent was not seen to start on it and that its
   tab shows whether it arrived, and not that the agent did not get it. The notice
   holds neither the text of the message nor the output of `deliver.py`; that
   output is written at the end of the message's file.
   - The request for the notice is written to the Supervisor's registry before the
     message is recorded as *ended*. While it cannot be written, the message keeps its
     state and the `watch` step tries again. So a step cut off between the two can
     give the notice a second time, and never leaves it out. From the registry on, the
     notice goes the way of the Supervisor's other notices, which is unchanged: it is
     sent once and not kept (`docs/specs/farm-rebuild.md`, the owner's words of
     2026-11-28). The message's file stays in the investigation's directory.
   - The notice of an agent that stopped under the owner's approval (rows T41 and
     T42) stays, with the reason, and names the file of a message that did not
     arrive in place of its text. A message under the owner's approval that did not
     arrive is written to such a file then.
   - No other notice comes of a message for the agent, a lane's items and their test
     results (item 6) excepted. The notices that a refused adoption has no
     agent to take it, that an investigation was given up, that a PR was closed without
     merging or that a step failed, and `LANDED`, stay as they are.

5. **The open lane.** When a lane with a kept agent opens, the main session is not
   told that the row is admitted and its lane open; the agent is (row T48). When
   that message did not arrive, the notice of item 4 also names the row and the
   lane. A lane without a kept agent is told to the main session as today.

6. **A lane's items.** Which of them go to the agent and which to the main session
   is unchanged, and so is that the main session answers in the agent's place one
   that did not arrive or that the agent does not answer (rows T67 and T68). The
   request that reaches the main session (`handoff` of
   `harness/supervisor/supervisor.py`) says which it is: the agent is gone, the item
   was sent and the agent was not seen to start on it, it could not be sent, or the
   agent ended its turns without an answer. It no longer says in each of them that
   the agent did not answer. A result of the lane tests that did not arrive goes to the main
   session with the item, as row T65 gives it one in *main*, and is not lost.

7. **Running work.** A review that runs when this work lands keeps the code it
   started with and delivers its result itself, with the `deliver.py` of item 1. A
   Supervisor that runs then keeps its old code until it is started again, and tells the
   main session of an open lane until then.

8. **Files and texts.** The work is in `harness/workers/scripts/deliver.py` and
   `_turn.py`, `scripts/investigate.py`, `scripts/investigation_states.py`,
   `harness/farm/lane_agent.py`, and `harness/supervisor/farm.py` and
   `supervisor.py`. Their docstrings and comments no longer describe what this
   work replaces: the delivery by the review's process and the notice with the whole
   text (`notify` of `scripts/investigate.py`). These documents are rewritten:
   - `skills/investigate/SKILL.md`, with the copy of its text in
     `skills/investigate/scripts/script_ownership.json`, where it says that the
     admitted row and its lane reach the main session as the Supervisor's notice;
   - `README.md`, `Resident Supervisor`: that the Supervisor sends an
     investigation's messages to its agent, and when the main session is told.

9. **Decision units.** Two, with the owner's words above as their basis:
   - the Supervisor sends an investigation's messages to its agent, and the main
     session is told only of one that did not arrive, without its text: partly
     supersedes d-ah-20261129-173758 (`docs/specs/farm-rebuild.md` item 3, the
     notice that a row is admitted and its lane open) and d-ah-20261203-204811
     (`docs/specs/keep-investigate.md`, a message for the agent that cannot be
     delivered goes to the main session), and is constrained by
     d-ah-20261203-224908 (which of a lane's items go to the agent);
   - what shows that an agent that was `done` has started is what item 1 says: partly
     supersedes d-ah-20261005-115508 (its third change, which waits for `working` or
     `done`). That a prompt to such an agent is not sent twice stands.

### States of a kept message

One machine for each kept message (item 2). *The agent is looked at* is each look
of the `watch` step at the agent, while the step runs. *The investigation ends* when
it is given up, its idea row is dropped or its lane closes.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T1 | waiting | the agent is looked at | it is gone, or cannot be sent to (item 3) | ended | the main session is told (item 4) |
| T2 | waiting | the agent is looked at | it is free, and no earlier kept message of the investigation waits | sending | the message is sent |
| T3 | waiting | the agent is looked at | otherwise | waiting | none |
| T4 | waiting | `approved` is taken (rows T29 and T31 to T33) | the message is a review's result | ended | none; the approval goes on from the Spec as it stands |
| T5 | waiting | `approved` is taken (rows T29 and T31 to T33) | otherwise | waiting | none |
| T6 | waiting, sending | the investigation ends | — | ended | nobody is told |
| T7 | waiting | * | — | waiting | none |
| T8 | sending | the sending ends | the agent has started (item 1) | ended | none |
| T9 | sending | the sending ends | it was held back (item 3), the message is a review's result, and `approved` was taken (rows T29 and T31 to T33) since the sending began | ended | none, as in row T4 |
| T10 | sending | the sending ends | it was held back (item 3) | waiting | none |
| T11 | sending | the sending ends | otherwise | ended | the main session is told (item 4) |
| T12 | sending | the next step finds that the one that sent is gone without the sending's end, as after a kill or a reboot | — | ended | the main session is told, as of a message that was sent (item 4) |
| T13 | sending | * | — | sending | none |
| T14 | ended | * | — | ended | none |

### Other designs considered

- Only the wait of item 1 is repaired, and the review's process goes on
  delivering: a result could not wait while the agent is at a dialog, and the rule
  of who is told would stay in several places. The owner chose 0a.
- The main session gets the whole text, as today, or nothing: the first makes it
  read what is the agent's, the second leaves a result that nobody reads.
- An unconfirmed message counts as delivered: one that was typed and not taken in
  would be lost without a word.
- The agent's transcript shows whether the message arrived: it is another file for
  each provider, and by F7 the status shows it in time.
- The review's process hands its result over once it is recorded, and tries again
  when it cannot: a process killed in between leaves the result waiting until a
  Supervisor starts.
- A message whose sending was cut off (row T12) is sent again: the agent could be
  given the same message twice.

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

- herdr stays the way a message is put into an agent's tab and the source of
  whether an agent works or rests. Doing without it is in idea row
  t-ah-20261202-231905.
- How the Supervisor brings a notice to a main session is not changed. That a second
  notice can replace one the session has not yet read was left for later by the owner
  (`docs/specs/farm-rebuild.md`, cycle 21) and is in idea row t-ah-20261203-002707.
- No work after the landing looks through transcripts for false notices or lost
  messages. The owner notices them in use: 「2については私が感じることだからいいや。あれなくね？みたいな感じで」
  (2026-12-04).

## Execution notes

Lane 131525-1.

- Choices the Spec left open. A kept message is a record in `status.json`
  (`messages`) with a file `message-N.md`; an undelivered message under the
  approval gets such a file too. One sending per agent is a lock on
  `send.lock` in the investigation's directory, whose descriptor `deliver.py`
  inherits, so a killed sender still excludes others until its delivery ends.
  `deliver.py`'s error envelope gained `given` and `held`.
- A herdr that closes the connection (`EmptyResponse`) during a prompt is read
  as possibly sent: the command pings before it prompts, so that error does not
  say whether the text went out.
- The registry is asked before herdr: a session it shows as ended is gone
  whatever herdr shows, and one that another process of its record runs is not.
  A pane that herdr shows without a session identity is taken for the agent.
- `state` hands its requests over under the investigation's lock, after its
  write, and puts the status back whole when one cannot be written. So no
  watcher acts on an `approved` or `stopped` that was not taken.
- The watcher also waits while a review run by hand (`investigate.py bare`) goes
  on, which leaves the investigation in *escalation*. It ends the zombie of a
  review it started, which would count as running.
- `kept.end` ends the kept messages before it closes the agent's tab, so the
  watcher cannot report the agent gone while its lane closes (row T6).
- A lane-test result stays in the item's record until it is delivered. A step
  killed between the delivery and that removal sends it a second time.
- Measured on 2026-12-04, herdr 0.9.0: three prompts to a `done` Claude Code
  pane were each confirmed started (`agent_get`) after 0.55 to 0.67 s, with one
  prompt each. `session_ended` over the real registry gave False for all 12
  sessions it holds open, True for all 7 closed, and None for the 3 `unknown`.
- The rows of the state table and the item cases were run against a fake herdr
  in disposable exploration. Not run live: a resident Supervisor with this code,
  and an investigation agent receiving a message from it.
- The watcher asks at each look whether the investigation has ended. The row and
  lane records are read again for it only when one of their directories has
  changed, as a record is always a new file: 0.2 ms a look in place of 50 to
  160 ms in the main checkout.
- The row's acceptance: 35 of 35 checks pass, with main c8fa54326 merged in.
- The one guard added, `test_deliver_gives_a_done_agent_time_to_start`, is for
  f-ah-20261204-132359. Records: d-ah-20261204-150525, d-ah-20261204-150526,
  f-ah-20261204-150452.

# delivery-faults

## Aim

What the Supervisor, the farm and the board deliver to a session or an agent
reaches it once, and is not lost: a notice is never overwritten before it is
read, a kept agent is sent each lane item once, a board notice is not
repeated to an agent that has not yet had a turn to read the first, and a
lane worker that only waits does not raise the same escalation again and again.

The owner's words:

- 2026-12-14: 「はい」 to recording a waiting lane worker that raises the same
  "rests" escalation again and again.
- 2026-12-17, on the board's second notice to a busy agent:
  「これなんで２重通知？」
- 2026-12-17, on a lane's questions reaching dev-release-finish twice:
  「devreleaseに何度も同じ質問がきてかわいそう」
- 2026-12-17, in this investigation, on the kept agent's redelivery:
  「これ、mainのやつが運用するようになったらもういらない仕組みじゃないの？
  そうでもないのか」, then 「はい」 to removing it and leaving an agent that
  ends its turn without answering to main-patrol (item 2).
- 2026-12-17, in this investigation: 「OK」 to the board's re-notice
  counting from the typing of the notice (item 3).
- 2026-12-17, in this investigation: 「はい。」 to waiter-route notices kept
  one file each and taken together, oldest first (item 1).
- 2026-12-17, in this investigation: 「はい。」 to not raising again a
  worker's rest with the same status line, then 「再開している、っていう
  状態が追えたらいいんだけどね」, then 「はい。」 to judging the turn after
  an answer as resumed, replied only or stopped anew, and raising once a
  rest after a resumed turn (item 4).
- 2026-12-17, after the first bare check: 「はい」 to its four findings as
  proposed (a fullauto round's kept agent left to main-patrol, which
  watches it once adopted, item 2; restarter.py's report written as a
  notice file of item 1; every Codex call item counted, and a Claude Code
  transcript read after the Stop report wait, item 4).
- 2026-12-17, after the second bare check: 「はい」 to its three findings as
  proposed (the board's touch at delivery on any route, hosted agents
  through `send_kept` as today, item 3; a worker's turn judged when its
  next rest starts, item 4; a waiter take capped at 9,000 characters,
  item 1), then, on the owner's 「基本的にエラー文は一行にする規則があるんだけどね。」,
  「はい」 to one notice per take instead, with no joining and no cap, and
  restarter.py's report made one sentence naming serve.err (item 1).
- 2026-12-17, after the third bare check: 「はい」 to its two findings as
  proposed ("replied only" only for a turn that ended normally, and a
  `blocked` rest raised as today, item 4; notice files created
  exclusively and named by a sequence number, item 1).

Read on 2026-12-17:

- **Waiter-route notice overwritten.** `send_notice` of
  harness/supervisor/supervisor.py, for route `waiter`, writes
  `waiters/<sha256(key)>.notice` through a temporary file and `os.replace`,
  and never looks for an unread notice there; the waiter branch of
  `Resident.wake` (the attempts path) writes the same file the same way.
  harness/hooks/supervisor_waiter.py reads the file, then unlinks it, then
  prints it: a notice written between that read and that unlink is removed
  unread too. `Supervisor.send_one` calls `send_notice` for the farm's
  notify with no delivery record and no retry; only `waiter_ready` (patrol
  and command_watch) checks that no `.notice` waits. Seen 2026-12-15: a
  board 'was moved' text written at a moment was overwritten 48 ms later by
  a 'did not arrive' report, and the waiter took only the report.
  harness/supervisor/farm.py has 9 `self.notify(origin, ...)` calls.
- **A kept agent's item typed again after it answered.** The answer an
  agent gives with `supervisor.py answer` is handed to the Supervisor as a
  request and recorded by the farm seconds later. `Carrier.turn_ended` of
  harness/farm/lane_agent.py redelivers the item when the agent's turn ends
  and the queue item is still `pending`, and reads no handed-over answer
  (`lane_now` there does read it, as a request of kind `answer` with the
  item's id). Seen three times:
  - 2026-12-16, score-loop: answer handed over before 01:38:20, turn end
    01:38:20, item typed again 01:38:22, answer recorded 01:38:44.
  - 2026-12-17, TDF dev-release-finish (lane 7bb7bd73-1), transcript times
    UTC: item rehearsal-locale typed 10:42:25, answer command run 10:42:47,
    typed again 10:42:54, recorded 10:42:57; item owner-steps typed
    10:43:23, answered 10:43:30, typed again 10:43:34, recorded 10:43:35.
    The agent answered each item a second time ("Already answered: ...").
    Both items' records in `_dev/farm/controller/kept/7bb7bd73-1.json` hold
    `redelivered: true`.
  - 2026-12-17, TDF agent-transfer (lane 59f19c60-1), item
    4a0b6fb2cd6f2b1d7c1d (a lane review), transcript times UTC: answer
    command run 11:23:34, typed again 11:23:40, the agent answered again
    11:23:50, the first answer recorded 11:23:55.
- **What the redeliveries did.** Of the 18 kept-agent items whose record
  in `_dev/farm/controller/kept/` holds `redelivered: true` (agent-harness
  and TDF, 2026-12-14 to 2026-12-17), the Claude Code transcripts show, for
  16, a typing of the item after the agent had already run `supervisor.py
  answer` on it, 9 of them followed by a second answer; for the other 2,
  the answer 8 h and 9 h after the last typing. None shows the agent
  answering first after a redelivery. In 6 of the 16, an `[lane]` text
  naming the item came 4 to 9 s before the first answer; whether it was a
  redelivery or a lane test result is not told apart.
- **A refused answer told to someone who did not give it.** `serve_answer`
  of harness/supervisor/farm.py, given an answer to an item already
  answered, and `refuse_answer` there, tell the item's origin
  (`origin_of_item`, the item's `session`), not the request's `author`.
  The agent-transfer agent's second answer above was refused, and the
  notice "The answer to item 4a0b6fb2cd6f2b1d7c1d was refused: it is
  answered, and its thread is closed or has no record of it" reached the
  agent-harness main session (11:23:55 UTC), which had not answered it;
  `supervisor.py show` takes a notice key, not an item id, and found
  nothing. The agent that answered was told nothing. The transcripts on
  this machine hold four such notices to the main session, all "it is
  answered": three of kept-agent items answered twice after a redelivery
  (1c43e831d4b3aa086e18, 6f689bf6a2d79804d619, 4a0b6fb2cd6f2b1d7c1d), one
  of a follow-main item of lane 6092784d-1 (deea0cbc9f3524845e0e), whose
  second answer's author the transcripts do not show.
- **The board's second notice.** TDF classify-off-aws, 2026-12-16 UTC
  (2026-12-17 JST): the main session posted at 18:37:19; the agent's turn
  ran from before then to 18:38:21 (a `todo_v3.py candidate` command took
  18:37:38 to 18:38:11); the first `[board]` notice entered the transcript
  at 18:38:23; the agent read the text at 18:38:26.36 (`board read
  --unread`, which marks it read); a second notice entered at 18:38:52,
  after the next turn ended at 18:38:41, and its read gave "No unread
  texts.". `board_tell_agent` of harness/supervisor/board_farm.py queues the
  notice in status.json and calls `Notices.touch` at that moment;
  `send_kept` of scripts/investigation_states.py types a queued message
  only while herdr shows the agent `idle` or `done`. The 30 s of
  `FIRST_NOTICE_SECONDS` (scripts/board_store.py) thus count from the
  queueing, not from the typing: the agent's long turn used them up, and
  `board_deliver` found the text still unread a few hundred ms before the
  agent read it. `board_tell_worker` touches at queueing the same way.
  Measured 2026-12-17 on this investigation's own pane: herdr showed
  `working` at each of 15 one-second readings while a 15 s Bash command
  ran, so the first notice was not typed into a running turn; the row's
  account that it was is not borne out.
- **The repeated rest escalation.** harness/workers/scripts/wait_any.py
  starts a new rest episode each time a writer or reviewer is not seen
  working for 10 s and the round has accepted no report of it.
  `tell_rest` of harness/supervisor/farm.py raises one ESCALATION to the
  main session per episode, or, since agent-forum (2026-12-15), for a
  status other than `blocked` in a lane with a kept agent, one board text
  to that agent per episode (`board_rest`, `once` keyed by episode). An
  answer to the item sends its text to the worker, which replies and
  stops, and a new episode starts 10 s later. The nine TDF rest items of
  2026-12-14 (lanes e03de7dc-1, episodes 1 to 7, and 692dd9e6-1, episodes
  1 and 2) each carried as last status line one of three stale `blocked:
  [key=...]` lines, unchanged from episode to episode under the same key;
  the main session's answers include "Same answer as before" and "Your
  status line is out of date".
  Neither worker's own transcript is left on this machine (searched
  ~/.claude/projects and ~/.codex/sessions), so whether they resumed after
  each answer is not known. A worker's status file
  (`report.md.status`) gets a line only when it stops (`blocked:`,
  `needs-decision:`, done), never for progress. The rest ends as soon as
  herdr shows the worker `working`, which a reply alone does.

## Repository

~/harness/agent-harness

## Scope

1. **Waiter-route notices queue.** Each notice to a session on the waiter
   route, from `send_notice`, from the waiter branch of `Resident.wake`
   and from harness/supervisor/restarter.py (its report of a failed
   Supervisor restart with the tail of serve.err, which today appends to
   the `.notice` path `start_restarter` passes it; it stays standard
   library only and is passed what it needs to name its file the same
   way), is written as a file of its own under the session's waiter directory,
   and never replaces another: it is created exclusively (`O_CREAT|O_EXCL`,
   no `os.replace` onto its name), named by a sequence number one above the
   highest of the session's notices waiting, and on a clash with a file of
   that number it takes the next number and tries again; no clock time
   orders notices. restarter.py writes its file the same way, with the
   standard library alone. A notice is written complete before it is given
   its numbered name, so the waiter never reads part of one. harness/hooks/supervisor_waiter.py takes the oldest
   notice waiting for its session, by renaming it before reading it, prints
   it alone on stderr as today, and removes it; notices written meanwhile,
   and any others waiting, stay for its next run, which the next turn end
   starts, so each notice reaches the session as a turn of its own, oldest
   first. No two notices are joined into one text: a notice is one sentence
   on one line (error-text items 2 and 5). restarter.py's report becomes
   one such sentence: that the Supervisor's restart failed, and to read the
   end of serve.err at its path; the lines of serve.err are no longer in
   it. `waiter_ready` is false while any notice of the session waits.
   A write that fails raises, so `send_one` reports it as today.
2. **No redelivery to a kept agent.** The `Carrier` of
   harness/farm/lane_agent.py types each message the lane sends the kept
   agent once: the item, and each result of the lane tests (`give_result`).
   A turn of the agent that ends while the item is still `pending`, however
   it ended, types nothing again; the redelivery (`redeliver`, `again`,
   `send_again`, the states `again` and `held` and the mark `stands`) is
   removed, and the record keeps that the agent ended a turn without
   answering, which the page shows as it shows `silent` today.
   A message that could not be typed is still tried again
   (`SEND_RETRY_SECONDS`), and an agent gone or moved still hands the item
   to the main session, as today. An agent that ends its turn without
   answering is main-patrol's stop: told to the session that started the
   investigation 10 min later, which records the ground or wakes the agent
   (main-patrol items 1 to 4; the dev-release-finish agent, `agent_state`
   `adopted`, has a registry work entry with no `lane` or `role` and so is
   watched). This replaces kept-wait item 2's delivery again (rows T61 and
   T67 of keep-investigate) and main-patrol item 6's keeping of
   lane_agent's redelivery. It holds in a fullauto round too: `auto_round`
   of scripts/investigation_states.py holds only while `agent_state` is
   `discussing`, so a fullauto round's kept agent (`adopted`) is watched by
   main-patrol and its stop is told to the starting session, in place of
   score-loop's note that the kept agent's phase keeps lane_agent's
   redelivery.
3. **A board notice counts from its typing.** For an investigate agent,
   `Notices.touch` for a recipient is called when `send_kept` has delivered
   the board message (`ended_by` `delivered`), not when it is queued, on
   whichever route it goes: an agent in herdr through deliver.py, an agent
   of the agent host through `send_hosted` (`agent_hand`), as
   `board_tell_agent` sends both today, although agent-forum item 7 names
   `hosted.tell` for the latter; for a lane
   worker, when its `send` of source `board` has been typed. While a
   board notice to a recipient is queued and not typed, no other is queued
   (as today). The first re-notice is thus due 30 s after typing, doubling
   as today.
4. **A worker's answered rest is followed, not raised again.** After a
   text is sent to a resting worker (an answer to its rest item, or a board
   text the kept agent posts to it), the Supervisor judges the worker's
   next turn, by records of the turn and not by its words, as one of:
   - resumed: the turn made at least one tool call of any kind (Claude
     Code: a `tool_use` block in the transcript; Codex: any `response_item`
     of the rollout that is a call, `function_call`, `custom_tool_call`,
     `local_shell_call`, `web_search_call`, `tool_search_call` and
     `image_generation_call` among them);
   - replied only: the turn ended normally (`turn_failure` of
     harness/workers/scripts/_turn.py finds no API error, usage limit or
     interrupt) with no tool call;
   - stopped anew: the worker's last status line differs from the one of
     the rest answered.
   A rest that follows "replied only" with the same status line, and whose
   status is not `blocked`, raises no item and no board text. A turn that
   ended otherwise is none of the three, and the rest after it, like a
   `blocked` rest, is raised as today (worker-alive item 3, agent-forum
   item 6). A rest that follows "resumed" with the same
   status line is raised once (the answer did not settle it). A rest after
   "stopped anew", or after the round has accepted a report of the worker,
   is raised as today. The page shows for each worker which of the three
   its last answered rest led to, its status line, and when the last text
   was sent to it. A worker whose record cannot be read (no transcript or
   rollout found) is judged "resumed". The turn is judged when the
   worker's next rest episode starts, not at the turn's end: a Claude Code
   transcript is written behind the conversation and may lack the turn's
   last records even when its Stop report goes out, and a rest starts at
   least 10 s after the worker was last seen working.
5. **Tests the lane runs.** The tests of `## Verification` run without
   herdr, a live agent or a live Supervisor: the waiter hook and the
   notice writers against a temporary state directory; `Carrier` with a
   fake `_turn` module and fake Supervisor rows; the farm's rest
   handling and `board_deliver` with fake stores and a fake clock.

## Verification

- Test: two notices written by `send_notice` to one waiter-route session
  2 ms apart reach it as two runs of the waiter hook, each printing one,
  oldest first; a third written while the hook is between its rename and
  its print stays waiting and is printed by the following run; no notice
  is printed twice and none is lost.
- Test: the same, with one notice from `send_notice` and one from the
  waiter branch of `Resident.wake`.
- Test: restarter.py's report, written while a notice from `send_notice`
  waits, is printed by the run after the one that prints that notice, and
  neither is lost; the report is one line holding the path of serve.err
  and no line of it, and `scripts/check_error_text.py`'s rule of error-text
  item 2 holds for it.
- Test: `waiter_ready` is false while one notice file waits and true when
  none waits and the waiter runs.
- Test: replaying the dev-release-finish timings (item typed, answer
  handed over 22 s later, turn end 7 s after that, answer recorded 3 s
  after that), the `Carrier` types the item once and its record ends
  `ended`.
- Test: a `Carrier` whose agent's turn ends without an answer, on a normal
  end, on an API error and on an interrupt, types nothing more over 2 h of
  fake clock while the item stays `pending`; a lane test result reaching
  the record then is typed once. A sending that fails as `unsent` is tried
  again after 15 s; an agent gone hands the item to the main session.
- Test: no `redeliver`, `send_again` or `stands` is left in
  harness/farm/lane_agent.py; the page (`page_view.py`) shows for an item
  whose agent ended a turn after the item was typed, without answering,
  that the agent ended its turn without answering and the answer is
  awaited, as it shows `silent` today.
- Test: on a fake clock, a board text posted while the recipient agent's
  turn runs for 60 s gives one notice, typed when the turn ends; no second
  notice is queued within 30 s of that typing; with the text still unread
  30 s after the typing and the agent free, a second is queued.
- Test: a lane worker's board notice touches at typing in the same way,
  and so does an investigate agent of the agent host, whose notice goes
  through `send_hosted`.
- Test: a worker's rest is raised and answered; it replies with no tool
  call and rests with the same status line, six times over: one item in
  all, and the page shows it replied only, waiting with that line, with
  the time of the last text. The same with a kept agent: one board text.
- Test: after the answer, the worker's turn makes a tool call and it rests
  with the same line: a second item is raised, and no third while it then
  replies only. A Codex worker whose rollout holds in that turn only a
  `local_shell_call`, and one with only a `web_search_call`, are each
  judged resumed.
- Test: a Claude Code worker whose transcript gets the turn's `tool_use`
  only after the turn end and its Stop report, before its next rest
  starts, is judged resumed.
- Test: after the answer, the worker's turn ends on an API error with no
  tool call and it rests with the same line: an item is raised; the same
  for a turn ended at a usage limit, and for a `blocked` rest after a
  replied-only turn.
- Test: two processes write notices to one session at once, 500 each, one
  of them as restarter.py writes: 1,000 files result, each read once by
  the waiter in number order and none lost; with the clock set back 1 h
  between two writes, the later write is still taken after the earlier.
- Test: a rest whose status line differs from the answered one is raised
  at once; so is a rest after the round accepted a report of the worker.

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

- Why a worker's `blocked:` status line is no report the round accepts.
- Delivery on the herdr and codex routes, and to hosted agents, beyond
  items 2 and 3.
- Where the farm sends the notice of a refused answer: it stays with the
  item's origin. With item 2, the double answers that made three of its
  four seen cases no longer arise. The owner, 2026-12-17: 「はい」 to leaving
  it out.

## Execution notes

- Item 1: `harness/supervisor/notice_files.py` writes a notice to a staging file created with `O_CREAT|O_EXCL`, then links it to `waiters/<sha256(key)>.notices/<12-digit number>.notice` one above the highest waiting, taking the next number on `FileExistsError`; the waiter hook renames the oldest to `.taken`, reads, removes and prints it. `restarter.py` holds its own copy of the writer, as it must run when landed code is broken, and its report is one sentence naming serve.err; the reason it failed goes to serve.err.
- Item 2: a turn that ends with the item pending records `silent` (a normal end) or `stopped` (an error or interrupt) and types nothing. A kept record an older Supervisor left in state `again` is not marked `silent` and waits for the answer like any other. A lane test result is typed once the agent is free, also after a turn an API error ended: kept-wait's wait for the agent's next turn after an error held it back, and the Verification of item 2 asks it typed.
- Item 3: the board message carries the recipient and the board directory, and `send_kept` touches when `T.send` returns `started`; this covers agents in herdr and agents of the agent host alike. A lane worker's board send touches in `on_send_text` when its step ends, also when it failed, so a failing send backs off as before instead of being retried every tick.
- Item 4: the judged state is kept in the worker's record of the round's wait state (`follow`), written under `state.lock` by `_run_state.note_text` and `change_follow`. A send records its start time (`began`) and a snapshot of the rest it answers, taken before typing because typing ends the rest. The judging is `Farm.rest_to_raise`, run when `tell_rest` first sees a new episode; its window starts at the answered text, or at the start of the previous judged rest when no text came between. The page shows the outcome, line and last text time in the tooltip of the lane's row.
- Tests: the gate's evidence rule keeps a test only as the reproduction of a defect, so one test per defect of the Spec's "Read on" is kept, each RED on the base commit (tests/EVIDENCE.jsonl). The other Verification cases (two writers of 500 notices each, `Resident.wake` and restarter ordering, `waiter_ready`, the host-agent and lane-worker board notice, resumed/error/blocked/new-line/unreadable/Codex cases of item 4) were run as disposable tests and all passed on the final tree. `tests/test_busy_wait.py` and its evidence lines are removed: its three tests guarded the timing of the removed redelivery.
- Premise not borne out: the Spec's Verification asks the page to show an item whose agent ended a turn without answering "as it shows `silent` today"; that text exists, but nothing in the tree ever set the case `silent` that `agent_case` of supervisor.py names, so the hand-off text for it is unreached as before.

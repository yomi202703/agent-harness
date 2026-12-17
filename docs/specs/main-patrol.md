# main-patrol

## Aim

When an investigation's agent stops (its turn ended, nothing of it runs,
and nothing moved for 10 min), the Supervisor tells the session that
started that investigation, once for that stop. That session reads the
agent's last message and either records the stop as a proper one (waiting
on the owner, a lane, a landing or the like) or, finding no such ground,
wakes the agent to do the work. A stop it recorded is not told again; a
stop it did not record is the agent's next stop when the woken turn ends,
and is told again. A background command of such an agent that runs 30 min
is told to the same session as facts. Nothing reads an agent's own words
to judge it, and no agent marks its own stop. idle-nudge's 30-min nudge to
every watched agent, and nudge-hold's stop of it, give way to this; no
timer patrols.

The owner's words:

- 2026-12-16, of idle-nudge (landed in merge e542b1024):
  「idlenudge、なんかすごい冗長なことやってない？」
- 2026-12-16, on the main session being nudged after 30 idle minutes:
  「これ、通知はmainだけでいいな。他の奴ら起こすのなんて君だけで十分だよな。」
- 2026-12-17, after the name-that-llm baseline agent sat silent for about
  two hours: 「やっぱtranscriptでの判定ダメだな。回避しようとするわ。
  mainが定期巡回した方が良いわ」
- 2026-12-17, on how Cairn and ARTEX handle stalled agents:
  「まあこっちとはちょっと当てはめずらいというか。そんな感じがするな。」
- 2026-12-17, in this investigation: on lane workers, 「stuckかどうかを
  確認できる人って今いるんでしたっけ？」, then 「OK」 to leaving them out
  (worker-alive item 3 already tells the main session of a resting
  worker); on which session watches, 「基本的に古い方だけでいいと思うよ」,
  then 「古い方、っていう判定は微妙か？investigateを立てたsession、が正しい
  かな」, then 「OK」 to an agent whose starting session is closed going to
  the session that most recently started an investigation; on waking an
  agent once and then only telling the owner, 「２はむしろ走らせるべきでは？」;
  on the fixed-period patrol, 「定期巡回、も正しくないのかもしれないな。
  正しく止まっている場合はそれを記録する、止まっており記録がないものは
  動かす、あーでもバックで最初は動いていてあとでスタックしてましたみたい
  なのが拾えないな」, then 「はい」 to telling a stop once and long-running
  background commands as facts, in place of a patrol; after the first bare
  check, 「はい、4件とも案のとおりで」 to its four findings as proposed (a
  pending scheduled wakeup and a usage-limit end are no stop, item 2;
  host-run agents out of item 5; the account of ARTEX and Cairn corrected);
  after the second bare check, on a usage limit, 「使用量上限の場合mainも
  パンパンだよ」, then 「ok」 to its five findings as proposed with that
  folded in (moved and fullauto agents out of item 1, item 6 narrowed to
  idle-nudge and nudge-hold, a usage-limit end counted only once the limit
  is over, a scheduled wakeup's due time from its schedule with 30 min of
  lateness, a turn the owner interrupted no stop); after the third bare
  check, 「はい、6件とも案のとおりで」 to its six findings as proposed (no
  `StopFailure` or `Interrupt` hook, kept-wait item 2 standing: how a turn
  ended read by `turn_failure`, widened to give the error kind; only a
  user's interrupt is no stop; a usage limit over per model family; no
  `quota_auto_resume_fired` reading; account-wide errors held as a usage
  limit; cron schedules read in the machine's local timezone); after the
  fourth bare check, 「loopに関してはnongoalにしてこれ以上言及しない、
  として. それ以外はまあOKか」 (an agent's own scheduled wakeups put in
  `## Non-goals` and the earlier provision for them taken out; the
  Supervisor's own interrupts told, a usage limit over only by a turn
  started after it, host-run agents back in item 5); after the fifth bare
  check, 「はい、4件とも案のとおりで」 to its four findings as proposed (the
  main session does not tell the owner of a stop on the owner's word,
  ask-scope item 6 standing; a run already ended at its notice told of
  nothing; a usage limit held back only when the told session runs the
  same model family; the account of a moved command's time limit
  corrected); after the sixth bare check, 「はい、2件とも案のとおりで」 to
  its two findings as proposed (a usage limit's kind told apart by Claude
  Code's own message, session and weekly limits held for every family;
  a limit over at the reset time its message states, or at a turn end as
  before, whichever comes first); after the seventh bare check, 「はい、
  案のとおりで」 to its one finding as proposed (a reset with a weekday read
  as the next such weekday and time); with the lane open, 「はい」 to
  naming what the lane tests drive (item 7).

Read on 2026-12-17:

- The name-that-llm investigation baseline (session ef535b61,
  ~/Projects/name-that-llm): nudged at 07:37, 08:07 and 09:11 JST; at 09:14
  it answered with a status ending 「次の作業（CPU のみ、すぐ着手します）」
  and ended its turn with nothing started and no background task. From then
  harness/supervisor/idle_nudge.py `held()` (nudge-hold item 2) held it:
  `response` `waiting`, a nudge answered, background reading `[]`. Nothing
  moved until the owner typed 「はい」 at 11:08 (1 h 53 min). At 09:14 the
  facts a program reads (waiting, no turn, nothing running) contradicted
  the agent's words (starting now); the agent itself was the one judging.
  Under item 2 below that stop is told at 09:24.
- Each open investigation's status.json records as `session` the session
  that started it (2026-12-17: five of six open investigations, in
  agent-harness, name-that-llm and TDF, by the agent-harness main f36c571b;
  pipeline-deploy in TDF by 3372834c, which is not open). name-that-llm has
  no main session open.
- What the Supervisor already reads of each session, with no agent text:
  `response` (`working`/`waiting`/`blocked`/`unknown`, from herdr's pane
  status), `response_epoch` (one more at each turn end), `observed_at`, the
  latest Stop report's running background tasks (`stops`, from Claude
  Code's Stop payload; for a hosted agent the host's `background`),
  deliveries and their times. Claude Code runs no Stop hook for a turn the
  user interrupts or that ends on an API error, so the latest Stop report
  may be of an earlier turn (nudge-hold, Read).
- harness/supervisor/command_watch.py already tells an agent itself of any
  Bash command of it, foreground or background, that has had under 1 s of
  processor time and no new output for 10 min, or a quiet poll loop
  (self-wait item 5); the agent's turn that notice starts ends as a turn of
  item 2. A command that keeps using processor time or writing output is
  never judged idle there. A process started outside Claude Code's
  background tasks (`nohup`, `setsid`, `disown`, a trailing `&`) is no
  background task; in transcripts modified since 2026-12-10 such starts
  numbered 52 against 668 Bash calls with `run_in_background` (nudge-hold,
  Read).
- A lane worker that stops without a report raises, after 10 s, one
  ESCALATION to the main session with its saved screen (worker-alive item
  3, from harness/workers/scripts/wait_any.py), reading no screen text;
  its idle commands go through command_watch, its 30-min commands through
  run_watch (idle-nudge item 8).
- Costs, measured: the agent-harness main's 11 nudge turns (2026-12-15 to
  16) each made one API call reading 57k to 266k cached tokens and writing
  79 to 321; at Opus 5.5 prices ($0.20/MTok cache hit, $8/MTok 1-h cache
  write, $20/MTok output) 2 to 6 cents each. Over the 7 days to
  2026-12-17, the Claude Code transcripts on this machine (737 sessions,
  lane workers and subagents among them) held 6,252 turn ends followed by
  an input, 813 of them (116 a day) after 10 min or more of quiet.
- idle-nudge as landed is 26 files and about 1,160 added lines;
  harness/supervisor/idle_nudge.py is about 130, run_watch.py and
  scripts/run_records.py (long runs told each 30 min, idle-nudge items 7
  and 8) about 350. The Stop hook ~/.claude/hooks/await-confirm.sh was
  removed on 2026-12-16 at the owner's word.
- harness/global/main-handbook.md: the main session posts to an
  investigation's thread only for its own correction, a misrouted result,
  or on the owner's word; waking an agent has no place there. The board
  reaches only investigations' threads.
- A turn that ends on an API
  error fires `StopFailure` (its matchers include `rate_limit`) and no
  Stop; after a claude.ai usage limit resets Claude Code goes on by itself
  (`quota_auto_resume_*` notifications). Neither is read by the Supervisor
  today: harness/hooks/supervisor_waiter.py reports `background_tasks`
  alone, and no hook of the harness is registered on `StopFailure`.
- Claude Code's hooks reference documents `quota_auto_resume_stale` (the
  usage limit reset while the machine slept more than about 30 min, and
  Claude Code waits for Enter) and `quota_auto_resume_disabled` (the wait
  ends without going on: the setting is off, the reset moved more than
  24 h away, repeated hits, or the continuation was blocked); `rate_limit`
  is also the `StopFailure` kind of a plain API rate limit, which has no
  auto-resume.
- Claude Code (2.1.335 or later; 2.1.347 on this machine) fires `Interrupt`
  with `source` `user`, `session` (Claude in another session stopped the
  turn) or `system` (a hook, plugin, permission check or service, with a
  `reason`) when an interrupt ends a turn, and no Stop. It also fires a
  `quota_auto_resume_fired` Notification when it goes on after a usage
  limit resets. `StopFailure`'s kinds include `authentication_failed`,
  `billing_error`, `account_on_hold` and `oauth_org_not_allowed`, which
  hold every session of the account as a usage limit does. An Opus or
  Sonnet usage limit may be of that model family alone (interactive-mode
  docs); lane writers run on Sonnet 5.5 (lane-sonnet). A session that
  reaches the plan's 5-hour limit keeps working briefly to a stopping
  point (wrap-up allowance). Claude Code counts as source `user` an
  interrupt whose request does not say who sent it, such as an Agent SDK
  `interrupt()` call; the agent host has an `interrupt` operation
  (harness/agent_host/claude.py).
- kept-wait item 2, on the owner's 「a」: no `StopFailure` or `Interrupt`
  hook is added, as they would add a Claude-only part to the herdr side
  that is to go; how a turn ended is read from the agent host's
  provider-neutral turn outcome, and for an agent in herdr from the Claude
  Code transcript until agents leave herdr, after the wait for a Stop
  report. `turn_failure` of harness/workers/scripts/_turn.py reads it so
  today, giving `usage_limit` (an API error record whose `error` is
  `rate_limit`), `failed` (any other API error record) or `interrupted`
  (a user text beginning `[Request interrupted by user`). These are
  records Claude Code writes, not the agent's words.
- agent-forum item 7 and session-carry item 5, honoured by idle-nudge item
  2: nothing is typed into the pane of a Claude agent that `moved_away`
  (harness/supervisor/claude_sessions.py) judges moved to a background
  session, and the work's main session is told once per move.
- score-loop: in a fullauto round the Supervisor nudges the investigation's
  agent when it is free with nothing pending (`nudge_wanted`,
  scripts/investigation_states.py, capped by `NUDGE_LIMIT`). A fullauto
  round is refused until idle-nudge's row is done
  (scripts/fullauto_round.py `idle_nudge_landed`); that row stays done.
- In an unattended session (an Agent SDK application, which is how the
  agent host runs Claude Code) a background command runs 30 min, or up to
  2 h with the `timeout` passed with `run_in_background`; a foreground
  command moved to the background runs 30 min from the move, or up to 2 h
  when the agent asked for a `timeout` past the foreground limit; Claude
  Code tells the agent when it stops one. command_watch reads the
  command shells of host-run Claude sessions as of any other.
- ARTEX (BaaRai/ARTEX), by its README: its planner is woken by graph
  changes, debounced, and has no timer; it pauses a worker for operator
  input after three identical polling calls or three identical failures.
  Cairn (oritera/Cairn), by its README: no heartbeat, timeout or stall
  detection. The brief this investigation began from said both judge
  stalls from process state and heartbeats and that ARTEX's planner runs
  on a timer of at least 10 min; their READMEs do not bear that out. The
  owner judged them a poor fit here.

## Repository

~/harness/agent-harness

## Scope

1. **Who is watched, and who is told.** Each open investigation's agent
   (status.json `agent_state` not `ended`), of whatever repository, is
   watched. It is told to the session that started that investigation,
   the `session` of its status.json, while that session is open; when it
   is closed, to the open session that most recently started an
   investigation (the latest `started_at` among open investigations'
   status.json whose `session` is open); with none such, to no one, and
   the page shows the stop untold. A lane worker is not watched (worker-
   alive item 3 covers it), nor a session that is no investigation's agent,
   nor an agent that `moved_away` judges moved to a background session
   (agent-forum item 7 and session-carry item 5 stand for it), nor the
   agent of an investigation in a fullauto round that `auto_round` of
   scripts/investigation_states.py holds (score-loop's `nudge_wanted`
   drives it).
2. **A stop.** A watched agent stops when its turn ends and, for 10 min of
   readings no two more than 60 s apart on the monotonic clock (a longer
   gap starts the 10 min again, as in command_watch), its `response` stays
   `waiting`, no turn of it starts, the Supervisor delivers nothing to it,
   and the Supervisor's reading of its background work taken after that
   turn ended lists none running. That reading is, for an agent run
   through the agent host, the host's `background` for it, and for any
   other agent a Stop report recorded after that turn ended that carries
   the list; with no such reading the agent stops as one with none
   running, and the notice says the reading is missing.
   How a turn ended is read by `turn_failure` of
   harness/workers/scripts/_turn.py, as kept-wait item 2 reads it (the
   host's turn outcome for a host-run agent, the Claude Code transcript
   after the wait for a Stop report for an agent in herdr), widened to
   give an API error's kind from the record's `error`; no hook is added.
   A turn that ends on a user's interrupt (`interrupted`) is no stop: the
   owner stopped it, and nothing is told until a later turn of it ends.
   A turn stopped otherwise (by a hook, a permission check or another
   session) is a stop as above, and so is one the Supervisor or the agent
   host interrupted: the Supervisor keeps each interrupt it sends, by
   session and time, and a turn that ends on it is not taken as the
   owner's.
   A turn that ends on a usage limit (`rate_limit`), or on an error that
   holds the whole account (`authentication_failed`, `billing_error`,
   `account_on_hold`, `oauth_org_not_allowed`), is told of nothing while
   it holds, the page showing the agent waiting on it, as the session told
   is held by it too. A usage limit's kind is read from the text of
   Claude Code's own error record (`You've hit your … limit`): a session
   (5-hour) or weekly limit is shared by every model and holds every
   session, as an account-wide error does; an Opus or Sonnet limit holds
   only sessions whose last turn ran that family, and when the told
   session's last turn ran another family, such a stop is told after
   10 min as any other, naming `rate_limit`. A record whose kind cannot be
   read is taken as a session limit.
   A hold is taken as over at the earlier of: the reset time the record
   states, when it states one, read in the machine's local timezone (a
   `resets` with a weekday and a time, as a weekly limit's message gives
   it, as the next moment after the turn end on that weekday at that time;
   one with a time alone, as the next moment after the turn end at that
   time); and the end of a turn of a Claude Code session the
   Supervisor knows that started after the agent's turn ended and did not
   end on an error of this paragraph, on a model of the family the limit
   holds for an Opus or Sonnet limit, of any family otherwise. A turn
   already running when the agent's turn ended (a wrap-up past the limit
   among them) shows nothing. The agent's 10 min count from that moment,
   and a stop then is told as any other, naming the error kind. No
   `quota_auto_resume_*` notification is read; an agent that Claude Code's
   own resumption starts again is no stop. A turn that ends on any other
   API error is a stop as above, and the notice names the error kind.
   A turn that ends
   with background work running is no stop: Claude Code's notice of that
   work's end, or command_watch's notice of it gone quiet, starts the next
   turn. An agent shown `blocked` does not stop. A stop ends when the
   agent's next turn starts, whatever starts it.
3. **The notice.** For each stop the Supervisor sends the session of item
   1 one text, once, through the route it uses for that session today,
   only while that session is `waiting`; stops found while it is in a turn
   go together in one text when that turn ends. For each stop it holds
   facts the Supervisor reads, nothing the agent wrote: the repository,
   the investigation name and session key, when the turn ended, the
   background reading (or that it is missing), the API error kind when
   the turn ended on one, when the Supervisor last
   delivered to the agent and what kind (owner's text, board, lane, wake),
   the herdr pane, and the two commands of item 4 with the stop's id.
4. **Record or wake.** The session told reads the agent's last message
   itself and does one of two, each by a new subcommand of
   harness/supervisor/supervisor.py given the stop's id:
   - Record: when the agent stops on a ground that is not its own work to
     do (waiting on the owner's word, a lane, a landing, an outside
     person), the session records the ground in a few words. The
     Supervisor keeps it on the stop, shows it on the page, and tells
     nothing more of that stop. It does not tell the owner of it: the
     main session relays nothing between the owner and an investigate
     agent (ask-scope item 6), and the agent's question stands in its own
     tab.
   - Wake: otherwise the subcommand delivers to the agent, through its
     route, whether or not it is on a board thread, a text naming what
     its last message says it would do and asking it to start that work
     in this turn, not to reply that it will. The woken turn's end is a
     new turn end of item 2, and a stop after it is told again, with no
     upper count.
   A stop neither recorded nor woken stays shown on the page as untold-to
   and unanswered until the agent's next turn. main-handbook.md gains the
   two subcommands as a place where the main session writes to another
   agent without the owner's word.
5. **Long background commands are told as facts.** A Bash command shell
   of a watched agent that command_watch reads, host-run or not, foreground or background,
   that has run 30 min is told to the session of item 1 then and each
   30 min after while it runs, in the form of idle-nudge item 7: what runs
   (the agent, the command line), since when, its processor time so far,
   whether its output grew since the last notice, its run id and the stop
   subcommand of idle-nudge item 7, which stops it as it stops a lane test
   today. A command that has ended by the time its notice would be sent
   is told of nothing (a host-run agent's command stopped by Claude Code
   at 30 min among them). Lane tests, narrow-path runs and lane worker
   commands stay told as idle-nudge items 7 and 8 say.
6. **No nudge.** idle-nudge's nudge (items 1 to 4 and 10) and nudge-hold
   (items 1 to 4) are removed: harness/supervisor/idle_nudge.py's
   per-agent nudge, `held()`, the page's nudge line and the kept agent's
   handling of a nudged turn. idle-nudge's nudge is sent to no session,
   the main session included. score-loop's `nudge_wanted` within a
   fullauto round, lane_agent's redelivery and command_watch stay as they
   are. The page shows, for a
   watched agent, a stop not yet answered, and a recorded stop's ground.
7. **What the lane tests drive.** So that the lane tests drive the work
   with a fake clock and a fake registry, without herdr or a live agent:
   - harness/supervisor/patrol.py holds the class `Patrol`, which the
     Supervisor makes as `Patrol(resident, route=wake_kind,
     waiter_ready=..., lane_of=...)`, with an optional `monotonic` clock,
     in place of `idle_nudge.Nudges`, and whose `step()` it calls at each
     reading where it called `Nudges.step()`. Of the resident it uses
     `engine` (`clock()`, `s`, `registry.save()`), `send_one(session,
     work, text, kind=...)`, `spawn(name, coroutine)` and, for a host-run
     agent, `hosted.service.runtimes[session['hosted']]` (its `state`
     `background`, `limit` with `reset_at` and `info` with `model`, and its
     `last_outcome`).
   - It finds the open investigations from the status.json files under
     `_dev/explore/*/` of each repository that is a key of
     `engine.s['queues']`, an investigation's agent as `run_watch.agent_of`
     finds it, and its starting session as `row_origin` of
     harness/supervisor/supervisor.py gives it from the status.json
     `session`.
   - A session's turn facts are its registry fields `response`,
     `response_epoch`, `working_at` (when its latest turn started),
     `waiting_at` with `epoch_at` (when it last turned `waiting`, and the
     epoch then), `observed_at`, `sent_at` and `last_delivery`, and the
     Stop reports in `engine.s['stops']`. How a herdr agent's turn ended is
     read from its Claude Code transcript, found by `transcript_file(native,
     config_dir)` of harness/workers/scripts/_turn.py and read by
     `transcript_end(path)` there, which gives `{outcome, error, text,
     model}`.
   - The stops are kept in `engine.s['patrol']['stops']`, keyed by stop
     id, each with at least `agent`, `state` (`open`, `recorded`, `woken`
     or `ended`), `told_to`, `told_at`, `ground`, `woken_at`, `background`
     and `error`. `Patrol.record(id, ground, caller)` and the coroutine
     `Patrol.wake(id, text, caller)` do item 4's record and wake, run by
     `supervisor.py record-stop ID --ground TEXT` and `supervisor.py
     wake-stop ID --text TEXT`; `Patrol.interrupted(key, by)` keeps an
     interrupt the Supervisor sends; `Patrol.row_of(key)` gives the
     page's facts of an agent's stop.
   - Item 5 goes through `run_watch.Runs.observe_commands` and
     `tell_commands`, which ask the resident's `patrol` for
     `watched_agent(key)` and `recipient_of_agent(key)`.

## Verification

- Test: on a Supervisor engine with a fake clock and registry holding two
  open sessions, each the `session` of one open investigation's
  status.json in a different repository, and each investigation's agent
  ending a turn with a Stop report listing no background task and then
  sitting `waiting` with no delivery, 10 min of readings send exactly two
  stop texts, one to each starting session, each naming only the agent it
  started, with each fact of item 3 and both commands; nothing is sent to
  any agent, and nothing more is sent over the next 2 h.
- Test: an investigation whose starting session is closed has its agent's
  stop sent to the open session whose investigation has the latest
  `started_at`, and to no other; with no such session it is sent to no one
  and the page shows it untold. A lane worker and a session that is no
  investigation's agent, stopping alike, get no stop text sent of them.
- Test: an agent whose turn ends with the Stop report listing a running
  background task is not told at 10 min nor at 2 h while that reading
  stands; when a later turn ends with none running, it is told 10 min
  after that turn end.
- Test: an agent whose latest Stop report predates its last turn end is
  told 10 min after that turn end, and the text says the background
  reading is missing.
- Test: a gap of more than 60 s in readings within the 10 min starts the
  10 min again; a delivery to the agent or a new turn within it ends the
  stop with nothing sent.
- Test: an agent in herdr whose transcript's last record is an API error
  with `error` `rate_limit`, its last turn on an Opus model, is told at no
  time over 2 h while only Sonnet sessions end turns normally, the page
  showing it waiting on the limit; when an Opus session then ends a turn
  not on such an error, it is told 10 min after that, naming
  `rate_limit`. One whose `error` is `billing_error` is told 10 min after
  any session's normal turn end. One whose error is of any other kind is
  told 10 min after its turn end, naming that kind. The same holds for a
  host-run agent from the host's turn outcome. An Opus session's turn that
  started before the agent's `rate_limit` turn ended and ends normally
  after it does not end the wait. With the told session's last turn on a
  Sonnet model, an Opus agent stopped by an Opus limit is told 10 min
  after its turn end; one stopped by a session or weekly limit is not, and
  its wait ends at a normal turn end of a session of any family that
  started after it. A record stating `resets` at a time 30 min after the
  turn end, with no session ending a turn, gets its stop told 40 min after
  the turn end. A weekly limit's record stating `resets` on a weekday
  three days after the turn end, with no session ending a turn, gets no
  stop told within those three days, and its stop told 10 min after that
  weekday and time.
- Test: a turn whose transcript holds a user text beginning `[Request
  interrupted by user` is told at no time over 2 h while no later turn of
  the agent starts; a turn stopped otherwise is told 10 min after it, and
  so is a host-run agent's turn ended by an interrupt the Supervisor sent.
- Test: no hook on `StopFailure`, `Interrupt` or `Notification` is added
  to the harness's hook settings.
- Test: an agent that `moved_away` judges moved, and the agent of an
  investigation `auto_round` holds, stopping alike, get no stop text sent
  of them, and nothing is typed into the moved agent's pane.
- Test: a background Bash command of a host-run watched agent running
  past 30 min is told at 30 min as any other; one that ended at 30 min
  before its notice was sent is told of nothing.
- Test: stops found while the told session is `working` are sent as one
  text when its `response` turns `waiting`.
- Test: the record subcommand on a stop keeps its words on the stop, the
  page shows them, and nothing more is sent of that stop; the wake
  subcommand delivers its text to the agent through its route (waiter,
  herdr and host routes each), records the delivery as a wake, and when
  the woken turn ends with none running the agent is told again 10 min
  later; three wakes in a row are each followed by a further stop text.
- Test: replaying the name-that-llm case (turn end at 09:14 with no
  background task, no delivery until 11:08), a stop text goes to the
  starting session at 09:24 and none to the agent.
- Test: a background Bash command of a watched agent that keeps using
  processor time is told to the starting session at 30 min and at 60 min,
  with processor time, output growth, run id and the stop subcommand; the
  stop subcommand ends it with SIGTERM to its process group and SIGKILL
  5 s later.
- Test: harness/supervisor/idle_nudge.py's per-agent nudge and `held()`
  are gone; a session idle for 2 h, the main session included, is sent no
  idle-nudge text; a fullauto round's agent free with nothing pending is
  still nudged by `nudge_wanted`; main-handbook.md holds the record and wake
  subcommands as a place where the main session writes to another agent
  without the owner's word.
- Owner: after landing, from the registry and the told sessions' transcripts
  over the first day the Supervisor runs it: each stop told, whether it
  was recorded or woken and in what words, whether each woken agent's
  next turn started a tool call of work or ended with words alone, the
  tokens each told session's turns on stop texts read and wrote, and each
  watched agent that sat `waiting` with none running for 1 h or more with
  its stop neither recorded nor woken.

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

- A program judging, from an agent's own words, whether it stopped
  properly.
- Any command, status or marker by which an agent records or ends its own
  stop.
- A patrol on a fixed period.
- A process an agent started outside Claude Code's background tasks
  (`nohup`, `setsid`, `disown`, a trailing `&`): it is in no background
  reading and no command_watch reading, and stays unseen.
- Lane workers, and sessions that are no investigation's agent.
- An agent's own scheduled wakeups (`/loop`, session crons): not read; a
  turn end with one pending is judged as any other.

## Execution notes

Built (lane 20139403-1):

- `harness/supervisor/patrol.py` (`Patrol`, stepped each pass of the Supervisor's loop, config key `patrol`). Items 1 and 2: each open investigation's agent is found from its `status.json` (`run_watch.agent_of`: the host agent, or the ledger entry of the recorded attempt), the told session is `row_origin(status)`, else the open session of the latest `started_at`. A window per agent restarts on a gap over 60 s, a new `response_epoch`, a delivery (`sent_at` or a dispatched attempt) or a reading other than `waiting`. The 10 min is counted from the first reading of the window. How the turn ended is read once the window is 15 s old (or half the span), so a limit is known long before the stop would be told; no hook is added.
- The Stop report that counts as "recorded after that turn ended" is one whose `at` is later than the session's `working_at`, which `observe` and `observe_hosted` now set when `response` turns `working`; the turn end shown in the notice is `waiting_at`, set with `response_epoch`. A host-run agent is read from the runtime's `background`, `limit`, `last_outcome` and model.
- `_turn.py`: `transcript_end(path)` gives the outcome, the API error's kind (the record's `error`), its text and the model; `turn_failure` reads it through `transcript_detail` and returns what it returned. `_turn.nudges` is gone.
- Holds: a usage limit's kind (session, weekly, a model family) is read from `You've hit your … limit`; the reset time (`resets 4:20am`, `resets Mon 9am`, `resets Dec 20, 3pm`) is read in the machine's local timezone as the next such moment after the turn end. A hold is over at the earlier of the reset time and the end of a normal turn of another Claude session (hosted or in herdr; read from its transcript or runtime on demand, from a log of the turn ends the Supervisor saw) that started after the agent's turn ended and, for a model-family limit, ran that family; the 10 min then count from that moment, or from the reset time. An account-wide error is held until such a turn. A model-family limit is not held when the agent's own last turn or the told session's last turn ran another family.
- A user's interrupt (`[Request interrupted by user`, or a host outcome `interrupted`) is no stop unless the Supervisor kept an interrupt it sent to that session since the turn began: `Patrol.interrupted` keeps one (`patrol.interrupts` in the registry). Nothing in the Supervisor sends an interrupt, so nothing calls it yet.
- Items 3 and 4: stops are kept in the registry (`patrol.stops`), told once through `send_one` (`kind` `stop notice`) while the told session is `waiting` with a ready route and not moved away, stops found meanwhile in one text; a failed send is tried again after 30 s. New subcommands `supervisor.py record-stop ID --ground TEXT` and `wake-stop ID --text TEXT` (ops `record_stop`, `wake_stop`); both refuse a stop whose agent has started a turn since, one already answered, and a caller that is the stopped agent itself. `wake-stop` sends `[agent-harness] TEXT` through the agent's route and records a delivery of kind `wake`. The notice's last delivery is the latest of the session's `last_delivery` (`send_one`'s kind, or `owner's text` for a text typed from the page), a dispatched attempt (`notice`), a delivered status.json message (its kind, such as `board` or `opened`, by the `delivered_at` it now gets) and an item the lane's kept agent was sent (`lane`, its `since`). main-handbook.md names both. The page shows, on the agent's row, an unanswered stop, who was told when, a recorded ground and a usage-limit wait.
- Item 5: `run_watch.Runs` also reads the commands of a watched agent (not a lane worker's) and tells the session of item 1 each span, with the run id and `stop-run`; it reads the process again just before sending, so a command that ended is told of nothing.
- Item 6: `idle_nudge.py` keeps only `span` and `how_long` (the 30 min of the run notices, `AGENT_HARNESS_NUDGE_SECONDS`); the nudge, `held()`, the page's nudge line, the session's `nudge`/`nudges`, `Carrier.nudged`/`nudges_seen` and `_turn.nudges` are removed. `tests/test_idle_nudge.py` and its two `tests/EVIDENCE.jsonl` lines went with the behaviour. `AGENT_HARNESS_PATROL_SECONDS` sets the 10 min for tests; `nudge_wanted`, lane_agent's redelivery and command_watch are untouched.
- Codex agents are watched like Claude ones, but how a Codex turn ended is not read (no transcript reading), so a Codex stop is a normal one.

Checked by disposable runs (not kept): a fake-clock Patrol over stand-in sessions and investigations in two repositories sent exactly two stop texts at 10 min and nothing more over 2 h; the closed-starter fallback, no recipient, lane worker and non-agent cases; running background work and a missing reading; the gap, delivery and recipient-working cases; record and three wakes in a row; a model-family limit with a Sonnet and with an Opus told session, a session limit, a billing error, another API error, a user's interrupt, a reset 30 min after the turn end (told at 40) and a weekly reset three days on; a host-run agent's background, limit and an interrupt the Supervisor sent. The same Patrol over the real `Supervisor.observe`, the socket op and the CLI parser. The real transcript line of a usage limit on this machine reads as `usage_limit`, `rate_limit`, `session`, with its reset time. The `Owner:` item (the first day's records) is for the owner after landing.

Premises that did not hold: the Spec says the Supervisor "keeps each interrupt it sends", but the Supervisor sent none before this work (interrupts come from the owner's page and CLI), so the keeping is in place with no caller. The Stop hook runs at the turn end, before herdr shows `waiting`, so a report is matched to its turn by `working_at`, not by the time `waiting` was first seen.

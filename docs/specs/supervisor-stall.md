# supervisor-stall: the Supervisor records what held up a reply and reads only what changed

## Scope

### The owner's words (verbatim)

- 2026-11-13, idea row t-ah-20261113-164152, after the
  `human-input-stale` UserPromptSubmit hook timed out after 5 s:
  「原因調査のinvestigateを立てましょうか。」
- 2026-11-13, on learning that the registry keeps records nothing reads:
  「そもそも持つ、必要はあるのだろうか？」
- 2026-11-13, on learning that replies slow down as calls overlap:
  「呼び出しが重なる、は本来もっと少なくなるはずでは？」
- 2026-11-13, on the caller that gave up at 16:41:
  「16:41はsleepじゃないかな？てかそれも確認できないのかい？今のsupervisorって.」
- 2026-11-13, choosing between first recording what held up a reply and
  first removing the waste already found: 「1」
- 2026-11-13, on learning that the records are kept on this Mac as a file
  that holds only the newest 500, and choosing where it lives: today's
  Supervisor state directory, `~/.local/state/agent-harness/supervisor/`,
  beside the registry and `serve.err`: 「1」
- 2026-11-13, answering whether 1 s is the threshold for a record, and
  whether `supervisor.py audit` should show the newest 10 records:
  「11秒 2ん？これ必要なの？別に記録構造さえわかってたら雑に探せそうだけど」
- 2026-11-13, on whether a `fault_history` entry should also keep the
  fault's reason, which records why a fault appeared rather than what held
  up a reply: 「1」 (not kept)
- 2026-11-13, on learning what a pass's file read reads (the queues, every
  run ledger under the run roots, every worker's status and report, every
  registered process, lane stops and the inbox):
  「そもそもlandingってみる必要あるんだっけ？あとescalationって機械的に検知できそうだけど。fileにescalationがあるかないか、というだけでしょ？ どのworkerがいるか、もそんなに難しいことなのかい？workerってherdrが基本的に管理できていそうだけど.worker単位でみるというよりlaneでみるという表現の方が正そうだし.」
- 2026-11-13, choosing between keeping this Spec to recording and also
  settling here what the Supervisor should watch: 「2」 (settle it here)
- 2026-11-13, on learning that a merge on GitHub reaches this Mac only when
  a later controller pass fetches the remote:
  「webhookがそろそろ必要そうだな。todoに残しておいてください.」
  (recorded as idea row t-ah-20261113-183215; not part of this Spec)
- 2026-11-13, choosing whether the Supervisor still tells the owner, through
  the row's origin session, that a LANDING request waits for the merge
  until a webhook exists: 「1」 (it still does)
- 2026-11-13, on reading a queue's request files only when a new one
  appears, and asking whether that means skipping a file whose hash was
  seen before: 「過去にみたハッシュ値？が同じファイルは見ない、って感じ？」;
  then, told that the file name is enough because a request, answer or
  withdrawal file is written once and never rewritten: 「1」
- 2026-11-13, on knowing a worker only from its registration at spawn,
  reading and watching none of its files, dropping its record when its
  session ends or its work is dropped, and watching lanes as a whole as
  now: 「1」
- 2026-11-14, on learning that the Codex thread a worker's launch finds
  reaches the Supervisor only through the run ledger:
  「codexについて考える必要は現時点ではないと思います。」; then, choosing
  to state that the Supervisor then cannot wake a Codex worker: 「1」
- 2026-11-14, asking whether matching a worker to its session through
  herdr is the easier way: 「そもそもherdrで管理する方が楽なの？他の手段はないのかな？」;
  then, choosing between having the worker's session name its worker when
  it registers, keeping herdr's matching with the herdr session id sent to
  the Supervisor, and leaving the naming to idea row t-ah-20261113-190205:
  「2」 (keep herdr's matching; the id is sent)
- 2026-11-14, on `round.py` registering again, as `spawn.py` does, a
  worker it restores after a reboot, since its record left when its
  session was found closed: 「1」
- 2026-11-14, on learning that herdr refuses the whole subscription when
  one named pane does not exist, and on subscribing, after each herdr
  read, only the panes that read reported for open sessions: 「1」
- 2026-11-14, on learning that a session closed by Claude Code `/clear` or
  `/resume` would leave at once and lose the mark that keeps a stale herdr
  session id from closing the running session: 「そんなコマンド使わない」
- 2026-11-14, on keeping the names of the queue files read, about 18.6 KB
  for agent-harness's 696 files and growing, and noting
  「結局残すんだったら重くなりそうだけど」; then, choosing to keep the
  names in the running Supervisor's memory only and read every file once
  when it starts: 「1」
- 2026-11-14, on dropping the Supervisor's own stopped-lane notice, too,
  once it is resolved: 「1」
- 2026-11-14, on the `human-input-stale` hook that sends `backup`:
  「このhookそもそも必要なの？」; then, on learning that all 29 delivery
  attempts recorded since 2026-11-10 came through it, because the main
  session's pane has no herdr `name` and so no `asyncRewake` waiter route,
  choosing to keep the hook and leave that route to another row: 「1」
  (recorded as idea row t-ah-20261114-005958; not part of this Spec)
- 2026-11-14, asking why requests are judged by staleness:
  「古いかどうか、でみる理由って何？」; then, on learning that the rule came
  from 2026-10-19 requests left pending after their rows ended, and that
  its result is now only a `stale:` line in `show`:
  「ん？いや、これってmergeかdrop起点じゃないの？」; then, choosing to stop
  the Supervisor's judging here and leave withdrawing a row's pending
  requests when it is merged or dropped to another row, and to leave the
  two pending ESCALATION requests whose rows have ended as they are:
  「2 b」 (recorded as idea row t-ah-20261114-011008; not part of this
  Spec)
- 2026-11-14, on worker records the repository's check registers with the
  live Supervisor (pane `guard-pane`, 731 on 2026-11-14), which no session
  ever matches and no rule removes once ledgers are not read; choosing to
  have the check register with a state directory of its own and to drop
  the records left once at start: 「1」
- 2026-11-14, on the same records reaching the live Supervisor when the
  worker tools' tests run outside the check, choosing to have those tests
  point at a state directory of their own however they are run: 「1」
- 2026-11-13, on dropping a controller's record, with its fault, once its
  process is found ended, not counting that end as a fault, and treating
  a lane's driver the same while the stopped-lane notice stays: 「1」
- 2026-11-13, on writing a continuing fault only when it appears, changes
  its reason or clears, and writing nothing on a pass that changed
  nothing: 「1」
- 2026-11-13, on dropping a resolved notice with its deliveries and
  attempts, and a closed session once no unresolved notice is addressed to
  it: 「1」
- 2026-11-13, on dropping a lane's record once the lane is closed or its
  state file was removed, and on fixing the herdr status subscription that
  herdr refuses (`missing field pane_id`):
  「1、だがそもそもこの部分のherdrへの依存をやめる、というのも考えられる。」
- 2026-11-13, choosing between ending the Supervisor's reliance on herdr
  for session state in this Spec and only fixing the subscription here:
  「2」 (fix the subscription here; ending the reliance is idea row
  t-ah-20261113-190205, not part of this Spec)

### Now

- `harness/supervisor/supervisor.py` runs one asyncio event loop. While a
  task runs on it, nothing else on the loop runs, until that task actually
  suspends: a new connection to `control.sock` stays unaccepted in the
  listen backlog with its line already sent, and an accepted one is not
  read or answered. Not every written `await` suspends: `writer.drain()`
  below the high watermark returns at once, and since Python 3.12
  `asyncio.wait_for(self.changed.wait(), ...)` on an already set
  `changed` returns without yielding. A task suspends only where it waits
  on a thread (the herdr read and the process-table read), a subprocess, a
  socket, a sleep or an unset event.
- One run of the main pass task in `Resident.run()` between two
  suspensions passes through several functions with no suspension between
  them. After `fetch()`'s last wait, its processing, `tick()`,
  `schedule_monitor()` and the per-session `reserve()` round run in one
  go; a pass that reads files but does not fetch runs `read_files()` into
  `tick()` and the round; a pass whose `changed` was set while it ran
  continues, without yielding, from its round into the next pass's
  `watch_files()` and `infrastructure()`. Other tasks hold the loop the
  same way: `connection()` around `handle()` for each request,
  `subscribe()` around `status_event()`, and the synchronous parts of
  `dispatch()`, `finish()`, `reset_delivery()` and `run_monitor()`.
- The main pass reads files when the one `changed` event is set or the
  file-read interval has passed; it reads `changed` once per pass, just
  before that choice. `changed` is set by a file notification; by a
  request whose `handle()` returned, except `audit`, `identity`, `whoami`
  and `controller_identity` (a refused request, or one that timed out
  being read, sets nothing); by every line `subscribe()` reads from the
  herdr subscription that is not an error, the reply that accepts its own
  `events.subscribe` request included, which also forces the next herdr
  read (an error reply, such as today's refusal below, raises before that
  and sets nothing); and at the end of
  every `dispatch()`, `finish()`, `reset_delivery()` and `run_monitor()`
  (every 60 s). Several causes set between two reads merge into one pass;
  with none set, the pass runs when its 0.5 s wait runs out.
- Every pass's file read runs `read_queue()` on each watched queue, and
  every `backup` request runs it on the queue of the caller's repository
  (`queue_home(message['repository'])`). It reads every request, answer and withdrawal
  record (`todo_v3.input_records()`, 351 in agent-harness on 2026-11-13),
  the writer's stale rule (`stale_inputs()`) and every row
  (`record_rows()`), rebuilds each notice with a full copy of its record
  and saves: about 0.25 s each time. Of what it computes, the stale reason
  is read only by `show_text()`; `reserve()` and the hand-off text do not
  read it. Of the 4.2 MB of notices, 3.98 MB is
  the records' `evidence`, which the Supervisor never reads. These files
  are one file per record, never rewritten (`scripts/records.py`).
- Every pass's file read also searches the run roots
  (`~/.local/state/herdr-ops/runs` and `_dev/farm/rounds`, two levels
  deep) for `created.json`, `created.jsonl` and `ledger.json`, reads every
  ledger found or recorded and its `wait-state.json`, rebuilds a worker
  record from each entry, and reads each unfinished worker's status file
  and report. It watches those files and their directories, so every
  write `wait_any.py` makes in a round directory starts another pass. On
  2026-11-13 the registry held 708 worker records, 631 of them with a
  ledger that no longer exists, 611 of those under pytest's temporary
  directories. A worker record is used only to pick its wake route
  (`wake_kind()`), its wake target (`Resident.target()`) and what
  `whoami` shows; no decision reads its progress, heartbeat,
  `stalled_suspect` or `infrastructure_hold`. `spawn.py` already
  registers each worker with the Supervisor (`op: work`) when it starts
  it, before the agent runs. What the worker tools learn about a worker
  later is written to its run ledger only, and reaches the Supervisor only
  through the ledger read: the Codex thread `deliver.py` finds after the
  launch (`codex_thread`, which `Resident.target()` passes to
  `wake_codex.py` and `attach_workers()` matches a session by), the herdr
  session id `_reports.remember_session()` records (`agent_session`), and
  the new pane, tab, session id and boot `round.py` records when it
  restores a worker after a reboot.
- A controller process (a pass, an answer or a lane's driver) is
  registered with `controller_child` or `controller_self`. When its
  process ends, `read_work()` marks the record `vanished`, sets an active
  `process` fault on it and keeps both for good. On 2026-11-13 the
  registry held 4,376 such records and faults, about 3,100 added on
  2026-11-11 alone. Only running controllers are read: by `watch_lanes()`
  and by `controller_identity()`, which matches a live pid and start
  time.
- `Registry.save()` serializes the whole state with `json.dumps` and
  compares it with what it last stored, about 0.1 s at 11.7 MB, on every
  call, and one pass calls it about ten times. A continuing fault is
  rewritten on every check: `fault()` sets its `at` to the current time,
  and no code reads that `at`. So nearly every save finds a change: on
  2026-11-13 the stored state was rewritten 91 times in 60 s, each time
  the whole 11.7 MB with `synchronous=FULL`.
- Resolved notices, their deliveries and closed sessions stay for good:
  on 2026-11-13, 349 of 351 notices were resolved, 147 of 148 deliveries
  resolved, and 77 of 84 sessions closed. A notice is resolved by its
  answer or withdrawal, or, for the Supervisor's own stopped-lane notice,
  by `resolve_stop()` when the lane moves again or its record leaves. A
  resolved notice is read only to be skipped; a closed session is read for
  the audit's `closed_origins`, which lists unresolved notices addressed
  to it, and its `orphaned_lanes`, which lists open lanes whose origin it
  is.
- A lane's record stays after its lane closed and its state file
  (`_dev/farm/controller/<lane>.json`) was removed: on 2026-11-13, 9 lane
  records each carried an active `status` fault for the missing file.
- `Resident.subscribe()` asks herdr for `pane.agent_status_changed`
  with no pane. herdr 0.9.0 refuses it (`invalid_request: missing field
  pane_id`), so the `herdr` `subscription` fault stays active and session
  state comes only from the herdr read every 5 s. On 2026-11-13 herdr
  started the same subscription when each entry named a pane
  (`{"type": "pane.agent_status_changed", "pane_id": ...}` returned
  `subscription_started`), and refused the whole request and closed the
  connection when one entry named a pane that does not exist
  (`pane_not_found`). `reconcile()` subscribes before its fresh herdr
  read.
- What the Supervisor keeps about a slow reply today:
  - sleep and network returns, as `recoveries` timestamps;
  - when the `backup` fault appeared and cleared, in `fault_history`,
    without its reason: `trim()` deletes a cleared fault, and with it the
    reason;
  - a caller that left before its reply, as a `ConnectionResetError` or
    `BrokenPipeError` traceback raised at `writer.drain()` in `serve.err`,
    with no time and no operation.

  It keeps no reply time, no record of what the loop was running while a
  request waited, and no record of what started that work. On 2026-11-13 a
  `backup` fault appeared at 16:34:56 and a caller left at about 16:41.
  Neither could be explained from the Supervisor's records: no sleep came
  between them (`pmset -g log`), and no `wait_any.py` was running.

### Finished behaviour: recording what held up a reply

1. **A request carries when it was sent.** `rpc()` adds `sent_at`, this
   Mac's wall-clock time as epoch seconds, to every request line just
   before sending it. The Supervisor counts a request's wait from
   `sent_at`, because a request held behind the loop is not yet accepted
   or read and its arrival cannot be seen by the Supervisor.
2. **A slow reply is recorded.** The Supervisor appends one record for each
   request whose reply is written more than 1 s after its `sent_at`, and for
   each request whose caller has left when the reply is written. A caller
   that left no longer writes a traceback to `serve.err`; this record
   replaces it.
3. **A long hold of the loop is recorded.** The Supervisor appends one record
   for each run of a task that holds the event loop for more than 1 s,
   from the moment the loop resumes the task to the moment the task
   actually suspends (or ends). Time a task waits on a thread, a
   subprocess, a socket, a sleep or an unset event is not a hold, and an
   `await` that returns without suspending does not end one.
4. **The records live outside the registry, in a known shape.** They are
   JSON Lines in `stalls.jsonl` in the state directory the running
   Supervisor serves (its `--state-dir`; for the launchd job
   `~/.local/state/agent-harness/supervisor/`), on this Mac only, so
   recording adds no registry write and a Supervisor started on another
   state directory writes its own file. The file keeps the newest 500
   records. The owner reads it directly; no command shows it. Every record
   has `kind`, `at` (local wall-clock time with its UTC offset, ISO 8601)
   and `seconds`:

   | `kind` | `at` | `seconds` | other fields |
   | --- | --- | --- | --- |
   | `reply` | the request's `sent_at` | from `sent_at` to the reply written | `op`; `read` (seconds from `sent_at` until the Supervisor read the line); `handled` (seconds its handling took); `caller_left` (true or false) |
   | `hold` | when the loop resumed the task | how long the task held the loop | `task`; `parts`; `op`; `woke`; `paths`; `state_bytes` |

   - `task` names the coroutine whose run held the loop: `run` (the main
     pass), `connection` (a request), `subscribe`, `dispatch`, `finish`,
     `reset_delivery` or `run_monitor`.
   - `parts` lists, in order, the Supervisor functions the task called
     during the hold, each with the seconds it took: for `run` the pass's
     own calls, such as `watch_files`, `infrastructure`, `reconcile`,
     `fetch`, `read_files`, `tick`, `schedule_monitor` and `reserve` (the
     whole per-session round as one part), repeated when the hold runs
     into the next pass; for `connection` `handle`; for `subscribe`
     `status_event`; for the others the engine functions they call, such
     as `usage`, `result` or `finish_without_show`. Each part's seconds
     count only its time inside this hold.
   - `op` is the request's `op`, for a `connection` hold only.
   - `woke`, for a `run` hold, gives each pass the hold ran in. A pass
     runs from `watch_files()` to its 0.5 s wait, and its work after the
     process-table read or a herdr read runs in a later hold than its read
     of `changed`; the Supervisor carries what that read found to every
     hold of the same pass. For each pass: the causes that set `changed`
     before the pass read it, each by name, `notification`, `request`
     (with its `op`), `herdr_subscription`, `dispatch`, `finish`,
     `reset_delivery` or `monitor`, or `timeout` when none did; and, when
     that was not `changed`, what chose the pass's work: `file_interval`,
     `herdr_interval`, `gap` (a scheduling gap forcing a herdr read),
     `sleep_or_network_return` or `start`. Other holds have an empty
     `woke`.
   - `paths` lists the watched paths that fired, when `woke` has
     `notification`.
   - `state_bytes` is the size of the registry state last stored.
5. **No message content is recorded.** A record holds only the names,
   times, durations, paths, flags and sizes item 4 lists. Of a request it
   keeps only `op` and `sent_at`, and it holds no argv, environment,
   transcript, prompt or reply text, as `process_table()` already reads
   none.

### Finished behaviour: what the Supervisor reads

6. **A queue record is read once while the Supervisor runs.** When it
   starts, the Supervisor reads every request, answer and withdrawal file
   of each watched queue, in the queue's record directories
   (`docs/human-input/items`, `answers` and `withdrawals`, and the same
   under `_dev/farm/records` where the queue keeps them there). A request
   that already has its answer or withdrawal makes no notice; one that
   does not makes its notice and, for LANDING, ESCALATION, IRREVERSIBLE and
   RECURRENCE, its delivery, as now; a stored notice whose request now has
   its answer or withdrawal is resolved. From then on it remembers, in its
   own memory and not in the registry, the names of the files it has read.
   On a notification from one of those directories it lists that queue's
   directories, on a `backup` request those of the caller's repository's
   queue, and on a recovery after a sleep or network return those of every
   watched queue, and reads only the files whose names it has not read. A
   new request makes its notice and delivery as above; a new answer or
   withdrawal resolves its notice, as now. A queue read that is refused
   because the writer holds the queue's lock, or that fails otherwise,
   records the repository's `queue` fault as now; while that fault is
   active the Supervisor lists that queue again at each file-read interval,
   and the read that succeeds clears the fault. This is the immediate
   reconciliation `docs/specs/agent-supervisor2.md` item 5 asks for after
   a stretch when a file cannot be read.
7. **A notice keeps only what the Supervisor uses of its record:** `id`,
   `type`, `recipient`, `rows`, `lane`, `session`, `runtime` or
   `provider`, `origin_writer`, `status`, and `decision` or `request`.
   Other fields, such as `evidence`, `answer` and `recommendation`, stay
   in the queue's own file only.
8. **The Supervisor judges no staleness.** It runs neither the writer's
   stale rule (`stale_inputs()`) nor the check that all of a request's rows
   are done or dropped, reads no rows for it (`record_rows()`), keeps no
   `stale_reason`, and `show` prints no `stale:` line. A request stays a
   notice until its answer or withdrawal; `todo_v3.py stale-inputs` still
   reports stale requests when run. This removes the stale reason from
   `docs/specs/agent-supervisor2.md` item 7 ("A stale record keeps its
   reason") and from what its registry and audit list keep for a notice.
9. **A worker is known from what the worker tools send.** The record
   `spawn.py` sends with `op: work` when it starts a worker is the
   Supervisor's source for that worker. Two worker tools that later write
   to the run ledger a fact the Supervisor uses also send `op: work` for
   the same attempt with the attempt's whole ledger entry holding that
   fact, as `spawn.py` sends it (the same `id`, `kind`, `runtime`, `row`,
   `ledger` and `repository`), so the record keeps its `origin` and the
   Supervisor merges it into that worker's record as it merges any
   `op: work` today: `_reports.remember_session()` the entry with the
   `agent_session` it records, and `round.py`, for a worker it restores
   after a reboot, the entry with its new `pane_id`, `tab_id`,
   `agent_session` and `boot_id`, which also registers the worker again
   when its record has left because its session was found closed
   (item 11). The Supervisor no longer searches the
   run roots or reads ledgers, and the `run_roots` and `ledgers` config
   keys go. `deliver.py` sends nothing itself: the `codex_thread` it
   writes to the ledger after a confirmed launch reaches the worker's
   record with the entry `remember_session()` sends, since `wait_any.py`
   calls it after `deliver.py` has written the thread. Until that send the
   Supervisor cannot wake that Codex worker (`wake_codex.py` answers
   `codex_thread_missing`), and its session is not matched by its thread.
   This changes `docs/specs/agent-supervisor2.md` item 11: a Codex worker
   is woken on the `codex_thread` of the record the worker tools sent, not
   of its run ledger entry.
10. **No worker file is read or watched.** The Supervisor reads and
    watches no worker status file, report, `ledger.json` or
    `wait-state.json`, and keeps no progress, heartbeat, `stalled_suspect`
    or `infrastructure_hold` for a worker; `wait_any.py` keeps judging its
    workers as now.

    Items 6, 9 and 10 change `docs/specs/agent-supervisor2.md` item 5: the
    Supervisor no longer watches worker status and report files or run
    ledgers, and no longer records the `stalled_suspect` and
    `infrastructure_hold` `wait_any.py` writes. A queue is no longer
    reconciled at the file-read interval, except while its `queue` fault
    is active (item 6): it is listed on a notification, a `backup` from its
    repository, a start and a recovery after a sleep or network return, so
    a request whose notification was missed is found at the next of those,
    not within 60 s. Lane status files are still read at the interval, as
    now. For workers only, they also change that Spec's item 2 (the
    registry keeps no heartbeat or progress for a worker), item 12
    (recovery reads no worker status or report file and no run ledger) and
    item 13 (the audit shows no heartbeat, progress, suspected stall or
    infrastructure hold for a worker). Lanes and registered background
    work keep these as now.
11. **A worker record leaves when its work ends.** It leaves the registry,
    with its faults, when its session is found closed (as `observe()`
    already decides from herdr and the process table) or when its work is
    dropped (`drop_work`, as now).

    A worker tool started by the worker tools' tests
    (`harness/workers/scripts/tests`) registers nothing with the
    Supervisor the launchd job runs, whether the repository's common check
    or anyone else runs them: the suite itself points
    `AGENT_SUPERVISOR_STATE_DIR` at a directory of its own for every test,
    so no worker record with a pane no session has, such as `guard-pane`,
    reaches the live registry. On its first start with
    this behaviour, the Supervisor drops, with their faults, once, the
    worker records no session is attached to whose run ledger file no
    longer exists or lies under pytest's temporary directories
    (`pytest-of-<user>`, where pytest keeps its last 3 runs); it checks
    only each ledger's path and whether the file exists, and reads none.
    On 2026-11-14 that was 784 records, all 776 with the pane `guard-pane`
    among them.
12. **Lanes are watched as a whole, as now.** The Supervisor still reads
    and watches each registered lane's status file and follows its driver
    and pass processes for the stopped-lane notice
    (`docs/specs/supervisor-owns.md` item 4).
13. **A controller record leaves when its process ends.** When the process
    table shows a registered controller process, a lane's driver included,
    has ended, its record leaves the registry with any fault it carries,
    and its end is not a fault. A lane whose driver has ended is still
    judged stopped from the running processes and reported as item 12
    says.

### Finished behaviour: what the Supervisor writes

14. **A continuing fault is not rewritten.** A fault's record changes when
    it appears, when its reason changes and when it clears; a check that
    finds the same fault with the same reason leaves the record as it is.
    This narrows "updated" in `docs/specs/agent-supervisor2.md` item 5
    ("One continuing fault of one target and kind is one active record,
    updated") to a change of reason.
15. **A pass that changed nothing writes nothing.** When nothing in the
    state changed, the Supervisor neither writes the registry nor
    serializes the whole state to find that out.
16. **A resolved notice leaves the registry.** When a notice is resolved,
    by an answer or a withdrawal or, for a stopped-lane notice, by
    `resolve_stop()`, it leaves the registry with its deliveries and their
    attempts. A queue notice's request file stays in the queue; it is not
    read again while the Supervisor runs, and on a start it makes no
    notice because its answer or withdrawal exists (item 6).
17. **A closed session leaves the registry once nothing waits for it.** A
    session found closed leaves the registry when no unresolved notice is
    addressed to it and no lane record names it as its origin. While a
    notice is, it stays, and the audit lists that notice as now; while a
    lane names it, it stays, and the audit lists that lane among
    `orphaned_lanes` as now (`docs/specs/agent-supervisor2.md` item 6). It
    leaves once that lane's record leaves (item 18).
18. **A lane record leaves when its lane has ended.** A lane's record
    leaves the registry, with its faults, when its state says `closed` or
    when a read finds its state file missing (a read that fails otherwise
    keeps the record and its last good state, as now). For a lane's state
    file this changes `docs/specs/agent-supervisor2.md` item 5, under
    which a missing file keeps the last good state.

### Finished behaviour: the herdr subscription

19. **The status subscription names each pane.** The Supervisor subscribes
    to `pane.agent_status_changed` with one entry naming the `pane_id` of
    each pane the last herdr read reported and an open registered session
    is bound to. After each herdr read it compares that set with the set
    it is subscribed with, and subscribes again only when the two differ.
    The reply to its own `events.subscribe` request still forces the next
    herdr read, as every line from the subscription does now; that read
    finds the set unchanged and subscribes nothing. At start and in
    `reconcile()` the Supervisor subscribes after its fresh herdr read, not
    before, since the panes it names come from that read. This reverses
    the order of `docs/specs/agent-supervisor2.md` items 4 and 12
    (subscribe, then fetch afresh): a change between the read and the
    subscription, which the subscription does not replay, is seen by the
    next 5 s herdr read, which stays as it is. herdr accepts the
    subscription, the `herdr` `subscription` fault clears, and a status
    change reaches the Supervisor as an event, as that Spec's item 4
    intends.

### Non-goals

- The hook's own waits: PR #199 changes those.
- The hook itself stays: it is today the only route that reaches the
  owner's main session. That the `asyncRewake` waiter route is not chosen
  for a session whose herdr pane has no `name` (`wake_kind()` reads
  `session['agent']`, which `fetch()` takes from that name) is idea row
  t-ah-20261114-005958.
- Fault reasons in `fault_history`: they stay as they are.
- Withdrawing a row's pending requests when the row is merged or dropped:
  idea row t-ah-20261114-011008. The pending requests whose rows have
  already ended stay pending until the owner answers or withdraws them.

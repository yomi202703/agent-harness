# Waiting on a run

Use `wait_any.py --created-file "$RUN/ledger.json"` for more than one worker,
and also for a worker with detached/background jobs. Run one background task
for the run (Claude Code Bash `run_in_background`), not an aggregate shell
`wait`. The script scans all active attempts and returns a batch with
`events[]`: each event has `seq`, stable `event_id`, `worker`, `attempt_id`,
`kind` and `payload`. Completion is a report published, bound to its ledger
entry and sealed (`_reports.complete`), never a file alone. A question,
UI `blocked`, pane diagnostic, or `stalled_suspect` wakes you without ending
the worker's assignment. `died` and `failed` are terminal. `failed` includes a starting entry older than
600 seconds after `created_at` (a spawn killed mid-start); pre-lifecycle entries
without `spawn_state` keep their original pane-observation behavior. A backend error is nonterminal.
A gone pane, backend error or failed start whose observation gap overlaps a
recorded outage or sleep (`harness/infrastructure/monitor.py`) is instead one
nonterminal `infrastructure_hold` event per episode, and the attempt stays live:
later scans recheck its report and pane. A failed start's gap is its start, up
to that 600 s deadline. A gone verdict or failed start waits, up to 90 s, for
the monitor's first observation after it, since a sleep is recorded only then.
A worker still gone after recovery is `died` with `failure_event`
`INFRASTRUCTURE_HELD`, which round.py stops as `infrastructure_hold`.

Spawn omits `--report` to allocate `$RUN/<name>-<attempt uuid>/report.md`;
`status_file` is beside it. The ledger and spawn result contain the paths and
run/worker/attempt ids. Delivery with `--created-file` uses that report and
puts the attempt identity in the protocol. Report-only task delivery can also
find the ledger beside the report/attempt directory; a spawned report found
with no ledger is refused `report_identity_missing` (pass `--created-file`).
A brief delivered with no ledger at all carries a report-bound identity, but no
waiter can complete it: wait_any and wait_report seal only a report its ledger
entry binds, and wait_report refuses an unbound one `report_identity_missing`.
Spawn the worker into a ledger to wait on it. A second spawn with the same
`--name`, `--task-id` and `--attempt-number` is the same dispatch: it returns
the existing entry (`reused`) while that worker is deferred or running, is
refused `dispatch_conflict` when its settings differ, and is otherwise refused
`dispatch_unknown`; pass the next `--attempt-number` (or another `--task-id`)
for a new attempt. If a name has multiple attempts, pass the returned
`--attempt-id` or target the pane id. One run identity per
ledger directory: reuse its ledger for additional workers, or use a separate
directory for another run (for example `$RUN/reviewer/ledger.json`). Spawn
refuses a conflicting identity as `run_identity_mismatch` before worker
creation, including after events are acked or a ledger is cleaned. Existing
wait files are never moved or reset. A legacy conflicting wait call carries
the same code: use the ledger that owns the state; preserve events and locks.
Explicit absolute reports remain accepted, but report and status channels
cannot overlap another uncleaned entry's channels or an existing final report.

```bash
python3 "$S/spawn.py" --name w1 --created-file "$RUN/ledger.json"
python3 "$S/spawn.py" --name w2 --created-file "$RUN/ledger.json"
python3 "$S/deliver.py" --target w1 --created-file "$RUN/ledger.json" --task-file "$RUN/task1.txt"
python3 "$S/deliver.py" --target w2 --created-file "$RUN/ledger.json" --task-file "$RUN/task2.txt"
python3 "$S/wait_any.py" --created-file "$RUN/ledger.json"  # one background task
```

After every wake:

1. Read the entire batch. If `overflow: true`, `result.detail_path` names its
   complete JSON envelope; `events: []` on that small envelope is a pointer,
   not an empty batch. The 1024-byte cap never drops durable events. Read
   `last_seq` from the full batch, not from a later `pending` invocation.
2. Immediately re-arm one successor with `--after-seq <batch last_seq>` before
   spending a turn handling it. This hides only this presentation's older
   events; it acknowledges nothing and never changes durable suppression.
   A successor may wake on newer events while you handle the first batch.
3. Handle each event idempotently. Questions belong to the owner. Preserve
   handled seq order; when all events through a batch cutoff are handled, run
   `wait_any.py --created-file ... --ack-through <cutoff>`. Never ack a later
   successor's events using the previous handling turn's receipt. Ack is disk
   only and can run while a waiter is armed. It never closes questions.
4. A fresh/recovery call omits `--after-seq`: all unacked events reappear,
   together with the open questions. If the old waiter still owns the lock,
   a second waiter refuses as `waiter_exists`; inspect `pending` and keep the
   live waiter. Do not unlink the lock or kill a process you did not create.

A fresh call also returns `kind: questions` immediately for still-open questions
even if their events were acknowledged; a successor cutoff suppresses that
repeated presentation while handling.

There are no event leases or expiration timers. A crashed handling turn must
replay; re-arm alone never means handled. If every worker is terminal, the
waiter returns `run_complete` with any remaining open questions; this does
not authorize dropping them or automatically cleaning up.

## Questions and delivery

Workers append `needs-decision: [key=<slug>] <question>` or
`blocked: [key=<slug>] <why>` and end their turn. Unkeyed lines get distinct
per-line keys. `payload.question_key` is qualified by attempt; use this exact
key to avoid name/key collisions. A repeated explicit key updates that open
question; different questions need different keys.

```bash
python3 "$S/deliver.py" --target <pane id> --created-file "$RUN/ledger.json" \
  --text-file "$RUN/quotation.txt" --resolve-key <question_key>
```

`--text` or `--text-file` must contain one quotation found verbatim in the
worker's TODO row or its named decision unit. `deliver.py` finds these using
the selected ledger entry's `cwd` and `task_id` (the TODO row id); text from a
different row or unit is refused. JSON string values in the row are decoded
before matching, so a newline or quote in the row's prose can be quoted exactly.
If neither record answers the question, take it to the owner, then send their
exact words with explicit attribution:

```bash
python3 "$S/deliver.py" --target <pane id> --created-file "$RUN/ledger.json" \
  --text-file "$RUN/owner-answer.txt" --resolve-key <question_key> --owner-answer
```

The script stores `Owner's own words:` before that text in the durable answer;
every replay and subsequent brief retains the attribution. `--owner-answer`
asserts that the supplied words came from the owner; it does not authenticate
their authorship. It requires `--resolve-key`, which refuses `--task-file`.
`answer_not_quoted` sends nothing and records no answer. Ask the owner when a
source quotation cannot answer the question (d-ah-20261017-022706, superseded by d-ah-20261017-183604).

Delivery validates the key and durably writes `answer-<id>.json` before any
pane send. The record holds the exact question revision, stable answer id and
verbatim answer text, with a monotonic sequence for that question key. Once it
exists the question is answered, including when the controller dies before
sending. A record-write failure sends nothing.
Receipts are optional evidence: zero receipts, or permanently failing receipt
writes, do not reopen the question.

Every send carries the same answer id and exact text. The prompt instructs the
worker to acknowledge an id already applied without applying it twice. Replay
an existing answer without supplying its text again:

```bash
python3 "$S/deliver.py" --target <pane id> --created-file "$RUN/ledger.json" \
  --answer-id <answer_id>
```

Repeating `--resolve-key` with the latest accepted text reuses its recorded id;
changed text is refused. Latest means the highest sequence, regardless of
timestamp. A new same-key question revision requires a new answer record.
`round.py --resume` accepts the recorded answer even with zero receipts. Both
resume and the one counted `--retry` read the worker's report and status file
first. A sealed report advances without a pane send, whether the pane is idle,
done or gone, and so does a published one not yet sealed, which the wait stage
seals or stops `died` when the pane is gone, or holds as `infrastructure_hold`
when that gap overlaps a recorded outage or sleep. Only an unfinished living attempt receives the latest recorded
answers under their original ids; a gone attempt without a report uses the
shared round recovery policy: `infrastructure_hold`, with no retry spent, when
it went across a recorded outage or sleep, otherwise `died` if the counted retry
is unspent and `exhausted` if spent. A replacement receives the records in its brief. Direct `--answer-id`
replay also skips sending when the attempt's report is published or sealed.
Manual `wait_any.py --close-key <key> --question-event <event>` closes only that
revision and cannot substitute for a durable answer when resuming a round.
Worker reports do not resolve questions, and event ack is separate from closure.

## Settles, pause and deadlines

The stall grace is 10,000 ms and poll interval 500 ms: **design defaults**,
not measurements on 0.9.0. Override with `--grace-ms` / `--poll-ms`. Grace
starts on observed idle/done, not on delivery. After grace, one
`stalled_suspect` event per episode prompts inspection; waiting continues.
A launch herdr never registered has no prompt to read: while its process holds
its launch line with its report published, it counts as settled, so the same
grace gives its stall; closing its tab with `cleanup.py --attempt-id` seals it.
Positive working or new status activity resets the episode. Unknown state
proves neither progress nor failure.

Before ending a turn with a job still running, append
`paused: <job> until <condition>`. Pause suppresses stall events until positive
working, a later non-pause status, or the report. It suppresses neither death
nor owner questions. A pause has no automatic expiry; inspect pending jobs on
the owner's request. Child agents still use spawn and their own tabs/reports;
ordinary background build/monitor jobs can now be declared explicitly.

`--timeout-ms` yields `kind: wait_timeout, events: []` when the wait budget
expires; no worker is marked timed out. No default deadline. Each pane get
is bounded; a full scan may overrun the caller's deadline while observing
all workers. Poll interval is not a measured bound on full-scan latency.

`wait_report.py` remains the single-worker/diagnostic path with its existing
`protocol_violation` and `--status-from`. Its held settle diagnoses missing
report protocol for a foreground-only brief; it never sets terminal state in
the run waiter. Choose `wait_any` even for one worker when background work is
possible. Recovery starts with `pending.py`; it reads disk, plus one `agent get`
on a pre-G7 worker whose published report is unsealed (and, when deliver.py
launched it and herdr shows it gone, one `pane process-info`), showing active
attempts, open questions (including unscanned status), unacked events and the
actual wait lock. Saved writer identity has no fresh commit count or tab probe.

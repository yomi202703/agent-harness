# Waiting on a run

Use `wait_any.py --created-file "$RUN/ledger.json"` for more than one worker,
and also for a worker with detached/background jobs. Run one background task
for the run (Claude Code Bash `run_in_background`), not an aggregate shell
`wait`. The script scans all active attempts and returns a batch with
`events[]`: each event has `seq`, stable `event_id`, `worker`, `attempt_id`,
`kind` and `payload`. Report publication alone is completion. A question,
UI `blocked`, pane diagnostic, or `stalled_suspect` wakes you without ending
the worker's assignment. `died` and `failed` are terminal. `failed` includes a starting entry older than
600 seconds after `created_at` (a spawn killed mid-start); pre-lifecycle entries
without `spawn_state` keep their original pane-observation behavior. A backend error is nonterminal.

Spawn omits `--report` to allocate `$RUN/<name>-<attempt uuid>/report.md`;
`status_file` is beside it. The ledger and spawn result contain the paths and
run/worker/attempt ids. Delivery with `--created-file` uses that report and
puts the attempt identity in the protocol. Report-only task delivery can also
find the ledger beside the report/attempt directory; standalone legacy briefs
carry a deterministic report-bound identity. If a name has multiple attempts,
pass the returned `--attempt-id` or target the pane id. One run identity per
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
  --text-file "$RUN/owner-answer.txt" --resolve-key <question_key>
```

Delivery validates the open key before prompting and closes only that question
revision at the first accepted answer prompt, before waiting for confirmation
or sending a second prompt. The receipt is durable closure intent for that
exact question revision; a fresh waiter or round resume replays it and journals
the closure after an interrupted publication. Later confirmation, re-prompt,
transport, pane or controller failures keep the accepted
answer and its closure. Confirmation only updates the existing receipt.
The receipt preserves the answer with `prompt_sent: true` and
`delivery_confirmed: false` when the check was unconfirmed. A first prompt
rejected before acceptance leaves the key open. `delivery_close_failed` carries
`resend: false`,
`question_key`, `question_event` and the sent-answer receipt path. Close only,
without resending:

```bash
python3 "$S/wait_any.py" --created-file "$RUN/ledger.json" \
  --close-key <question_key> --question-event <question_event>
```

A newer same-key revision refuses an older close. Close-only is idempotent;
only use it for an answer with a sent-prompt receipt. Recover a pending journal
and accepted receipt with a fresh waiter before considering close-only repair.
If the prompt call itself was interrupted before acceptance could be recorded, inspect the pane
before deciding to send anything.
Worker reports do not resolve questions, and event ack is separate from closure.

## Settles, pause and deadlines

The stall grace is 10,000 ms and poll interval 500 ms: **design defaults**,
not measurements on 0.9.0. Override with `--grace-ms` / `--poll-ms`. Grace
starts on observed idle/done, not on delivery. After grace, one
`stalled_suspect` event per episode prompts inspection; waiting continues.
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
possible. Recovery starts with `pending.py`; it reads disk only, showing active
attempts, open questions (including unscanned status), unacked events and the
actual wait lock. Saved writer identity has no fresh commit count or tab probe.

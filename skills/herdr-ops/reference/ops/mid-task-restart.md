# Asking mid-task and surviving a restart

Run `pending.py` first after restart or compaction. It reads disk, plus one
`agent get` on a pre-G7 worker whose published report is unsealed (and, when
deliver.py launched it and herdr shows it gone, one `pane process-info`): saved
attempt identity, active workers, all open questions, unacked events and actual
waiter lock ownership. Runs under `HERDR_OPS_RUNS_ROOT` (default
`~/.local/state/herdr-ops/runs/`) are discoverable; other ledgers need
`--created-file`. Even cleaned runs remain visible while durable work is open.

For multiple workers, use the sequence/ack and keyed-answer recipe in
[multiwait.md](multiwait.md). Fresh waiters omit `--after-seq` so unhandled
batches replay. Status byte cursors and open questions survive compaction;
reports never silently resolve questions. Keep the named live waiter when a
second call refuses; dead process locks release automatically.

Single-worker `wait_report.py` needs the one ledger entry that binds `--report`
and the target (`--created-file`, or a ledger beside the report or in its
parent); with none it refuses `report_identity_missing`. Owner question lines end
as `needs_decision` / `worker_blocked`, carrying `line` and `status_lines`.
After delivering the owner's answer, resume with `--status-from <status_lines>`.
That diagnostic path does not record answers; use wait_any for durable keyed
closure or background jobs. Its `protocol_violation` is a held-settle diagnostic,
not a run-level terminal verdict. Completion is a report published, bound to
its ledger entry and sealed (`_reports.complete`), never publication alone.

Spawn and deliver bound their handshakes; wait_any and wait_report have no
default deadline. New grace/poll settings are design defaults, not measured
herdr numbers. All measured transport claims remain in contract-0.9.0.md.

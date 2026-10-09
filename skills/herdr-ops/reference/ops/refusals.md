<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## What the scripts refuse

| script | exit 0 means | error codes |
|---|---|---|
| `pin_check.py` | client, server and `ping` all match 0.9.0 / 22 / generation 1; `server.compatible`, `endpoint_compatible` true; `restart_needed` false | `pin_mismatch` (every differing field listed), `server_down`, `socket_error` |
| `spawn.py` | a new tab exists, `agent start` exited 0 with a `result` envelope, and the ledger entry is `started: true`. It does not read `result.agent`, though the contract measured one on every start (§2, 3/3) | `occupied` (process-info shows an agent already in the pane), `timeout` (8 `agent_pane_busy` retries or the start timeout), `agent_name_not_found` (one failed allocation, normalized as `WORKER_GONE`; the failed tab stays in the ledger, with no fresh-tab retry inside spawn; the shared round recovery policy records `died` if its one counted `--retry` is unspent, `exhausted` if spent), `error` (a writer's worktree is kept and named in the message), `git_failed` (git launch or command failure, repository/worktree NEXT), `local_state_failed` (local admission/allocation files, offending admission path named), `worktree_exists`; JSON exit 2 `bad_name` (`--name` off `^[a-z][a-z0-9_-]{0,31}$`), `no_workspace`, `effort_unsupported`, `model_unsupported`, `model_and_argv`, `not_git`, `farm_lane_required`, `bad_worktree`, `worktree_without_write`, `report_not_absolute`, `run_identity_mismatch`, all before any worktree or tab exists; bare argparse exit 2 with no JSON for `--focus`, `--from-pane`, `--split`, which the parser never defines, and `--allow-subagents`, which it no longer does |
| `deliver.py` | a deferred entry started with one line naming `start-brief-<attempt>.txt` beside the report as its last argument, since herdr refuses an agent argument holding a control character such as a newline; the accepted start confirms delivery (`confirmed_by: agent_start`, never a re-prompt), and a start that timed out while herdr shows the kind's agent working or finished in the pane counts as accepted (`start_timed_out`; herdr leaves its name unregistered, so target it by pane id) (codex: `codex_thread` names the thread later prompts are queued to), or `agent prompt` (codex with a thread: `codex queue`) accepted and a wait observed `working` or `done`, or a fresh `agent get` confirmed delivery (`confirmed_by: agent_get`); `prior_status` names the pre-send state; answer replay with an existing final report sends nothing (`confirmed_by: worker_report`) | `blocked` (prompt rejected or a later get observed blocked; no re-prompt), `agent_not_ready`, `agent_prompt_stalled` (after one re-prompt, still idle/ready), `agent_start_failed` (the deferred start failed; the entry stays deferred, rerun deliver; a refusal of the start is terminal like a refused prompt, and a named `agent_not_ready` keeps its code; an accepted start is recorded before the codex thread lookup, so an interrupted lookup never leads to a second start), a failed `codex queue` is recoverable `error`, or `died` when `agent get` then finds the worker gone, `delivery_unconfirmed` (get failed, state unknown, or unchanged prior `done`; no re-prompt), `error`; a keyed answer is durably recorded before any send; its exact revision is answered with zero receipts or sends; replay uses the same answer id and text, with an instruction to acknowledge an applied id without applying twice; receipt failures cannot reopen it; JSON exit 2 `report_not_absolute` (`--task-file` requires `--report ABS_PATH`), `invalid_target`, missing/corrupt ledger, `run_identity_mismatch`; delivery refusals carry `recoverable`, false for terminal validation/refusal errors and true for transient delivery failures |
| `wait_any.py` | every visible event from a full run scan, replayed until --ack-through; oversized batches use an explicit detail pointer | `waiter_exists`, `bad_ack`, `error`; `stalled_suspect` is nonterminal and `wait_timeout` has no worker verdict; see multiwait.md |
| `wait_report.py` | the report path exists as a regular file | `needs_decision` and `worker_blocked` (a wake line in `<report>.status` at or after `--status-from`; `line`, `status_lines`, `status_file` ride in the error object), `blocked`, `died` (`agent get` says `agent_not_found`), `protocol_violation` (`idle`/`done` held past `--hold-ms` with no file), `timeout` (only if `--timeout-ms` was passed; there is no default deadline), `error`; JSON exit 2 `report_not_absolute`; bare argparse exit 2 with no JSON for `--created-file` and `--subagent-hold-ms`, which the parser no longer defines |
| `cleanup.py` | every ledger tab is closed, already gone, or is this session's own tab; `writers` and `reader_wrote` are reported, never acted on; the ledger gets `cleaned_at` (not on `--dry-run`) | `close_failed` (ids and codes listed), `error` |
| `pending.py` | disk-derived active attempts, open questions, unacked events and waiter lock per run; saved tab/writer identity, no herdr/git probe; `tab_alive` is always null | none of its own |
| `worktrees.py` | `list`: every `deleg/*` branch; `close`: the worktree removed and the branch deleted. Git only, no herdr call | `unmerged`, `dirty`, `no_branch`, `git_failed` (including git launch failures); JSON exit 2 `not_git`, `no_into`, `not_deleg` |

Every error envelope also carries `next`, the move for its code, from `_common.NEXT`; this table is the longer form. Codes the orchestrator never sees: `agent_pane_busy` is retried inside `spawn.py` and comes back as `timeout` or `occupied`.


All JSON stdout lines are capped at 1024 bytes, including the newline. Overflow
adds top-level `detail_path` (the full JSON envelope) and `bytes_suppressed`
(full line bytes minus stdout bytes). Long strings become prefixes and large
collections become counts. Read the detail file only when those details are
needed; error codes and routine operational fields remain inline when they fit.
Per invocation, delivery re-sends at most once, only after a fresh `agent get`
says idle/ready. Recorded keyed answers may be replayed in later invocations.
A delivery confirmation never replaces the final report file.

Delivery reads the prior state before sending. `done` confirms delivery only
when the prior state was not `done`; an existing finished pane must reach
`working` or show a change away from `done` in a subsequent `agent get`.
An unchanged `done` returns `delivery_unconfirmed` after exactly one prompt.
If writing the overflow detail fails, stdout still carries the reduced
record, with `detail_path: null` and a short `detail_error`.

Spawn also refuses report/status collisions or existing finals as `report_in_use`.
Delivery with --resolve-key validates the question and commits its durable answer
before sending. `answer_record_failed` sends nothing; `answer_conflict` refuses
changed text on replay; `answer_not_found` refuses an unknown `--answer-id`.
Receipts are evidence only. Recovery uses the answer record even with zero
receipts. It first reads the report and status file; a finished worker advances
without a send. Only unfinished living work receives the latest answers, ordered
by per-question sequence, under the same ids. Replaying to a vanished worker
without a report is normalized as `WORKER_GONE`; the shared round recovery
policy records `died` if the counted retry is unspent, `exhausted` if spent. See multiwait.md.

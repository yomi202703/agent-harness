# Run-level waiting design

Status: owner-approved scope, implementation plan for lane/herdr-multiwait-1.
The governance decision units are the owner's integration work. Mechanical
rules below belong to scripts/_run_state.py, wait_any.py, spawn.py and deliver.py;
their command-level tests decide them. Caller handling and re-arm order remain prose.

## Evidence and decisions

Evidence ids refer to sections b–e of the supplied 20261005T132318-kunchen
study (Firstmate snapshot f470a01c098c), not new measurements:

1. One run waiter returns every visible event in a completed scan, including
   old unacked events. Reject aggregate shell wait and per-worker background
   bookkeeping: the supplied 13-worker incident hid completed work/questions.
   Queue-before-cursor follows f5bd1a740d69; batching follows 9931f81efcd9,
   without copying its 30-second coalescing latency.
2. Use flock on a permanent run-local wait.lock inode. Never unlink it or
   reclaim by PID. The OS releases ownership on death; concurrent reclaimers
   cannot both acquire it (0b11b105b888). A separate short state.lock permits
   acknowledgement/resolution while the waiter sleeps. A ledger.lock serializes
   allocation and ledger writes by spawn. All are local-filesystem advisory locks.
3. Events have monotonic seq and stable attempt-bound event_id. Ack only after
   handling, through the batch's last_seq, never through a later observed seq.
   Reject expiring event leases per PR #2065 / f9b9d43c360e. Default fresh calls
   replay all unacked events. For immediate successor re-arm, --after-seq is a
   presentation cutoff only: skip the batch currently being handled without
   acknowledging it. Restart omits that flag, so compaction replays everything.
   Without this explicit cutoff, immediate re-arm would repeatedly exit on the
   same unacked batch. It is not persisted suppression or an expiring lease.
4. Report (regular final file, as in the existing protocol) wins; still ingest
   simultaneous status lines and retain every question. Order report before
   status; any new status suppresses lower-priority pane/death/stall events for
   that worker in this scan. Death is terminal; stall, blocked and status are
   not. Unknown/backend errors become nonterminal diagnostic events; scan all
   workers even when one backend fails. Address pane_id when ledgered, avoiding
   recycled-name attempts.
5. Stall grace 10,000 ms and poll 500 ms are design defaults, not herdr
   measurements. Grace begins on observed settle, never delivery; it buffers
   transient turn boundaries but proves nothing about detached work (951f5cf2d5f7,
   96542a421cac, 1f2c9548f468). Surface once per episode; positive working or
   new status activity resets the episode. paused: <job> until <condition>
   suppresses suspicion until working, a later non-pause status, or the report
   (7788fa36195d). No mandatory model-authored heartbeat.
6. Keep wait_report.py's protocol_violation as the compatible single-worker
   diagnostic for briefs that exclude detached work. It does not set run-level
   terminal state; callers with background work choose wait_any even for one
   worker. Replace the old blanket background prohibition in current recipes.
7. Questions use attempt_id:slug, or an identity/epoch/byte-offset key per
   unkeyed line. Store all open questions independently of ack and terminal
   state (bb352e7b70c0, bf01a423efb8, db0280fe8a75). Answerer closes exactly the
   prevalidated question revision after confirmed delivery (6c206edd235e).
   Reject report-clears-questions: PR #5955 is unmerged, and the studied shortcut
   contradicts its brief. A newer same-key revision is not closed by an old answer.
8. Spawn allocates <run>/<worker>-<attempt uuid>/report.md if omitted. Report
   and status paths are canonicalized and checked against both channel paths
   of every uncleaned ledger entry and pre-existing final reports. Refuse before
   creating tabs/worktrees; fresh attempts never reuse auto paths. This is a
   local strengthening, not Firstmate's task-scoped allocation (study b5).
9. Preserve the 1024-byte stdout envelope: oversized batches live losslessly
   in unique immutable detail files, with explicit overflow/count/seq fields.
   Failure to write detail returns an error and leaves events unacked, never
   silently shortens a batch (58b52eeec186; fef37b95d9d5).
10. pending.py uses disk only (including advisory lock probing); no herdr or
    git subprocess. It lists active attempts, open questions, unacked events,
    waiter ownership and saved writer identity, including cleaned runs with
    unresolved work. Completion, answer delivery, review and cleanup stay separate.

## Files and formats

All state lives beside --created-file (one ledger per run). Existing ledgers
get deterministic legacy attempt ids from their entry identity, with no rewrite.

- ledger.json: existing fields plus created[].run_id, worker_id, attempt_id,
  report and status_file. Tab identity is recorded before start as before.
- wait.lock: stable flock inode; owner JSON {pid, started_at}; advisory ownership,
  not the stale JSON, determines whether a waiter is live. Never remove it.
- state.lock and ledger.lock: stable serialization inodes, also never removed.
- wait-state.json: version, run_id, last_seq, ack_seq, workers keyed by attempt;
  each worker carries terminal, byte cursor {identity: [dev, ino], epoch, offset}, paused,
  settled_since and stall episode; open_questions keyed by qualified question key.
- events.jsonl: one JSON event per line {seq,event_id,worker,attempt_id,kind,payload}.
  Complete records are immutable, seq increases across the entire run. Result,
  died and status ids are derived from attempt/episode or file epoch/byte offset.
- wait-journal.json: atomically published {state,events} transaction, fsynced
  before events append; recover by appending missing ids, fsync, atomically
  publishing state, then removing the journal. Cursor advancement therefore
  follows durable event logging. Only a torn, incomplete last log record can be
  truncated during recovery; no complete event is rewritten or removed.
- delivery-<uuid>.json: confirmed answer receipt with key and expected event_id;
  written before closure, supports a close-only retry without resending.
- detail-wait_any-<uuid>.json: full envelope, not overwritten by later batches.

Status is UTF-8 newline-delimited text, incrementally read in binary. Consume
complete lines only; leave partial trailing bytes for the next scan. fstat binds
reads to the opened inode. Replacement/shrink increments an epoch and restarts
at zero; old question records survive. Same-inode rewrite-and-regrow between
observations is outside the append-only worker protocol and cannot be detected
from size/identity alone. Report/status identity is enforced at allocation and
brief delivery; report content remains free-form Markdown, not a new schema.

## Failure modes and recovery

- Kill before journal: rescan unchanged cursors. Kill after journal, partial log,
  log fsync or state rename: replay journal idempotently before any new mutation.
- Disk full or malformed durable state: fail explicitly; do not acknowledge or
  guess lost state. pending can expose the pending journal without modifying it.
- A worker finishes while questions are open: terminal result is recorded, open
  questions remain visible in pending and wait batches even after event ack.
- Answer confirmed but closure fails: report delivery_ok/close_failed and receipt;
  close only with wait_any --close-key/--question-event; do not resend. A crash
  between external delivery confirmation and receipt publication cannot prove
  whether input arrived; inspect the pane before any resend. No exactly-once claim.
- Event while handling: successor scans above --after-seq; acking the old cutoff
  does not consume newer events. Fresh process recovers disk state without job ids.
- Pane backend timeout: bounded individual gets; errors do not terminate worker
  or prevent other workers' scan. No claim of 500 ms total scan latency across
  slow backends. Wait timeout bounds waiting, not a worker's assignment; one
  in-flight full scan may finish after the deadline.
- A paused job never finishes: waiter remains live until report, activity, death
  or caller timeout; the owner chooses inspection/cancellation. No auto cleanup.

## Validation

Use fake_herdr subprocess tests for full batches, handling interleaving, singleton
refusal/kill reclaim, fresh-process replay, cursor replacement/partial writes,
path collisions, stall-to-report, pause reset, exact-key closure, ack bounds,
report-plus-question, overflow and journal crash boundaries. Existing tests keep
single-worker compatibility. Acceptance is skillctl validate herdr-ops and the
whole script unittest suite, with receipts after the final lane commit, followed
only by farm integrate --check-only.

Recovery clarification: fresh wait_any calls immediately present open questions
even when their notification events were already acked; --after-seq only
suppresses that repeated presentation while a handling successor is armed.

Legacy standalone task delivery carries a deterministic report-bound identity;
report-only callers discover spawn identity from a nearby ledger. New recipes
pass --created-file explicitly, using the exact ledger attempt id.

Answer validation first reconciles complete new disk status spans under the
state lock, so pending-view questions can be answered before a waiter scan.
This flushes their durable event records before recording the resolution.

## Live-run repair: directory ownership (2026-10-05)

The owner supplied f-ah-20261005-153841 and f-ah-20261005-153842: after a
writer result was waited and acked, a second reviewer ledger in the same
directory got a different run_id and failed against the writer's wait state.
The generic NEXT incorrectly claimed that a herdr call had failed.

Choose one run identity per ledger directory, enforced by spawn before client
updates and rechecked under ledger.lock before any report directory, worktree
or tab allocation. A durable run-owner.json records run_id and the original
ledger path; this reservation persists even if worker creation fails. Reuse
that ledger to retry, or use another directory. A new empty ledger is durably
published before its owner reservation so even failed tab creation can retry. Ownership persists after ack
and cleanup. The same run_id may use another ledger path, but separate worker
sets should use separate directories: the wait state is still run-wide.

For legacy directories with no owner record, discover sibling JSON-format ledgers
by their run_id/created fields plus wait-state.json and wait-journal.json.
Spawning into the owning ledger adopts the directory without changing existing
state, events, cursors or lock inodes. Legacy discovery reads ledger.json,
*-ledger.json and *.ledger as authoritative ledgers. Other filenames get a
4096-byte header check for both run_id and created JSON keys before parsing;
unmarked or unreadable unrelated files are ignored. Legacy arbitrary filenames
with both keys beyond that header are outside discovery: use the selected
ledger to claim ownership first. New owner records cover all filenames.
A directory containing conflicting legacy identities refuses further spawn;
existing ledgers remain readable and the ledger owning the wait state still
replays and acks it. No automatic migration or deletion is authorized.

Reject per-ledger wait namespaces: migrating existing state and stable lock
inodes while a waiter or answer delivery is active risks splitting ownership
and losing replay guarantees. Reject wait-only refusal as the primary guard:
it discovers the mistake after creating and delivering work to a reviewer.
Keep wait-time run_identity_mismatch for already-existing conflicting ledgers;
validate before recovering any journal so the wrong ledger changes no durable
transaction files. Unsupported versions, corrupt files, filesystem failures
and scan/output persistence failures use local_state_failed; absent ledgers
use ledger_missing. Each code has its own NEXT; actual herdr call failures
retain error. Answer-key validation also separates identity and local state
failures from question_not_found.

The writer recipe now uses $RUN/reviewer/ledger.json, with its report still
at $RUN/review.md; all reviewer recovery and acknowledgement use that ledger.
Regression tests use fake herdr for spawn → writer result → wait → ack → second
spawn refusal, separate reviewer directory success, legacy adoption, arbitrary
new ledger filenames, wrong-ledger journal preservation and local error codes.


Round-2 failure classification: run_herdr tags launch/transport OSError as
HerdrCallError, still an OSError for compatible callers. Spawn and wait_any
catch that tag before local errors and emit error. Local errors after resource
creation carry tab_id, pane_id and saved writer identity in the envelope and
name the kept resources in NEXT, including when ledger publication failed.
Nothing is automatically closed or removed. run_identity_mismatch is a usage
refusal (exit 2) consistently in spawn, wait_any and deliver; local failures
and herdr failures exit 1. Regression tests inject failures only with fake
herdr and temporary local files; they never invoke the live service.


## Admission and git failure review repair (lane/herdr-waitany-3)

Marker-only discovery is a hint: skip full-read/UTF-8/JSON failures and JSON
with a non-ledger shape (anything other than an object carrying run_id and a
created list). A brief quoting both keys, including task.txt from the live
spawn refusal, cannot reserve a directory. A valid marker-discovered ledger
still contributes its identity and refuses conflicting spawns. The selected
ledger and authoritative ledger names remain strict, including wrong shapes;
run-owner.json and durable wait files remain authoritative. Admission read,
parse, shape and owner-publication errors name the offending path. These
predicates and error envelopes are enforced by _run_state.py and spawn.py tests.

Use the existing git_failed code for git subprocess launch OSError as well as
checked nonzero exits. _worktree.git labels at the backend boundary, including
check=False probes; spawn's reader probes and worktrees.py list/close therefore
share the label and repository-focused NEXT. Local run file errors retain
local_state_failed and herdr calls retain error. prepare_writer attaches its
captured worktree identity to a subsequent git failure; spawn includes the
kept writer, tab and pane facts in its envelope and NEXT. No failure removes
resources. Tests inject git launch failures before allocation, after a writer
cut, and in worktrees list/close, using temporary files and fake herdr only.

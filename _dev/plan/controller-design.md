# Controller: row state machine, event policy, budgets, records, ready list

Status: design for row t-ah-20261006-162130 under d-ah-20261006-162027, written before any code; the first cut is
t-ah-20261006-162134 (harness/farm/controller.py). Records choices only. A point an existing unit settles is cited,
not restated; a choice no unit settles is marked **O<n>** and listed for the owner in the last section.

## 1. Frame

The controller is a script (d-ah-20261006-162027). It claims an executable row (d-ah-20261006-162029), drives
rounds through herdr-ops `round.py`, and keeps no state that cannot be rebuilt from disk. A round is the
reviewer-fixes loop: a writer in round 1 only, a fixing reviewer from round 2, and a read-only outside check
whose validated envelope (`review_summary.py`) decides the round (d-ah-20261010-161500, d-ah-20261013-124703).
Authority is fixed: the owner lands, approves irreversible acts and decides a `left_behind` recurrence
(d-ah-20261006-150646, d-ah-20261010-130955; first `left_behind` per d-ah-20261010-161500 R5); the controller adds
only its three escalations: a row that cannot start, a row `exhausted` after K rounds, a state it cannot recover.

## 2. Row state machine

| state | meaning | leaves to |
| --- | --- | --- |
| `pending` | open executable row on main, not claimed | `claimed` when eligible (work-packet S4: open, admitted decision, every `depends_on` landed); `waiting-dependency` otherwise |
| `waiting-dependency` | a `depends_on` row is not landed on main | `pending` when it lands; `blocked-authority` on a cycle |
| `claimed` | claim file written atomically (temp + rename, refused if present) | `writing` once `open_lane.py` anchors the generated contract; `waiting-collision` on a collision refusal; `blocked-authority` (cannot start) on any other refusal, e.g. red_at_base or an ungeneratable contract |
| `waiting-collision` | `open_lane.py` refused on a live lane's paths | `claimed` (retry open) when a lane ref under `refs/heads/lane/` closes or lands; a blocking lane in `ready@sha` is listed as a merge event (d-ah-20261006-162028), not a failure |
| `writing` | round 1: writer, then fixing reviewer, on the lane branch | `precheck` on a valid report, clean worktree and recorded head |
| `revision` | round n >= 2: fixing reviewer handed the open items (d-ah-20261013-124703) | `precheck`, as `writing` |
| `precheck` | the row's `done` run on the head, typed outcome (verification-cost V2, V3) | `reviewing` on passed; red output becomes an open item and the round ends not approved; error is machinery (section 3) |
| `reviewing` | outside check on the same head; envelope read through `review_summary.py` | `ready@sha` on approve with `integrate.sh --check-only` 0; `revision` on changes-needed or blocking while rounds < K; `exhausted` at K; `blocked-authority` on `needs_decision` or `left_behind` |
| `ready@sha` | ready against main M (d-ah-20261006-162028); no clock | `validating` only on the owner's landing word; listed as stale when main has moved (integrate exit 3) |
| `validating` | `integrate.sh` builds and checks the merge candidate under the lock | `landed` on exit 0; stays on exit 4 (lock held, retried, nothing spent); `revision` on exit 5 with the candidate output as an open item, counted as a round |
| `landed` | main carries the candidate | terminal; row marked done on main (work-packet S9), `close_lane.py` |
| `transient-failure` | a step failed for a reason outside the row (section 3) | the interrupted state on a retry; `blocked-authority` (cannot recover) when the transient budget is spent |
| `blocked-authority` | a judgement the script cannot make; holder is the session or the owner per the Authority tiers | the interrupted state when the answer is recorded; the answer starts a new round and rewrites nothing (grill-run v2 design, "An owner answer starts a new round") |
| `exhausted` | K substantive rounds without approval | owner: another K rounds, a split, or `abandoned` |
| `abandoned` | owner's word only; `close_lane.py --abandon` | terminal |

A field-less row is never claimed; it waits for the planner (d-ah-20261006-162029), not the owner.
`abandoned` and `blocked-authority` are reachable from every non-terminal state.

## 3. Event policy for outcomes that never reach a reviewer

Timeouts are detection only: a deadline passing kills nothing and decides nothing. It triggers a liveness probe
(`agent get`, `pane process-info`, the run ledger; herdr-ops model.md §2), and the probe's finding decides, as
`wait_any.py`'s nonterminal `stalled_suspect` already does. Worker failures are classified by `_worker_failure.py`.

| event | detected by | policy | budget |
| --- | --- | --- | --- |
| writer dies without report | probe finds the pane gone (WORKER_GONE) | keep the branch's commits; dirty tree handled as below; spawn a fresh worker for the same round, brief naming the dead attempt's record | 1 transient |
| timeout | deadline passes | probe: working, append a stall record and keep waiting; gone, as died; idle with no report held (`protocol_violation`), close only the tab this run created (`cleanup.py`) and treat as died | none for the deadline itself |
| dirty worktree | `git status` after a worker ends | save `git diff` and the untracked list into the attempt record, then restore the tracked paths to the head, so no unreviewed and uncommitted change is carried or lost (**O4**) | 1 transient |
| malformed report or envelope | work-packet T5 check; `review_summary.py` refusal | a retryable failure of the whole step attempt (d-ah-20261007-180152); an exception inside the controller's own completion machinery stops at once and spends no round (d-ah-20261010-113044) | 1 transient |
| flaky acceptance | precheck outcomes disagree on one tree | re-run once; two reds is a substantive red; red then passed is flaky: recorded, not green; a second flake of the same command is cannot-recover; a V2 `timeout` outcome is treated as one flake | 1 transient |
| vendor unavailable | spawn or delivery TRANSIENT codes; chatgpt-app unavailable | wait with backoff on a cheap probe, never a spawn; never swap the reviewer to the same family as the writer (d-ah-20261006-162029); escalate after a wall-clock bound (**O3**) | none |
| controller crash | restart | rebuild from the claim file, the attempt records and the herdr run ledger (`pending.py`); a recorded worker that is live or unprobed is waited on (`wait_any.py` replay), never replaced; an attempt record is written before each spawn so a spawn without a record cannot occur | none |
| branch moved | the lane head differs from the head recorded after the last step, by a commit no recorded worker made | freeze the row: no reset, no adoption; `blocked-authority` (cannot recover). Main moving is not this event: it only makes `ready@M` stale (d-ah-20261006-162028) | none |

## 4. Budgets

Two counters, never mixed. **Substantive rounds, K = 3** (d-ah-20261006-162027): one per outside-check verdict
other than approve, per precheck red, and per `validating` exit 5. **Transient retries**: one per step per round,
as `round.py --retry` and d-ah-20261007-130600 keep one retry for a failure, death or timeout; a second
transient failure in the same step is cannot-recover. Deadline passes, vendor waits, lock waits and collision
waits spend neither. **O1**, **O2**.

## 5. Per-attempt records

Until `refs/farm/control` exists (d-ah-20261006-173813; t-ah-20261006-173947, t-ah-20261006-173948), state lives
outside every worktree at `~/.local/state/farm-controller/<row-id>/` (**O5**): `claim.json` (row id, lane, round,
attempt, worker identity, controller pid and start), an append-only `events.jsonl` of state transitions, and one
directory per attempt, `r<round>-<step>-a<n>/`, written atomically, never edited, holding:

- row id, lane, round, step (writer, fixing-reviewer, precheck, outside-check, validate), attempt; both budget
  counters before and after;
- work packet hash and brief path (work-packet T1), and the paths of every earlier attempt report given in it;
- worker identity: vendor, model pin, herdr run and ledger path, tab and pane id, start and end times;
- base sha, head before and after, the commits made, and the dirty-tree patch when one was saved;
- the report path and its validation result; the envelope verbatim, with finding ids, `same_theme_as` labels and
  the open items handed on;
- every acceptance run: argv, tree id, typed outcome, duration, log path (verification-cost V1);
- every liveness probe with its finding, the normalized `failure_event`, the stop cause and the next state.

A row exhausted after three rounds is then read from disk alone: which items each round carried, which closed,
which returned and with what label, and whether a round repeated an approach an earlier record shows reverted
(the retrigger of d-ah-20261006-162027).

## 6. Owner-facing ready list

One file, `ready.md` beside the row directories, rewritten after every transition and printed by one command.
Section 1, ready to land: per lane, row id, lane, head sha, the main M it is certified against, stale or current,
the envelope and receipt paths, and what it blocks (rows in `waiting-collision` on its paths, rows in
`waiting-dependency` on it); ordered by rows blocked, then `p`, then id. Section 2, waiting on the owner:
`blocked-authority` rows held by the owner with the question and its key, and `exhausted` rows with their
record path. Rows held by the session do not appear. Nothing else reaches the owner (d-ah-20261006-162027).

## 7. Open points for the owner

- **O1.** K = 3 (d-ah-20261006-162027) against "no round cap" in d-ah-20261007-130600 and d-ah-20261010-161500 R8,
  restated by d-ah-20261013-124703; no relation supersedes either. This design keeps K = 3, since it is the only
  unit governing the controller, and `exhausted` reaches the owner rather than stopping work silently.
- **O2.** Whether a row needs a total transient ceiling across rounds beyond one retry per step per round.
- **O3.** The wall-clock bound after which an unavailable vendor goes to the owner; none exists today.
- **O4.** Whether restoring tracked paths after saving the patch counts as an irreversible act.
- **O5.** The state directory until the control ref exists, and moving claims and events there once it does.
- **O6.** The first `left_behind` goes to the orchestrator (d-ah-20261010-161500 R5), which for a herdr-ops round is
  the session; that adds a third role to the two d-ah-20261006-162027 leaves the session. This design routes it to
  the session as `blocked-authority`, and the second `left_behind` on the same item to the owner.
- **O7.** Whether a `validating` exit 5 spends a substantive round, as chosen here, or is counted apart.

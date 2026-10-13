# Controller: row state machine, event policy, budgets, records, ready list

Status: pre-code design for t-ah-20261006-162130 / d-ah-20261006-162027; first cut t-ah-20261006-162134,
`harness/farm/controller.py`. Settled rules are cited; proposals and unresolved choices are **O<n>** in §7.

## 1. Frame

The script claims executable rows (d-ah-20261006-162029) and reconstructs state from disk. Target: reviewer-fixes
R1–R7 amended by d-ah-20261013-124703 (writer only round 1). Current `skills/herdr-ops/scripts/round.py` still
runs writer/read-only reviewer each round; this target awaits rollout. Authority: d-ah-20261006-150646,
d-ah-20261010-130955, amended for first `left_behind` by d-ah-20261010-161500 R5 (**O6**). Controller escalations
add only cannot-start, exhausted-at-K and cannot-recover (d-ah-20261006-162027); landing/irreversible acts stay owner-only.

## 2. Row state machine

| state | meaning | leaves to |
| --- | --- | --- |
| `pending` | open executable row on main, not claimed | `claimed` when eligible (work-packet S4); unmet dependencies → `waiting-dependency`, occupied paths → `waiting-collision` |
| `waiting-dependency` | a `depends_on` row is not landed on main | `pending` when it lands; `blocked-authority` on a cycle |
| `claimed` | under the scheduler lock, refuse an existing claim, then publish it (work-packet S1) | `writing` once `open_lane.py` anchors the generated contract; `waiting-collision` on collision/capacity refusal; `blocked-authority` (cannot start) on other refusals, e.g. red_at_base or ungeneratable contract |
| `waiting-collision` | paths/capacity occupied or open refused | `pending` if unclaimed, else `claimed` to retry when capacity/path reservation clears; blocking ready lane is a merge event (d-ah-20261006-162028) |
| `writing` | round 1: writer, then fixing reviewer, on the lane branch | `precheck` on a valid report, clean worktree and recorded head |
| `revision` | round n >= 2: fixing reviewer handed the open items (d-ah-20261013-124703) | `precheck`, as `writing` |
| `precheck` | row's `acceptance` (formerly `done`) on recorded head; verification-cost V2, V3 | `reviewing` on passed; substantive red/absent becomes an open item: charge once, then `revision` below K or `exhausted` at K; machinery follows §3 |
| `reviewing` | outside check on that head; envelope via `review_summary.py` | R6 satisfied: `integrate.sh --check-only` 0 → current `ready@sha`, 3 → stale `ready@sha`; findings/open items → charge once, `revision` below K or `exhausted` at K; authority questions/`left_behind` → `blocked-authority` |
| `ready@sha` | ready against main M (d-ah-20261006-162028); no clock | `validating` only on the owner's landing word; listed as stale when main has moved (integrate exit 3) |
| `validating` | owner-authorized `integrate.sh` checks candidate under the lock | `landed` on exit 0; stays on exit 4 (lock wait, nothing spent); exit 5: classify by §4 before any spend; substantive → `revision` below K or `exhausted` at K (**O7**), infrastructure → `transient-failure`, ambiguous → `blocked-authority`; exit 1/unknown: freeze for reconciliation |
| `landed` | main carries the candidate | terminal; row marked done on main (work-packet S9), `close_lane.py` |
| `transient-failure` | a step failed for a reason outside the row (section 3) | the interrupted state on a retry; `blocked-authority` (cannot recover) when the transient budget is spent |
| `blocked-authority` | script cannot decide; session/owner holder per Authority tiers | recorded answer resumes the interrupted state; if work must change, a new round carries it without rewriting history or resetting budgets (grill-run v2 §6); landing needs authorization for the chosen SHA |
| `exhausted` | K substantive rounds without approval | owner: another K rounds, a split, or `abandoned` |
| `abandoned` | owner's word only; `close_lane.py --abandon` | terminal |

Field-less rows wait for the planner (162029). Owner abandonment and authority stops are reachable from any nonterminal state.
Ready requires R6 on **one unchanged commit, clean worktree**: completed outside check, no findings, passed
acceptance, no open items (reviewer-unfixed included). List exit 3 stale immediately when main moved before approval.
Gate refusals/uncertain landing → `blocked-authority`; reconcile main/receipts before retry.

## 3. Event policy for outcomes that never reach a reviewer

Timeouts are detection only: probe (`agent get`, `pane process-info`, ledger; herdr-ops model.md §2), never kill
or replace on elapsed time. `wait_any.py` supplies `stalled_suspect`; `_worker_failure.py` classifies failures.
Recoverable events → `transient-failure`; machinery stops/unrecoverable events → `blocked-authority`. **O8**.

| event | detected by | policy | budget |
| --- | --- | --- | --- |
| writer dies without report | pane gone (WORKER_GONE), report/status rechecked | preserve commits; handle dirt below; retire only run-owned tabs (`cleanup.py`); same-round replacement receives prior records | 1 transient |
| timeout | deadline passes | working/unprobed: keep waiting; gone: death policy; idle alone: `stalled_suspect`, inspect report/status/questions; replace only on confirmed failure, never elapsed time alone | none for deadline |
| dirty worktree | status after worker ends | archive index and worktree separately (`git diff --cached --binary HEAD`, `git diff --binary`), status, untracked bytes/modes; verify archive before any restore of either layer; hold `blocked-authority` pending **O4**, then recover same step | 1 transient on retry |
| malformed report or envelope | work-packet T5; `review_summary.py` | retry whole worker-report step, including validation (d-ah-20261007-180152); outside check incomplete/unreadable: stop immediately, no retry-as-approval (R6); controller completion exception: same stop (d-ah-20261010-113044) | 1 transient for worker report; none for machinery stop |
| flaky acceptance | same tree/command/environment disagree | bypass cached result for one diagnostic rerun (V1); consistent reds → §2 substantive red; disagreement or V2 timeout → `transient-failure`, never green; if its retry is spent → cannot-recover | 1 transient |
| vendor unavailable | spawn/delivery TRANSIENT; chatgpt-app unavailable | cheap probe/backoff, no replacement spawn; preserve R2's outside-check order and writer/fixing-reviewer family split (162029); escalate at wall-clock bound (**O3**) | none |
| controller crash | restart acquires controller lock | reconcile spawn intent, ledger (`pending.py`), report/status and replayed `wait_any.py` events; wait on live/unprobed workers, including ledger entries absent from controller completion records; ambiguous spawn → `blocked-authority`, never blindly respawn | none for reconciliation |
| branch moved | the lane head differs from the head recorded after the last step, by a commit no recorded worker made | freeze the row: no reset, no adoption; `blocked-authority` (cannot recover). Main moving is not this event: it only makes `ready@M` stale (d-ah-20261006-162028) | none |

## 4. Budgets

Separate counters: **K = 3** (162027), charge each unapproved round once (outside findings, reviewer-unfixed,
precheck red/absent). Exit 5 alone never spends K: `integrate.py`'s `build_candidate`, `run_acceptance` and
`remove_checkout` share it (`integrate.sh` forwards it). Inspect stdout/stderr and the candidate receipt, if created.
Proven candidate defects (merge conflict, unsupported entry, acceptance-induced mutation, typed red/absent on an
intact candidate) → substantive open item and one candidate-failure cycle charge (**O7**); checkout setup/cleanup
failures or command/environment errors → `transient-failure`, reconcile owned scratch before same-step retry;
missing/mixed/ambiguous evidence → `blocked-authority`, no spend. **Transient**: propose one retry/step/round
(**O2**); `round.py --retry` remains once per whole round, never multiplied. Second failure → cannot-recover.
§2's K guard and durable spend ids prevent double charges on replay. Deadline/vendor/lock/collision waits spend
neither. Round/check order persists (R7); only recorded owner grant resets counters (**O1**).

## 5. Per-attempt records

Until `refs/farm/control` (d-ah-20261006-173813; rows 173947/173948), use external
`~/.local/state/farm-controller/<row-id>/` (**O5**). Serialized scheduler/controller locks and claims prevent
duplicates (work-packet S1, S10). Persist claim in append-only `events.jsonl` before lane/spawn; `claim.json` is a checkpoint.
In each `r<round>-<step>-a<n>/`: immutable atomic **intent.json before spawn** (identity/start, ledger/name,
packet/brief, input head, counters before); immutable bindings/probes; atomic **completion.json after step**
(end, output head, result, counters after). Missing completion means unfinished, not unspawned. Link intent/spend ids; retain:

- row/lane/round/step/attempt, budgets before/after; packet hash, brief and all prior report paths (work-packet T1);
- vendor/model pin, herdr run/ledger, tab/pane, start/end;
- base/main/head/tree ids, fix commits, staged/unstaged patches and untracked archive;
- report/validation, verbatim envelope, finding ids/`same_theme_as` labels, open items handed on;
- acceptance argv/environment/tree, typed outcome, duration/log (V1); integration argv/exit/stdout/stderr/receipt, classification evidence;
- probes, normalized `failure_event`, stop/next state, keyed answers and approach changes (R7).

Disk alone explains three spent rounds: carried/closed/returned items and labels, failed checks, fix commits,
approach changes/reversions, retries and every spend (162027 retrigger; reviewer-fixes R7).

## 6. Owner-facing ready list

Derived `ready.md` beside row directories, atomically rebuilt after every transition/restart and printed by one command.
Section 1, ready to land: per lane, row id, lane, head sha, the main M it is certified against, stale or current,
the envelope and receipt paths, and what it blocks (rows in `waiting-collision` on its paths, rows in
`waiting-dependency` on it); ordered by rows blocked, then `p`, then id. Section 2, waiting on the owner:
`blocked-authority` rows held by the owner with the question and its key, and `exhausted` rows with their
record path. Rows held by the session do not appear. Nothing else reaches the owner (d-ah-20261006-162027).

## 7. Open points for the owner

- **O1.** Controller K = 3 (162027) versus no cap (d-ah-20261007-130600, 161500 R8, 124703): no relation resolves
  their controller scope. Retain this row's K proposal and owner exhaustion escalation pending resolution.
- **O2.** Per-step retry budgets versus `round.py`'s existing per-round retry; whether a row also needs a total ceiling.
- **O3.** The wall-clock bound after which an unavailable vendor goes to the owner; none exists today.
- **O4.** Authority to restore index/worktree after verified archival; until settled, freeze and retain originals.
- **O5.** Proposed state directory/record layout; migration to control-ref events when built (173947/173948).
- **O6.** The first `left_behind` goes to the orchestrator (d-ah-20261010-161500 R5), which for a herdr-ops round is
  the session; that adds a third role to the two d-ah-20261006-162027 leaves the session. This design routes it to
  the session as `blocked-authority`, and the second `left_behind` on the same item to the owner.
- **O7.** Whether a proven substantive candidate failure spends K as proposed in §4 or is counted apart; infrastructure exit 5 never spends K.
- **O8.** Proposed §3 recovery choices beyond cited rules (flaky checks, vendor backoff, ambiguous spawn); §6 ranking.

# grill-run v2: design

Status: accepted with d-ah-20261007-021526, 2026-10-07. Written by session
projects-de from the owner's rulings in the shown chatgpt-app conversations 6ac50af1, 6ac51728 and 6ac528c2. It replaces
`_dev/plan/grill-run/plan.md` (Draft 3, accepted 2026-10-05).

## 1. What

One command, `run.py <unit id>`, takes an admitted decision unit and works the TODO rows that name it, on one
branch, until the branch is ready for the owner to land:

1. Work rows until no row is operable.
2. Run the six seats, one at a time, once each. Their findings become rows, which are worked.
3. Run a final sweep of all six seats over the finished branch. If it produces rows, work them and sweep again.
4. Stop at `READY_TO_LAND`, or earlier at a state that needs the owner.

The owner is needed only for landing the branch, an irreversible act, and a decision the unit does not make.

Owner's words:
- 2026-10-06: 「これっていわゆるkunchenのnomistakesやgn~~みたいなもんでspecやplanを元に走り続けるみたいな仕様なんだよ.」
- 2026-10-06: 「何度agent立てても同じ指摘が部分的にあるんだったらそりゃ冗長でしょ?」
- 2026-10-06: 「そのbranchで継続作業させたら良いのでは？同じ作業の引き継ぎ役はずっと同じbranch上で良いじゃん。」
- 2026-10-07: 「1branch上で作業が無くなるまでやったあと、seatsを回すで良い気もしますね. 1回というよりも1席ずつ、の方が良いと思います.」
- 2026-10-07: 「3でoK」 (the round cap; replaced by no cap, d-ah-20261007-130600)
- 2026-10-07: 「reviewerと作業者はtodo decisiondrivenで会話するなら制限なんてなくね？todoみるんだから全部1回目だろ.」
- 2026-10-07: 「操作不可能なtodoがなくなったら、だ.」, and 「OKどちらも.」 to a script deciding operability
- 2026-10-07: 「あとseatsに裸agentがまだ入っていないな... chatgptも入っていない.」
- 2026-10-07: 「unitをかく→unitに紐づいたtodoをみる→agentにはそのtodoの存在だけ知らせる」, then 「ok」
- 2026-10-07: 「todoの件数自体,別になんだろう。制限を設ける必要はない気がします。」
- 2026-10-07: 「解決したtodoはagent自身が削除するのではなく、status?だっけそれを変更して変更したら解決済みとして元decisionに機械的に反映されるのが良いんじゃないのか？appendをtodo.json自体におくのはちょっとおかしい」
- 2026-10-07: 「doneとするagentはreviewerのみに限定する、とかか？」, then 「oK.」 to the reviewer declaring and the script applying, and to renaming the row's `done` command
- 2026-10-07: 「6つの seats は固定でいいように見える. seatsの全体flowは1回目でやり切るでいいように見える. final sweepでtodoが出た場合は 確かに。またそれを解決するagentを呼ぶ必要があるからやり直しだ.」
- 2026-10-07: 「red-firstだが、そんなにtodoって失敗ルールがあるのかな・・・？」, 「もう一度だけ同じ seat に確認させるは果たして必要なのか？」, 「samethemeasはseatsでも入れるべきだろう.」
- 2026-10-07: 「「branch 上の作業完了」と「現在の main に merge 可能」は別概念ってのは納得できないが.」
- 2026-10-07: 「賛成.」 to four statuses with operability derived
- 2026-10-07: 「私はunit1つにphase1~4を書いてtodoは1つにする,だと思ってたわ.」, then the one-row rule
  (d-ah-20261007-022107); 「ラウンド 60 分、acceptance 10 分、seat 30 分、ChatGPT 20 分という案でよい.」
  (d-ah-20261007-022108); 「lane grill-run-p0q: 取り込まずに閉じる.」
- 2026-10-07 (6ac528c2): 「1 A」 (an `acceptance` failure after ok spends the round), and on `p` / `owned_paths`:
  「一度このsystemを作ったあとにtodoの棚卸しをやるphaseを設ける必要がありそうだ、でもそれ以降は既存状態で問題ないだろう.」
- 2026-10-07 (6ac5fe12): 「OK」 to revising the design before phase 3 round 3: one queue baseline, one spawning
  function, an owner answer as a new round (d-ah-20261007-171737)

## 2. Why v1 is replaced

v1 spent fourteen audit rounds on Phase 0 of eight, under a five-to-seven seat panel over every commit. Rounds 5 to
11 returned 50 to 76 findings each; round 14 found CommonMark corner cases; one stuck seat stalled a round behind
the panel barrier. no-mistakes issue 683 records the same failure: 27 re-reviews in 8.2 hours.

## 3. The decision and its rows

- **The unit** says what is built. It is admitted after the owner-visible chatgpt-app review and is never edited.
  Its seats run under the owner's standing word in its text (d-ah-20261005-190321).
- **A row** is the current state of one piece of work, not a record. It carries `id`, `decision`, `body`, `p`,
  `owned_paths`, `status`, optionally `acceptance`, `depends_on` and `origin`, and, while it waits, `reason`.
- **Immutable once on main:** `id`, `decision`, `body`, `p`, `owned_paths`, `acceptance`. A changed task is a new row;
  an order or prerequisite found during a run is a new row and `depends_on`, and a scope the row cannot hold is a new
  row if the unit derives it, else `waiting_owner`. The one exception is the inventory at adoption (section 9).
- **Changed only by `run.py`:** `status`, `reason`, `depends_on`, and new rows. A worker's or reviewer's commit that
  touches the queue fails that round: the row does not complete.
- **The queue guard** (d-ah-20261007-171737) is two checks and nothing else. A writer or reviewer commit is refused
  when the round's commit range touches `docs/TODO.jsonl`, read from the diff, not inferred from who wrote. And
  before each queue write `run.py` checks the file against the hash of the queue as it last committed it; that hash
  changes only when `run.py` commits a queue write. Nothing re-reads the current file into the baseline, an owner
  wait and an owner answer included.
- **`status`** is one of four:

  | status | meaning |
  |---|---|
  | `open` | normal; workable now or once its dependencies are done |
  | `waiting_owner` | needs the owner's answer; `reason` holds the question |
  | `blocked` | cannot move for a structural cause (a cycle, an unknown id); `reason` says which |
  | `done` | the reviewer said ok and `acceptance`, if any, passed |

  Nothing else is persisted. Which row is being worked is runtime state, not a status.
- **`acceptance`** is an optional command, the row's machine check (formerly `done`). A row without one completes on
  the reviewer's ok alone. There is no red-first rule.
- **`p`** orders only, lowest first, ties in file order; a row is ranked by the lowest `p` of itself and the rows waiting on it, computed at selection and never written.
- **One row at admission.** A unit is admitted with exactly one row naming it: build what the unit and this design
  state. Phases and their order stay in the design, where the worker reads them. Every further row is added by the run
  (d-ah-20261007-022107).
- **Added rows.** A prerequisite found mid-run becomes a new row at `p` 1, and the row that needed it gains
  `depends_on`. A seat finding becomes a row only through the derivability verdict (section 7). There is no cap;
  each added row carries `origin` (the row or seat it came from) and the final report counts rows per origin.
- **The unit's state is derived**, never written into the unit: a script reads the rows that name it.

## 4. One branch per unit

- The run works on one farm lane, `lane/unit-<unit id>`. Its owned paths are the union of its rows' `owned_paths`;
  its acceptance is the rows' `acceptance` commands.
- Rows are committed on that branch in turn, and `run.py` commits each status change there too. Nothing lands on
  main inside the run; the owner lands the branch with `integrate.sh`.

## 5. The state machine

`inspect_unit` is a script. A row is **operable** when its status is `open`, every `depends_on` row is `done`, and
no live process is working it. It then derives one unit state, first match wins:

| # | state | condition | action | exit |
|---|---|---|---|---|
| 1 | `BUSY` | another live run holds the unit's lock | stop | 20 |
| 2 | `RUNNABLE` | some row is operable | work the lowest-`p` operable row (section 6) | - |
| 3 | `NEEDS_SEATS` | no row operable, no row `blocked`, and a seat sequence is due: the first pass while unfinished, or a final sweep once every row is `done` and no final sweep has finished on the current head | run the next seat (section 7) | - |
| 4 | `WAITING_OWNER` | some row is `waiting_owner` | stop; list every question and every blocked row | 21 |
| 5 | `BLOCKED` | some row is `blocked`, or open rows wait on nothing that can move | stop as an error | 22 |
| 6 | `READY_TO_LAND` | every row `done`, the last final sweep produced nothing on the current head, every `acceptance` passes on the head, and `integrate.sh --check-only` passes against the current main | stop; the owner lands | 0 |
| 7 | `BLOCKED` | anything else | an `inspect_unit` gap, reported as such | 22 |

Rows in `waiting_owner` do not stop the first pass in state 3: the seats run while the owner answers. A final sweep needs every row `done`. An owner answer is recorded in the
row's `reason` with the owner's words, and `run.py` sets the row back to `open`.

`run.py` enters `waiting_owner` only when no writer, reviewer or `acceptance` child of the unit is alive. Seats run
in their own scope beside it (d-ah-20261007-171737).

**Timeouts.** A writer or reviewer round, an `acceptance` command, a seat and a chatgpt-app call each have a
deadline. A step past it is retried once; a second timeout sets the row (or, for a seat, a new row naming the seat)
to `waiting_owner`. A timeout spends no round.

**Children** (d-ah-20261007-171737). One function is the only place `run.py` and its adapters start a child. It
starts the child in a new process group, waits with that step's own deadline, and kills and reaps the whole group in a
`finally` before it returns. A herdr worker is owned through a ledger the same function creates before anything is
spawned and cleans up in the same `finally`. A record of what ran is for audit, never for deciding what to kill.

**Retries** (d-ah-20261007-180152). The retry function takes one argument, a callable that performs one whole attempt
of a step, and calls it again on a retryable failure; it knows nothing of launching, reading, parsing or validating.
Each step (deriving a row's fields, writer, reviewer, `acceptance`, a seat, a chatgpt-app call) supplies that callable,
and what it returns is the step's accepted final value: every check of the step's output, a later normalisation or
cross-field check included, runs inside it. No check of a step's output runs after the retry function returns, so a
malformed or invalid output is a retryable failure like a crash.

## 6. Working one row

Nobody writes a brief. `round.py` takes the row id and builds the worker's and the reviewer's prompt from it: the row
id, where the queue and the units live, the report protocol and, from round 2, every earlier round's findings for
that row. A worker that cannot tell what to build from the row and its unit answers `needs_decision`.

```
loop:                                                   # no round cap (d-ah-20261007-130600)
    r = round.py(lane, unit, row, earlier findings)     # writer -> reviewer of the other model family
    worker failed, died or timed out: retry once without spending the round; then waiting_owner
    needs_decision: waiting_owner with the question; the answer starts a new round (below)
    reviewer ok, acceptance (if any) passes, the queue untouched: status done
    reviewer ok but acceptance fails: round not ok; the output is a finding for the next round
    a finding marked same_theme_as an earlier one: waiting_owner "repeat"
```

What ends the loop without a cap (d-ah-20261007-130600):

- The writer's unit of work is the invariant a finding violates, closed at every sibling site in the changed area,
  not only the line the finding cites.
- The reviewer reports a defect class once, anchored at one site and listing every sibling site, and labels a
  follow-on of an earlier fix round, saying whether that fix introduced, left behind or moved the defect.
- A fix round whose own code introduced defects beyond what the finding needed is reverted to the minimal fix.

- **An owner answer starts a new round** (d-ah-20261007-171737). It never resets or reuses an exhausted or stopped
  round: the answer is appended to the row's `reason`, and a new round directory starts whose prompt carries the
  earlier findings and the answer. Earlier round records are not changed. This round spends nothing.
- **Who decides done.** The worker reports; only the reviewer declares a row complete; `run.py` applies it.
- **same_theme_as** means an earlier finding's defect is still there after a fix was made for it, not a finding in
  the same area. One recurrence sets `waiting_owner`.
- `changes-needed` and `blocking` lead to the same next round. There is no plateau rule.

## 7. Seats

Six seats, fixed, in this order, each run once on the head at its start, recording that head:

1. `subject` / `mutation-gap`: a mutation the acceptance checks fail to catch.
2. `verifier`: an attack on the acceptance checks themselves.
3. `contract`: the unit's stated rules against the code.
4. `composition`: the rows together.
5. A naked agent: web search and read-only APIs, no tree. It receives the unit text and a change description
   `run.py` writes from the diff.
6. ChatGPT through chatgpt-app, as a new conversation, given the same two texts.

- **Findings.** Every seat finding goes to a derivability reviewer other than the seat: a fix the unit derives becomes
  a row; anything else becomes a `waiting_owner` row holding the question. Seats 5 and 6 findings are normalised to
  `claim`, `evidence`, `affected_scope`, `proposed_action` first.
- **same_theme_as across seats.** A finding matching an open row is linked to that row and creates nothing. A finding
  matching a row already `done` is the defect returning after its fix: the row made for it starts as
  `waiting_owner`.
- **One pass.** A seat runs once in the sequence; whether its findings were fixed is seen by the reviewer, the later
  seats and the final sweep.
- **Holes.** A hole is retried once; a second is a `waiting_owner` row naming the seat.
- **Final sweep.** Once every row is `done`, all six seats run again in order on the head. If the sweep produces rows,
  they are worked and the final sweep runs again. There is no cap on sweeps; a returning defect stops the loop
  through same_theme_as.

## 8. What v1 keeps and drops

| v1 element | v2 |
|---|---|
| plan.md checked by `check_plan.py` | the decision unit and its review receipt |
| per-commit seat panel, generation records, `check_generation.py` | dropped; six seats once each, then final sweeps |
| outside eyes, retired from the seats skill 2026-10-06 | back as seats 5 and 6, findings sorted by a reviewer |
| completion records, removal of finished rows | dropped; `status` on the row |
| sealed check written before the worker, red first | `acceptance`, optional, no red-first rule |
| hole retries across runtimes | one retry, then `waiting_owner` |
| plateau rule | dropped |
| farm lane and `integrate.sh` | kept: one lane per unit, `--check-only` against current main before `READY_TO_LAND` |
| explanation before acceptance | kept: the `READY_TO_LAND` report in plain Japanese, with added-row counts per origin |

## 9. Phases

1. **The queue.** `check_todo.py` and `new_todo.py`: `status` (the four values; existing rows `open`), `acceptance`
   replacing `done` (a one-time rename of every row, the only edit to rows already on main), `reason`, `origin`,
   status and `depends_on` writable only through a script; `run_todo_done.py` sets `status: done` instead of
   removing the row. The receipt and superseded checks of d-ah-20261006-210203 landing 2 stay.
2. **round.py.** Takes the row id instead of `--task-file`; worker names unique per lane
   (f-ah-20261007-011922); an answer delivered with `--resolve-key` is recorded even when the delivery check reports
   unconfirmed (f-ah-20261007-015237); the two minors deferred from herdr-chain-1.
3. **run.py and inspect_unit.** Sections 3 to 7, tested over fake round.py, seats, naked-agent and chatgpt-app
   calls: every unit state with its precedence; exit 0 only at `READY_TO_LAND`; no round cap, the loop ending only at reviewer ok or a same_theme_as recurrence; a resumed
   round spending nothing; a worker's queue edit refused; the queue baseline moving only at `run.py`'s own commits;
   every child started by the one spawning function and its group gone at each deadline; for every retried step, a failure at its last check retrying the whole attempt once before `waiting_owner`; an owner answer leaving
   earlier round records unchanged; seats running beside `waiting_owner` rows; a returning
   defect stopping the final sweep; the stale-main check refusing `READY_TO_LAND`.
4. **Adoption.** One inventory of every existing row against the row contract (`body`, `p`, `owned_paths`,
   `acceptance`, `depends_on`), fixing what is ambiguous, the only edit to those fields on main; after it rows are
   stable input. `skills/grill-run/SKILL.md` and the registry; grill-plan and grill-exec removed; v1's plan to
   `_dev/archive/`; lane grill-run-p0q closed unmerged; one real unit run to `READY_TO_LAND`.

## 10. Open items

1. Timeout values: settled (d-ah-20261007-022108): round 60 min, `acceptance` 10 min, seat 30 min, chatgpt-app 20 min.
2. Lane grill-run-p0q: settled, closed unmerged.
3. Rows in parallel: not in v2.

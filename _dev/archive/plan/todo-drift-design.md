# TODO Reconciliation and Human Input Queue

Status: design v0.2 (authoritative), 2026-10-15; decisions d-ah-20261015-193546, d-ah-20261015-202654; source
conversation 6ad0ae4a-b824-83ec-97d6-fae7af2c5618 turn 4 (SPEC v0.2 "TODO Reconciliation & Human Input Queue"); the
two discussion turns before it explain it. TODO row: t-ah-20261015-193556. The owner adopted SPEC v0.2 as the
complete and authoritative specification: 「これを完全な正とします」 (d-ah-20261015-202654). This file states that specification
in English and maps it onto this repository; it adds no rule the specification does not state. Where the
specification leaves a choice open, section 20 says so.

## 1. Purpose

- **aim**: prevent TODO rot inside the ordinary work cycle, instead of correcting it afterwards by audit.
- **approach**: reuse the existing TODO queue, decision units, git and worker records; add as little new
  machinery as possible.
- **three parts**:
  1. **Merge Reconciliation**: at merge, every related row is given an explicit result: done, remainder,
     consolidation or continuation.
  2. **Human Input Queue**: questions for the owner and for other people are managed on their own, so they can
     be asked together.
  3. **Event-driven updates**: merge, owner judgement, a question sent and an answer received are the moments a
     row is updated.
- **priorities**: p1/p2/p3 stay. Priority is redesigned only as far as this change needs (section 8).
- **why not v0.1**: the conversation's turn 1 found that v0.1's STALE detection confused "newer evidence exists"
  with "the row is wrong", and that its commit rule would make agents rewrite rows to silence a check; turn 2
  placed the update cycle at work boundaries, not on a clock (d-ah-20261015-202654, rejected options).

## 2. Principles

- **P1 A TODO row states a requirement.** A row is a requirement not yet met, not a progress log. Commit
  counts, worker state and branch merge state are not copied into rows. Each kind of information has one source:

  | information | source |
  | --- | --- |
  | requirements not yet met | TODO |
  | execution state of the work | git / lane / herdr |
  | what to confirm with a person | Human Input Queue |
  | approved judgements | decision unit |

- **P2 A row is updated when the amount of requirement left changes.** A row need not be rewritten per commit.
  It must be updated when a partial delivery, a change of scope or a consolidation changes what the remaining
  work means. Forbidden in particular: a partial result has been accepted, yet the original requirement stays as
  if untouched.
- **P3 Merge is a mandatory reconciliation point.** While the result for a related row is undetermined, an
  integration does not finish successfully. A row that is not finished also needs an explicit result:
  continuation, replacement by a remainder, or consolidation into another row.
- **P4 Waiting on a person is a question of its own.** Writing the reason for `waiting_owner` as free text on
  each row is no longer the practice. A question to a person has its own id and records its recipient, its
  related rows, its delivery and its answer. The recipient is not limited to the owner.
- **P5 An agent does not shrink a requirement on its own.** An agent may propose and perform the tidying of
  implementation results and the split into remaining work. It may not delete an owner-approved requirement or
  relax an acceptance condition; that needs the owner's judgement. What is enforced mechanically is whether the
  judgement was recorded; whether the judgement is right is checked separately.

## 3. Current behaviour this builds on

Each citation was re-read on branch `spec/todo-drift` at 61f51083.

- **queue shape**: any of `status`, `acceptance`, `reason`, `origin` on any row makes the file v2
  (`scripts/check_todo.py:139`, `scripts/check_todo.py:985-994`). A legacy row without a policy admits only
  `body`, `p`, `done` (`scripts/check_todo.py:119-120`, `scripts/check_todo.py:446-453`).
- **v2 statuses**: open, waiting_owner, blocked, done, dropped (`scripts/check_todo.py:143`); waiting_owner and
  blocked require `reason` (`scripts/check_todo.py:491-493`). `id`, `decision`, `body`, `p`, `owned_paths`,
  `acceptance`, `origin`, `quote` are immutable (`scripts/check_todo.py:149-150`); `update` writes only
  `status`, `reason`, `depends_on` (`scripts/check_todo.py:152`, `scripts/new_todo.py:311-329`), and every state
  write requires a v2 queue (`scripts/new_todo.py:371-375`).
- **done is the reviewer's**: `new_todo.py update` refuses `status: done` unless called by
  `run_todo_done.py --reviewer-ok` (`scripts/new_todo.py:316-317`). Reviewer completion refuses a row that is not
  open, has unmet dependencies, or whose acceptance is not satisfied (`scripts/run_todo_done.py:217-239`).
- **dropped**: written only by `new_todo.py drop`, whose `reason` must name an existing decision unit
  (`scripts/new_todo.py:348-362`, `scripts/check_todo.py:543-554`). A dropped row is final; "work that comes back
  is a new row with `origin` naming it" (`scripts/check_todo.py:53-61`). A row that is not finished and lists a
  dropped row in `depends_on` fails validation (`scripts/check_todo.py:557-571`).
- **successor rows**: a unit's initial rows carry no `origin`; every further row carries `origin`
  (`scripts/check_todo.py:86-89`, `scripts/check_todo.py:357`). A row added with `origin` inherits that row's
  `quote` (`scripts/new_todo.py:428-430`).
- **derived waits**: "Whether a row is waiting is derived from `depends_on` on every run and printed ... no
  status records it"; a `lane:<name>` entry is met once `lane/<name>` is an ancestor of HEAD or the registry row
  carries `closed_at` (`scripts/check_todo.py:44-51`, `scripts/check_todo.py:758-776`,
  `scripts/check_todo.py:829-855`).
- **priority already inherited for rows**: "In v2, the run ranks a row by the lowest priority of itself and the
  rows waiting on it, without rewriting `p`" (`harness/global/reference/governance-todo.md:12-14`).
- **done-command audit**: `evaluate` returns `satisfied` for exit 0, `open` for any other exit, `unevaluated`
  only on `OSError`, `timed_out` past the deadline (`scripts/run_todo_done.py:107-116`). Legacy commands run in
  the installation's root, v2 commands in the queue's repository root when the file is under `docs/`
  (`scripts/run_todo_done.py:119-120`, `scripts/run_todo_done.py:133`,
  `harness/global/reference/governance-todo.md:59-62`). A repository-relative legacy command audited through
  the shared installation therefore runs in the wrong tree; this is the problem R3 names.
- **farm integration**: `harness/farm/integrate.sh` is "The only route by which lane work enters main"
  (`harness/farm/integrate.sh:2`). Landing builds the merge with `git merge-tree --write-tree` and
  `git commit-tree` from main and the lane head (`harness/farm/integrate.py:273-290`); there is no working-tree
  merge into which a queue change could be staged today. A lane head main already carries is "nothing to land"
  and exits 0 (`harness/farm/integrate.py:21-24`, `harness/farm/integrate.py:675-678`). None of `open_lane.py`,
  `close_lane.py`, `integrate.py` reads or writes the queue.
- **farm row linkage**: lane contracts forbid `docs/**` (example: `contracts/chatgpt-big-1.toml:4`), so only the
  controller writes a lane's row. A contract names its row only in a comment (`contracts/chatgpt-big-1.toml:1`);
  the contract's required keys hold no row id (`harness/farm/contract.py:21`), nor does the registry
  `contracts/lanes.jsonl`. `close_lane.py` checks that the commits are in the target, not how they got there
  (`harness/farm/close_lane.py:36-38`).
- **grill-run**: lane `unit-<unit>` on branch `lane/<lane>` (`skills/grill-run/scripts/run.py:125-132`); its
  rows are those whose `decision` is the unit (`skills/grill-run/scripts/run.py:250-251`). It writes the queue
  only through `new_todo.py` and commits it on the lane branch (`skills/grill-run/scripts/run.py:327-338`). It
  writes `waiting_owner` with the question text as `reason` (`skills/grill-run/scripts/run.py:401-403`,
  `skills/grill-run/scripts/run.py:525-529`), `blocked` on machinery failure
  (`skills/grill-run/scripts/run.py:514-517`, `skills/grill-run/scripts/run.py:628-631`), and an owner's answer
  by appending it to `reason` (`skills/grill-run/scripts/run.py:880-885`). It runs `integrate.sh --check-only`
  only (`skills/grill-run/scripts/run.py:860`); the landing itself is the owner's.
- **herdr-ops**: workers never touch the queue; the round brief says "Do not edit the TODO queue"
  (`skills/herdr-ops/scripts/round.py:219-222`). A ledger entry records `run_id`, `worker_id`, `attempt_id`,
  `report`, `status_file` and the writer's worktree, but no row id (`skills/herdr-ops/scripts/spawn.py:272-292`).
  `blocked:` and `needs-decision:` lines live in the report's `.status` file outside git
  (`skills/herdr-ops/scripts/wait_report.py:11-14`); `pending.py` reads them and copies saved writer identity
  without calculating commit counts (`skills/herdr-ops/scripts/pending.py:4-5`,
  `skills/herdr-ops/scripts/pending.py:21-37`). `cleanup.py` calculates writer commit counts and uncommitted
  status (`skills/herdr-ops/scripts/cleanup.py:53-63`), normally closes the run's tabs
  (`skills/herdr-ops/scripts/cleanup.py:117-136`), and persists `cleaned_at` after successful full-run cleanup
  (`skills/herdr-ops/scripts/cleanup.py:150-157`); worktrees are untouched
  (`skills/herdr-ops/scripts/cleanup.py:15-16`). Writers work on `deleg/*` branches
  (`skills/herdr-ops/scripts/spawn.py:9-12`); herdr-ops has no command that integrates them.
- **reach**: every repository with `docs/TODO.jsonl` runs `check_todo.py` at commit through the global pre-commit
  hook and docops (`scripts/git-hooks-global/pre-commit:62-78`, `skills/docops/scripts/check_repo.py:69-70`).
- **no Q&A ledger here**: this repository has no question ledger; "Q&A" appears only in prose of a few units.

## 4. Data model

No general workflow engine is built. What is needed is a question record related to rows, and the result of
each integration.

### 4.1 TODO

- **file**: the existing `docs/TODO.jsonl`, v2 structure unchanged: `id` (stable row id), `body` (approved
  requirement), `p`, `status` (existing states), `reason` (why stopped, replaced or ended), `depends_on`,
  `done` / `acceptance` (completion condition).
- **no new status.**
- **immutability kept**: `body` and the completion condition stay immutable. When the requirement left changes,
  a successor row is created as needed.

### 4.2 Human Input Queue record

- **source**: in a repository with an existing Q&A ledger, that ledger is the source. If a new ledger is added,
  the same question is never managed twice.
- **minimal record**:

  ```json
  {
    "id": "q-001",
    "recipient": "owner",
    "question": "<what to confirm>",
    "todo_refs": [{"id": "t-101", "blocks": true}, {"id": "t-102", "blocks": false}],
    "status": "draft",
    "delivery": null,
    "answer": null,
    "resolution": null
  }
  ```

- **fields**:
  - `id`: the question's unique id.
  - `recipient`: who is asked: `owner` or another person.
  - `question`: what is to be confirmed.
  - `todo_refs`: related rows and the dependency on each.
  - `blocks`: whether, without the answer, that row's completion condition cannot be met. It does not mean the
    row cannot be started; work that can proceed without the answer may proceed.
  - `status`: the question's progress (4.3).
  - `delivery`: when, to whom, by which channel, in which batch it was sent.
  - `answer`: the answer received and where it came from.
  - `resolution`: which judgement or work the answer was carried into.
- **recipients**: identified as `owner` or `human:<id>` (for example a manager or an external reviewer). A
  person is registered by an identifier and a display name only; no authentication, permissions or organisation
  chart. Being a valid recipient is distinct from being able to approve a change of requirement.

### 4.3 Question states

- `draft`: an agent registered the question; not sent. Shown in the owner's pending list all the same.
- `asked`: presented or sent to the person. Requires an actual delivery record; generating a question never
  makes it `asked`.
- `answered`: an answer was received and recorded. Never approves a change of requirement by itself.
- `resolved`: the answer was processed, or the question was confirmed unnecessary. The move records the decision
  unit or row it was carried into, or why it became unnecessary.

### 4.4 Row-to-run correspondence

- **when**: on starting a lane or worker, the target row is kept in the existing run record, for example
  `{"todo_id": "t-101", "lane": "lane/<name>", "run_id": "<run>"}`.
- **meaning**: identification linking a run to a row, not a copy of work state.
- **writers**: workers still never edit the queue; the controller owns updates of TODO and Q&A.
- **here**: bare herdr-ops spawn ledger entries have no row id
  (`skills/herdr-ops/scripts/spawn.py:272-292`), nor do the farm contract (`harness/farm/contract.py:21`) or
  registry `contracts/lanes.jsonl`. grill-run selects rows by unit (`skills/grill-run/scripts/run.py:250-251`)
  but passes each row, lane, branch and worktree to herdr-ops rounds
  (`skills/grill-run/scripts/run.py:436-444`). Those round records bind `row`, `lane`, `branch` and `worktree`
  (`skills/herdr-ops/scripts/round.py:870-871`, `skills/herdr-ops/scripts/round.py:961-972`); history validation
  requires these fields (`skills/herdr-ops/scripts/round.py:800-801`) and rejects assignment mismatches
  (`skills/herdr-ops/scripts/round.py:869-874`). Phase 3's read-side integration can reuse these round records
  for row-to-run correspondence; bare spawn ledgers cannot supply that correspondence without an added
  explicit row link.

## 5. Merge Reconciliation

### 5.1 Triggers

Reconciliation of related rows is required on:

- a farm lane integration: `harness/farm/integrate.sh` / `integrate.py`;
- grill-run's final integration: the same route, run by the owner after `READY_TO_LAND`;
- herdr's import of an implementation branch: herdr-ops has no such command today (section 3); see section 20;
- the existing `integrate.py` integration.

Workers do not change rows; the controller makes the confirmed row update at integration.

### 5.2 Identifying the related rows

In order:

1. the row id in the lane / run metadata (4.4);
2. the row id recorded in the farm contract;
3. the row id recorded in a commit or a decision unit.

The first two are the main linkage. A full-text search of commit messages is auxiliary. In a v2 queue, which has
ids, an integration whose related rows cannot be identified does not finish successfully.

### 5.3 Outcomes

Each related row gets exactly one outcome. Whether external input is needed is recorded in the Human Input
Queue independently of the outcome; a partial completion whose remainder needs an owner judgement takes
`REMAINDER` and a question at once.

- **DONE**: the requirement is fully met; the row becomes `done`. Needs: the completion condition holds, the
  required verification passed, and no acceptance condition is left unmet. A merged branch alone is never
  grounds for DONE. Here: through `run_todo_done.py --reviewer-ok`, the only writer of `done`
  (`scripts/new_todo.py:316-317`).
- **REMAINDER**: part was achieved and the remaining work changed; a successor row is created. Because v2
  `body` is immutable, the old row becomes `dropped`, and its `reason` records what was achieved, the merge that
  evidences it, and the successor. Here `dropped` does not mean the requirement was abandoned unmet; the reason
  states that the successor carries it on. No unmet part of the old row may vanish from the successor. Example:
  a row "implement extraction, classification and verification"; extraction and classification land; the old
  row is dropped with a reason naming the landing and the successor; the successor's body is "implement
  verification". Here: `new_todo.py drop` and `new_todo.py add` with `origin` naming the old row
  (`scripts/check_todo.py:53-61`, `scripts/check_todo.py:86-89`).
- **CONSOLIDATE**: the row is folded into another; the old row ends naming its target. The old row becomes
  `dropped` with the reason and target. The target must contain every unmet requirement of the rows folded into
  it. Unresolved questions and dependencies referring to an old row are moved to the target (the validator
  already refuses an unfinished row that depends on a dropped one, `scripts/check_todo.py:557-571`). Rows are
  never consolidated merely because they are "in the same area"; that no requirement is lost is confirmed.
- **CONTINUE**: the same requirement is being worked, but no independent result has been accepted yet; the row
  stays as it is, no new row is made, and the reconciliation record states briefly why it continues. Splitting a
  row every time code advances partly is forbidden; a row is split only when an accepted result changes the
  definition of what remains. This keeps merges from multiplying rows.

### 5.4 Order of an integration

1. the lane becomes ready to integrate;
2. related rows are collected (5.2);
3. the controller decides each outcome;
4. any successor rows and questions are prepared;
5. the reconciliation is validated;
6. the git integration and the row updates are performed;
7. final verification;
8. the integration completes.

- **same commit**: for an ordinary git merge, use `--no-commit` or similar so the row updates are in the
  integration commit. Here: landing builds its commit with `merge-tree` and `commit-tree`
  (`harness/farm/integrate.py:273-290`), so the row updates would enter that candidate tree; how is open
  (section 20).
- **failure**: a failed validation does not let the integration finish successfully.
- **already carried**: when main already carries the target commits, the same merge commit cannot be made. The
  reconciliation is still not skipped: the needed updates are committed separately before the lane is closed.
  Here: the "nothing to land" path (`harness/farm/integrate.py:675-678`), which exits 0 today.
- **outside git**: when the Q&A ledger is outside git, git and the ledger cannot be updated atomically. Both
  results are verified, and if only one succeeded the state is reported as needing recovery.
- **re-run**: re-running the same integration never creates a successor row or question twice.

### 5.5 Limits on the agent's judgement

- **the controller may on its own**: close a requirement clearly complete; separate the achieved part from the
  remainder; consolidate duplicate rows; register a question needed for implementation.
- **owner judgement needed**: deleting a requirement; relaxing an acceptance condition; when it cannot be judged
  whether the remainder is needed; when a business choice between implementation approaches is needed. The
  controller then registers a question.
- **stopping**: once the question is registered and the existing requirement is preserved, waiting for the
  owner's answer is no reason to stop every integration. When loss of a requirement cannot be prevented, the
  integration stops.

## 6. Human Input Queue operations

### 6.1 Registering

- **when**: during work, at merge, while reviewing a decision unit, whenever needed. Creating a question needs no
  owner approval.
- **required at creation**: whom to ask; what to ask; which rows it relates to; what cannot be done without the
  answer.
- Registration alone never makes a question sent.

### 6.2 Owner list

- **command**: `python scripts/human_input.py list --recipient owner` shows unresolved owner questions in one
  command, so an agent need not read every row to find what to confirm with the owner.
- **output shape**: a heading, then per question its id, `[DRAFT]` or `[ASKED]`, the question, `Blocks:` or
  `Related:` rows, and `Priority:` (section 8); then `<n> unresolved questions`.
- **others**: the same for another person, `--recipient human:<id>`.
- **several repositories**: the listing can span each repository's Q&A source; no central question database
  is created.

### 6.3 Batching

- Unsent questions to the same recipient can be sent in one batch; a batch is per recipient.
- A batch's composition is fixed once its content and question ids are fixed; a question arising after it is
  sent goes into the next batch.
- Each question records the same `batch_id`; the delivery record has the shape
  `{"batch_id": "b-001", "sent_at": "<ISO time>", "channel": "<channel>", "recipient": "human:<id>"}`. This is
  a record format, not an assumed time.
- Generating a batch never makes it sent; a question becomes `asked` only once the actual sending is confirmed.
- The first implementation does not automate e-mail or other sending. It provides batching, fixing what is sent,
  and updating the delivery record.

### 6.4 Duplicate questions

- Several unsent questions to the same recipient asking for the same judgement may be merged into one question,
  carrying over every row reference.
- Never merged automatically because their texts look alike: merging questions about different conditions can
  make the answer ambiguous.
- At first the agent proposes a merge and the controller applies it.

### 6.5 Receiving an answer

- `asked` becomes `answered` with the answer recorded; the related rows are then re-evaluated, never
  automatically made DONE.
- The question becomes `resolved` once the needed judgement or carry-over is complete.
- An answer that changes the specification gets a decision unit. A plain fact check need not; recording where it
  was carried suffices.

### 6.6 Questions and row status

- An unresolved question shows when a row is read, for example `Human input: q-001`, `Recipient: owner`,
  `Question status: draft`, `Completion blocked: yes`.
- `blocks: true` alone never moves a whole row to `waiting_owner`: part may proceed while waiting.
- With no executable work left and the owner's answer awaited, the existing `waiting_owner` may be used; fully
  stopped on another person's answer, the existing `blocked`.
- The row's `reason` cites the question id and does not repeat the question text. Here: grill-run's `wait`
  writes the question text into `reason` today (`skills/grill-run/scripts/run.py:401-403`).
- When a question is resolved, the related rows' status is re-evaluated; a row stopped for another reason is
  never returned to `open` automatically.

## 7. Event-driven updates

| event | required action |
| --- | --- |
| lane integration | fix the related rows' outcomes |
| partial delivery or deploy | reconcile what was delivered against the remaining work |
| owner orders a stop | update the row's status and reason |
| owner approves a change of requirement | record a decision, update the row |
| question registered | record recipient and related rows |
| question sent | record what was sent, when, by which channel |
| question answered | record the answer, re-evaluate the related rows |
| question resolved | re-evaluate the corresponding dependencies and stops |

- A permanent stop by the owner makes the row `dropped`, citing the decision that grounds it. A temporary stop
  uses the existing `blocked` or `waiting_owner` with a reason.
- An event never requires auditing every row; only the rows it affects are processed.
- A git merge and a real deploy are different events. A requirement that includes production release is never
  DONE merely because it was merged.

## 8. Priorities

- **kept**: p1 high, p2 normal, p3 low; the system is not changed.
- **question priority**: derived from its related rows: a question related to a p1 row and a p3 row shows as p1.
  The question record stores no priority of its own.
- **batch priority**: derived from the highest priority among the related rows of its questions. This keeps a
  question needed to advance p1 work from being left as p3.
- **not executability**: high priority is not "can run now"; the existing dependency judgement stays
  (`scripts/check_todo.py:829-855`; the row-level ranking at `harness/global/reference/governance-todo.md:12-14`
  is the same idea for rows).

## 9. Read side

- **sources**: when the controller reports remaining work, it reads at least TODO, git / lane, herdr reports,
  the Human Input Queue and decision units.
- **output shape**: per row, its status and the lines that apply: `Worker:`, `Branch:`, `Merge:`,
  `Human input:` (question id, recipient, state), `Completion blocked:`, `Reconciliation:`, `Successor:`.
- **disagreement**: when a reconciliation result disagrees with the row's current status, a warning is printed.
  An old row still `open` after a `REMAINDER` is never reported as finished processing.
- **no evidence**: shown as `UNVERIFIED`, never asserted as `NOT_STARTED`.
- **rejected**: v0.1's `STALE` / `CURRENT` by commit time alone is not adopted.
- **here**: no read command exists today; pieces are spread over `check_todo.py` (waits), `pending.py` /
  `cleanup.py` (workers, branches) and `contracts/lanes.jsonl`. Section 11 places it.

## 10. Validation rules

Mechanical enforcement is limited to these. "One command" follows the global layer's "Authoring a rule".

- **R1 Integration completeness.** In a v2 queue, an integration with a related row lacking an outcome does not
  finish successfully.
  - one command: yes. `todo_reconcile.py`'s check, run by `integrate.py` before main moves; landing exits
    non-zero.
- **R2 Remainder conservation.** `REMAINDER` and `CONSOLIDATE` need a valid target; without one the old row
  cannot be ended. Whether the requirement is preserved in meaning is confirmed by the controller.
  - one command: the target's existence, yes (`todo_reconcile.py`, against `docs/TODO.jsonl`). Semantic
    preservation: no, prose; the specification assigns it to the controller.
- **R3 No unverified completion.** A row cannot become DONE while its completion condition fails or cannot be
  evaluated. `run_todo_done.py`'s running legacy commands in the installation root is fixed. Results distinguish
  at least PASS, FAIL and UNKNOWN; UNKNOWN only when the condition could not be evaluated, such as a broken
  execution environment; a missing artefact directory alone is not UNKNOWN.
  - one command: yes, `run_todo_done.py` (audit classification and `--reviewer-ok`, which already refuses any
    state but satisfied, `scripts/run_todo_done.py:234-239`). Changed: the legacy cwd
    (`scripts/run_todo_done.py:133`) and the classification in `evaluate`
    (`scripts/run_todo_done.py:107-116`).
- **R4 Question reference integrity.** A row id a question refers to exists. References to consolidated or
  replaced rows are moved to the target as needed.
  - one command: existence, yes (`human_input.py`, against `docs/TODO.jsonl` and `docs/TODO.done.jsonl`).
    "As needed" re-pointing: prose.
- **R5 Delivery evidence.** A question never becomes `asked` without an actual delivery record.
  - one command: the record's presence on the move, yes (`human_input.py` refuses the move without one). Whether
    the sending really happened: no, prose; sending is not automated (6.3).
- **R6 No implicit approval.** An answer from a person other than the owner never changes an owner-approved
  requirement by itself. Within an explicit delegation recorded in a decision unit, that person may.
  - one command: no, prose. Existing backstops only: v2 `body` and `acceptance` are immutable
    (`scripts/check_todo.py:149-150`) and a drop needs a decision unit (`scripts/check_todo.py:543-554`); neither
    tells whose answer grounded the unit.
- **R7 Idempotency.** Re-running the same integration or answer processing creates no duplicate row or question.
  - one command: yes, as a kept test that runs each twice and compares the queue and the Q&A source
    (scenario A9).

## 11. Operations and where they live

| operation | here |
| --- | --- |
| register, list, record delivery, record answer and resolution | `scripts/human_input.py` (new) |
| row processing at integration | `scripts/todo_reconcile.py` (new) |
| the git integration itself | `harness/farm/integrate.py` and similar, extended |
| adding and updating rows | `scripts/new_todo.py`, reused |
| verifying completion | `scripts/run_todo_done.py`, fixed |
| reading remaining work | the reconciliation's read function and existing records |

- `todo_reconcile.py` manages no TODO database of its own; it calls the existing queue writer and coordinates
  integration-time processing.
- Reconciliation results are kept in the merge commit's record or similar; no separate persistent progress
  ledger is added.

## 12. Acceptance scenarios

Only scenarios answering known failures are required; exhaustive cases that answer no known failure are not, and
reconciliation must not swell the test suite.

| # | scenario | expected |
| --- | --- | --- |
| A1 | integrate a lane linked to a row with no outcome | integration fails |
| A2 | only part of a row delivered | a successor row is made; no remaining work is lost |
| A3 | several rows consolidated | the mapping from old rows to target remains |
| A4 | worker finished, branch not integrated | reported as not integrated, not as not started |
| A5 | an owner judgement is needed | an owner question is shown |
| A6 | three unsent questions to the same person | can be gathered into one batch |
| A7 | a question only created | stays `draft`, never `asked` |
| A8 | a person's answer received | related rows re-evaluated, never automatically DONE |
| A9 | the same integration re-run | no duplicate successor row or question |
| A10 | the done command's execution environment is broken | UNKNOWN, not DONE |

## 13. Legacy queues

- **problem**: TDF uses an id-less legacy queue. Reading rows and registering questions work as they are, but
  strict reconciliation needs stable row ids; line numbers or row text break on reordering or editing.
- **agent-harness (v2)**: the first target. Existing ids are used; mandatory reconciliation at merge is enabled.
- **TDF (legacy)**: first, reconciling rows against run records, and question batching. Stable row ids come when
  reconciliation is enforced there; whether by the existing `TODO.policy.json` or by migrating to v2 is chosen
  after checking compatibility with the existing validator. Here: the policy's id namespace is
  `t-ah-YYYYMMDD-HHMMSS` and is "not generalised ahead of" a second repository
  (`scripts/check_todo.py:132-134`).
- **honesty**: that strict linkage is impossible without ids is not hidden; provisional matches are warnings.

## 14. Mapping to the seven drift patterns

The seven patterns are those of row t-ah-20261015-193556.

1. **A partly landed row never narrowed to its remainder.** `REMAINDER` (5.3) with R2 (target required) and R1
   (no integration without an outcome); P2. Scenario A2.
2. **An owner stop and a lane block recorded only in units and lane status.** Owner stop: the event table (7),
   "owner orders a stop" updates the row; permanent stop is `dropped` citing its decision, temporary is
   `blocked` / `waiting_owner`. Lane block: the read side (9) reads git / lane and herdr reports beside the row;
   a block that needs a person becomes a question (6.6). v0.2 names no event that writes the row when a lane
   blocks without a question.
3. **Delegated lanes finished on unmerged branches with no write-back.** The read side (9) reports such a row as
   not integrated (A4); the row-to-run correspondence (4.4) links the branch to its row; the write-back happens at
   integration through reconciliation (5), owned by the controller.
4. **Questions moved to another ledger with no row update.** The Human Input Queue (4.2): one source per
   question, never managed twice; the row's `reason` cites the question id, not its text (6.6); P4.
5. **Row bodies copying ledger counts that later change.** Addressed only as principle P1 (each kind of
   information has one source; execution state is not copied into rows) and, for questions, 6.6. v0.2 gives no
   mechanism or check for counts copied into a body.
6. **A done command that depends on the environment.** R3: PASS / FAIL / UNKNOWN, the legacy-cwd fix, DONE only
   on PASS. Scenario A10.
7. **A session answering what is left from row text after compaction.** The read side (9) and completion
   condition ④: remaining work is reported from TODO plus git / lane, herdr reports, the queue and decision
   units, with `UNVERIFIED` where evidence is missing. v0.2 does not say how a session is made to use it; a
   session-start hook is not part of it.

## 15. Phases

In v0.2's order; each becomes its own TODO row admitted on the owner's word (d-ah-20261015-202654).

### Phase 1: Human Input Queue

- **delivers**: registration of the owner and other people; linkage to rows; listing per recipient; batch sending
  of unsent questions; recording answers and resolutions; consistency with an existing Q&A ledger. After it, an
  agent can list what awaits the owner.
- **owned paths**: `scripts/human_input.py` (new); the queue's source file in this repository (location open,
  section 20); its kept tests under `tests/` and their lines in `tests/EVIDENCE.jsonl`.
- **rules**: R4, R5, R6 (prose).
- **scenarios**: A5, A6, A7, A8.

### Phase 2: Merge Reconciliation

- **delivers**: built into the existing integration: automatic collection of related rows; the four outcomes;
  successor rows; consolidation; linkage with question registration; consistency guaranteed when an integration
  finishes successfully. Runs first on agent-harness's v2 queue.
- **owned paths**: `scripts/todo_reconcile.py` (new); `harness/farm/integrate.py`; the row id in run records:
  `harness/farm/contract.py`, `harness/farm/open_lane.py`, `skills/herdr-ops/scripts/spawn.py`;
  `skills/grill-run/scripts/run.py` (questions instead of question text in `reason`, 6.6); kept tests under
  `tests/` and the skills' test directories.
- **rules**: R1, R2, R7.
- **scenarios**: A1, A2, A3, A9. A10 and R3 (`scripts/run_todo_done.py`) are listed in no phase by v0.2;
  Phase 2's DONE outcome depends on them (section 20).

### Phase 3: Read-side integration and TDF

- **delivers**: a combined view of TODO, git, questions and decisions; matching TDF's legacy queue against run
  records; introducing ids in TDF and applying reconciliation there; checking against the existing audit of 41
  rows. Rewriting all 41 rows into a new format at once is not required; currently active work is reconciled
  first.
- **owned paths**: `scripts/todo_reconcile.py` (read function); whichever of `scripts/check_todo.py` /
  `scripts/new_todo.py` the id route chosen for TDF needs; the TDF repository itself, outside this tree.
- **scenarios**: A4.

## 16. Non-goals

- a new TODO priority system;
- a general workflow engine;
- account or permission management for people;
- automatic sending by e-mail or chat;
- periodic wholesale rewriting of rows;
- a mechanism that infers a row's correctness from commit times;
- a hook that forces a row update merely because a decision unit cites it;
- a resident process watching every git operation;
- automatic change of requirements or relaxing of acceptance conditions.

A direct git merge that bypasses the existing integration route is outside the guarantee for now.

## 17. Completion conditions of the specification

1. **A row cannot be left behind at merge**: an integration never finishes successfully with a related row
   unprocessed.
2. **A partial completion becomes the right remainder**: the remaining work passes to a successor row; the old
   row does not stay as if untouched.
3. **An agent can see questions for people at once**: unresolved questions for the owner and for others can be
   fetched, sent together, and sent ones told apart from unsent ones.
4. **Remaining work is reported from records beyond TODO**: an unintegrated branch or a worker's report is not
   ignored in favour of asserting "not started" from row text.

## 18. The central design decision

- Consolidating TODO rows and consolidating questions are separate operations, and stay so. Consolidating rows
  organises requirements; consolidating questions makes communication with people efficient. Several rows
  depending on one question need not be merged into one implementation row; merging rows never loses existing
  questions or their answer history.
- The purpose of Merge Reconciliation is not to change a row every time; it is to always settle whether a row
  should change. Getting this wrong makes every merge produce meaningless row updates. So `CONTINUE` is a formal
  outcome, and its reason and execution evidence are kept in the integration record.

## 19. Removed from v0.1

- STALE / CURRENT judged by the age of evidence against the row's last write;
- the commit-time rule on decision units that cite a row without the row being written;
- parsing path operands of done commands, and classifying a missing parent directory as unevaluated (v0.2: a
  missing artefact directory alone is not UNKNOWN);
- `kept` naming the newest evidence as what clears staleness;
- evidence found by searching decision relations;
- tracking commits to paths a row body cites;
- v0.1's "Not decided here" list, replaced by section 20.

## 20. Not decided here

Each item is open in v0.2 or in d-ah-20261015-202654; nothing below is recommended.

- **Where the Human Input Queue lives in this repository.** No Q&A ledger exists here; v0.2 requires only that
  an existing ledger be the source where there is one and that no question be held twice. File, format, and
  where person identifiers and display names are registered are open.
- **Carrying the outcome with the merge.** Whether `integrate.py` can put the row updates into the candidate
  commit it builds with `commit-tree` (`harness/farm/integrate.py:273-290`), and what happens when the Q&A ledger
  is outside git (unit's unknown-then). v0.2 gives only the fallback: verify both, report recovery when one side
  failed.
- **Where the reconciliation record is kept.** v0.2 says "the merge commit's record or similar" and that
  `CONTINUE` keeps its reason and evidence in the integration record; the form (message, trailer, file) is open.
- **The row id in run records.** v0.2's `{"todo_id", "lane", "run_id"}` is an example; which key, in the
  contract, the registry or the herdr ledger, is open.
- **herdr branch integration.** v0.2 lists "herdr's import of an implementation branch" as a trigger, but
  herdr-ops has no integrating command; whether one is added, or `deleg/*` merges count as direct git merges
  outside the guarantee (section 16), is open.
- **grill-run's lane-side row writes.** v0.2 puts the confirmed row update on the controller at integration;
  whether grill-run's `waiting_owner` / `blocked` writes on the lane branch stay, and how its `wait` registers an
  owner question, is open.
- **Which decision unit a REMAINDER or CONSOLIDATE drop names.** The validator requires a dropped row's
  `reason` to name an existing unit (`scripts/check_todo.py:543-554`); v0.2 asks for the achievement, the merge
  and the target, and names no unit.
- **What counts as a broken execution environment for UNKNOWN**, beyond v0.2's one negative example, and which
  root a legacy command runs in once the installation root is no longer used.
- **Which phase carries R3 and A10.** v0.2's phase lists do not name the `run_todo_done.py` fix.
- **What makes two integrations "the same"** for R7, and how a successor or question already made is recognised.
- **TDF's stable ids.** `TODO.policy.json` or migration to v2, chosen after checking compatibility with the
  existing validator (unit's unknown-then); the policy's id namespace is this repository's
  (`scripts/check_todo.py:132-134`).
- **Listing across repositories.** How the owner list finds each repository's Q&A source without a central store
  (unit's unknown-then).
- **The delivery record.** What the controller records as proof of an actual sending, given no sending is
  automated; batch id allocation.
- **Question merging interface.** v0.2 says the agent proposes and the controller applies; the commands are open.
- **The auxiliary commit search.** Which commit-message pattern counts as recording a row id (5.2, item 3).

# Work packets and queue-wide scheduling

Status: admitted by the owner on 2026-10-09 after one admission review
(chatgpt-app, one defect, fixed in M2). Records decisions only;
how each is built and verified is the writer's and reviewer's work
(d-ah-20261009-015126). Covers root items (a) transmission and (b) selection
and parallelism, in the owner's order.

Evidence: survey reports at f69f14a7 (transmission: 21 dispatch paths;
selection: ranking exists only inside one unit, few open rows carry a
structured decision, none carry depends_on, the 2-unit parallel rule is
unbuilt). Owner's questions of 2026-10-09 and a chatgpt-app second opinion
(conversation 6ac7e4de) on the scheduling half.

## 1. Problem

- What a worker is told depends on the route that called it. Only grill-run's
  spec route hands over exact, hash-checked bytes; every other route passes
  free text written by the session. No route hands over the lane contract.
- What runs next is the session's judgement each time. Parallelism is capped
  at 2 units (d-ah-20261007-150225), a cap chosen while agents could have
  competed for the same row.
- grill-run writes queue status on the lane branch, so its lane conflicts with
  main's queue whenever main's queue moved (seen on the scanner pilot,
  2026-10-09).

## 2. Decisions on transmission

T1. A queue row reaches a worker as a work packet: one immutable file built by
    code from committed sources (the row, its decision unit, the spec when the
    unit pins one, the lane contract, one authority file), carrying its own
    hash. Every route that works a queue row takes the packet instead of free
    text.
T2. Work that is not a queue row (an investigation) keeps a free-text brief,
    and the brief says it is not row work. Such work never lands on main.
T3. When a spec is pinned it is the only source of build obligations; the row
    and unit are context (d-ah-20261008-171106).
T4. Worker authority is stated in one file; other layers point to it.
T5. A worker's report names the packet hash and gives, per acceptance item,
    pass, fail or n/a with its evidence. A report that names another packet or
    omits an item is refused. This checks what the worker claims, not that it
    is true; the reviewer and the controller's own acceptance runs remain the
    evidence.
T6. The reviewer receives the same packet and the writer's report, marked as
    claims to verify, on every route.

## 3. Decisions on scheduling

S1. One controller selects and assigns work. Agents never choose rows. Selection
    and reservation happen as one serialized step, so two assignments cannot
    take the same row or overlapping paths.
S2. The row is the unit of selection and claim. The decision unit is the
    traceability and context bundle, not the scheduling grain.
S3. A lane carries one row by default. The controller puts several rows in one
    lane only when they cannot be built, accepted or landed separately without
    breaking main (for example an interface change and its callers).
S4. A row is eligible when it is open, names an admitted decision, every
    depends_on row has landed on main (not merely finished), and its
    owned_paths do not overlap any unlanded lane.
S5. Ranking is the row's priority, then its id (d-ah-20261007-031909), across
    the whole queue.
S6. Limits, set as configuration and changed by evidence, not by code edits:
    - unlanded lanes (working, in review, or waiting for the owner to land),
      in total: 4 to start;
    - acceptance-test runs at once: 2 to start;
    - running agents follow from the lane limit and are bounded by plan quota.
    These replace the 2-unit cap of d-ah-20261007-150225.
S7. The numbers move on measured landings per day, rework (rebase and re-test)
    per landing, owner landing latency, owner decision latency (measured
    separately), and load-caused test failures. Raise the lane limit while
    landings rise without more rework.
S8. Follow-up work. Workers and reviewers propose; only the controller writes
    rows, with origin and depends_on. A follow-up is added and scheduled
    automatically only when it is needed to meet an acceptance condition the
    owner already approved. Any other follow-up waits for the owner. Duplicates
    are merged; a dependency cycle is refused when the row is written.
S9. The queue is written on main only. A lane carries code; row status changes
    are applied on main by the controller after the owner lands the lane.
    grill-run stops writing the queue on its lane.
S10. Claims are not reclaimed automatically. A claim whose worker has stopped is
    released by the controller after it inspects the worktree.
S11. Landing stays the owner's, one lane at a time; a batch landing command, if
    built, re-checks each lane against main after the previous one lands.
S12. Stale validation: a lane is re-checked against current main before it
    lands (row t-ah-20261006-162132 builds this).

## 4. One-time queue migration

M1. Every open row gets a structured decision and its depends_on. Code proposes
    both from the row text; the owner approves a table of row, decision,
    prerequisites and the text each came from, before anything is written.
M2. A dependency the text does not establish is marked unresolved, never
    guessed. A row whose subject no longer exists (for example
    t-ah-20261006-121211, whose mktemp calls are gone) is proposed for
    retirement through a won't-do unit, as todo-stale-1 did; retirement needs
    the owner's explicit approval, recorded in the M1 table.

## 5. Not decided here

Whether seats are needed (item c) and the unit's form (item d).

## 6. Build order

1. Packet builder, report check, and the packet taken by deliver.py and round.py.
2. grill-run's adapters, seats and outside seats take the packet; grill-run
   stops writing the queue on its lane (S9).
3. Authority file and pointers.
4. Queue migration (M1, M2), owner-approved.
5. Controller: selection, claim, limits, follow-up rule, cycle check.
6. Measurement of S7.

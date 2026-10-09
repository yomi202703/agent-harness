# Verification cost: run each check once, bounded, on the commit that lands

Status: admitted by the owner on 2026-10-09 as d-ah-20261009-144302. Records the decisions the owner makes;
how each is built, and the edge cases of building it, are the writer's and
reviewer's work (d-ah-20261009-015126). One chatgpt-app admission review is
enough for a design: it aligns the owner's decision with the session, it does
not prove the implementation (d-ah-20261009-015116). Earlier revisions of this
draft went through seven reviews and grew mechanics this version moves back to
implementation.

Evidence: measurements of 2026-10-09, the owner's question 「非常に長いが
冗長性はあるのかな？」 and a chatgpt-app review of the current pipeline
(conversation 6ac87026), whose items 3, 4, 5 and 8 the owner sent to design.

## 1. Problem

- Opening a lane runs its acceptance at base with no timeout: 13 min 22 s for
  codex-queue-1; grill-queue-main-1 was killed after 30 min with nothing
  recorded, so the retry started from zero. grill-run bounds acceptance at
  600 s, so such a suite can never pass there.
- One command runs at base, by the writer, by the reviewer, for the receipt
  and at inspection. Nothing records that it already ran on a given tree.
- `red_at_base` accepts any non-zero exit, so "no tests collected", a timeout
  or a usage error passes as "the test fails at base".
- One unit test (428 s) executes the real queue's row commands.
- integrate.py checks receipts on the lane head, then merges into whatever main
  is. When main has moved, the tree that lands was never tested.

## 2. Decisions

V1. Record and reuse runs. Each official run of an acceptance command is
    recorded (tree, command, environment, outcome, duration). A later
    requirement for the same command on the same tree and environment, within
    24 hours, uses the record instead of running again. Entries that read
    state outside the tree (marked `live`) always run.

V2. Bound every command. Each acceptance entry has a timeout: 600 s for new
    contracts, 3600 s for existing ones. A timeout is its own outcome, never a
    pass or an expected red.

V3. Type the outcomes: passed, red (tests ran and failed), absent (the named
    test does not exist yet), error. A base declaration accepts only the
    outcome it names; error always refuses.

V4. Target acceptance: a lane's acceptance is the tests of its owned paths and
    named dependents. New tests are proven by collecting their exact names, not
    by a `-k` rerun of a suite.

V5. Test what lands. integrate.py builds the merge commit first, runs the
    lane's acceptance and the repository-wide suite on it, and moves main to it
    only if main has not moved meanwhile; otherwise it rebuilds. If landing
    stops partway, integrate.py says so and the owner reconciles.

V6. The real-queue unit test checks structure only; executing the queue's
    commands stays with `scripts/run_todo_done.py`.

V7. Only the session or the grill-run controller makes official records; the
    writer's own runs are not evidence. Known limit: workers run as the same
    user and could write a record deliberately, as they could today's receipts.

## 3. Rejected

- Dropping the base check: it caught a lane that could not meet its acceptance
  (f-ah-20261005-120320); bounding and typing keep the value at less cost.
- Running the full suite at every lane head: multiplies the slowest command by
  the rounds and still misses the tree that lands.
- Parallel tests (xdist) now, or raising grill-run's 600 s bound: target and
  speed up the suites first.

## 4. Unknown, measured first

- U1. Duration of the repository-wide suite. Over 60 minutes, V5 returns to
  the owner before it is built.
- U2. Which entries are `live`.

## 5. Rollout

R1 measure U1 and U2; R2 V2 and V3; R3 V6; R4 V1 and V7; R5 V4 and V5, under
TODO row t-ah-20261009-144318; each step lands separately on the owner's word.

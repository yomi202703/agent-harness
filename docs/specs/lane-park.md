# lane-park

## Aim

A lane whose open items wait only on an act of the owner stops starting
rounds until the owner reports that act, and its kept agent can hold it there.
Today nothing holds such a lane: every answer to a lane item starts the next
round, and a round that ends with open items starts the next one at once.

What happened, read on 2026-12-17:

- TDF lane 7bb7bd73-1 (investigation dev-release-finish) waits only on the
  owner: a measurement on the office line, and deploy steps 3, 4 and 6 that
  run only on the owner's word, done at the office on 2026-12-18.
- Its rounds 1 to 9 each ended `changes-needed` (exit 10); rounds 2 to 9 ran
  a reviewer only, made no commit and held the same four open items, the
  lane tests tdf-dev-schema, dev-stack, dev-publish and production, failing
  alike (`open_items` of `round-N.json` in
  `~/Projects/TDF/_dev/farm/rounds/7bb7bd73-1/`). Round 10 began 22:11 JST.
- The kept agent's lane-review answers at cycles 3, 6 and 9
  (`~/Projects/TDF/_dev/farm/controller/reviews/7bb7bd73-1.json`) each said
  to run no round until the owner reports a step taken. Each answer started
  the next round.

Why, in the code:

- `on_round` of `harness/supervisor/farm.py`: on exit 10 it starts the next
  round at once unless `review_due` raises the lane review, which it does
  on every third cycle (`REVIEW_PERIOD`).
- `resume` of `harness/supervisor/farm.py`: an answer to a lane item, the
  lane review included, starts the next round whatever its words say; the
  review's words are only recorded as a judgment.
- An item left open holds the lane (docs/specs/lane-review.md item 5,
  「もし人間エスカレーションと決定した場合はそこで中断していいだろう」), but the
  review item asks the agent to record its judgment by answering it, and
  `Carrier` of `harness/farm/lane_agent.py` delivers an unanswered item
  again and then marks it `silent`, which the Supervisor shows as "the agent
  ended its turns without answering it" (`AGENT_CASES` of
  `harness/supervisor/supervisor.py`).

The owner's words, 2026-12-17: 「parkで、案3も入れて」, choosing that the
agent parks an open item (item 1) over an answer that carries a hold, and
taking in the stop on an unchanged repeat (item 3).

## Repository

~/harness/agent-harness

## Scope

1. **Park.** The kept agent keeps its lane stopped on an open lane item that
   starts a round (`starts_round` in its evidence) with
   `inv NAME park --item ID --until TEXT`, TEXT naming the act of the owner
   it waits on. The item stays pending, so no round starts. While it is
   parked the carrier delivers it to no one again, it is not `silent`, and no
   Supervisor notice tells of it as unanswered; `scripts/status_view.py` and
   the Supervisor's page show the lane as parked until TEXT. The agent
   answers the item when the owner reports the act, and the answer does what
   it does today.
2. **Texts.** The lane review's decision text and the `[lane]` message of
   `kept.message` say that an answer starts the lane's next round, and that a
   lane whose open items wait only on an act of the owner is parked, not
   answered.
3. **No round on an unchanged repeat.** When a round ends with exit 10 and,
   beside the round before it, has the same judged commit, the same main it
   rejoined, the same lane tests' digest and the same set of failing lane
   tests as its only open items, with no answer, judgment or amendment
   recorded between the two, the Supervisor starts no next round. It raises
   an item to the kept agent naming the two rounds, which the agent answers
   to start the next round or parks under item 1.

## Verification

- Test: an answer to a parked item's lane starts no round until the agent
  answers the item; `park` on an item that does not start a round, or on one
  not pending, is refused.
- Test: a parked item is not delivered again and is not marked `silent`
  through two turn ends of the kept agent without an answer.
- Test: after two rounds that differ in none of the inputs item 3 names, the
  Supervisor's steps hold no round step of that lane and one pending item
  names the two rounds; a difference in any one input starts the next round
  as today.

## Preconditions

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- The period of the lane review stays three (docs/specs/escalation.md item 1).
- Stopping the rounds of TDF lane 7bb7bd73-1 now is not this work.

## Execution notes

- Park: `park` in `harness/farm/lane_agent.py` (wired in `scripts/investigate.py` and `scripts/inv`) refuses an item that is not a pending item of the lane, does not carry `starts_round`, or is not held by the kept agent. It writes `parked` on the item's kept record. `Carrier.step` returns at once for a parked item, so there is no redelivery and no `silent`. `Farm.resume` starts no round when another item of the lane is parked and pending, and re-points the held step to the parked item. `scripts/status_view.py` shows `parked_until`; `page_view.waiting_on` says parked. A notice of a kept item reaches the main session only when its lane is closed or the item is in state `main` (`with_agent` of `harness/supervisor/supervisor.py`), and a parked item is never in state `main`, so while the agent holds a parked item no notice tells of it; once the lane is closed the main session answers it in the agent's place.
- Texts: `kept.PARK_TEXT` is added to the `[lane]` message of every item that starts a round, after the lines its kind already gives; the lane review's decision text says the same.
- Unchanged repeat: round records had no lane tests digest, so `lane_stage.tested` now writes `lane_tests_digest`. Rounds recorded before it cannot match and start the next round as today. `Farm.repeat_item` raises a `lane-repeat` item (`kept.REPEAT`) after the review check, comparing `judged_commit`, `lane_tests_digest`, `rejoin.main`, the failing lane-test set (only `lane-test` open items), `judgments`, `answers`, `amendments_told`, and no new `escalation_answers`.
- Premise found wrong: `agent_case` of `harness/supervisor/supervisor.py` reads `item['case']`, which nothing writes, so `AGENT_CASES['silent']` never fires from the carrier's `silent` flag. Left unchanged.
- Checked with disposable tests only (parked item through two turn ends sends nothing and is not `silent`; each input of the repeat check makes it not a repeat), plus the existing `test_kept_wait_item`, `test_status_view`, `test_supervisor`, `test_busy_wait`. Not exercised: `resume` with a parked item against a live Supervisor, and `park` refusals against a live queue. `ruff check` adds no errors to the touched files.

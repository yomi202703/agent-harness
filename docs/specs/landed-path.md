# landed-path

## Aim

`LANDED` items stay in the main checkout's record store and are never
committed, so the home folder their answer command names no longer stops
`scripts/records.py carry`. In use, carry in agent-harness, MSprimary and TDF
lands the stored records it names while `LANDED` items holding the home folder
stand in the store.

## Scope

1. `carry_plan` in `scripts/records.py` leaves out of what `carry` lands:
   every item whose `type` is `LANDED` and that the selected main does not
   hold; every answer and withdrawal whose `input` names such an item in
   `_dev/farm/records/`; and every answer and withdrawal whose `input` is
   missing, is not a string, or names no item found on the selected main or in
   `_dev/farm/records/`. Such a record stays in `_dev/farm/records/`
   uncommitted, as an item of no lane does. An item whose `type` is missing
   or other than `LANDED` is not a `LANDED` item. `carry` lands the rest of
   what it names while such records stand in the store.
   Of the items, answers and withdrawals of a lane whose PR merged without
   them, which `carry` lands today, only the records this item names stop
   being carried; every other one, an ESCALATION item and its answers and
   withdrawals among them, is carried as now.

## Verification

- Test: in a repository made for the test in a temporary directory, whose
  `.agent-harness.json` names `service` `local`, and whose record store holds two `LANDED`
  items naming the home folder, an answer to the first, a withdrawal of the
  second, an answer whose `input` names no item anywhere, an answer with no
  `input`, a withdrawal whose `input` is a number, and other records carry
  names, an ESCALATION item of a merged lane and its answer, an item of a
  merged lane with no `type` and an answer to a `LANDED` item already on main
  among them,
  `scripts/records.py carry` lands the other records on the repository's local
  main; that main then holds none of
  the seven records named first, and each stays in `_dev/farm/records/`
  (item 1).

## Preconditions

- The record stores of agent-harness, MSprimary and TDF hold the home folder
  in no record other than `LANDED` items.
- On main, `harness/farm/registry.py` writes an opened lane's `worktree`, and
  `escalate` of the Supervisor's farm engine in `harness/supervisor/farm.py`,
  the one writer of ESCALATION items (`harness/farm/controller.py` is not on
  main), writes an ESCALATION item, with
  the home folder spelled `~`.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.

## Non-goals

- The text `write_landed` in `harness/farm/integrate.py` writes into a
  `LANDED` item, its answer command naming the main checkout by its absolute
  path included, is not changed.
- The publication leak scan of `scripts/repo_policy.py` and
  `harness/leak-check/` is not changed.
- `LANDED` items and their answers already on main are not removed.
- How `carry` treats a stored `.json` record that is not valid JSON or whose
  JSON is not an object is not changed.
- A stored record that item 1 does not name and that holds the home folder
  still stops carry.
- `lane_input_files` and the lane's record commit in
  `harness/farm/integrate.py` are not changed.

## Follow-ups

- t-ah-35b209de6ae8a58cb6588ebe2e45772d: Investigate replacing the owner's home folder with ~ where records and other published text are written or copied, as an improvement of leak-check, so that a home path is turned into ~ instead of only being refused by the publication leak scan.
- t-ah-07c6fa23cb0be783f68a1223af45ca4f: Once this work is on main, run scripts/records.py carry in the main checkouts of agent-harness, MSprimary and TDF and confirm that each lands its stored records while the LANDED items holding the home folder stay in the store.

## Execution notes

- `carry_plan` in `scripts/records.py` now also leaves out a `LANDED` item the selected main does not hold, an answer or withdrawal whose `input` is not a string or names no item on the selected main or in the store, and one that names a `LANDED` item only the store holds. Every other record it carried before is still carried.
- Guard: `tests/test_carry_landed.py` (the Verification test), with its line in `tests/EVIDENCE.jsonl`; RED on the lane's base, GREEN on the change. `tests/` without the Supervisor tests passes.

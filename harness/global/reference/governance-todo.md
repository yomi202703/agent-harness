# The TODO queue

Read this when reading `docs/TODO.jsonl` to pick the next item, when writing to it, or when judging whether a line belongs on the queue at all. Reading comes first because three of the rules below bind the reader. The row shape is settled by running the queue validator named below; what is here is what no command decides.

## the TODO queue's unobservable rules

`docs/TODO.jsonl` contains one work item per line. A question, measurement prompt, or other non-work line that cannot supply an observation showing the work is finished does not enter the queue.

- A reader takes the lower `p` first.
- Items with the same `p` stay in file order.
- A finished item is deleted rather than marked complete.

`scripts/check_todo.py` checks the record and command shape but never executes `done`; executing data would turn the queue into a script. The checker cannot enforce which item a reader takes, cannot observe the order in which a reader reads equal-priority items, and cannot know when an item has finished, so the three reader-and-writer rules above bind the writer and reader directly.

## a queue with a policy file

A repository may keep `TODO.policy.json` beside its queue (d-ah-20261006-210203, replaced by d-ah-20261007-021526). Its presence turns on rules the validator enforces only there: every row carries an `id`, and every row the policy does not list as grandfathered carries a `decision` naming the unit that is its plan, the envelope a worker builds inside and a reviewer judges against. Without the file the validator behaves as it always has, so a repository that has not opted in changes nothing. The validator's messages state the rules; what is here is what it cannot observe.

The queue scripts still implement the original policy format described here. The successor, d-ah-20261007-021526, defines grill-run v2's retained rows with four statuses, immutable priority and `acceptance` in place of `done`; consult it for the rules that replace deletion and priority edits when that format is adopted.

- A row's id is never written by hand. In a repository with a policy, its own `scripts/new_todo.py add` allocates the id and appends the row; it refuses a queue without a policy.
- A changed task is a new row with a new id. Once a row's id is committed, its task text, its finish check and its decision do not change; editing it is refused at commit, while changing its priority or removing the row stays open.
- The grandfathered list is written once, by `new_todo.py backfill` when the policy is first enabled, and is not added to afterwards.
- When a repository without `scripts/new_todo.py` wants these rules, it is the retrigger of d-ah-20261006-210203 (replaced by d-ah-20261007-021526), not a copy of the script.

## the "won't do" lookup

- A "won't do" is recorded in decisions only (the dated call, with rationale) and removed from TODO; do NOT keep a "won't-do" index in TODO (it duplicates decisions and bloats the queue). When you need the list of rejected items to avoid re-proposing one, grep decisions (and archive) for the dated "won't do" calls before proposing. Under the unit form, a "won't do" is an ordinary unit whose `choice` states the rejection; grep `docs/decisions/units/` (or the path the freeze pointer names) the same way.

## what is not TODO

The same lookup that keeps won't-do off the queue keeps these off it too; they belong in decisions, in another repo's queue, or nowhere:

- A freeze ritual: draft an intent record, grill, "owner ratifies" a standing convention.
- Other-session or other-repo work: "do not edit X from this repo", "lives in skill Y".
- A done-elsewhere pointer: the work already shipped, the line is a reminder.
- A won't-do still sitting on TODO (won't-do lives in decisions; the lookup is the previous section).
- An Active item that says do not start.
- A Deferred item whose trigger is waiting for the owner to approve a default the pass itself should enact or BLOCK on.

A maintenance pass that sees one of these and does not name it has not judged the queue. Surfacing is the job; deleting owner-authored lines is not.

# The TODO queue

Read this when reading a TODO queue to pick the next item, when writing to it, or when judging whether a line belongs on the queue at all. Reading comes first because three of the rules below bind the reader. The row shape is settled by running the queue validator named below; what is here is what no command decides.

## reading the queue

A tree that keeps `docs/rows/` holds one state record per row there, and
`python3 ~/harness/agent-harness/scripts/todo_v3.py ready --root <repo>` prints
its rows that can be started now; such a tree holds no `docs/TODO.jsonl`
(docs/specs/local-main-pr-only.md item 2). The rest of this section and the
sections below describe `docs/TODO.jsonl`, which a tree without `docs/rows/`
still keeps.

`docs/TODO.jsonl` contains one work item per line. A question or measurement
prompt that cannot supply an observation showing the work is finished does not
enter the queue. Lower `p` comes first; ties rank by `id`, oldest first
(d-ah-20261007-031909, replacing the file-order tie rule). File order has no
meaning. Every queue script writes rows sorted by `(p, id)`, restoring that
order on its next write; validation never refuses an unsorted file. In v2, the run
ranks a row by the lowest priority of itself and the rows waiting on it, without
rewriting `p` (d-ah-20261007-021526, superseded by d-ah-20261013-122756, d-ah-20261016-171129, d-ah-20261019-003909).

`scripts/check_todo.py PATH` validates data without executing its command. Its
`TODO-SHAPE legacy`, `TODO-SHAPE v2` or `TODO-SHAPE v3` line identifies
the file's format. No commit hook checks a queue; run the TODO validator
directly to inspect one.

## legacy queues and adoption

A file adopts v2 when **any row has `status`, `acceptance`, `reason` or `origin`**.
Recognition is file-wide: a mixed queue is refused, rather than interpreting
rows individually. A file with none of those fields stays legacy, with its
previous three required fields and optional policy rules. No other repository
needs to be edited to keep using the shared validators. Adoption requires the
existing `TODO.policy.json`; no new policy key or marker file is needed. Empty
files have legacy shape; an adopted queue's retained rows prevent it becoming
empty. The git guard refuses reverting an adopted queue, deleting it or removing
its policy.

Phase 1 adoption is exactly one edit of every existing row: rename `done` to
`acceptance` with the same command, and set `status` to `open`. No other task
field changes in that migration. Existing missing decision/path metadata stays
under the existing policy exemptions until the separate phase 4 inventory.
Existing rows that share a unit are retained too; the one-row admission rule
applies to new admissions, not retroactive regrouping of those rows.

## v2 rows and the queue writer

The executable row contract lives in the queue validator. V2 retains rows
with four statuses: `open`, `waiting_owner`, `blocked`, `done`. The waiting and
blocked statuses carry a non-empty `reason`. `acceptance` is optional and keeps
the former command restrictions. New rows carry `owned_paths`; one initial row
admits a unit, and further rows carry `origin` naming the row or seat they came
from (d-ah-20261007-022107, superseded by d-ah-20261007-111159). No red-first rule applies.

`scripts/new_todo.py add` reads a row without an id from stdin, allocates its id
and writes it as `open` unless a waiting/blocked status was supplied.
`scripts/new_todo.py update --id ROW` reads only `status`, `reason`, `depends_on`
changes from stdin. It refuses `done`: the reviewer declares completion with
`scripts/run_todo_done.py PATH --reviewer-ok ROW`. That command runs the row's
optional `acceptance`, refuses unfinished dependencies, and sets `status: done`
only after reviewer ok and a passing or absent check. Its default audit and
`--exit-on-satisfied` remain read-only; a passing command alone is not completion.
The writer and staged guard refuse changing a done row to another status: a
returning defect takes a new row (d-ah-20261007-021526, superseded by d-ah-20261013-122756, d-ah-20261016-171129, d-ah-20261019-003909).
For a legacy queue, every audit command still runs from the installation's
repository root, as before adoption, including audits of other repositories.
Only v2 commands use the queue's repository root when its file is under
`docs/`; a v2 file elsewhere uses the installation root.
A worker reports; only the reviewer declares completion (d-ah-20261007-021526, superseded by d-ah-20261013-122756, d-ah-20261016-171129, d-ah-20261019-003909).

When run against staged changes, the shared validator freezes existing `id`,
`decision`, `body`, `p`, `owned_paths`, `acceptance` and provenance `origin`,
refuses row removal, and requires a script-issued receipt for mutable state
and new rows. Receipts live
in the **per-worktree** git directory at `todo-writes/`, bound to the absolute
queue path, HEAD queue lines and proposed lines, independent of line order.
Line contents and multiplicity remain bound; a reorder needs no receipt and
does not invalidate an existing receipt. A script cannot launder a manual
state edit through a later update; a receipt for different HEAD queue contents
or proposed lines does not authorise the commit. This is a cooperative guard for agents who
can already write `.git`, not an authentication boundary against that access.
The unit review receipts, derivability and superseded-unit checks of
d-ah-20261006-210203 landing 2 (queue semantics replaced by d-ah-20261007-021526, superseded by d-ah-20261013-122756, d-ah-20261016-171129, d-ah-20261019-003909)
are separate admission/dispatch/integration responsibilities; this phase does
not change them.

## legacy reader rules

These rules remain in force **only for legacy queues**. V2's run selects rows
and writes reviewed statuses; it retains finished rows as described above.

- A reader takes the lower `p` first.
- Items with the same `p` stay in file order.
- A finished item is deleted rather than marked complete.

Every script writes the queue sorted by `(p, id)`, so equal-`p` rows in file
order are oldest id first; line order carries no other meaning under
d-ah-20261007-031909. An unsorted file is accepted and sorted on the next write.

The checker cannot enforce which item a reader takes, cannot observe the order in which a reader reads equal-priority items, and cannot know when an item has finished. Those judgments bind a legacy reader; v2 delegates them to its run
and reviewer.

## a queue with a policy file

`TODO.policy.json` enables ids and decision references in both formats. Every row
carries a script-allocated id, and every row not in the fixed `grandfathered`
list names its decision unit. `new_todo.py backfill` enables that policy once;
the list cannot grow afterwards. A changed task takes a new id. For legacy
queues only, priority edits and deletion remain allowed and the finish command
is called `done`. A repository without its own `scripts/new_todo.py` wanting
these rules is the retrigger of d-ah-20261006-210203 (replaced by
d-ah-20261007-021526, superseded by d-ah-20261013-122756, d-ah-20261016-171129, d-ah-20261019-003909), not a reason to copy the script.

## the "won't do" lookup

- A "won't do" is recorded in decisions only (the dated call, with rationale) and removed from a legacy TODO queue; an adopted queue retains the row and the run applies its reviewed status. Do NOT keep a "won't-do" index in TODO (it duplicates decisions and bloats the queue). When you need the list of rejected items to avoid re-proposing one, grep decisions (and archive) for the dated "won't do" calls before proposing. Under the unit form, a "won't do" is an ordinary unit whose `choice` states the rejection; grep `docs/decisions/units/` (or the path the freeze pointer names) the same way.

## what is not TODO

The same lookup that keeps won't-do off the queue keeps these off it too; they belong in decisions, in another repo's queue, or nowhere:

- A freeze ritual: draft an intent record, grill, "owner ratifies" a standing convention.
- Other-session or other-repo work: "do not edit X from this repo", "lives in skill Y".
- A done-elsewhere pointer: the work already shipped, the line is a reminder.
- A won't-do still sitting on TODO (won't-do lives in decisions; the lookup is the previous section).
- An Active item that says do not start.
- A Deferred item whose trigger is waiting for the owner to approve a default the pass itself should enact or BLOCK on.

A maintenance pass that sees one of these and does not name it has not judged the queue. Surfacing is the job; deleting owner-authored lines is not.

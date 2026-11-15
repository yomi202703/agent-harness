# herdr-ops: quote from the whole tracked tree; refuse self-contradicting reviews

## Scope

Build decision d-ah-20261017-183604:

> round.py and deliver.py accept a quotation that appears verbatim in any file tracked at the lane's base commit, not only the row and its decision unit; free text stays refused, the owner's own words stay marked as the owner's, and new_todo.py add still refuses a row whose quotation is not the whole choice of its decision unit. review_summary.py refuses a review report that closes a handed item and in the same report marks a finding left_behind on that item or on any item with the same root.

This bound holds for v3 (Spec) rows exactly as for v2 rows. docs/specs/todo-v3.md section 3.3 removes the row's own `quote` field and its verbatim check against a decision; it does not remove the bound d-ah-20261017-022706 puts on text the orchestrator sends to workers:

> deliver.py --resolve-key sends only quotations that appear verbatim in the row or its decision unit; a question they do not answer goes to the owner, and the owner's own words are sent marked as the owner's.

d-ah-20261017-183604 widens where those quotations may come from and keeps that bound. For a v3 row the row's spec is part of the tracked tree. Done when an approach brief or answer quoting any tracked file at the base is accepted, free text is still refused, and a report that closes an item and re-raises it as left_behind is refused.

Answers no longer carry this bound (docs/specs/discard-words.md item 9, superseding the answer part of d-ah-20261017-022706 and d-ah-20261017-183604): an answer to a worker's question is the main session's text, delivered as written with no quotation check against tracked files and no `Owner's own words:` marking, whether or not the main session asked the owner first. `new_todo.py add`'s row quotation is unchanged.

## Owned paths

- `skills/herdr-ops/scripts/**`

## Acceptance

`python3 -m pytest -q skills/herdr-ops/scripts/tests`

## Non-goals

No new permanent tests. No change to the exit codes of round.py.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices.

## Execution notes

Reconciliation 3aed0a02a9d52fff18a524fa811ab1b27c2a987e t-ah-20261018-000115 DONE: Whole-tree quotes landed; 8:2 to a new row.


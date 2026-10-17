# herdr-ops: quote from the whole tracked tree; refuse self-contradicting reviews

## Scope

Build decision d-ah-20261017-183604:

> round.py and deliver.py accept a quotation that appears verbatim in any file tracked at the lane's base commit, not only the row and its decision unit; free text stays refused, the owner's own words stay marked as the owner's, and new_todo.py add still refuses a row whose quotation is not the whole choice of its decision unit. review_summary.py refuses a review report that closes a handed item and in the same report marks a finding left_behind on that item or on any item with the same root.

For a v3 row the row's spec is part of the tracked tree. Done when an approach brief or answer quoting any tracked file at the base is accepted, free text is still refused, and a report that closes an item and re-raises it as left_behind is refused.

## Owned paths

- `skills/herdr-ops/scripts/**`

## Acceptance

`python3 -m pytest -q skills/herdr-ops/scripts/tests`

## Non-goals

No new permanent tests. No change to the exit codes of round.py.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices.

# herdr-ops: pin quotation sources to the lane base

## Scope

Fix the finding left open when lane quotes-whole-tree landed (3aed0a02), as the outside check stated it in round 8:

`skills/herdr-ops/scripts/deliver.py` `--quotation-base` only checks that the commit is an ancestor of the worktree HEAD, not that it is the lane's base, so a standalone caller can pin a lane commit that contains files the worker wrote and then have those files accepted as quotation sources.

Done when a quotation base that is not the lane's base is refused and the suite below passes.

## Owned paths

- `skills/herdr-ops/scripts/**`

## Acceptance

`python3 -m pytest -q skills/herdr-ops/scripts/tests`

## Non-goals

No new permanent tests. No change to which files at the base may be quoted.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices.

## Execution notes

Reconciliation 245302733f32f5f378d527ea65b774bb58dc034a t-ah-20261018-010002 DONE: deliver.py refuses a quotation base that is not the lane's base; landed on the owner's word


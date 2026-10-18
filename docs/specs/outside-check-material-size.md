# herdr-ops: outside-check material carries the reached code, not whole related files

## Scope

On 2026-10-18 lane review-roles-1 round 2 sent the ChatGPT outside check a material of 873,578 bytes: 43,519 for row, spec, decision and diff; 182,437 for the 9 changed files in full; 647,322 for 39 related (calling and called) files in full, of which `skills/chatgpt-app/scripts/ask.py` alone was 233,665. The send timed out in its check stage after 1800 s, so the outside check never completed and the round stopped.

Finished behaviour: a related file enters the outside-check material as the definitions in it that call, or are called by, the changed code, each with its path and line numbers, instead of its full text. Changed files still go in full.

## Owned paths

- `skills/herdr-ops/scripts/outside_check.py`

## Acceptance

`python3 -m pytest -q skills/herdr-ops/scripts/tests`

## Non-goals

No new permanent tests (d-ah-20261018-042132).

## Agent discretion

Apply docs/specs/todo-v3.md.

## Execution notes

Reconciliation bb4dcb2c0482d54514797832da50464f74f6a123 t-ah-20261018-050714 CONSOLIDATE: The owner chose splitting over trimming: 「大きすぎるなら分割して別セッションにおくる」 Target: t-ah-20261018-050948.


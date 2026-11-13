# herdr-ops: an outside-check material too large for one ChatGPT send is split across conversations

## Scope

On 2026-10-18 lane review-roles-1 round 2 sent the ChatGPT outside check a material of 873,578 bytes (43,519 for row, spec, decision and diff; 182,437 for 9 changed files in full; 647,322 for 39 related files in full). The send timed out in its check stage after 1800 s, the outside check never completed and the round stopped. The owner's answer: 「大きすぎるなら分割して別セッションにおくる」.

Finished behaviour: when the ChatGPT outside-check material is larger than one send carries, `outside_check.py` splits it into parts, each starting with the row, spec, decision and diff, and the files divided between the parts with no file cut. Each part is sent as its own new ChatGPT conversation. The check completes only when every part has answered, and its findings are those of all parts together. A material that fits one send is sent as now.

## Owned paths

- `skills/herdr-ops/scripts/outside_check.py`

## Acceptance

`python3 -m pytest -q skills/herdr-ops/scripts/tests`

## Execution notes

Reconciliation 6684a5580bc690f239b1dfc274a76f09f19533fb t-ah-20261018-050948 DONE: Oversized ChatGPT outside-check material is split into parts sent to separate conversations, and findings are combined.


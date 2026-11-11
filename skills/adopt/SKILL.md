---
name: adopt
description: Admit an investigated Spec to the TODO queue, only when the owner types /adopt NAME.
---

# adopt

| Caller choice | Selection |
| --- | --- |
| When to use | After the owner types `/adopt NAME`, run `HERDR_ENV=1 python3 AGENT_HARNESS/scripts/investigate.py adopt --transcript PATH --worktree WORKTREE` from the investigated repository's main checkout, AGENT_HARNESS being the agent-harness checkout and WORKTREE a worktree of that repository on the session's own branch (create one with `git worktree add` from the remote's main when the session has none); it admits that investigation's bare-checked Spec as a TODO row, committed on that branch, lands that branch's records PR without the owner's merge when the branch holds records only, and closes its agent's tab; `/adopt NAME yolo` makes the row yolo, whose lane PR the farm merges once ready. Report the row id and the landing it prints. |
| Owner authority | Only the owner adopts a Spec; never initiate admission on the session's judgment. |

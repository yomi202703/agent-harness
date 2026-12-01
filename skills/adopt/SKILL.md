---
name: adopt
description: Admit an investigated Spec to the TODO queue, only when the owner types /adopt NAME.
---

# adopt

| Caller choice | Selection |
| --- | --- |
| When to use | After the owner types `/adopt NAME`, run `HERDR_ENV=1 python3 AGENT_HARNESS/scripts/investigate.py adopt --args TEXT` from the investigated repository's main checkout, TEXT being the arguments of the owner's `/adopt` as typed and AGENT_HARNESS the agent-harness checkout; no session worktree is needed. It merges the main selected by `.agent-harness.json` (local main or freshly fetched GitHub or Bitbucket main) into the investigation's branch `investigate/NAME`, admits that investigation's bare-checked Spec there as a TODO row, committed on that branch, closes its agent's tab and starts the controller pass that opens the row's lane from that branch, whose PR carries the Spec, the admission and the implementation; no records PR lands. When a row the idea row depends on is not done on main, it admits nothing and names those rows: the owner types `/adopt NAME` again once they are done. In a repository whose `.agent-harness.json` names a `service` other than `local`, it also admits nothing when the leak scan of the Spec or of the `/adopt` text fails: that Spec or text is rewritten before `/adopt` is typed again. `/adopt NAME yolo` makes the row yolo, whose hosted lane PR the farm merges once ready. The farm automatically merges all ready local lane PRs. Report the row id it prints; the lane's start is the controller's to report. |
| Owner authority | Only the owner adopts a Spec; never initiate admission on the session's judgment. The session passes the owner's `/adopt` arguments as typed; no tool checks that the owner typed them. |

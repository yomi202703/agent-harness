---
name: adopt
description: Admit an investigated Spec to the TODO queue, only when the owner types /adopt NAME.
---

# adopt

| Caller choice | Selection |
| --- | --- |
| When to use | After the owner types `/adopt NAME`, run `HERDR_ENV=1 python3 AGENT_HARNESS/scripts/investigate.py adopt --transcript PATH` from the investigated repository, AGENT_HARNESS being the agent-harness checkout; it admits that investigation's Spec as a TODO row and closes its agent's tab. Report the row id it prints. |
| Owner authority | Only the owner adopts a Spec; never initiate admission on the session's judgment. |

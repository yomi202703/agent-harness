---
name: barecheck
description: Run the bare check of an investigation's current Spec, only when the owner types /barecheck NAME.
---

# barecheck

| Caller choice | Selection |
| --- | --- |
| When to use | After the owner types `/barecheck NAME`, run `HERDR_ENV=1 python3 AGENT_HARNESS/scripts/investigate.py idle --name NAME` from the investigated repository's main checkout, AGENT_HARNESS being the agent-harness checkout; it starts the bare check of that investigation's current Spec in the background, and the findings reach the investigate agent's tab when it completes. Report whether it started (`checking`), the Spec is the one already checked (`unchanged`), or a check is still running and nothing started (`running`; the owner types it again once that check's findings arrive). |
| Owner authority | Only the owner starts a bare check: run `idle` only on the owner's `/barecheck NAME`, never on the session's judgment; no tool checks that the owner typed it. The one exception is a yolo investigation (`/investigate NAME yolo`), whose own agent runs `investigate.py idle --name NAME` itself. |

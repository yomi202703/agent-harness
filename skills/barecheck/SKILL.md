---
name: barecheck
description: Run the bare check of an investigation's current Spec, only when the owner types /barecheck NAME.
---

# barecheck

| Caller choice | Selection |
| --- | --- |
| When to use | After the owner types `/barecheck NAME`, run `HERDR_ENV=1 python3 AGENT_HARNESS/scripts/investigate.py idle --name NAME --transcript PATH` from the investigated repository's main checkout, AGENT_HARNESS being the agent-harness checkout and PATH the transcript of the session the owner typed it in; it starts the bare check of that investigation's current Spec in the background, and the findings reach the investigate agent's tab when it completes. Report whether it started (`checking`), the Spec is the one already checked (`unchanged`), or a check is still running and nothing started (`running`; the owner types it again once that check's findings arrive). |
| Owner authority | Only the owner starts a bare check; never run it on the session's judgment. The one exception is a yolo investigation (`/investigate NAME yolo`), whose own agent runs `investigate.py idle --name NAME` itself, with no `--transcript`. |

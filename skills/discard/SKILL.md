---
name: discard
description: Put an investigation that will not be adopted in the Trash, only when the owner types /discard NAME.
---

# discard

| Caller choice | Selection |
| --- | --- |
| When to use | After the owner types `/discard NAME...`, run `python3 AGENT_HARNESS/scripts/investigate.py discard --transcript PATH` from the investigated repository; it closes each agent's tab and puts `docs/specs/NAME.md` and `_dev/explore/NAME/` in the Trash. |
| Owner authority | Only the owner discards; the names come only from the owner's own `/discard` in the transcript, and an adopted (tracked) Spec is refused. |

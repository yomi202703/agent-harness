---
name: chatgpt-app
description: Ask the signed-in ChatGPT desktop app and capture its reply; not browser automation or tool-using agents.
---

# chatgpt-app

```bash
python3 ~/.claude/skills/chatgpt-app/scripts/agent.py --help
python3 ~/.claude/skills/chatgpt-app/scripts/agent.py send --await --prompt-file /path/prompt.txt --file /path/material.pdf
```

Start `send` and `reply` with `--await` as a Bash command with
`run_in_background`, and wait for its completion notification: it ends with the
invocation's final record and `next`. When asked about a send that is still
running, answer from `agent.py look INVOCATION_ID` or the invocation record
(`agent.py invocation INVOCATION_ID`).

Write the prompt in English, self-contained for a new conversation and in your
own words. Quote the owner's words only when the wording itself is what you ask
about. Every prompt has these seven headings, in this order:

| heading | what goes under it |
| --- | --- |
| `## Request` | what is to be decided, the kind of answer and its language |
| `## Background` | the facts needed for the answer |
| `## Current state` | the method, events and results so far |
| `## Constraints` | what cannot change, the owner's decisions among it |
| `## Options` | the options and their weak points |
| `## Unknowns` | what is not known |
| `## Questions` | numbered questions |

A part with nothing to say holds `None.`. A reply tells only what is new. Send
material with `--file`, once per file, instead of pasting it. A read (`fetch`,
`read --all`) saves the conversation's files and names their paths.

Keep a supplied prompt file as provided. Request JSON only when a program
consumes the answer; otherwise let the conversation choose its format.

Choose whether the task calls for a new question or a follow-up to an existing
conversation, how much time it deserves, and whether preserving the existing
reasoning effort with `--effort keep` is appropriate.

Assess uncertain outcomes through invocation, attempt and conversation evidence
before deciding on a separate submission. Choose whether showing an issued
conversation would help the owner. Interpret the answer and judge whether it
meets the task.

When repairing, consult `agent.py verify --help` for check selection and
[ui-contract.md](reference/ui-contract.md) for UI assumptions and proof details.
Consult [parallel.md](reference/parallel.md) for resource behavior,
[faq.md](reference/faq.md) for underlying conditions, and
[owner-view.md](reference/owner-view.md) when giving the owner screen instructions.
When integrating code, read the API of `scripts/client.py` from its code.

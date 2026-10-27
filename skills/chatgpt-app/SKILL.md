---
name: chatgpt-app
description: Ask the signed-in ChatGPT desktop app and capture its reply; not browser automation or tool-using agents.
---

# chatgpt-app

```bash
python3 ~/.claude/skills/chatgpt-app/scripts/agent.py --help
python3 ~/.claude/skills/chatgpt-app/scripts/agent.py send --prompt-file /path/prompt.txt
```

Choose the prompt's meaning in English, quoting the owner's words verbatim.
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
When integrating code, consult the `scripts/client.py` API docstrings.

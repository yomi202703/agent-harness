---
name: opencode-ops
description: Choose the task, execution policy and completion criteria for OpenCode runs through the shared client.
---

# opencode-ops

Choose the prompt and working directory for the task. Use a harmless toy
prompt for a live check. Choose an agent appropriate to the work and decide
whether a model fallback is warranted when the free tier is throttled.

Choose `prompt_only()` when the model must reach nothing outside the prompt,
and choose its free model when the default does not fit:

```python
import client as oc
answer = oc.prompt_only(prompt, schema=schema)
```

Choose which tools and external paths the task needs. Express the intended
access in `permission` as `{action, resource, effect}` rules.

```python
text = oc.run(prompt, cwd=repo, permission=rules)
```

Choose `run()` when the client should own the process, or `run_command()`
when the calling application needs to coordinate its lifecycle.

Judge task completion from the answer and the required files or other
postconditions. Decide whether the reported failure warrants another
attempt, a model fallback, or a change to the task.

Consult `reference/opencode-manual.md` when maintaining the client.

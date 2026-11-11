---
name: claude-ops
description: Read before code in this repo calls the claude CLI, to choose the prompt, the answer schema and the model of a prompt-only call.
---

# claude-ops

Use the shared client interface in `scripts/client.py`:

```python
answer = cl.prompt_only(prompt, schema=schema)
```

`prompt_only()` is a prompt-only call: the model reaches nothing outside the prompt you pass.

Choose what the call needs:

- Choose the prompt; put everything the model must read into it.
- Choose `schema` when a program will consume the answer; without it the answer is text.
- Choose `model` only when the CLI's default does not fit the task.

Choose `prompt_argv()` and `judge()` when the process must stay with the caller.

Judge task completion from the answer against the task's postconditions.

Follow the runtime NEXT action after a refusal or failure.

For client maintenance, read `reference/claude-manual.md`.

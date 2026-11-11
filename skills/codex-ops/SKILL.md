---
name: codex-ops
description: Read before code in this repo calls Codex to choose task access, working directory, thread continuity, output schema and process ownership.
---

# codex-ops

Use the shared client interface in `scripts/client.py`:

```python
run = cx.run_exec(prompt, access=cx.READ_ONLY, cwd=repo, schema=schema)
run.payload, run.thread_id, run.usage
```

Choose `prompt_only()` when the model must reach nothing outside the prompt:

```python
answer = cx.prompt_only(prompt, schema=schema)
```

Choose what the task needs:

- Choose `READ_ONLY` for inspection, `READ_ONLY_NETWORK` for investigation needing live sources, or `WORKSPACE_WRITE` for edits in the working tree. Choose `BYPASS` only when containment comes from outside Codex. Choose `ISOLATED` when the task also needs restricted reads, and decide its readable and writable roots.
- Choose `cwd` and input/output locations to fit the task's sandbox boundary.
- Choose `resume=thread_id` when the task should continue an existing thread.
- Choose `schema` when a program will consume the answer.

Choose to own the process when its lifecycle must stay with the caller. Read `scripts/client.py` for the managed, caller-owned and pane-worker interfaces.

Judge task completion from the payload and required files against the task's postconditions.

Follow the runtime NEXT action after a refusal or failure.

For client maintenance, read `reference/codex-manual.md`, `scripts/remeasure.py` and the update API in `scripts/client.py`.

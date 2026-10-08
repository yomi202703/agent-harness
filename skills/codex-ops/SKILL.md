---
name: codex-ops
description: Read before code in this repo calls codex (`codex exec` or the TUI); the shared client owns the argv, pins and judgement, so a caller picks only access, cwd, resume and schema.
---

# codex-ops

Never build a codex command line by hand. Code in this repo links `scripts/client.py` as `<skill>/scripts/codex_client.py` (a relative symlink, with `requires = ["codex-ops"]` in registry.toml) and calls it:

```python
run = cx.run_exec(prompt, access=cx.READ_ONLY, cwd=repo, schema=schema)
run.payload, run.thread_id, run.usage
```

The client owns everything about codex: the binary and its version, model and effort, depth 0, auth, stdin, the strict schema, the argv, and how the run is judged. A caller chooses only what the run means:

- `access`: `READ_ONLY` to inspect with network off; `READ_ONLY_NETWORK` to investigate with live native web search and outbound network (including public GitHub/arXiv APIs), with no writable filesystem roots; `WORKSPACE_WRITE` to edit inside `cwd`; `BYPASS` only when something outside codex contains the worker. These leave reads open to the whole disk. `ISOLATED` closes them too: `isolated_profile(name, home=, writable=)` writes a permissions profile into the home the run loads, and `exec_argv(access=ISOLATED, profile=name, home=)` selects it; the caller owns the process and removes the profile after. `run_exec` refuses it.
- `cwd`: the tree the run works in. Under a sandbox, a path outside it fails quietly, so keep inputs and outputs inside it.
- `resume=thread_id` to continue a thread instead of starting fresh.
- `schema` when a program reads the answer; without it, `run.payload` is text.

A process the caller must own uses `exec_argv()` then `outcome()`; a herdr pane worker uses `tui_args()`.

A returned Run means the turn completed, not that the task did: a command the sandbox refused still ends in exit 0. Check the payload and any file the task had to write.

Every refusal or failure is `CodexOpsError`; `report()` is an ERROR line and a NEXT line, so do what NEXT says. A caller's own docs name only its own choices and point here.

## Reference

- `reference/codex-manual.md` - the dated measurements behind the client. For maintenance only.
- `scripts/remeasure.py` - re-measures them; `--live` spends plan allowance. `--live --admit` records a full pass in `~/.local/state/codex-ops/admitted.json`, which `check_version()` accepts beside `TESTED_VERSION`.
- `update_codex()` - upgrades a Homebrew codex when a build is pending and admits it with that suite; a herdr pane worker calls it before `tui_args()`, whose `UPDATE_ARGS` keep the TUI's own update prompt off.

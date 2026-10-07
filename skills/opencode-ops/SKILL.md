---
name: opencode-ops
description: Read before code in this repo calls opencode (`opencode run`); the shared client owns the argv, pins and judgement, so a caller picks only the prompt, cwd, agent and permissions.
---

# opencode-ops

Never build an opencode command line by hand. Code in this repo imports
`scripts/client.py` and calls it:

```python
import client as oc
argv = oc.run_command(prompt, cwd=repo)
text = oc.run(prompt, cwd=repo)
```

The client owns everything about opencode: the binary and its version, the
model pin, the `--format json` stream, the argv, and how the run is judged.
A caller chooses only what the run means:

- `prompt`: the message. Non-empty; a harmless toy prompt for live checks.
- `cwd`: the directory the run works in (`--dir`). Must exist; resolved
  absolute before it goes on the argv.
- `model`: default is the pin; pass another `provider/model` id only to fall
  back when the free tier is throttled.
- `agent`: e.g. `"plan"` for a no-edit run; default is the `build` agent.
- `permission`: a dict inlined as `OPENCODE_PERMISSION` to restrict the run,
  e.g. `{"edit": "deny", "bash": "deny", "task": "deny"}`. Deny is enforced
  even under `--auto`; the client never passes `--auto`.

Defaults you are restricting from: the `build` agent allows everything.
`read` is allow except `*.env` files, which are denied; `doom_loop` and
`external_directory` (any path outside `--dir`) ask. Nothing about the
defaults is safe to assume twice: they are quoted from the docs in the
manual and re-measured when the version moves.

A failure looks like this: exit 1 with a `{"type":"error"}` event on stdout
carrying the provider's message (bad model id), or exit 1 with usage text
and no JSON at all (bad flag). Exit 0 with no `text` part is a failure too.
`hole()` names the reason; `run()` raises it as an `OpencodeOpsError` kind.
Both use one parsed decision: any error event fails even with exit 0 and
partial text; otherwise a non-zero exit keeps its code and stderr. Only
exit 0 with a malformed stream is `protocol`. The exact measured
client-origin refusal is `origin-refused`; other process/provider failures
are `exit`. Quota messages are UNKNOWN on 1.18.35 (2026-10-07), so
`usage-limit` recognition stays inactive until a message is measured.

Subagents run through the `task` tool (`general` has full tool access;
`explore`/`scout` are read-only). Stop them with `"task": "deny"` in the
permission map (object form `{"task": {"*": "deny"}}` also measured).

Unattended runs must leave nothing at `ask`: there is nobody to answer the
dialog. In a non-interactive `run`, an `ask` is auto-rejected, not queued
(measured: an outside-`--dir` read fails with "The user rejected permission
to use this specific tool call." and the run exits 0 without stalling), so
pre-allow every path the run may touch, e.g. `external_directory` for its
input/output directories, and deny the rest.

A caller that owns the process uses `run_command()`, checks `hole()` is
None, then calls `read_output()`; the common case is `run()`, which builds
the command and uses the same parser and classification.

A returned string means the run completed with answer text, not that the
task did: always check the file the task had to write. Every refusal or
failure is `OpencodeOpsError`; `report()` is an ERROR line and a NEXT line,
so do what NEXT says. On a non-zero exit, keep stdout and stderr and do not
retry blindly: `hole()` names the reason (bad model, bad flag, free-tier
refusal), and most of them do not clear on retry.

## Reference

- `reference/opencode-manual.md` - the dated measurements behind the client.
  For maintenance only. Every fact carries the command, the output, the date
  (2026-10-07) and the version (1.18.35).

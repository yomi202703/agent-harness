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

A caller that owns the process uses `run_command()` then `hole()` +
`read_output()`; the common case is `run()`, which does all three.

A returned string means the run completed with answer text, not that the
task did: always check the file the task had to write. Every refusal or
failure is `OpencodeOpsError`; `report()` is an ERROR line and a NEXT line,
so do what NEXT says. On a non-zero exit, keep stdout and stderr and do not
retry blindly: `hole()` names the reason (bad model, bad flag, free-tier
throttle), and most of them do not clear on retry.

## Reference

- `reference/opencode-manual.md` - the dated measurements behind the client.
  For maintenance only. Every fact carries the command, the output, the date
  (2026-10-07) and the version (1.18.35).

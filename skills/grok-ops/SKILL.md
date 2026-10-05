---
name: grok-ops
description: Run grok from another agent through a client that owns the pin, depth 0, the tool filter, the structured-output route and the envelope; a caller chooses only cwd, tools, schema, deny rules and resume.
---

# grok-ops

The client `~/harness/agent-harness/skills/grok-ops/scripts/client.py` owns every grok fact and every run. A skill that calls grok links it once, from its own `scripts/` directory, and names `grok-ops` in its `requires` row in agent-harness's `registry.toml`:

```bash
cd ~/harness/agent-harness/skills/<skill>/scripts && ln -s ../../grok-ops/scripts/client.py grok_client.py
```

```python
import grok_client as gx                  # scripts/ is on sys.path when the script runs from there
schema = {"type": "object", "properties": {"findings": {"type": "array"}}, "required": ["findings"]}
try:
    run = gx.run_single(prompt, cwd="~/Projects/TDF", tools=("read_file", "grep"), schema=schema,
                        deny=("Bash(rm *)",), timeout=900)
except gx.GrokOpsError as exc:
    print(exc.report())                   # an ERROR line and a NEXT line; do what NEXT says, then stop
else:
    run.payload                           # a dict with every required key; run.session_id to resume
```

`run_single` is the one entry point, and these keywords are the caller's whole choice:

- `cwd`: the directory the worker runs in; `~` and relative paths are made absolute.
- `tools`: a tuple of filter names from `gx.FILTER_NAMES` (`read_file`, `grep`, `list_dir`, `run_terminal_cmd`, `search_replace`, `web_search`, `web_fetch`, ...), or `None` for every default tool. A name outside the set is refused before the run.
- `schema`: a dict, a JSON object schema with a non-empty `required` list. Add `tool_free=True` only when the job calls no tool at all (a classification of the prompt itself).
- `deny`: rules shaped `Prefix` or `Prefix(pattern)` with a prefix from `gx.DENY_PREFIXES` (`Bash`, `Write`, `Edit`, ...). They block the literal shape only; the directory is the containment.
- `resume`: an earlier `run.session_id`; `max_turns`: a positive int; `timeout`: seconds, default 900.

A `Run` means the envelope came back and the payload fits the schema. It does not mean the work happened: a permission cancel still ends in a fluent answer, so check the side effect you asked for. The owner's grok plan is cancelled, so a run can end in `usage-limit`; its NEXT says to move the job to another runtime, not to retry.

Maintenance, not dispatch: `python3 scripts/remeasure.py` checks the facts the client rests on against the installed grok (`--live` spends allowance), and `reference/grok-manual.md` is the measurement ledger behind them.

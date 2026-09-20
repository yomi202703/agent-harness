---
name: grok-ops
description: "Hot-path launch card another LLM reads immediately before calling grok. Use on grok -p, grok dispatch, grok CLI wiring, --json-schema, --tools, --deny, or permission cancel. Not the full grok manual."
---

# grok-ops

Another LLM reads this file immediately before calling grok. The hot path is the operator card below. If a run did no work, open `reference/faq.md`. Open `reference/grok-manual.md` only when a number or its warrant is required.

## Hot path

If you are dispatching now, the operator card is the whole hot path.

```bash
grok -p '<prompt, ending in an OUTPUT CONTRACT that embeds the schema>' \
  -m grok-4.6 --effort high \
  --tools "read_file,grep,list_dir,run_terminal_cmd" \
  --cwd /path/to/repo \
  --output-format json
```

- Pin `-m grok-4.6 --effort high` at the dispatch site. `--cwd` is the repo path.
- Stay on effort `high`. `xhigh` exists on 4.6 and not on 4.5; `max` exists on neither. A wrong level exits 1 before any API call, naming the allowed set.
- Omit `--json-schema` on a dispatch that needs tools. Put the schema in the prompt as an OUTPUT CONTRACT, pass `--output-format json`, and take the last JSON object from `text`.
- `--json-schema` is for a tool-free job only. The field to read then is `structuredOutput`.
- Omit `--permission-mode`. If a headless run must not stall on approval, pass `--always-approve` (it approves everything).
- Containment is `--deny` at the dispatch site. A deny rule written into the checkout stays inert until the folder is trusted.
- One bad `--tools` token voids the whole allow-list. `--disallowed-tools` has the same trap. Canary by counting tools: file/shell bound = token count + 2. A list that includes `web_search`/`web_fetch` is 6, not 4. 22 = allow-list void. 32 = the flag never reached the CLI. Filter names only; display names void the list.
- `--tools` takes filter names: `run_terminal_cmd`, `web_search`.
- Depth 0 is `--disallowed-tools Agent`. `--no-subagents` does not block spawning.
- A prohibition is `--deny 'Bash(rm *)'`. A bare typo prefix is inert. A pattern blocks that shape only; `unlink` still runs. Bare `Bash` removes the shell.
- Timeout is not a CLI flag. Wrap the process. Default 900s; seats 1800s.
- A second pass over the same material is `--resume <sid>` with `GROK_AUTO_COMPACT_THRESHOLD_PERCENT=35`.
- Crossing 200K doubles the rate, reportedly on the whole request, not the overage. The window is 500K; list price is the first 200K.
- If the side effect did not happen, treat it as a permission cancel. A fluent 7-second answer describing work it never did is the same shape. A stop after one turn is `--max-turns`, except that X/web backend search does not increment `num_turns`, so one turn alone is not a hole.
- Size the task up, not down. Do not assert a missing capability; enumerate the tools.
- `--deny NotebookEdit` (bare or parenthesised) exits 1 as an unsupported tool prefix. Read prefixes from the running CLI.
- This machine is already always-approve. `~/.grok/config.toml` sets it under `[ui]`, so omitting the permission flag still approves everything.
- Run `grok inspect` in the dispatch cwd. Inspect has no `--cwd` flag; cd first. It prints the instruction / hooks / skills / MCP / permission load that actually resolved.

## Read next

- `reference/faq.md`: triage and FAQ. permission cancel, `--json-schema`, `--tools` void, 22/32/bound, timeout. Next file when the hot path is not enough.
- `reference/grok-manual.md`: the measurement ledger. Open only when a number or its warrant is required. Wiring is §4; the flag table is §5.1. Triage ends in faq.md; do not come back here for a broken run.

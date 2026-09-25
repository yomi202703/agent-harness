---
name: grok-ops
description: Read immediately before calling grok; covers `grok -p`, dispatch wiring, `--json-schema`, tools, denies, and permission cancellation, not the full manual.
---

# grok-ops

Another LLM reads this file immediately before calling grok. The hot path is the operator card below. If a run did no work, open `reference/faq.md`. Open `reference/grok-manual.md` only when a number or its warrant is required.

Checked 2026-09-25 against grok CLI 1.0.41 (`4220f3b224a6`), `grok models`, `~/.grok/models_cache.json`, and docs.x.ai. The public headless page lags this CLI. Trust `grok --help` for flags.

## Hot path

If you are dispatching now, the operator card is the whole hot path.

```bash
grok -p '<prompt, ending in an OUTPUT CONTRACT that embeds the schema>' \
  -m grok-4.7 --effort high \
  --tools "read_file,grep,list_dir,run_terminal_cmd" \
  --cwd /path/to/repo \
  --output-format json
```

- Pin `-m grok-4.7 --effort high` at the dispatch site. `--cwd` is the repo path. An unpinned run takes `grok-4.7`, which `grok models` prints as the default. Do not pin `grok-4.7-build-fast`. The model cache describes it as 2× the price.
- Stay on effort `high`. It is the default. This CLI checks the level locally and exits 1 before any API call. The menu on `grok-4.7` is `xhigh, high, medium, low`. `max`, `none`, and `minimal` are rejected.
- Omit `--json-schema` on a dispatch that needs tools. Put the schema in the prompt as an OUTPUT CONTRACT, pass `--output-format json`, and take the last JSON object from `text`. Last measured on 1.0.24, where 3 of 6 tooled runs returned without calling a tool. Not re-run on 1.0.41.
- `--json-schema` is for a tool-free job only. The field to read then is `structuredOutput`.
- Omit `--permission-mode`. If a headless run must not stall on approval, pass `--always-approve` (it approves everything). `bypassPermissions` is the documented alias of that mode. `auto` and `acceptEdits` are not.
- Containment is `--deny` at the dispatch site. A deny rule written into the checkout stays inert until the folder is trusted.
- One bad `--tools` token voids the whole allow-list. `--disallowed-tools` has the same trap. Canary by counting tools: file/shell bound = token count + 2. A list that includes `web_search`/`web_fetch` is 6, not 4. 22 = allow-list void. 32 = the flag never reached the CLI. Those counts were taken before 1.0.41 and have not been re-counted. Filter names only; display names void the list.
- `--tools` takes filter names: `run_terminal_cmd`, `web_search`.
- Depth 0 is `--disallowed-tools Agent`. On 1.0.41, `--help` and the shipped user guide say `--no-subagents` disables spawning. The older measurement that it does not is not current evidence and has not been re-run. Pass `Agent` anyway.
- A prohibition is `--deny 'Bash(rm *)'`. A bare typo prefix is inert. A pattern blocks that shape only; `unlink` still runs. Bare `Bash` removes the shell.
- Timeout is not a CLI flag. Wrap the process. Default 900s; seats 1800s.
- A second pass over the same material is `--resume <sid>` with `GROK_AUTO_COMPACT_THRESHOLD_PERCENT=35`.
- Crossing 200K doubles the rate on the whole request, not the overage. For `grok-4.7` the window is 500K, list price is the first 200K ($2 / $0.50 cached / $6 output per 1M), and the rate at or above is $4 / $1 / $12.
- If the side effect did not happen, treat it as a permission cancel. A fluent 7-second answer describing work it never did is the same shape. A stop after one turn is `--max-turns`, except that X/web backend search does not increment `num_turns`, so one turn alone is not a hole.
- Size the task up, not down. Do not assert a missing capability; enumerate the tools. Use the vendor table in the manual.
- `--deny NotebookEdit` (bare or parenthesised) exits 1 as an unsupported tool prefix. Reconfirmed on 1.0.41. Read prefixes from the running CLI.
- This machine is already always-approve. `~/.grok/config.toml` sets `[ui] permission_mode = "always-approve"`. `yolo = false` on the same table does not override it. Omitting the permission flag still approves everything.
- Run `grok inspect` in the dispatch cwd. Inspect has no `--cwd` flag; cd first. Reconfirmed on 1.0.41. It prints the instruction / hooks / skills / MCP / permission load that actually resolved.

## Read next

- `reference/faq.md`: triage and FAQ. permission cancel, `--json-schema`, `--tools` void, 22/32/bound, timeout. Next file when the hot path is not enough.
- `reference/grok-manual.md`: the measurement ledger. Open only when a number or its warrant is required. Wiring is §4; the flag table is §5.1. Triage ends in faq.md; do not come back here for a broken run.

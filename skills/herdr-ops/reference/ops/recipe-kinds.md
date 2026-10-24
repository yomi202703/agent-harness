<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## Recipe

One run ledger, one report per attempt. For multiple workers run `wait_any.py`;
for a single-worker diagnostic run `wait_report.py` in the background (Claude Code: Bash `run_in_background`) and keep talking to the owner; you are re-invoked when it exits, with the report or an error code. `--kind` chooses the agent (`claude`, `codex`), defaulting to `claude`. `--model` is that agent's model id. For `codex`, omitted model and effort land on codex-ops' pin, and the argv is codex-ops' `tui_args`; read `codex-ops` for what it holds and what bounds the worker. Before a codex pane starts, `spawn.py` runs codex-ops' `update_codex()`: when Homebrew has a newer codex it upgrades it and admits it with `remeasure.py --live --admit`, which spends plan allowance and takes minutes; the result rides in `codex_update`. The TUI's own update prompt is off, because the brief's first Enter would pick "Update now" and type the rest into the shell (d-ah-20261005-002700). A codex-ops refusal, a failed upgrade or a failed admission included, is exit 2 `codex_refused`. For `claude`, `--model` is optional and is passed as `--model`; `--effort` is refused because that flag is unmeasured. Any other kind takes its argv after `--` and refuses `--model`.


For a bare `--kind codex` worker, read codex-ops' [manual](../../../codex-ops/reference/codex-manual.md)
for its environment setup, then pass the variables with `spawn.py --env KEY=VALUE`.
For `--kind claude`, pass `spawn.py --env CLAUDE_CONFIG_DIR=/path/to/separate-signed-in-directory`.
Sign in to that directory beforehand. Repeat `--env` for additional variables;
the pane shell receives and confirms them before the agent starts. The ledger, trace
and stdout record the keys only. Spawn state is `starting`, then `running` on confirmed
start or `failed` on failure; `wait_any.py` keeps watching a starting worker and emits
one terminal `failed` event for a failed start, or a nonterminal `infrastructure_hold`
event and a recheck of the pane when that start overlaps a recorded outage or sleep.

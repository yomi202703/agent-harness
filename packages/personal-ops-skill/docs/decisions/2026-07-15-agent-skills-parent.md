# agent-skills owns installation

The personal-ops implementation is now a package inside `~/Projects/agent-skills`.
The package remains the owner of stream, self-model, pattern-coach, self-harness,
and the personal-ops compatibility alias. The parent `registry.toml` and
`scripts/skillctl.py` own installation into Claude Code and Codex.

Runtime data locations do not change. Raw evidence remains under
`~/.local/share/personal-ops-*`, and bounded derived state remains under
`~/personal-ops`.

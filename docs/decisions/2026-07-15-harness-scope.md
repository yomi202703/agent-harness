# Harness scope

The canonical repository is `~/Projects/agent-harness`, not a skills-only
repository. It owns global guidance, custom agents, skills, and hook
definitions for Claude Code and Codex.

Claude's global guidance remains the exact owner-authored source. Codex receives
a generated `AGENTS.md` containing that source followed by a product adapter.
This preserves owner rules without sending Claude-only model names or paths to
Codex unchanged.

Machine-local settings, credentials, history, telemetry, caches, plugin state,
and MCP authentication remain outside the repository. Configuration wiring may
refer to canonical files, but the mutable local config files remain local.

Skill `_dev/` and the other declared protected paths are ignored but canonical
on disk. Installation fails before mutation when protected runtime state is
missing or differs. This rule exists because the first migration moved ignored
`_dev/` directories out of the active runtime until rollback restored them.

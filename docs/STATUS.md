# Current status

- This private repository is the canonical source for the owner's Claude Code and Codex harness. Its sole branch is `migrate-agent-skills`.
- The shared fleet surface contains exact global guidance, seven typed agents, and twenty-eight skills. Runtime directories are links to canonical packages, and protected skill `_dev/` state is guarded before replacement.
- Install, rollback, and adoption serialize through one portable per-user lock. Durable journals, preimage/postimage comparison, interrupted-group recovery, and the managed-set ledger protect every owned mutation and retire removed skills, agents, and MCP entries conservatively.
- Hook capabilities and typed-agent model mappings fail closed. MCP secrets remain environment references, and OpenCode reads the existing `.agents/skills` tree without gaining a third install surface.
- The latest mac-main install group is `20260719T023832-fae23a95`. The full 60-test suite, render check, skill validation, live audit, and Claude/Codex probe are green. OpenCode `1.18.3` is installed through the official Homebrew tap, and its dedicated live skill/config probe is green.
- The ivy methodology skill is retired. The separate ivy application in `~/Projects/ivy` remains self-contained and owner-maintained.
- Fleet transport is ready for the Windows desktop and second MacBook stages described in TODO. Four personal-data repositories remain local, secret-clean, and remote-less until the Windows host is prepared.
- Stream daily-review shards remain pending until the owner chooses a lower-cost model, a higher budget, or a delta-only redesign.

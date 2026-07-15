# agent-harness

Canonical source for the user's Claude Code and Codex harness.

## Owned surfaces

- `harness/global/CLAUDE.md`: exact global Claude guidance.
- `harness/generated/AGENTS.md`: generated Codex guidance containing the exact
  Claude guidance followed by a Codex surface adapter.
- `harness/agents/`: Claude typed agents and generated Codex custom agents.
- `skills/` and `packages/personal-ops-skill/skills/`: shared skills.
- `harness/config/hooks.toml`: canonical lifecycle hooks rendered for both clients.
- `harness/config/settings.toml`: Claude `settings.json` keys the harness owns
  outright, hooks aside. A declared key with an empty value claims the key and
  declares that it must carry nothing.
- `harness/config/mcp.toml`: secret-free shared MCP declarations.
- `harness/machines/`: path, interpreter, and device overlays for each PC.
- `scripts/harnessctl.py`: transactional install, audit, and rollback.

Machine-local settings, credentials, transcripts, telemetry, caches, and
private datasets stay outside this repository. Protected ignored state such as
skill `_dev/` remains on disk inside the canonical skill and is checked before
any runtime replacement.

Codex CLI `0.144.4` or newer is required. Version `0.139.0` was observed to load
the generated hook configuration without executing it and to reject models
accepted by the current configuration. `probe --check-binaries` enforces this
minimum.

## Commands

```sh
python3 scripts/render_harness.py
python3 scripts/harnessctl.py --machine mac-main doctor --source-only
python3 scripts/skillctl.py adopt-state --all --from claude --dry-run
python3 scripts/skillctl.py validate --all
python3 scripts/harnessctl.py --machine mac-main install --replace --retire-legacy --dry-run
python3 scripts/harnessctl.py --machine mac-main install --replace --retire-legacy
python3 scripts/harnessctl.py --machine mac-main audit
python3 scripts/harnessctl.py --machine mac-main probe --check-binaries
python3 scripts/harnessctl.py rollback <transaction-id>
python3 scripts/harnessctl.py sync pull
```

Claude skills are linked into `~/.claude/skills`; Codex skills into
`~/.agents/skills`. Global guidance is linked into `~/.claude/CLAUDE.md` and
`~/.codex/AGENTS.md`. Codex custom agents live under `~/.codex/agents` and
Claude typed agents under `~/.claude/agents`.

Claude `settings.json` is not replaced. Hook groups carrying the
`AGENT_HARNESS_HOOK` marker are reconciled while unrelated hooks are
preserved, and the keys declared in `harness/config/settings.toml` are taken
outright, because a key that holds one value between all comers has nowhere to
carry a marker and no way to be shared. Every undeclared key is left alone:
permissions, and the other keys the Claude UI writes at runtime, are never
written by the harness and are rejected from the declaration. Codex hooks are
rendered into a versioned
state directory before the runtime symlink changes, so a render cannot mutate
the active hook file outside a transaction. MCP entries are merged only when
declared; credentials and secret-looking values are rejected from canonical
configuration.

For another PC, clone this repository, add or select a machine overlay, run
`doctor --source-only`, then run the dry-run and install commands. `sync pull`
uses `git pull --ff-only` and refuses a dirty worktree. Runtime state never
flows back into Git automatically; use the explicit `adopt` commands for that.

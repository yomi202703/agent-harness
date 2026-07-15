# agent-harness

Canonical source for the user's Claude Code and Codex harness.

## Owned surfaces

- `harness/global/CLAUDE.md`: exact global Claude guidance.
- `harness/generated/AGENTS.md`: generated Codex guidance containing the exact
  Claude guidance followed by a Codex surface adapter.
- `harness/agents/`: Claude typed agents and generated Codex custom agents.
- `skills/` and `packages/personal-ops-skill/skills/`: shared skills.
- `harness/hooks/codex/hooks.json`: Codex lifecycle collection hooks.
- `scripts/harnessctl.py`: transactional install, audit, and rollback.

Machine-local settings, credentials, transcripts, telemetry, caches, and
private datasets stay outside this repository. Protected ignored state such as
skill `_dev/` remains on disk inside the canonical skill and is checked before
any runtime replacement.

## Commands

```sh
python3 scripts/render_harness.py
python3 scripts/skillctl.py adopt-state --all --from claude --dry-run
python3 scripts/skillctl.py validate --all
python3 scripts/harnessctl.py install --replace --retire-legacy --dry-run
python3 scripts/harnessctl.py install --replace --retire-legacy
python3 scripts/harnessctl.py audit
python3 scripts/harnessctl.py rollback <transaction-id>
```

Claude skills are linked into `~/.claude/skills`; Codex skills into
`~/.agents/skills`. Global guidance is linked into `~/.claude/CLAUDE.md` and
`~/.codex/AGENTS.md`. Codex custom agents live under `~/.codex/agents` and
Claude typed agents under `~/.claude/agents`.

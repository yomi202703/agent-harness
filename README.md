# agent-skills

Canonical, Git-managed source for personal Agent Skills used by Claude Code and
Codex. Each agent receives a per-skill directory symlink; independent runtime
copies are treated as drift.

## Commands

```sh
python3 scripts/skillctl.py inventory
python3 scripts/skillctl.py validate --all
python3 scripts/skillctl.py install --all --dry-run
python3 scripts/skillctl.py install rika-chan --replace --retire-legacy
python3 scripts/skillctl.py audit
python3 scripts/skillctl.py rollback <transaction-id>
python3 scripts/skillctl.py doctor
```

`install` writes Claude skills to `~/.claude/skills` and Codex skills to
`~/.agents/skills`. Legacy user copies under `~/.codex/skills` are inventoried
but not used as a new install target. OpenAI system skills and plugin caches are
outside this repository.

Existing destinations are never replaced implicitly. `--replace` moves them
into a transaction backup under `~/.local/state/agent-skills/transactions`
before creating the new link. `rollback` restores the previous directories.

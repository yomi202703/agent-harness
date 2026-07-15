# Repository instructions

This repository is the canonical source for user-owned Agent Skills. Runtime
directories such as `~/.claude/skills`, `~/.agents/skills`, and
`~/.codex/skills` are install surfaces, never source directories.

Use `python3 scripts/skillctl.py` for inventory, validation, installation,
auditing, adoption, and rollback. Every mutation must support a dry run, keep a
transaction backup, and fail on an unmanaged collision unless replacement was
explicitly requested.

Keep each installed skill as a flat directory package with one root
`SKILL.md`. Do not symlink an individual `SKILL.md`, and do not add nested
`SKILL.md` files inside an installed package. Keep system, plugin-cache, and
third-party skills outside this repository unless ownership is explicitly
adopted.

Run `python3 -m unittest discover -s tests` after changing `skillctl` or the
registry. Run `python3 scripts/skillctl.py validate --all` after changing skill
content or paths.

Never commit credentials, transcripts, telemetry, runtime state, or private
datasets. Store transaction state under `~/.local/state/agent-skills`.

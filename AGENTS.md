# Repository instructions

This repository keeps its governance records in `docs/`: STATUS (where things
stand), TODO (what is next), decisions (why a choice was made), and archive
(frozen history). The decisions ledger is in unit form under
`docs/decisions/units/`, one file per decision, with relations as separate
records in `docs/decisions/relations/`. Validate with
`python3 scripts/check_decision_records.py`.

This repository is the canonical source for the user-owned Claude and Codex harness. Runtime
directories such as `~/.claude/skills`, `~/.agents/skills`, and
`~/.codex/skills` are install surfaces, never source directories.

`_dev/` and the other paths in `protected_runtime_paths` are protected, ignored,
on-disk state. Never replace a runtime skill while protected state is absent
from or differs from the canonical skill. Run `adopt-state` first; a mismatch
is a hard stop.

Use `python3 scripts/skillctl.py` for skill inventory and adoption, and
`python3 scripts/harnessctl.py` for full render, install, audit, probe, Git
transport, and rollback. Every mutation must support a dry run, keep a
transaction backup, and fail on an unmanaged collision unless replacement was
explicitly requested. Git pull is fast-forward only and requires a clean tree.

After every pull that lands new or changed skills, run
`python3 scripts/harnessctl.py --machine <this-machine> install` as an absolute
rule. A pull only updates source; the runtime surfaces (`~/.claude/skills`,
`~/.agents/skills`) are symlinks created by install, so a pulled skill is not
usable until install links it. Always pass the machine identity (this Mac is
`mac-main`, or set `AGENT_HARNESS_MACHINE`); omitting it makes the renderer
fall back to the hostname, which drifts the device name in the rendered hooks
and triggers a false collision on the codex/claude surface config. Run `audit`
after install and expect every target `ok-link` with no surface drift.

Keep each installed skill as a flat directory package with one root
`SKILL.md`. Do not symlink an individual `SKILL.md`, and do not add nested
`SKILL.md` files inside an installed package. One exception, and only one: a
package's own top-level `vendor/` may hold third-party trees copied in
unmodified, each keeping its own `SKILL.md`. The Claude runtime discovers
`skills/*/SKILL.md` one level deep and not recursively, so a vendored tree
never becomes an undeclared installed skill there (d-ah-20260809-001); the
`~/.agents` surface has not been measured, so a skill carrying `vendor/` is
declared `targets = ["claude"]` until it is. A vendored tree is redistributed,
not adopted: it stays byte-identical to its upstream commit, and its source,
commit and licence go in the package's `NOTICE.md`. Keep system,
plugin-cache, and other third-party skills outside this repository unless
ownership is explicitly adopted.

Run `python3 -m unittest discover -s tests` after changing `skillctl`, the
registry, or `skills/leak-check/leak_scan.sh`. Run
`python3 scripts/skillctl.py validate --all` after changing skill content or
paths.

Never commit credentials, transcripts, telemetry, runtime state, or private
datasets. Canonical hook and MCP config must remain secret-free. Put per-PC
paths and device names in `harness/machines/`; store rendered and transaction
state under `~/.local/state/agent-harness`.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.

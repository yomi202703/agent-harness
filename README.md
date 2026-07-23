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
- `harness/config/surfaces.toml`: supported capabilities and hook events per client.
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
python3 scripts/harnessctl.py --machine mac-main probe --surface opencode
python3 scripts/harnessctl.py rollback <transaction-id>
python3 scripts/harnessctl.py sync pull
```

Claude skills are linked into `~/.claude/skills`; Codex skills into
`~/.agents/skills`. Global guidance is linked into `~/.claude/CLAUDE.md` and
`~/.codex/AGENTS.md`. Codex custom agents live under `~/.codex/agents` and
Claude typed agents under `~/.claude/agents`. OpenCode is a read-only consumer
of the existing `~/.agents/skills` tree, not a third install target. Its probe
disables Claude skill discovery and verifies every reported skill location
against the canonical registry.

Install, rollback, and adoption commands serialize through one per-user lock.
Each transaction writes its journal and preimage before mutation, records a
postimage afterward, and refuses to roll back a target changed by another
actor. An interrupted group is recovered before the next install. The managed
set ledger retires removed skills, typed agents, and MCP entries only while
they still match the last harness-written value.

Claude `settings.json` is not replaced. Hook groups carrying the
`AGENT_HARNESS_HOOK` marker are reconciled while unrelated hooks are
preserved, and the keys declared in `harness/config/settings.toml` are taken
outright, because a key that holds one value between all comers has nowhere to
carry a marker and no way to be shared. Every undeclared key is left alone:
permissions, and the other keys the Claude UI writes at runtime, are never
written by the harness and are rejected from the declaration. Codex hooks are
rendered into a versioned state directory before the runtime symlink changes,
so a render cannot mutate the active hook file outside a transaction. MCP
entries are merged only when declared. Secret MCP environment fields must use
a strict `{env:VAR}` reference; the value is never rendered or backed up, and
install fails closed when the referenced variable is undefined.

For another PC, clone this repository, add or select a machine overlay, run
`doctor --source-only`, then run the dry-run and install commands. `sync pull`
uses `git pull --ff-only` and refuses a dirty worktree. Runtime state never
flows back into Git automatically; use the explicit `adopt` commands for that.

## Terminal

The owner's terminal on macOS is cmux, a native app built on libghostty. This
harness configures nothing for it. cmux integrates with Claude Code through
`cmux-claude-wrapper`, which passes a `--settings` overlay at launch and never
writes `~/.claude/settings.json`, so it does not collide with the settings this
harness renders. The attention ring, pane flash, and notification reordering are
all on by default.

Terminal rendering, keybindings, fonts, and theme come from
`~/.config/ghostty/config`; cmux's own behavior comes from
`~/.config/cmux/cmux.json`. Neither is managed by `harnessctl`; carry them by
hand when moving to another machine.

Do not run `cmux hooks setup` with no argument. It installs hooks for every
supported agent found on PATH, and its Codex integration writes
`~/.codex/hooks.json` and `~/.codex/config.toml`, both of which this harness
owns; the two installers would overwrite each other. Claude Code is not in that
agent list, so there is no reason to run the bare command.

### Tabby (retiring)

Tabby was the previous terminal, and `packages/tabby-claude-status/` still
vendors the two hand-written plugins that made it usable: the workspace-tab
attention indicator (`tabby-ivymee-claude-status`) and the Japanese IME
double-input fix (`tabby-ime-fix`). Both exist only to patch Electron and
xterm.js defects that a native terminal does not have, so cmux replaces them
with no owner-written code.

The sources, the `tabby-claude-hook` attention hook, and its `hooks.toml`
registration are deliberately still here. Tabby's installed plugins are
symlinks into `packages/tabby-claude-status/`, so deleting the directory would
stop the glow and the IME fix on a machine still running Tabby. They come out in
one commit once the parallel trial confirms cmux, which is phase 4 of
`_dev/plan/cmux-migration.md`. Rationale is in
`docs/decisions/2026-07-19-cmux-migration.md`.

While they remain, the build and placement steps are unchanged: the harness
carries no node or npm, so building is manual (Node.js is a prerequisite).

```sh
cd packages/tabby-claude-status && npm ci && npm run build
cd packages/tabby-claude-status/tabby-ime-fix && npm install && npm run build
```

`tabby-ime-fix` has a peer-dependency conflict from its upstream deps
(`@angular/animations` ^9 vs ^15); its `.npmrc` sets `legacy-peer-deps=true` so a
plain `npm install` resolves. Each build emits `dist/index.js`. Tabby loads
plugins from `~/Library/Application Support/tabby/plugins` on Mac and
`%AppData%\tabby\plugins` on Windows, resolved through the `file:` dependency
method described in `packages/tabby-claude-status/CLAUDE.md`. A third-party
companion, `tabby-scroll-fix`, is not vendored here; its clone step and the
caveat about a local commit missing from upstream are tracked in `docs/TODO.md`.

`harnessctl` does not build or place any plugin. It owns only the attention hook
symlink.

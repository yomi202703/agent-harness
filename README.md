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

## Tabby plugins

`packages/tabby-claude-status/` vendors the owner's two hand-written Tabby
plugins: the root plugin (npm package `tabby-ivymee-claude-status`, the
workspace-tab attention indicator) and `tabby-ime-fix/` (the Japanese IME
double-input fix). Three other plugins that ran alongside them on the source
machine are third-party upstream clones, not vendored here. One of them,
`tabby-scroll-fix`, is a useful companion for running Claude Code in Tabby and
has its own clone step below; `tabby-ai-assistant` and `tabby-ssh-button-bar`
are not wired into Tabby and are left out.

### Attention hook (automatic)

The attention indicator's completion hook, `tabby-claude-hook`, is owned by the
harness. `harnessctl install` symlinks it to `$HOME/.local/bin/tabby-claude-hook`
on every machine, and `harness/config/hooks.toml` registers it through the
`external_script` path so `settings.json` points Claude lifecycle events at it.
If a hand-written copy already sits at that path, adopt it with
`install --replace`. No manual step is needed for the hook.

### Plugin build (manual)

The harness deliberately carries no node or npm; building the plugins and
placing them into Tabby is a manual step (see
`docs/decisions/2026-07-17-tabby-integration.md`). Node.js is a prerequisite
(`OpenJS.NodeJS` on Windows via winget). Build each plugin in its own directory:

```sh
cd packages/tabby-claude-status && npm ci && npm run build
cd packages/tabby-claude-status/tabby-ime-fix && npm install && npm run build
```

The root builds clean. `tabby-ime-fix` has a peer-dependency conflict from its
upstream `tabby-terminal`/`tabby-settings` deps (`@angular/animations` ^9 vs
^15); its `.npmrc` sets `legacy-peer-deps=true` so a plain `npm install`
resolves. Each build emits `dist/index.js`.

### Placement into Tabby

Tabby loads plugins from its plugins directory: `~/Library/Application
Support/tabby/plugins` on Mac, `%AppData%\tabby\plugins` (`$env:APPDATA\tabby`)
on Windows. Placement follows the existing `file:` dependency method described
in `packages/tabby-claude-status/CLAUDE.md` and
`skills/transplant/reference/windows.md`: Tabby's
`plugins/node_modules/<plugin>` entry resolves to the built plugin directory (a
symlink on the source Mac). On Windows the relative path does not carry across,
so rewrite the `file:` dep to the restore-target absolute path before running
`npm install`. Tabby loads plugins at startup, so a rebuild takes effect only
after Tabby restarts; rebuilding is harmless to a running Tabby.

### Companion plugin: tabby-scroll-fix (optional)

`tabby-scroll-fix` is a third-party Tabby plugin (upstream
`github.com/a-rank/tabby-scroll-fix`) that stops Claude Code's TUI redraws from
jumping and flashing the Tabby viewport: it strips the `\x1b[3J`
clear-scrollback sequence and rewrites `\x1b[2J` to an in-place clear. It is not
vendored into this repo. To reproduce the setup on another machine, clone it
beside the others and build it:

```sh
git clone https://github.com/a-rank/tabby-scroll-fix.git ~/Projects/tabby-scroll-fix
cd ~/Projects/tabby-scroll-fix && npm install --legacy-peer-deps && npm run build
```

Then symlink `~/Projects/tabby-scroll-fix` into Tabby's plugins directory the
same way as the plugins above.

Caveat: the source machine's checkout carries one local commit that is not on
the a-rank remote (a split-chunk escape and double-patch fix). A plain clone of
upstream misses it. To carry that fix, push the local commit to a personal fork
and clone that, or copy the existing checkout directly.

`harnessctl` does not build or place these plugins. It owns only the attention
hook symlink above.

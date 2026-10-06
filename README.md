# agent-harness

Canonical source for the user's Claude Code and Codex harness.

This repository keeps a root `AGENTS.md`, with `CLAUDE.md` as a symlink to it
(d-ah-20261001-124002). It holds only facts about this machine that no command in
this tree can reproduce -- chiefly that two symlinks outside the tree point into
it, so an edit here changes what every agent on this machine loads. Rules do not
go there: they are enforced by the scripts and the single validation route below
rather than injected into every session as prose.

## Owned surfaces

- `harness/global/CLAUDE.md`: exact global Claude guidance.
- `harness/generated/AGENTS.md`: generated Codex guidance containing the exact
  global guidance shared with Claude.
- `harness/agents/`: Claude typed agents and generated Codex custom agents.
- `skills/`: shared skills.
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

Read [harness layout](harness/global/reference/HARNESS.md) before installing
on a fresh machine or adding a harness source.
[Absorbed mechanisms](harness/global/reference/absorbed-agency-agents.md)
explains surface manifests and roster growth;
[file-mediated traces](harness/global/reference/traces.md) describes
asynchronous coordination. Historical documents and views live under
`_dev/archive/`; [the freeze pointer](docs/decisions/README.md) resolves their
former `docs/` paths.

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
python3 scripts/harnessctl.py --machine mac-main sync pull
python3 scripts/check.py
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
requires an explicit machine, uses `git pull --ff-only`, refuses a dirty
worktree, then installs the pulled tree, retires removed managed entries, and
audits live parity. Runtime state never flows back into Git automatically; use
the explicit `adopt` commands for that.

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

### Tabby (removed)

Tabby was the terminal before cmux, and this repo vendored the two hand-written
plugins that made it usable: the workspace-tab attention indicator and the
Japanese IME double-input fix. Both existed only to patch Electron and xterm.js
defects that a native terminal does not have.

Everything Tabby went out on 2026-07-30: the `packages/tabby-claude-status/`
sources, the `tabby-claude-hook` attention hook and its `harnessctl` surface,
and the `hooks.toml` registration. The terminal is now WezTerm plus herdr, which
carries its own per-agent state and needs none of it. Reasoning is in
`docs/decisions/units/d-ah-20260730-018.md` and `-037.md`; the plugins' own
records, including nineteen bug write-ups on Electron plugin loading and CJK
input, are kept in `_dev/archive/tabby-retirement-2026-07/`.

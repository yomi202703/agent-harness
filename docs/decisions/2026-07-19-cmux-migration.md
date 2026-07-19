# 2026-07-19: Move off Tabby to cmux, and retire the hand-written Tabby plugins

Plan: `_dev/plan/cmux-migration.md`. Question tree: `_dev/archive/grill/cmux-migration.md`.

## Decision

Adopt cmux (a native macOS terminal built on libghostty) as the daily driver on
mac-main, and retire all three Tabby plugins once a parallel trial confirms the
replacement. Tabby stays installed and its harness wiring stays intact until the
trial passes.

## Why

The vendored Tabby work is a workaround cost, not an asset. Measured on the
tree: 1119 lines of hand-written plugin code, of which 847 lines are the
attention indicator alone, plus 19 bug entries in
`packages/tabby-claude-status/docs/bugs/`. Two of the three plugins
(`tabby-ime-fix`, `tabby-scroll-fix`) are not features at all: they patch
Electron and xterm.js defects that do not exist in a native terminal. The third,
the attention indicator, is a standard cmux feature.

cmux gives the same three outcomes with zero owner-written code, so migrating
pays down maintenance rather than adding capability.

## Scope decided

Q1 of the question tree asked whether the Windows desktop will run Tabby. The
owner answered that there is no plan and no decision, so the cross-platform lane
is not a reason to keep Tabby. Evidence supporting that: the Windows Tabby
placement steps in `README.md` and `WINDOWS.md` have never been executed, and
the desktop is not yet on the tailnet. Restoring the lane later is a git-history
operation, since the source also stays frozen in the original repo
`yomi202703/tabby-claude-status`.

Terminal config stays outside harnessctl. Tabby's `config.yaml` was captured by
transplant only, and cmux gets the same treatment: `~/.config/cmux/cmux.json`
and `~/.config/ghostty/config` become capture targets, not managed surfaces.

## What the trial found before it started (2026-07-19)

Two findings changed the plan, both discovered by reading the installed app
rather than by guessing.

The settings.json collision the plan was built to avoid does not exist for
Claude Code. cmux handles Claude Code through `cmux-claude-wrapper`, which
passes a `--settings` overlay at launch and never writes
`~/.claude/settings.json`. It also preserves a user-supplied `--settings`, and
it only normalizes `CLAUDE_CONFIG_DIR` when one is already set, defaulting to
`$HOME/.claude`. Verified: the settings.json checksum is unchanged across cmux
install and first launch.

The collision does exist for Codex. `cmux hooks setup` with no argument installs
hooks for every supported agent found on PATH, and its Codex integration writes
`~/.codex/hooks.json` and `~/.codex/config.toml`. Both are harnessctl-owned
(`scripts/harnessctl.py` L265 and L496), so the two installers would overwrite
each other. Claude Code is not in the `hooks setup` agent list at all, so there
is no reason to run the bare command. This is recorded as a line not to cross in
the plan.

As a consequence, Phase 2 of the plan (rewrite the hook body to dual-emit
`cmux notify` alongside the state-file write) turned out to need no change at
all. `automation.claudeCodeIntegration`, `notifications.unreadPaneRing`,
`notifications.paneFlash`, and `app.reorderOnNotification` are all default true,
and the generated `cmux.json` is a fully commented-out template, so the defaults
stand. Tabby's glow and cmux's native ring run independently, which is exactly
the parallel operation the phase wanted, with nothing to revert.

Notification attribution is by socket peer, not by an emitted escape sequence.
`automation.socketControlMode` defaults to `cmuxOnly`, and calling
`cmux notify` from outside cmux is refused with "Access denied: only processes
started inside cmux can connect". An agent running inside a pane therefore
attributes to its own surface automatically. The fallback of emitting OSC 99
from a hook is not available anyway, because cmux suppresses raw OSC
notifications on surfaces running a hook-integrated agent.

## State at the end of this session

Phase 0 and Phase 1 install are done; cmux 0.64.19 is installed and running, and
the owner's existing `~/.config/ghostty/config` carries over unchanged. Phase 2
closed with no diff. Phase 3 is the owner's one-to-two week parallel trial and is
the gate on Phase 4 (retiring the Tabby assets). No repo file was changed beyond
the plan, this entry, and one TODO line.

Verification run: `pytest tests -q` 60 passed, `harnessctl --machine mac-main
probe` ok, `~/.claude/settings.json` checksum unchanged, `tabby-claude-hook`
byte-identical to its pre-work backup. A bare `harnessctl probe` reports drift on
`surface/codex/hooks` and `surface/claude/settings-hooks`, but that is the
pre-existing machine-identity mismatch already tracked in TODO (`default` versus
`mac-main`), not a cmux effect.

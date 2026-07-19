---
name: stocktake
description: >-
  Update-lag sweep over the tools already installed on this machine. Seeds
  from the machine-readable inventory (Homebrew formulae/casks, global npm,
  uv tools, standalone CLIs, Tabby plugins), asks brew/npm what trails
  upstream, then reads the release notes of the core tools (Claude Code,
  Codex, Tabby, gemini-cli) between the installed and the latest version and
  reports adoptable new features as proposals. Kills the "my environment is
  behind the frontier" gap for owned tools; discovering tools not yet
  installed is out of scope for this skill. Proposal-only: never runs upgrades
  or edits config. Triggers: "stocktake", 「棚卸し」, 「更新遅れチェック」,
  「新機能出てない?」, or a session-start lag-sense reminder that the
  stocktake sweep is stale.
---

# stocktake

The lag this kills: a tool you already run ships a feature and you keep
working without it. Most of "my environment is behind the frontier" is this,
not missing tools. The population is your own inventory, so the noise floor
is near zero ── every hit is relevant by construction. This is a
low-latency-source doctrine pointed at owned stock instead of new arrivals.

## Sweep procedure

1. Census + lag check:
   `python3 ~/.claude/skills/stocktake/inventory.py --check`
   writes `~/.claude/stocktake-lib/inventory.json` and prints a digest:
   installed versions, brew/npm items behind upstream, and each core tool
   with its releases URL and its movement since the last sweep.

2. Core-tools changelog read (the judgment step). For each core tool whose
   installed version trails the latest release, read the release notes
   BETWEEN the installed and the latest version (`gh api
   repos/<repo>/releases --paginate` or WebFetch on the releases URL;
   Claude Code also keeps `CHANGELOG.md` at the repo root). Extract
   feature-level items that touch the owner's actual usage: harness, skills,
   hooks, MCP, agent orchestration, terminal workflow. Dependency bumps and
   routine fixes get one line total, not analysis.
   - For Claude Code feature semantics, the claude-code-guide agent knows
     the docs; dispatch it (model pinned sonnet) to confirm how a feature
     behaves before proposing adoption.

3. Report, proposal-only:
   - Adoptable features: each with one line on how it would land in this
     environment (which skill/hook/config it would touch). Proposals stop at
     the description; the owner approves any change separately.
   - Plain version bumps: a single list, no commentary.
   - Owner-action items: upgrades to run (`brew upgrade ...`), app updates.
     Never run them yourself.

4. Mark the sweep:
   `python3 ~/.claude/skills/stocktake/inventory.py mark`
   writes `last-sweep.json` (trace per docs/traces.md: consumer = the
   lag-sense session-start hook, ttl 7 days). Skipping this step leaves the
   stale reminder firing at every session start.

## Lines

- Installed-only. No discovery of new tools and no popularity ranking
  anywhere ── discovery of new tools is out of scope, and mixing an
  installed-sweep with discovery is how precision dies.
- Proposal-only. No upgrades, no config or skill edits from this skill.
- The weekly rhythm is enforced by notification (lag-sense hook), not by
  unattended runs.

## Files

- `inventory.py`: census, lag check, and sweep marker. stdlib only.
- State lives in `~/.claude/stocktake-lib/` (`inventory.json`,
  `last-sweep.json`) and is never committed.

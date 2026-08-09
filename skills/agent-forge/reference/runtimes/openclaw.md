---
last_verified: 2026-08-10
stale_after: 2026-08-24
status: current
provenance: local-primary
verify_locally: true
sources:
  - path: reference/raw/local/2026-08-10-openclaw.md
    lines: "7-15"
  - path: reference/raw/local/2026-08-10-openclaw.md
    lines: "19-27"
  - path: reference/raw/local/2026-08-10-openclaw.md
    lines: "29-30"
  - path: reference/raw/local/2026-08-10-openclaw.md
    lines: "34-38"
  - path: reference/raw/local/2026-08-10-openclaw.md
    lines: "41-45"
  - path: reference/raw/local/2026-08-10-openclaw.md
    lines: "48-61"
  - path: reference/raw/local/2026-08-10-openclaw.md
    lines: "65-66"
---

## agent-workspaces
value: one workspace per agent; skills install per agent under <workspace>/skills/
since: 2026-08-10
source: raw/local/2026-08-10-openclaw.md#L7-L15
status: current

## tui-agent-selection
value: none; `tui` has --session but no --agent, and with zero routing rules it reaches the default agent only
since: 2026-08-10
source: raw/local/2026-08-10-openclaw.md#L19-L27
status: current

## tui-history-default
value: --history-limit defaults to 200, so connecting replays the session's past turns
since: 2026-08-10
source: raw/local/2026-08-10-openclaw.md#L29-L30
status: current

## job-status-excludes-delivery
value: a cron job's announce can record delivered:false with an error while the job status stays ok; delivery that must fail loudly belongs inside the command
since: 2026-08-10
source: raw/local/2026-08-10-openclaw.md#L34-L38
status: current

## cron-interpreter
value: commands run through `sh -lc`, which on macOS resolves /usr/bin/python3 (3.9.6), not the interactive shell's python
since: 2026-08-10
source: raw/local/2026-08-10-openclaw.md#L41-L45
status: current

## plugin-installed-vs-loaded
value: `channels list` says installed for a plugin whose runtime status is error with toolNames []; a version-mismatched plugin also aborts mutating CLI commands until disabled
since: 2026-08-10
source: raw/local/2026-08-10-openclaw.md#L48-L61
status: current

## attach
value: `openclaw attach` binds Claude Code to a gateway session with scoped MCP tools; help read, never run
since: 2026-08-10
source: raw/local/2026-08-10-openclaw.md#L65-L66
status: current

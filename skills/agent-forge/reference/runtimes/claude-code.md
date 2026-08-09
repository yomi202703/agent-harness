---
last_verified: 2026-08-09
stale_after: 2026-08-23
status: current
provenance: local-primary
verify_locally: true
sources:
  - path: reference/raw/lanes/t2.md
    lines: "150-195"
  - path: reference/raw/local/2026-08-09-verified.md
    lines: "11-26"
---

## version
value: 2.1.226
since: 2026-08-09
source: raw/local/2026-08-09-verified.md#L13-L14
status: current

## spawn-cap
value: none
since: 2026-08-07
source: raw/lanes/t2.md#L155-L155
status: current

## subagent-depth
value: 3
since: 2026-07-24
source: raw/lanes/t2.md#L166-L167
status: current

## concurrent-subagents
value: 20
since: 2026-07-21
source: raw/lanes/t2.md#L154-L154
status: current

## tools-resolution
value: fail-closed in 2.1.208+, refuses to start when the list resolves to zero
since: 2026-08-09
source: raw/lanes/t2.md#L179-L179
status: current

## skills-preload
value: fail-open, starts without the skill when the field does not resolve
since: 2026-08-09
source: raw/local/2026-08-09-verified.md#L21-L25
status: current

## agent-dispatch-tool
value: Agent, input keys description/prompt/subagent_type
since: 2026-08-09
source: raw/local/2026-08-09-verified.md#L16-L19
status: current

## agents-wizard
value: removed in 2.1.198; agents are created by editing files or in natural language
since: 2026-08-09
source: raw/lanes/t2.md#L192-L192
status: current

---
last_verified: 2026-08-09
stale_after: 2026-08-23
status: current
provenance: local-primary
verify_locally: true
sources:
  - path: reference/raw/lanes/t1.md
    lines: "1-559"
---

## skill-scan-paths
value: scans .claude/skills/ and .agents/skills/ by default alongside its own
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## agent-paths
value: .grok/agents/ and ~/.grok/agents/ only; no .claude/agents/ compatibility
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## agent-flag-failure
value: --agent <path> exits 0 and the default agent answers when the path misses
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## subagent-depth
value: 1; a subagent calling spawn_subagent fails with a depth-limit error
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## skills-frontmatter
value: documented but absent
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## output-formats
value: plain, json, streaming-json, streaming-messages-json
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## parallel-cap
value: unstated by the vendor
since: 2026-08-09
source: raw/lanes/t2.md#L1-L20
status: current

---
last_verified: 2026-08-09
stale_after: 2026-08-23
status: current
provenance: local-primary
verify_locally: true
sources:
  - path: reference/raw/lanes/t1.md
    lines: "243-245"
  - path: reference/raw/lanes/t1.md
    lines: "295-300"
  - path: reference/raw/lanes/t2.md
    lines: "10-14"
  - path: reference/raw/lanes/t2.md
    lines: "44-50"
  - path: reference/raw/local/2026-08-09-verified.md
    lines: "27-61"
---

## skill-scan-paths
value: scans .claude/skills/ and .agents/skills/ by default alongside its own
since: 2026-08-09
source: raw/lanes/t1.md#L297-L297
status: current

## agent-paths
value: .grok/agents/, ~/.grok/agents/, and bundled ~/.grok/bundled/agents/
since: 2026-08-09
source: raw/lanes/t1.md#L243-L245
status: current

## claude-agents-compat
value: none; the compat.claude agents cell gates CLAUDE*.md, not .claude/agents/
since: 2026-08-09
source: raw/local/2026-08-09-verified.md#L41-L49
status: current

## agent-flag-failure
value: --agent <path> exits 0 and the default agent answers when the path misses
since: 2026-08-09
source: raw/local/2026-08-09-verified.md#L35-L37
status: current

## subagent-depth
value: 1; a subagent calling spawn_subagent fails with a depth-limit error
since: 2026-08-09
source: raw/lanes/t2.md#L46-L48
status: current

## skills-frontmatter
value: documented but absent
since: 2026-08-09
source: raw/local/2026-08-09-verified.md#L57-L60
status: current

## output-formats
value: plain, json, streaming-json, streaming-messages-json
since: 2026-08-09
source: raw/local/2026-08-09-verified.md#L32-L33
status: current

## parallel-cap
value: unstated by the vendor
since: 2026-08-09
source: raw/lanes/t2.md#L12-L12
status: current

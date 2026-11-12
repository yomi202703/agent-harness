---
name: leak-check
description: Stop private content (PII, secrets, real business data) from reaching a public surface, by mechanism and not by eye.
---

# leak-check

## Scan

Choose when to scan and which public surface to protect. Identify private terms
that generic patterns cannot recognize for the repository's denylist.

Scanner interface, run from the target repository: `sh ~/harness/agent-harness/skills/leak-check/leak_scan.sh` (usage in its header).

## Reference

- Read `reference/operating-notes.md` when a scan surprises you.
- Read `reference/gitignore-allowlist.md` when choosing how to keep real data out
  of a new repository.

---
name: leak-check
description: Stop private content (PII, secrets, real business data) from reaching a public surface, by mechanism and not by eye; and collect the fleet's failure records into agent-harness through that same scanner, on the owner's word.
---

# leak-check

## Scan

Choose when to scan and which public surface to protect. Identify private terms
that generic patterns cannot recognize for the repository's denylist.

Scanner interface, run from the target repository: `sh ~/harness/agent-harness/skills/leak-check/leak_scan.sh` (usage in its header).

## Collect

Collect across repositories only on the owner's instruction, choosing the
repositories the owner named. Interpret the contradicted premise, search unknown
provenance, and decide whether the record is a failure. Choose what it became:
a check, a policy change, an environment change, or an unresolved shape.

Collection and review interface: `python3 ~/harness/agent-harness/skills/leak-check/scripts/collect.py --help`.

## Reference

- Read `reference/operating-notes.md` when a scan surprises you.
- Read `reference/gitignore-allowlist.md` when choosing how to keep real data out
  of a new repository.

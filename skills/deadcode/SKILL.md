---
name: deadcode
description: Scan a git worktree for dead-code candidates with installed Python and JavaScript detectors and a literal-reference finder for orphan scripts, hooks, tests and reference files; consolidate evidence and guide a session through triage and reversible verified cleanup.
---

# deadcode

Run when asked to audit unused code or scripts, before a cleanup pass, or after a change leaves suspicious dependents. Start from the repository root:

```sh
python3 skills/deadcode/scripts/deadcode.py scan . --json skills/deadcode/_dev/scan.json
```

The scanner's `--help` owns options and detection rules. Read detector statuses before findings: `not_run` is a coverage gap, never a clean result. Each finding includes a subject, detector evidence and a confidence rule. Confidence ranks review order; it is not proof that deletion is safe. The reference finder distinguishes `orphan` from `test-only`, with literal references as evidence; implicit framework wiring and external consumers remain a session judgment.

Read [reference/protocol.md](reference/protocol.md) before acting on a scan. Investigate the candidate in context, select a small batch and the repository's existing verification commands, and preserve uncertain entrypoints. Read [reference/consolidation.md](reference/consolidation.md) when choosing a detector for an uncovered language or interpreting the survey's overlaps.

This skill never deletes, installs a detector, or claims coverage of units no installed adapter covers. It does not establish stale CI jobs, Python unused package dependencies, or semantic reachability of arbitrary shell scripts. A scan cannot see private consumers outside the root. The trial in `_dev/trial-agent-harness.md` records evidence from this repository without applying cleanup.

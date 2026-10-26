---
name: deadcode
description: Scan a git worktree for dead-code candidates with installed Python and JavaScript detectors and a literal-reference finder for orphan scripts, hooks, tests and reference files; consolidate evidence and guide a session through triage and reversible verified cleanup.
---

# deadcode

Choose this skill for an unused-code audit, a cleanup request, or suspicious dependents left by a change. The [CLI](scripts/deadcode.py) exposes scanning, batch verification and reporting through `--help`.

Judge static evidence against dynamic dispatch, framework conventions and external consumers. Confidence sets review priority; it does not establish that deletion is safe. Preserve uncertain entrypoints and decide whether a test-only contract or an unlinked reference still serves a purpose.

Choose a small reversible batch sharing one reason and verification scope, and the repository's existing checks that exercise its wiring. Decide which candidates to retain and explain their contracts. The [triage reference](reference/protocol.md) develops these caller choices. Choose whether an uncovered language warrants another detector using the [survey](reference/consolidation.md); semantic reachability remains a caller judgment.

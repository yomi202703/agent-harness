---
name: leak-check
description: Stop private content (PII, secrets, real business data) from reaching a public surface, by mechanism and not by eye; and collect the fleet's failure records into agent-harness through that same scanner, on the owner's word.
---

# leak-check

Two jobs, one scanner. `leak_scan.sh` is the law for everything about detection: what counts as a secret, an email, a home path, a data file or a denylist word; what is read (the blob that will be committed or pushed, not the working tree); how the scan set is counted so a silently shrunken set never reads as a pass; what is printed (fingerprints, never the matched value); and the exit codes. Its header comment is the manual and `tests/run_all.sh` is the contract. Do not restate any of it here or in a caller; when a run surprises you, read the header and `reference/operating-notes.md`.

An agent chooses only when to scan and what to scan.

## Scan

- `sh leak_scan.sh --staged` before a commit; `sh leak_scan.sh --tracked` to audit a whole public surface; `sh leak_scan.sh install` to wire the pre-commit and pre-push hooks and `sh leak_scan.sh doctor` to read how a repository is wired.
- Exit 0 is a pass over the set it names in `[SCAN-SET]`. Exit 1 is a hit: open the `file:line` it prints, redact or move the value, and run again; a pass is only the post-repair run. Exit 2 is an error, and a run that could not read is not a pass.
- Private words that no generic pattern catches go in a denylist the scanner reads (global in this directory, per repository in the git common dir); both are PII in plain text and are never tracked. `--no-verify` is the documented emergency escape and nothing else bypasses the gate.

## Collect

The failures role (`~/harness/agent-harness/harness/global/reference/governance-failures.md`) keeps one record per contradicted premise in each repository's `docs/failures/`. This skill is the only thing that moves them across a repository boundary, and only when the owner says so:

```bash
python3 scripts/collect.py collect --repos ~/Projects/TDF,~/Projects/trawl,~/Projects/MSprimary
python3 scripts/collect.py digest
python3 scripts/collect.py review f-ah-20261005-012844 --became check=skills/codex-ops/scripts/remeasure.py
python3 scripts/collect.py reject f-ah-20261005-013019 --reason "a fix written in epistemic language"
python3 scripts/collect.py gate --repos ...      # whether phase 1 of the design may end
```

`collect` reads committed records, scans the exact bytes it will append with the origin's own denylist, and appends `collected` or `withheld` events to `docs/failures/collected.jsonl` in agent-harness; it writes nothing into the repository it reads. Its report ends in a `NEXT:` line whenever something was withheld, a record failed the form, or a record's `source` or `decision` is UNKNOWN, so do what NEXT says. `--rescan` re-runs verdicts reached under an earlier scanner or denylist.

`review` and `reject` are the review session's two outputs. What a failure becomes is a check, a policy line or an environment change, named in `--became`; a prose lesson is not an option, by the owner's ruling.

## Reference

- `reference/operating-notes.md` - what running the gate over a repository shows that reading the scanner does not: the known warnings, the shapes one's own commits trip, how to measure whether the gate is working.
- `reference/gitignore-allowlist.md` - how a new repository is initialised so that real data is kept out of git before the first commit.
- `~/harness/agent-harness/_dev/plan/failures-design.md` - why collection works the way it does.

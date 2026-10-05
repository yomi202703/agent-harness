---
name: leak-check
description: Stop private content (PII, secrets, real business data) from reaching a public surface, by mechanism and not by eye; and collect the fleet's failure records into agent-harness through that same scanner, on the owner's word.
---

# leak-check

Two jobs, one scanner. `S=~/harness/agent-harness/skills/leak-check` is this skill; every command below runs from inside the repository being scanned or collected from, because the scanner reads that repository's git and its own denylist there.

`$S/leak_scan.sh` is the law for everything about detection: what counts as a hit, what is read, how the scan set is counted, what is printed and the exit codes. Its header comment is the manual and `$S/tests/run_all.sh` the contract; neither is restated here or in any caller. An agent chooses only when to scan and what to scan.

## Scan

- `sh $S/leak_scan.sh --staged` before a commit; `--tracked` to audit a whole public surface. The `GATE:` line is the verdict and names the repair; a pass is only the post-repair run, and a run that could not read is not a pass.
- `sh $S/leak_scan.sh doctor` reads how a repository is wired and `install` wires it; both say what they did.
- A private word no generic pattern catches goes in a denylist the scanner reads; the header says where. `--no-verify` is the documented emergency escape and nothing else bypasses the gate.

## Collect

The failures role (`~/harness/agent-harness/harness/global/reference/governance-failures.md`) keeps one record per contradicted premise in each repository's `docs/failures/`. This skill is the only thing that moves them across a repository boundary, and only when the owner says so. The order is collect, digest, then one review event per record:

```bash
python3 $S/scripts/collect.py collect --repos ~/Projects/TDF,~/Projects/trawl   # the repositories the owner named
python3 $S/scripts/collect.py digest                                            # what is pending, grouped; the ids come from here
python3 $S/scripts/collect.py review <f-id> --became check=<path> | policy=<d-id> | env=<d-id> | open
python3 $S/scripts/collect.py reject <f-id> --reason "<why this is not a failure, 20+ characters>"
```

`collect` reads committed records only, scans the exact line it will append under the origin's own denylist, and appends events to `docs/failures/collected.jsonl` in agent-harness; it writes nothing into the repository it reads. A `withheld` event means the scanner hit the record's text, so the hub holds its id and the detector's fingerprint and never the text: the origin repository's own session answers it with a new record whose value is redacted, and the next `collect` picks that up. A record whose `source` or `decision` is `UNKNOWN` was filed without a search; the review does the search, and the answer is the `review` or `reject` event, nothing else. The report ends in a `NEXT:` line whenever any of this applies.

`--became` names what the failure turned into: `check=` a script that is red on the failure, `policy=` a unit that added a line to the always-loaded policy, `env=` a unit that changed the environment, `open` seen and not yet scripted. A prose lesson is not an option, by the owner's ruling. `--rescan` re-runs earlier verdicts under a changed scanner or denylist.

## Reference

- `$S/reference/operating-notes.md` - what running the gate over a repository shows that reading the scanner does not; read when a run surprises you.
- `$S/reference/gitignore-allowlist.md` - how a new repository is initialised so real data is kept out of git before the first commit.

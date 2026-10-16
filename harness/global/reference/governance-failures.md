# The failure record

Read this when something you relied on has turned out false and you are about to file it, and before collecting or reviewing failure records. The validator, `~/harness/agent-harness/scripts/check_failure_records.py`, is the authority on shape; what is here is what it cannot see. The design and its history are in `~/harness/agent-harness/_dev/plan/failures-design.md`.

## What a failure is

One observed contradiction of one premise. A premise is a claim that was being relied on: a line in a manual, a test's assumption, a default in a script, a sentence in a plan, an expectation nobody wrote down. The failure is that reality disagreed with it, once, in an observable way. Four things that are not failures: a fix written in epistemic language ("the system did not handle X" with no claim it would), a preference change, a single timeout filed against a statement about the usual case, and a design judgement the owner revised. Recurrence is kept visible by filing each observation on its own: three records with one premise are three records.

The owner's ruling that makes this role exist: failures are the asset and the thing a human should read (「失敗こそが最大の資産でありそれこそ人間が見るべきもの」, 2026-10-05). The asset is not the record but what the review turns it into, below.

## Filing

From inside the repository where the premise broke, as soon as the contradiction is seen and before the fix is forgotten:

```bash
python3 ~/harness/agent-harness/scripts/new_decision.py failure \
    --observed 2026-10-03 --run "remeasure.py --live 2026-10-03" < body.md
```

The body is the field list without a title line and without `id`:

```markdown
- premise: the claim that was relied on, in one sentence
- source: where it was written (file and section, test name, plan line, unit id), or UNKNOWN
- broke: how the contradiction was observed: the command, the measurement, the report
- decision: d-ah-... | UNKNOWN | NONE
- provenance: date=YYYY-MM-DD; actor=...; model=...; kind=...
```

The tool allocates the id from the clock (`f-<ns>-YYYYMMDD-HHMMSS`, the namespace read off the repository's decision ids), creates the file with `O_EXCL` under `docs/failures/` beside the ledger, and appends `observed=`, `git=` and `run=` to provenance. `--observed` is when reality contradicted the premise, which is not the filing time the id carries; it defaults to today. `--run` is a locator several records from one run share, so a review does not count one incident four times.

What is asked of the filer:

- `premise`, stated so that it could have been true. "The system handles X correctly" is not a premise, it is a wish written after the fix; the validator cannot tell the two apart, the review can, and sends the second kind back as `rejected`.
- `broke`, the observation and nothing else. Not the cause, not the fix, not what should have happened.
- `source` and `decision` only when already known. `UNKNOWN` means "not identified at filing" and nothing more; the filer does no searching. `NONE` in `decision` is reserved for the review's finding that no unit covered the premise.
- Not: cause, fix, severity, owner. The validator refuses those fields. The agent that just made the fix is the reader least placed to say what the failure was, and a form that asked would be filled from the fix.

The directory is append-only, like the ledger: a committed record is never edited or deleted; a wrong record is answered by another record. The repository's own validators are unchanged by filing, and nothing is written outside the repository.

## Collection

Only the owner's word starts it, and only leak-check's `collect` crosses a repository boundary:

```bash
python3 ~/harness/agent-harness/skills/leak-check/scripts/collect.py --repos ~/Projects/TDF,~/Projects/ivy
```

For each repository it lists the committed `docs/failures/*.md`, subtracts the (repository, id, sha256) triples the hub already holds (set reconciliation; no clock watermark, so a record that arrives late through a merge or a restored tree is never skipped), runs `leak_scan.sh` over the exact bytes that would be appended, and appends one event per record to `~/harness/agent-harness/docs/failures/collected.jsonl`: `collected` with the five fields, or `withheld` with the detector's fingerprint and never the text. Each event records the scanner revision and the denylist hash it passed under; `--rescan` re-runs earlier verdicts under a changed policy. It writes nothing into the repository it reads. The report ends with a `NEXT:` line when anything was withheld or when a record's `source` or `decision` is UNKNOWN, which is where the review starts.

## Review: a failure becomes a check

The review reads the `collected` events that have no `reviewed` or `rejected` event yet (`collect.py digest` groups them by premise shape), with the owner, or with ChatGPT through chatgpt-app when the owner asks for a second reader. For each record or shared shape it asks: what one command would have gone red at the time, and where else in the fleet the same shape stands today.

The output is one of three things, and the first is the default (owner, 2026-10-05: 「教訓でなくそれ自体を検証スクリプトに落とす。今後２度と同じミスをしないような頑健なスクリプトを構築したい」):

1. A check: a script red on the failure as it happened and green once the premise holds, admitted only after it has been seen red on the historical case. It lives where what it reads lives: a check about any repository's tree takes `--root` beside `check_repo_shape.py` and can run against each repository in the fleet; a check about agent-harness joins `scripts/check.py`'s route; a check about a tool's behaviour joins that skill's admission suite (`remeasure.py` for codex).
2. A line in the always-loaded policy, `~/harness/agent-harness/harness/global/CLAUDE.md`, when no command can decide it, with the reason written in the unit.
3. A change to the environment: a hook, a sandbox setting, a denylist entry, a pinned version, something that makes the mistake impossible rather than detected.

Each adoption is a decision unit in agent-harness with `kind=check` in provenance, `basis=` the failure ids, `confirmation` the command that runs the check, and `retrigger` the shape's next appearance. The unit is the receipt; the script is the asset. Then `collect.py review <id> --became check=<path>` (or `policy=<unit>`, `env=<unit>`, `open`) or `collect.py reject <id> --reason "..."` appends the event. `open` means the shape was seen and the check is not built yet; the digest counts those, and that count is the hub's queue. No prose lesson is written anywhere: a shape that cannot be scripted yet is an `open` event, not a paragraph an agent is expected to remember.

Nothing the review produces is applied to the origin repository by the hub. A fleet check will go red there when its repository is checked, and that red belongs to the origin's own session.

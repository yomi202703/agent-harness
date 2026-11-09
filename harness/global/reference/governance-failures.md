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

The tool allocates the id from the clock (`f-<ns>-YYYYMMDD-HHMMSS`, the namespace read off the repository's decision ids), claims it across worktrees and captures `observed=`, `git=` and `run=` in provenance. In agent-harness it creates one record file, `docs/failures/records/<id>.json`, holding the six original fields, and prints that file's path followed by `id <id>`, the id to cite; it commits nothing. A repository that keeps `failures.jsonl` instead gets one JSON object with status `recorded` appended to it. In repositories with neither it creates a markdown file with `O_EXCL` as before. A defective body costs no id and writes no record. `--observed` is when reality contradicted the premise, which is not the filing time the id carries; it defaults to today. `--run` is a locator several records from one run share, so a review does not count one incident four times.

Lane sessions file failures from their own worktrees with the same command as main sessions. Their records reach main with their lane's work; in agent-harness each is a file of its own, so parallel filings never conflict. In a repository that keeps `failures.jsonl`, the JSON file uses Git's union merge driver: parallel appends survive both merge and merge-tree; concurrent edits to one record produce duplicate ids that validation refuses until reconciled. Filing and trial updates share an exclusive lock in the Git common directory; trial updates replace the file atomically.

What is asked of the filer:

- `premise`, stated so that it could have been true. "The system handles X correctly" is not a premise, it is a wish written after the fix; the validator cannot tell the two apart, the review can, and sends the second kind back as `rejected`.
- `broke`, the observation and nothing else. Not the cause, not the fix, not what should have happened.
- `source` and `decision` only when already known. `UNKNOWN` means "not identified at filing" and nothing more; the filer does no searching. `NONE` in `decision` is reserved for the review's finding that no unit covered the premise.
- Not: cause, fix, severity, owner. The validator refuses those fields. The agent that just made the fix is the reader least placed to say what the failure was, and a form that asked would be filled from the fix.

The six original fields (`id`, `premise`, `source`, `broke`, `decision`, `provenance`) are immutable; a wrong observation is answered by another record. In agent-harness every record is one file under `docs/failures/`, never rewritten or deleted (`docs/specs/local-main-pr-only.md` item 2): `records/<id>.json` holds the six original fields; each change of `status`, `check`, `tried` and `prevented` is a new file under `status/` naming the failure in its `failure` field, and the failure's current status is its newest status record, `recorded` when it has none; each same-failure link is a file under `links/` and each collection event a file under `events/`, named by a clock id. In a repository that keeps `failures.jsonl`, only `status`, `check`, `tried` and `prevented` may change there. Markdown records in other repositories remain append-only. `scripts/check_failure_records.py` checks both forms and their staged changes.

## Recording protection

`recorded` means only that the contradiction was recorded. It may carry a pending `check` and `tried`, even if the check file does not exist, but never `prevented`. All migrated records start here, including records whose collection review names a check. Policy and environment responses stay `recorded`.

`enforced` needs a tracked repository-relative `check` file containing the failure id, structured `tried`, and a successful `prevented` result. There are two mechanism kinds:

- `stop`: the mechanism receives and stops the failing operation. `tried` holds exactly `kind: "stop"`, `command: ["python3", "<check>", ...]`, `input` (stdin: the Claude Code hook input of the failing operation, naming its `hook_event_name`), `commit` (the full commit with the mechanism) and `before` (a strict ancestor commit before the mechanism was added).
- `fix`: a construction change prevents the failure, confirmed by a test. `tried` holds exactly `kind: "fix"`, `command: ["python3", "-m", "pytest", "-q", "-s", "<check>::<test name>"]`, `commit` (after the fix) and `before` (a different ancestor commit). The selector must collect exactly one pytest item; class methods and individual parameter ids are allowed. A guard that detects repository state is proved this way with a test, rather than as a stop operation.

The mechanism itself emits this exact whole line where it confirms protection (the hook for `stop`, the test for `fix`):

```text
protected <id>: read docs/failures/failures.jsonl id <id> for the reason
```

The line is not changed, though it names `docs/failures/failures.jsonl`, because committed proofs carry it exactly; in agent-harness the record it points to is `docs/failures/records/<id>.json`, and its current status is its newest record under `docs/failures/status/`.

Run `python3 scripts/try_failure.py <id>` inside the origin repository. It runs argv without a shell in a clean checkout of `tried.commit`. For `stop`, the whole marker line decides success regardless of exit code; it first replays the same `input` in a clean checkout of `tried.before` through every hook that commit's `harness/config/hooks.toml` declares for the input's `hook_event_name` and `tool_name`, each rendered from that commit's `harness/config/hooks.toml` by the current `scripts/render_harness.py` (an external script runs as the file this machine holds now), and the trial is refused, recording nothing, unless every one of them lets the operation through (no exit 2, no deny or block answer, no marker). For `fix`, it first verifies one collected item, then brings only the check test file into a clean checkout of `tried.before`: that test must exit nonzero without the marker before the fix, and exit zero with the marker after it. Importing a component absent before the fix counts as red. The runner never emits the marker itself.

Only `scripts/try_failure.py` writes `prevented` in the normal workflow. It records exactly `exit_code` (integer) and `output` (combined stdout/stderr string), plus `before`: an object with those same fields for `fix`, or for `stop` a list of each earlier hook's `hook`, `exit_code` and `output`; it sets status to `enforced` (in agent-harness by a new status record for each member of the group). A pending trial is likewise a status record with status `recorded`, `check` and `tried`. A failed trial writes nothing. The staged-change guard replays every added or changed proof (every staged new status record that holds one) and compares exit codes and whole-marker presence: a handwritten `prevented` is refused unless the claimed trial actually succeeds. No free prose is accepted in either trial field.

Every validator run also runs enforced mechanisms in the current working tree. A missing or untracked check file, an id removed from it, a missing marker, or a failing `fix` test warns that the failure may reproduce and needs checking again. Validation stays red until someone writes a new status record with status `recorded` and no `prevented` (in `failures.jsonl`: sets status to `recorded` and removes `prevented`). Any person or agent may do that; `check` and `tried` can remain for a later trial. Removing a test or script is never itself refused; only validation stays red until its record is set back to `recorded`.

## Same-failure groups and automatic resolution

Links between failure records are files under `docs/failures/links/` (`relations.jsonl`, one object per line, beside `failures.jsonl`), each holding `subject`, `type` (only `same-failure`), `object` (two failure ids) and `provenance`. Append one with `python3 scripts/new_decision.py failure-link --subject <id> --object <id> --actor <who>`. Links are append-only; the validator refuses an absent id, another type and a staged change that rewrites or removes a committed link. Records joined by links, transitively, are one group: one check and one `try_failure.py <id>` trial resolve it, every member then becomes `enforced` with the same `check`, `tried` and `prevented`, and the validator accepts the proof for each member because it carries a member's marker.

On every run, `harness/farm/controller.py` starts work on agent-harness's `recorded` records: `skills/leak-check/scripts/collect.py groups` forms candidate groups from existing links and premise shape, and the controller writes one `docs/specs/failure-group-<id>.md`, admits and releases its row, so it runs as an ordinary lane with at most two groups at work. The worker decides which records are the same failure, reproduces, analyses, writes the check, sees it fail, fixes, sees it pass, and runs the trial; a reproduced `enforced` member is set back to `recorded` and reported. A failure that does not reproduce for an unknown condition stays `recorded` and is escalated to the owner. Only the pull request's merge waits for the owner.

## Collection

Only the owner's word starts it, and only leak-check's `collect` crosses a repository boundary:

```bash
python3 ~/harness/agent-harness/skills/leak-check/scripts/collect.py --repos ~/Projects/TDF,~/Projects/ivy
```

For each repository it reads the committed record files under `docs/failures/records/` with their status records when present, else committed `docs/failures/failures.jsonl`, otherwise committed markdown records. Migration alone does not cause another collection: the original immutable fields keep their collection identity. It subtracts the (repository, id, sha256) triples the hub already holds (set reconciliation; no clock watermark, so a record that arrives late through a merge or a restored tree is never skipped), runs `leak_scan.sh` over the exact bytes that would be appended, and writes one event per record as a new file under `~/harness/agent-harness/docs/failures/events/`: `collected` with the five fields, or `withheld` with the detector's fingerprint and never the text. Each event records the scanner revision and the denylist hash it passed under; `--rescan` re-runs earlier verdicts under a changed policy. It writes nothing into the repository it reads. The report ends with a `NEXT:` line when anything was withheld or when a record's `source` or `decision` is UNKNOWN, which is where the review starts.

## Review: a failure becomes a check

The review reads the `collected` events that have no `reviewed` or `rejected` event yet (`collect.py digest` groups them by premise shape), with the owner, or with ChatGPT through chatgpt-app when the owner asks for a second reader. For each record or shared shape it asks: what one command would have gone red at the time, and where else in the fleet the same shape stands today.

The output is one of three things, and the first is the default (owner, 2026-10-05: 「教訓でなくそれ自体を検証スクリプトに落とす。今後２度と同じミスをしないような頑健なスクリプトを構築したい」):

1. A check: a script red on the failure as it happened and green once the premise holds, admitted only after it has been seen red on the historical case. It lives where what it reads lives: a check about any repository's tree takes `--root` beside `check_repo_shape.py` and can run against each repository in the fleet; a check about agent-harness joins `scripts/check.py`'s route; a check about a tool's behaviour joins that skill's admission suite (`remeasure.py` for codex).
2. A line in the always-loaded policy, `~/harness/agent-harness/harness/global/CLAUDE.md`, when no command can decide it, with the reason written in the unit.
3. A change to the environment: a hook, a sandbox setting, a denylist entry, a pinned version, something that makes the mistake impossible rather than detected.

Each adoption is a decision unit in agent-harness with `kind=check` in provenance, `basis=` the failure ids, `confirmation` the command that runs the check, and `retrigger` the shape's next appearance. The unit is the receipt; the script is the asset. Then `collect.py review <id> --became check=<path>` (or `policy=<unit>`, `env=<unit>`, `open`) or `collect.py reject <id> --reason "..."` appends the event. `open` means the shape was seen and the check is not built yet; the digest counts those, and that count is the hub's queue. No prose lesson is written anywhere: a shape that cannot be scripted yet is an `open` event, not a paragraph an agent is expected to remember.

Nothing the review produces is applied to the origin repository by the hub. A fleet check will go red there when its repository is checked, and that red belongs to the origin's own session.

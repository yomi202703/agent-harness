# The failure record

Read this before filing a contradicted premise, merging failures or discarding failures. The validator, `~/harness/agent-harness/scripts/check_failure_records.py`, is the authority on shape; what is here is what it cannot see. The design and its history are in `~/harness/agent-harness/_dev/plan/failures-design.md`.

## What a failure is

One observed contradiction of one premise. A premise is a claim that was being relied on: a line in a manual, a test's assumption, a default in a script, a sentence in a plan, an expectation nobody wrote down. The failure is that reality disagreed with it, once, in an observable way. Four things that are not failures: a fix written in epistemic language ("the system did not handle X" with no claim it would), a preference change, a single timeout filed against a statement about the usual case, and a design judgement the owner revised. Recurrence is kept visible by filing each observation on its own: three records with one premise are three records.

The owner's ruling that makes this role exist: failures are the asset and the thing a human should read (「失敗こそが最大の資産でありそれこそ人間が見るべきもの」, 2026-10-05). A failure is only a record: nothing processes it on its own, and it is investigated once the owner and the main session gather it into an idea row, below.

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

The tool allocates the id from the clock (`f-<ns>-YYYYMMDD-HHMMSS`, the namespace read off the repository's decision ids), claims it across worktrees and captures `observed=`, `git=` and `run=` in provenance. In agent-harness it creates one record file, `docs/failures/records/<id>.json`, holding the six original fields, and prints that file's path followed by `id <id>`, the id to cite. In a repository configured by `.agent-harness.json`, run in a checkout whose HEAD is main or detached, it writes the record in a worktree of its own at that HEAD, commits it on a new branch of its own there and lands it with `scripts/land_records.py`, without the owner's merge, one PR per record; the checkout's HEAD stays where it was, the landing fast-forwards the main checkout and the path printed is the record's path there, and the landing result follows on stderr. Run in a lane's or an investigation's worktree on its own branch, it writes the record and commits nothing. A repository that keeps `failures.jsonl` instead gets one JSON object of the six original fields appended to it; no status is written. In repositories with neither it creates a markdown file with `O_EXCL` as before. A defective body costs no id and writes no record. `--observed` is when reality contradicted the premise, which is not the filing time the id carries; it defaults to today. `--run` is a locator several records from one run share, so a reader before a merge does not count one incident four times.

Lane sessions file failures from their own worktrees with the same command as main sessions. Their records reach main with their lane's work; in agent-harness each is a file of its own, so parallel filings never conflict. In a repository that keeps `failures.jsonl`, the JSON file uses Git's union merge driver: parallel appends survive both merge and merge-tree; concurrent edits to one record produce duplicate ids that validation refuses until reconciled. Filings share an exclusive lock in the Git common directory.

What is asked of the filer:

- `premise`, stated so that it could have been true. "The system handles X correctly" is not a premise, it is a wish written after the fix; the validator cannot tell the two apart, the owner and the main session can when they read it before a merge.
- `broke`, the observation and nothing else. Not the cause, not the fix, not what should have happened.
- `source` and `decision` only when already known. `UNKNOWN` means "not identified at filing" and nothing more; the filer does no searching. `NONE` in `decision` is reserved for a later finding that no unit covered the premise.
- Not: cause, fix, severity, owner. The validator refuses those fields. The agent that just made the fix is the reader least placed to say what the failure was, and a form that asked would be filled from the fix.

The six original fields (`id`, `premise`, `source`, `broke`, `decision`, `provenance`) are the whole record and are immutable; a wrong observation is answered by another record. In agent-harness every record is one file, `docs/failures/records/<id>.json`, never rewritten or deleted (`docs/specs/local-main-pr-only.md` item 2). The files under `docs/failures/status/` and `docs/failures/events/` stay as they are and are never rewritten or deleted, but nothing reads them. In a repository that keeps `failures.jsonl`, no tool reads a key of a line but the six fields. Markdown records in other repositories remain append-only. `scripts/check_failure_records.py` checks every form and its staged changes.

## Merging failures into an idea row

A failure record changes nothing when it is merged. The owner and the main session of a repository read the list of its failures that no row other than a dropped one holds and no discard record names (below):

```bash
python3 ~/harness/agent-harness/scripts/todo_v3.py failures --root <repo>
```

It prints one JSON line per failure, oldest observed first, with its `id`, `observed` date, `premise` and `broke`. Only failures committed on the repository's main are listed; a failure filed from the main checkout reaches main through the PR `new_decision.py` lands for it, and one filed in a lane's or an investigation's worktree through that branch's PR; it is merged after.

The ones they want investigated together are gathered into one idea row with the command that already gathers idea rows (`docs/specs/idea-merge.md`):

```bash
python3 ~/harness/agent-harness/scripts/todo_v3.py merge --root <repo> \
    --row <idea row> [--row ...] --failure <id> [--failure ...] [--summary TEXT]
```

A merge takes at least one `--row`: failures are always gathered into idea rows, never into a row of their own. One `--row` with one or more `--failure` needs no `--summary`. The new idea row's `failures` names the given ids in order, followed by those of the merged rows; its `summary` holds only the merged rows' texts and the new summary, never a failure. An id not committed on main is refused before any write. A failure may be named by more than one row; a failure of a row dropped other than by `merge` is listed again, unless a discard record names it.

The idea row is then started and adopted like any idea row. `scripts/investigate.py` hands the investigate agent's start brief and the bare check each named failure's id, `premise` and `broke`, as the failure records the work started from.

## Discarding failures

A failure the owner has said is not worth investigating is discarded:

```bash
python3 ~/harness/agent-harness/scripts/todo_v3.py discard --root <repo> \
    --failure <id> [--failure ...] --reason "<the owner's words>"
```

It writes one discard record, `docs/failures/discarded/<clock id>.json`, holding `failures` (the ids in the order given), `reason` and `date`, and commits and lands it as `merge` does, without the owner's merge. An id not committed on main is refused before any write, and `--reason` must not be empty. The failure record itself is kept, unchanged; the discard takes it off the `todo_v3.py failures` list for good, whatever later happens to the rows that name it. There is no way to put a discarded failure back on the list. A discard writes no row: a row that names a discarded failure keeps naming it, `merge --failure` still accepts it, and `scripts/investigate.py` still hands it to the start brief and the bare check.

The main session and agents discard only failures the owner has said to discard, by id, never by date or any other rule, with the owner's words as the `--reason`.

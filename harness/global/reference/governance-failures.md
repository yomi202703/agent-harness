# The failure record

Read this before filing a contradicted premise, merging failures or discarding failures. The validator, `~/harness/agent-harness/scripts/check_failure_records.py`, is the authority on shape; what is here is what it cannot see. The design and its history are in `~/harness/agent-harness/_dev/plan/failures-design.md`.

## What a failure is

One observed contradiction of one premise. A premise is a claim that was being relied on: a line in a manual, a test's assumption, a default in a script, a sentence in a plan, an expectation nobody wrote down. The failure is that reality disagreed with it, once, in an observable way. Four things that are not failures: a fix written in epistemic language ("the system did not handle X" with no claim it would), a preference change, a single timeout filed against a statement about the usual case, and a design judgement the owner revised. Recurrence is kept visible by filing each observation on its own: three records with one premise are three records.

The owner's ruling that makes this role exist: failures are the asset and the thing a human should read (「失敗こそが最大の資産でありそれこそ人間が見るべきもの」, 2026-10-05). A failure is only a record: nothing processes it on its own, and it is investigated once the owner and the main session gather it into an idea row, below.

## Filing

From inside the repository where the premise broke, as soon as the contradiction is seen and before the fix is forgotten (a lane's writer files every premise, one about agent-harness itself included, in its own lane's worktree):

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

The tool allocates the id from the clock (`f-<ns>-YYYYMMDD-HHMMSS`, the namespace read off the repository's decision ids), claims it across worktrees and captures `observed=`, `git=` and `run=` in provenance. In every repository it creates one record file, `docs/failures/records/<id>.json`, holding the six original fields, and prints that file's path followed by `id <id>`, the id to cite. In a repository configured by `.agent-harness.json`, run where it does not refuse (in the main checkout, among others) in a checkout whose HEAD is main or detached, it writes the record in a worktree of its own at that HEAD, commits it on a new branch of its own there and lands it with `scripts/land_records.py`, without the owner's merge, one PR per record; the checkout's HEAD stays where it was, the landing fast-forwards the main checkout and the path printed is the record's path there, and the landing result follows on stderr. Run in a lane's worktree it writes the record and commits nothing, and the lane's writer commits it with its work; run with its decisions root in any other linked worktree of a configured repository with a main checkout, an investigation's among them, it refuses and names the main checkout to file from. A defective body costs no id and writes no record. `--observed` is when reality contradicted the premise, which is not the filing time the id carries; it defaults to today. `--run` is a locator several records from one run share, so a reader before a merge does not count one incident four times.

Lane sessions file failures from their own worktrees with the same command as main sessions. Their records reach main with their lane's work; in agent-harness each is a file of its own, so parallel filings never conflict. Every other session files from the main checkout with HEAD on main or detached, running the command in it or, from a working directory outside every lane's worktree, with `--root` naming its decisions root; when that HEAD is on another branch it files nothing, does not switch that checkout, and tells the owner the premise. A premise about agent-harness itself seen in another repository goes to agent-harness's ledger, filed from agent-harness's main checkout, except that a lane's writer files it in its own lane's worktree like every other premise, where it lands in that repository's ledger with the lane's PR. A worker on a brief with no Spec records nothing and states the premise in its report; the session that delivered the brief files it under this rule. A filing that reported `landed: false` (`new_decision.py` prints on stderr the landing result `todo_v3.py` `land_row` returns) is landed by its filer with `scripts/land_records.py --root` on a worktree of its `records/` branch rather than filed again. Such a record stays committed on that branch with its PR open, and `record_checkout` has removed its own worktree after the filing, so the filer adds one on the branch in a temporary directory and removes it (`git worktree remove`, the branch kept) once `land_records.py` has printed its result, as `record_checkout` removes its own; `land_records.py` then, for local landing, opens the branch's PR again at the current main and merges it, and on every service brings local main up to it (reporting `main_not_followed` when it cannot).

What is asked of the filer:

- `premise`, stated so that it could have been true. "The system handles X correctly" is not a premise, it is a wish written after the fix; the validator cannot tell the two apart, the owner and the main session can when they read it before a merge.
- `broke`, the observation and nothing else. Not the cause, not the fix, not what should have happened.
- `source` and `decision` only when already known. `UNKNOWN` means "not identified at filing" and nothing more; the filer does no searching. `NONE` in `decision` is reserved for a later finding that no unit covered the premise.
- Not: cause, fix, severity, owner. The validator refuses those fields. The agent that just made the fix is the reader least placed to say what the failure was, and a form that asked would be filled from the fix.

The six original fields (`id`, `premise`, `source`, `broke`, `decision`, `provenance`) are the whole record and are immutable; a wrong observation is answered by another record. In agent-harness every record is one file, `docs/failures/records/<id>.json`, never rewritten or deleted (`docs/specs/local-main-pr-only.md` item 2). The files under `docs/failures/status/` and `docs/failures/events/` stay as they are and are never rewritten or deleted, but nothing reads them. In a repository that keeps `failures.jsonl`, no tool reads a key of a line but the six fields. The markdown failure records of TDF (Bitbucket `concierge_tarou/lab_tdf_agent`), MSprimary (Bitbucket `concierge_tarou/lab_primarylife`) and ivy (GitHub `yomi202703/ivy`) may be deleted rather than migrated. The owner's choice is recorded in d-ah-20261126-183926, and the decision that adopts `docs/specs/repo-reshape.md`, d-ah-20261128-031237, records the owner's later choices about these deletions; either is read from any repository with `python3 ~/harness/agent-harness/scripts/new_decision.py show <id> --root ~/harness/agent-harness/docs/decisions`. Before its deletion, no such record is edited. Each is deleted only once it is on main, in a commit that is not a merge, made after it, so main's history holds the record before its deletion; a record that a branch merged later brings back to main is deleted again the same way.

A deleted record is read at the parent of a commit that deleted it, which `git -C <checkout> log --full-history --diff-filter=D <remote>/main -- docs/failures/<id>.md` names, run on the main checkout of TDF (`~/Projects/TDF`, remote `bitbucket`), MSprimary (`~/Projects/MSprimary`, remote `bitbucket`) and ivy (`~/Projects/ivy`, remote `origin`) in turn; no id is a record of two of them, and a cited id may belong to a repository other than the citing one, so search all three. The command changes nothing and reads main as last fetched in that checkout; `git -C <checkout> fetch <remote>` first brings in later deletions. To find a deleted record by its content, `git -C <checkout> log --full-history --diff-filter=D --name-only <remote>/main -- 'docs/failures/*.md'` lists each deleting commit with the records it deleted, and `git -C <checkout> grep PATTERN <commit>^ -- 'docs/failures/*.md'` searches them as they were before that commit. The command may name more than one such commit, and the parent of each one it names holds a version of the record.

Those repositories file from then on as `docs/failures/records/<id>.json`, as every repository does. Markdown records in every other repository remain append-only. `scripts/check_failure_records.py` checks a failures directory's records and their staged changes, reading only the `records/` store where there is one; it refuses a staged deletion of a markdown record only where there is no `records/`; and it runs as a check only in agent-harness's own `scripts/check.py`, so it judges no deletion in another repository.

## Merging failures into an idea row

A failure record changes nothing when it is merged. The owner and the main session of a repository read the list of its failures that no row other than a dropped one holds and no discard record names (below):

```bash
python3 ~/harness/agent-harness/scripts/todo_v3.py failures --root <repo>
```

It prints one JSON line per failure, oldest observed first, with its `id`, `observed` date, `premise` and `broke`. Only failures committed on the repository's main are listed; a failure filed from the main checkout reaches main through the PR `new_decision.py` lands for it, and one filed in a lane's worktree through the lane's PR; it is merged after.

The row to merge them into is found in the list of idea rows, one JSON line each, oldest first, with its `id`, `date`, `text` (each paragraph cut to 150 characters), `failures`, and the `investigation` or unclosed `lane` that has taken it up:

```bash
python3 ~/harness/agent-harness/scripts/todo_v3.py ideas --root <repo> [--row ID ...]
```

`--row ID`, once or more, takes any row and prints, in place of `text`, its `paragraphs`, each whole with its number. For a row that is no idea row it also prints `status`, `reason` and `spec`, and for one `merge` or `split` ended, `now`: the rows that took its place.

Failures go to idea rows with the command that adds to and gathers idea rows (`docs/specs/idea-merge.md`, `docs/specs/idea-flex.md`):

```bash
python3 ~/harness/agent-harness/scripts/todo_v3.py merge --root <repo> \
    --row <idea row> [--row ...] --failure <id> [--failure ...] [--summary TEXT]
```

A merge takes at least one `--row`: failures are always gathered into idea rows, never into a row of their own. With one `--row` it adds to that row, which keeps its id: the `--summary` as one more dated piece after its text, and the failures after those it names; what the row already holds is not added again, and `--failure` needs no `--summary`. With several it makes one new row and ends the given ones; the new row's `failures` names the given ids in order, followed by those of the merged rows, and its `summary` holds only the merged rows' texts and the new summary, never a failure. `--summary` is only what is added: the rows' texts are taken by themselves, and a `--summary` that already begins with a `YYYY-MM-DD: ` date is not given a second one. An id not committed on main is refused before any write, and so is a `--summary` that contains the whole text of a given row, with or without the date and `From` path that text begins with.

A row that an investigation was started from (a `_dev/explore/*/status.json` of the main checkout names it as `idea_row`, whether or not its agent still runs) can still be added to while each such investigation waits for the owner or is under review; its agent is sent what the row gained. It is not merged with others or split. A row that is being adopted, whose investigation has ended, or that an unclosed lane holds takes no addition: record the matter as an idea of its own, or give it to the agent with `investigate.py tell`. Dropping the row ends the investigation or the lane.

A row is split with `split`, in one of two forms. `--parts FILE` (`-` for standard input) makes a new idea row for each object of a JSON list, holding `paragraphs` (numbers `ideas --row` prints) or `text` or both, and optionally `failures`; `--rest` makes one more row of what no part was given, `--leave` leaves it to the ended row. `--merged` puts a merged row back to the rows it was merged from, under their old ids:

```bash
python3 ~/harness/agent-harness/scripts/todo_v3.py split --root <repo> --row <id> --parts FILE [--rest|--leave]
python3 ~/harness/agent-harness/scripts/todo_v3.py split --root <repo> --row <id> --merged
```

An idea row whose text no longer holds, as when a premise it leans on has changed, is rewritten with `todo_v3.py rewrite --root <repo> --row <id> --summary TEXT`, TEXT being the whole new text. The row keeps its id and its failures, and the earlier text stays in the row's earlier state record. The agent of an investigation of the row that has not ended is sent the whole new text. A row that is not an idea row is refused.

A dropped row that never held a Spec is made an idea row again, under its id, with `todo_v3.py reopen --root <repo> --row <id> --reason TEXT`. A failure may be named by more than one row; a failure of a row dropped other than by `merge` or `split` is listed again, unless a discard record names it.

The idea row is then started and adopted like any idea row. `scripts/investigate.py` includes each named failure's id, `premise` and `broke` in the investigate agent's start brief as the failure records the work started from.

## Discarding failures

A failure the owner has said is not worth investigating is discarded:

```bash
python3 ~/harness/agent-harness/scripts/todo_v3.py discard --root <repo> \
    --failure <id> [--failure ...] --reason "<the owner's words>"
```

It writes one discard record, `docs/failures/discarded/<clock id>.json`, holding `failures` (the ids in the order given), `reason` and `date`, and commits and lands it as `idea` does, without the owner's merge. An id not committed on main is refused before any write, and `--reason` must not be empty. The failure record itself is kept, unchanged; the discard takes it off the `todo_v3.py failures` list for good, whatever later happens to the rows that name it. There is no way to put a discarded failure back on the list. A discard writes no row: a row that names a discarded failure keeps naming it, `merge --failure` still accepts it, and `scripts/investigate.py` still includes it in the investigate agent's start brief.

The main session and agents discard only failures the owner has said to discard, by id or by the number of a `/main sort` proposal item that names them, never by date or any other rule, with the owner's words as the `--reason`.

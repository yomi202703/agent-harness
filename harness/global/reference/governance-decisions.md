# The decision record

Read this when writing a decision unit or a relation record, or when a field will not fill honestly. The record validator is the authority on shape and settles every question by being run; what is here is the part it cannot see.

Read a decision through `~/harness/agent-harness/scripts/new_decision.py show <id>`: it prints the decision you looked up, every decision on its `supersedes` chain, and the current answer to its question, each with every relation that names it. A record file can still be opened directly: a replaced unit's file holds `"relation": true`, which says a newer one exists and names none; the `supersedes` relation records name it, and `show` gathers those for you.

## per-unit decision record (unit form)

The existing decisions role stays: append-only, never rewrite past entries, record why a choice was made and what happened. The unit form is a refinement of that role, not a fifth role. It exists because a prose ADR that bundles several decisions into one entry cannot support reversal detection, and because a future failure catalogue - (trigger condition, the question that would have caught it) - should be a projection of the decision record rather than something excavated from prose.

Two fields carry that projection: `unknown-then` (what was unknown at decision time, which becomes the catalogue question) and `retrigger` (when this decision becomes relevant again, which becomes the catalogue trigger). A field that cannot be filled honestly is recorded as UNKNOWN, never guessed. Fabricating `unknown-then` poisons the catalogue this form exists to feed.

`scripts/check_decision_records.py` is the authority on shape. The field list, the id pattern, the closed relation-type list, the prohibition on nesting a relation inside a unit, and which requirement binds which dates all live there and are settled by running it. What follows is what the validator cannot check.

### The record files

One JSON file per decision, `units/{id}.json`, and one per relation, `relations/{id}.json`, under the decisions root: one JSON object per file, in the form failure records take, created once and never rewritten, moved or deleted, but for one change: the mark of a replaced unit (below). The object's keys are the field names and each value is a string, except `rejected` when it lists options: a JSON array holding one string per option.

A ledger written as one markdown file per record, `{id}.md`, moves to this form with `new_decision.py migrate`, run in that tree: it turns every markdown record under `units/` and `relations/` into its `.json` file with the fields as the validator parses them, removes the markdown file, and writes nothing when the result would fail `check`. In a ledger that holds `.json` records the validator refuses a markdown record, such as one a lane or a records pull request brought in after `migrate` ran, with a message naming `migrate`. A `.json` record whose `.md` of the same id is in a commit reachable from `HEAD` is a migrated record and is judged as one already on main.

### The mark of a replaced unit

A unit that is the object of a `supersedes` relation, of either extent, is marked with `"relation": true` directly after its `id`. It is the one change made to a record once written. `new_decision.py` writes it, in the same run and commit as the `supersedes` relation, into a `.json` unit that lacks it; nobody writes it by hand, and a new unit's body may not hold a `relation` field. It names no newer unit: `show` does. `check_decision_records.py` accepts `relation` only as that JSON value and only on a unit some `supersedes` relation has as its object, and does not report a replaced unit without it.

### Writing a unit

The body you give `new_decision.py unit` on stdin is a field list, not free prose with optional headings; the tool writes it as the JSON object `migrate` would make of it. Copy this shape:

```markdown
- question: ...
- choice: ...
- rejected:
  - option A - criterion that ruled it out
  - option B - criterion that ruled it out
- unknown-then: ...
- retrigger: ...
- confirmation: ...
- provenance: date=YYYY-MM-DD; actor=...; model=...; basis=...; kind=...
```

A unit that changes an earlier one is written with its relation by the same run. For each relation from the new unit to an existing one the body holds one line, not indented:

```markdown
- supersedes: ID EXTENT DESCRIPTION
- constrained-by: ID DESCRIPTION
- enabled-by: ID DESCRIPTION
```

ID is the existing unit, EXTENT is `whole` or `partial` and DESCRIPTION is the rest of the line. Each line becomes a relation record of its own, with the new unit as its subject and the unit's provenance as its provenance; the unit record holds none of them. The run refuses, before it takes an id or writes a file, when an ID names no unit in the tree it writes into, an EXTENT or DESCRIPTION is missing, two lines have the same type and ID, an indented line stands between such a line and the next unindented one, or the unit or a relation breaks a rule of the validator for new records. It prints the path of the unit and then that of each relation. Where it commits and lands what it writes, they are one commit and one landing. Nothing is written by hand into the earlier unit or beside a citation of it.

A new unit or relation cites no place the owner did not prepare: no path under `/tmp`, `/var`, `/private`, `~/.local/` or `~/.claude/projects/` (home written any way), no `scratchpad`, and no path beginning `_dev/`. Those places are temporary or drafts and leave when their work ends, so put what the record draws from them into the record itself; a decision about such a directory names it in words. `new_decision.py` refuses such a body and `check_decision_records.py` reports such a record until it is on main; records already on main are never judged (docs/specs/work-placement.md item 1).

### Allocating an id

The id ends in the write-time clock stamp, `HHMMSS`, and it is taken at the moment the file is created. Do not read the directory for the highest suffix and add one: that read happens when a session starts thinking and the matching write happens when it finishes, and by then the numbers that looked free are taken. Concurrent sessions in one working tree hit this routinely, and because the write is usually a redirect it lands as a silent overwrite of another session's record. An append-only ledger cannot notice that it lost an entry, and the form checks cannot either, because the surviving file is a well formed record.

So allocate from the clock, create the file with `O_EXCL`, and step to the next free second when the name is taken. One tool does this for every repo on the form, and it is also the one that reads (`show <id>`) and checks (`check`, the same validation as `check_decision_records.py`) decisions: `~/harness/agent-harness/scripts/new_decision.py unit` (or `relation`), body on stdin without a title line and without an `id` field. In a repository configured by `.agent-harness.json`, run it in the main checkout with HEAD on the configured main branch or detached, or from a working directory outside every lane's worktree with `--root` naming that checkout's decisions root. It refuses when the working tree holding the decisions root is any other linked worktree of a main checkout whose `.git` is a directory, so a run from an investigation's worktree with `--root` naming the main checkout's decisions root is not refused, and the linked worktrees of a main checkout whose `.git` is a file are left as before; it also refuses when the decisions root lies outside the working directory's tree and either of them is a lane's worktree. The decisions root it walks up for is the directory holding `units/`, so a ledger under `report/decisions` is found as readily as one under `docs/decisions`, and it reads the namespace prefix off the ids already in the directory, so a repo with its own prefix needs no argument. `--root` and `--prefix` override both, and an empty ledger is asked for its prefix rather than given one. A `relation` is also refused, before an id is taken and before anything is written, when its subject or object names no unit among the unit files in the tree it writes into (see Writing a relation). Records written under the older `-NNN` sequence keep their ids; the id pattern admits both and nothing is renumbered.

The second half of the guard is at commit time: a staged change that modifies or deletes an existing record is refused, because a record is written once; the one change it passes is one that adds the mark to a unit and nothing else. That is the one signal an overwrite leaves behind. Correct a decision by a new unit and a `supersedes` relation, never by editing the old one.

### What the validator cannot check

The validator sees that a field is present, and for `confirmation` it now sees one thing about the content. It cannot see whether the rest says the right kind of thing:

- `question` states the question that was decided, not the answer. Later situations are matched against the question, so one phrased as its own conclusion matches nothing.
- `rejected` gives one nested bullet per option with the criterion that ruled it out, and the field line itself carries nothing; the record holds them as an array, one element per option. If no alternative was considered, write UNKNOWN rather than inventing one. Enforced from 2026-10-02 and dated forward for the same reason as the two sub-keys above: measured 2026-10-01 over n=499 units, the split was 342 nested against 2 on the field line through 2026-09-29, then 30 against 37 on 2026-09-30 and 11 against 77 on 2026-10-01.
- `confirmation` says how you would check the decision is in force, not whether it was right. From 2026-10-02 the validator requires one of two shapes: a command in backticks whose first token is a runner (`python3`, `grep`, `git`, `pytest`, `bash`, `test` and the rest of `CONFIRMATION_RUNNERS`), or `UNKNOWN` followed by at least 40 characters saying why no check is possible — a colon, a dash or a space all separate them, because what the rule is for is the reason, not the punctuation. Both arms exist because the asymmetry is real: a work item that cannot state its finish is not a work item, but a decision that cannot be mechanically confirmed still happened and is worth recording — so forcing a check where none exists produces a fake one, which is worse than prose because it reads as enforcement. What the rule buys is that `grep -l '"confirmation": "UNKNOWN' docs/decisions/units/*.json` lists the unenforced decisions, and a claim a grep could decide can no longer be written as prose. Measured 2026-10-01 over n=491 units, which is what the rule answers: 51 carry no field, 202 carry prose with no command, and 45 of the 80 written that day are the literal UNKNOWN with nothing after it. The 238 that do carry a command are still run by nothing, and as of 2026-10-01 that is a **ruling, not a gap** (d-ah-20261001-210308): a confirmation is documentation. Three measurements, all 2026-10-01: of the 30 skills the commands name, n=19 no longer exist, so those decisions describe a tree that is gone and running their checks would report failures about deletions that were themselves decisions. And the cheapest decidable property of such a command -- does its path argument resolve -- cannot be decided from the text: of n=88 repo-relative-looking path arguments in units written since 2026-09-20, 14 do not resolve and only 3 are real, the rest being `git rev:path` syntax, a pathspec like `:!docs/decisions`, or a path relative to a `cd` earlier in the same command. Deciding them needs a shell's working directory, which is to say needs executing them. A decision that needs enforcement gets a check in the repository.
- `provenance` is a `;`-separated list of `key=value`. `date=` (the day the decision was reached), `actor=` (who reached it) and `model=` (the model that wrote the record) are required, UNKNOWN where not recoverable; `basis=` (the path, conversation date or measured fact it rested on) and `note=` are optional. `kind=` is a short free tag and is deliberately not a closed list: measured 2026-10-01 over n=422 uses there are 51 distinct spellings, and the four this line used to name as the whole list covered 133 of them, 111 of those before 2026-09-30 — so the closed list never described the ledger and was corrected rather than enforced. `date=` and `actor=` went the other way for the opposite reason: measured the same day over n=499 units, 460 carry both and all 39 that carry neither are dated 2026-09-30 or 2026-10-01, which is a two-day drift and not a convention, so the validator requires them from 2026-10-02.
- `id` and a relation's `type` are the only fields that can never be UNKNOWN: an unidentified record cannot be named by any relation, and UNKNOWN is not a member of the closed type list.

A requirement added after records already exist binds only records dated on or after the day it was adopted, and that date is read off the record id. The ledger is append-only, so a frozen record cannot grow a field it was never written with. Do not read the date off `provenance` (prose the author typed, editable until commit) or off the file's mtime (a fact about the filesystem, not about the decision).

Do not add free-form sections that re-bundle several decisions into one file. If two questions were decided, write two unit files and, when one depends on the other, a relation from the later one.

### Writing a relation

Relations are independent records. Nesting a relation inside a decision unit is the defect this form rejects: it makes edges unaddressable and turns supersession into something a reader has to infer from prose.

```markdown
- subject: d-ah-...
- type: supersedes
- object: d-ah-...
- description: how the subject relates to the object, in a sentence
- extent: whole
- provenance: date=YYYY-MM-DD; actor=...; kind=...
```

`description` says how the subject relates to the object. `extent`, on a `supersedes` relation only, is `whole` when the subject replaces all of the object and `partial` when it replaces only part of it, such as one rejected alternative. Both are required of a relation not yet on main and not migrated; relations already on main or migrated do not gain them, and a `supersedes` relation without `extent` is read as `partial`. `show` prints a wholly replaced decision as the one line `superseded: <old> by <new>`, and a partly replaced one in full beside its successors. The validator refuses a cycle of `supersedes` relations, and `show` fails on one.

A relation from a new unit is written by the unit's run (Writing a unit). `new_decision.py relation` links two units that both exist, and it marks the object of a `supersedes` relation as that run does. It refuses a relation whose `subject` or `object` names no unit, and the message names the end that does not resolve. It resolves each end against the unit files under `units/` of the tree it writes the relation into, the same set of ids `check_decision_records.py` resolves endpoints against, whether or not those files are staged or committed. It fetches nothing and does not validate the rest of the tree. That tree is a fresh worktree at the main checkout's HEAD when you file from the main checkout, or the lane's own worktree. So a unit filed just before from the main checkout is there once its landing returned `landed: true` without `main_not_followed`. A unit whose landing returned `landed: false`, or `landed: true` with `main_not_followed`, is not there, and neither is a unit the owner merged on the remote that the main checkout has not followed yet; file the relation again once the main checkout has followed. In a lane's worktree, a unit that reached main after the lane branched is not there either.

`subject` is the decision that holds the relation, the later or active one. Three types and nothing else:

- `supersedes` - subject replaces object. Reversal detection reads this edge and no other.
- `constrained-by` - object narrowed subject's options.
- `enabled-by` - object made subject possible.

One relation per file. If a decision both supersedes one prior decision and is constrained by another, its body holds two relation lines.

### What the unit form deliberately does not change

- Append-only: never rewrite a past unit or relation; the mark `new_decision.py` writes into a replaced unit is the one change. Correct a mistake by a new unit plus a `supersedes` relation.
- Ledgers and archives never decay (see agent-harness `harness/global/reference/traces.md`).
- Topic split of a large pre-unit prose ledger remains available during transition (next section). Once a repo is on the unit form, split is unnecessary: each unit is already one file.

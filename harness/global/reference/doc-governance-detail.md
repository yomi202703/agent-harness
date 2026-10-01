# Documentation governance: optional roles and finer rules

Conditional detail from the global working preferences. The three documentation roles stay in the global doc; read this when a repository needs the always-loaded layer or TODO queue rules, an optional role, a large decisions ledger split, the per-unit decision record form, or the "won't do" lookup rule.

## per-unit decision record (unit form)

The existing decisions role stays: append-only, never rewrite past entries, record why a choice was made and what happened. The unit form is a refinement of that role, not a fifth role. It exists because a prose ADR that bundles several decisions into one entry cannot support reversal detection, and because a future failure catalogue - (trigger condition, the question that would have caught it) - should be a projection of the decision record rather than something excavated from prose.

Two fields carry that projection: `unknown-then` (what was unknown at decision time, which becomes the catalogue question) and `retrigger` (when this decision becomes relevant again, which becomes the catalogue trigger). A field that cannot be filled honestly is recorded as UNKNOWN, never guessed. Fabricating `unknown-then` poisons the catalogue this form exists to feed.

`scripts/check_decision_records.py` is the authority on shape. The field list, the id pattern, the closed relation-type list, the prohibition on nesting a relation inside a unit, and which requirement binds which dates all live there and are settled by running it. What follows is what the validator cannot check.

### When a repo adopts the unit form

Adoption is per-repo and explicit: a repo joins by placing the freeze pointer, never by a fleet-wide sweep, and a repo without one stays on the plain prose ledger with nothing moving it. Freeze the existing prose ledger in place and do not migrate old entries; migration is a separate later job, so that failure stays attributable. Put new unit files beside the freeze under a path the pointer names, one file per decision rather than blocks in a single ledger (blocks grow when the writer is tired, which reproduces the defect this form rejects), and relation records in a sibling directory the pointer also names. The first new record should be the adoption decision itself: if the form cannot express its own adoption, the design has failed.

The freeze pointer is a short README beside the frozen ledger saying, in plain language, that old prose entries are frozen and new decisions go to the unit path. Do not delete or rewrite frozen entries. The pointer is the switch and the only one, so read it off the repo instead of assuming a form, and never convert a repo silently.

### Writing a unit

One markdown file per decision, named `{id}.md`. The body is a field list, not free prose with optional headings. Copy this shape:

```markdown
# d-ah-YYYYMMDD-HHMMSS

- id: d-ah-YYYYMMDD-HHMMSS
- question: ...
- choice: ...
- rejected:
  - option A - criterion that ruled it out
  - option B - criterion that ruled it out
- unknown-then: ...
- retrigger: ...
- confirmation: ...
- provenance: date=YYYY-MM-DD; actor=...; model=...; basis=...; kind=human|llm|code|mixed
```

### Allocating an id

The id ends in the write-time clock stamp, `HHMMSS`, and it is taken at the moment the file is created. Do not read the directory for the highest suffix and add one: that read happens when a session starts thinking and the matching write happens when it finishes, and by then the numbers that looked free are taken. Concurrent sessions in one working tree hit this routinely, and because the write is usually a redirect it lands as a silent overwrite of another session's record. An append-only ledger cannot notice that it lost an entry, and the form checks cannot either, because the surviving file is a well formed record.

So allocate from the clock, create the file with `O_EXCL`, and step to the next free second when the name is taken. One tool does this for every repo on the form: `~/harness/agent-harness/scripts/new_decision.py unit` (or `relation`), body on stdin without a title line and without an `id` field. Run it from anywhere inside the repo whose ledger is being written: it walks up for the decisions root, so a ledger under `report/decisions` is found as readily as one under `docs/decisions`, and it reads the namespace prefix off the ids already in the directory, so a repo with its own prefix needs no argument. `--root` and `--prefix` override both, and an empty ledger is asked for its prefix rather than given one. Records written under the older `-NNN` sequence keep their ids; the id pattern admits both and nothing is renumbered.

The second half of the guard is at commit time: a staged change that modifies or deletes an existing record is refused, because a record is written once. That is the one signal an overwrite leaves behind. Correct a decision by a new unit and a `supersedes` relation, never by editing the old one.

The validator sees that a field is present, and for `confirmation` it now sees one thing about the content. It cannot see whether the rest says the right kind of thing:

- `question` states the question that was decided, not the answer. Later situations are matched against the question, so one phrased as its own conclusion matches nothing.
- `rejected` gives one bullet per option with the criterion that ruled it out. If no alternative was considered, write UNKNOWN rather than inventing one.
- `confirmation` says how you would check the decision is in force, not whether it was right. From 2026-10-02 the validator requires one of two shapes: a command in backticks whose first token is a runner (`python3`, `grep`, `git`, `pytest`, `bash`, `test` and the rest of `CONFIRMATION_RUNNERS`), or `UNKNOWN:` followed by at least 40 characters saying why no check is possible. Both arms exist because the asymmetry is real: a work item that cannot state its finish is not a work item and `check_todo.py` excludes it, but a decision that cannot be mechanically confirmed still happened and is worth recording — so forcing a check where none exists produces a fake one, which is worse than prose because it reads as enforcement. What the rule buys is that `grep -c '^- confirmation: UNKNOWN' docs/decisions/units/*.md` counts the unenforced decisions, and a claim a grep could decide can no longer be written as prose. Measured 2026-10-01 over n=491 units, which is what the rule answers: 51 carry no field, 202 carry prose with no command, and 45 of the 80 written that day are the literal UNKNOWN with nothing after it. The 238 that do carry a command are still run by nothing, and as of 2026-10-01 that is a **ruling, not a gap** (d-ah-20261001-210308): a confirmation is documentation. Three measurements, all 2026-10-01: of the 30 skills the commands name, n=19 no longer exist, so those decisions describe a tree that is gone and running their checks would report failures about deletions that were themselves decisions. And the cheapest decidable property of such a command -- does its path argument resolve -- cannot be decided from the text: of n=88 repo-relative-looking path arguments in units written since 2026-09-20, 14 do not resolve and only 3 are real, the rest being `git rev:path` syntax, a pathspec like `:!docs/decisions`, or a path relative to a `cd` earlier in the same command. Deciding them needs a shell's working directory, which is to say needs executing them. So the executable claim lives where it already has a shape something checks: a row in `docs/TODO.jsonl` whose `done` is one of four openers with no shell metacharacters. A decision that needs enforcement gets a check in the repository and a queue row that runs it, and its `confirmation` names that row. `scripts/run_todo_done.py` runs every row's needle and is in `scripts/check.py`'s route; it refuses any file `check_todo.py` has not passed, so the validator's promise that `done` is data is kept and this is the one place it is executed. Its first run, over n=26 rows, found 2 already satisfied -- one real, one a needle that had gone true on an unrelated mention of a version string.
- `provenance` names when, who (human / LLM / code, named where known), and what it rested on: a path, a conversation date, a measured fact. `model=` names the model that wrote it, or UNKNOWN.
- `id` and a relation's `type` are the only fields that can never be UNKNOWN: an unidentified record cannot be named by any relation, and UNKNOWN is not a member of the closed type list.

A requirement added after records already exist binds only records dated on or after the day it was adopted, and that date is read off the record id. The ledger is append-only, so a frozen record cannot grow a field it was never written with. Do not read the date off `provenance` (prose the author typed, editable until commit) or off the file's mtime (a fact about the filesystem, not about the decision).

Do not add free-form sections that re-bundle several decisions into one file. If two questions were decided, write two unit files and, when one depends on the other, a relation record.

### Writing a relation

Relations are independent records. Nesting a relation inside a decision unit is the defect this form rejects: it makes edges unaddressable and turns supersession into something a reader has to infer from prose.

```markdown
# r-ah-YYYYMMDD-HHMMSS

- id: r-ah-YYYYMMDD-HHMMSS
- subject: d-ah-...
- type: supersedes
- object: d-ah-...
- provenance: date=YYYY-MM-DD; actor=...; basis=...; kind=human|llm|code|mixed
```

`subject` is the decision that holds the relation, the later or active one. Three types and nothing else:

- `supersedes` - subject replaces object. Reversal detection reads this edge and no other.
- `constrained-by` - object narrowed subject's options.
- `enabled-by` - object made subject possible.

One relation per file. If a decision both supersedes one prior decision and is constrained by another, write two relation files.

### What the unit form deliberately does not change

- Append-only: never rewrite a past unit or relation. Correct a mistake by a new unit plus a `supersedes` relation.
- Ledgers and archives never decay (see agent-harness `docs/traces.md`).
- Topic split of a large pre-unit prose ledger remains available during transition (next section). Once a repo is on the unit form, split is unnecessary: each unit is already one file.

## authoring a governance rule

Before adding or substantively rewriting a rule in either governance document, ask: does one command decide whether this rule holds? If it does, the answer is **script** together with the file name that will hold it. Otherwise, the answer is **prose**. No third answer exists, and nothing records the question having been asked.

`scripts/check_doc_script_gate.py` enforces the consequence of this authoring gate.

`scripts/check_doc_roles.py` enforces documentation roles.

## the always-loaded layer

The repository root `AGENTS.md` is the always-loaded knowledge layer. Put only facts that cannot be observed from the repository tree there: facts about people, printed forms, client conventions, and engine quirks. Do not copy facts that a command can reproduce, because only the copy can become stale.

- Reaching either cap triggers a split into a conditional-read reference file. Leave one trigger line in `AGENTS.md` that says when to read the split subject.

`scripts/check_always_loaded.py` enforces the two byte caps, the bullet boundary, the pointer form, and target existence.

## the TODO queue's unobservable rules

`docs/TODO.jsonl` contains one work item per line. A question, measurement prompt, or other non-work line that cannot supply an observation showing the work is finished does not enter the queue.

- A reader takes the lower `p` first.
- Items with the same `p` stay in file order.
- A finished item is deleted rather than marked complete.

`scripts/check_todo.py` checks the record and command shape but never executes `done`; executing data would turn the queue into a script. The checker cannot enforce which item a reader takes, cannot observe the order in which a reader reads equal-priority items, and cannot know when an item has finished, so the three reader-and-writer rules above bind the writer and reader directly.

## decisions ledger split (once large)

- decisions may be split into one append-only file per topic (mirroring the repo's modules) once a single ledger grows large enough to bloat context on read: the point of the split is that you open only the relevant topic file, not the whole history. When split, freeze the pre-split monolith in archive and route new entries to the topic files; pointers name the topic (e.g. "decisions/<topic> <date>"). Routing a new entry to its topic is the writer's (the AI's) judgment call; do not ask the user which file, default to the cross-cutting bucket when unsure. This rule applies to pre-unit prose ledgers. A repo on the unit form does not need it.

## optional roles (a repo takes one only when it needs it)

- sources (optional) = origin index for material that came from outside. One line per item: what it is and where it came from (project, license), and whether it was borrowed or deliberately passed over. Passed-over items earn a line too: the evidence of a sweep is usually a clone directory that will not survive, and the index is what remains of it. Do NOT record what was changed locally: git already holds the diff, and a "what we changed" field rots on the next edit and starts lying. A source line is write-once and stays true.

## the "won't do" lookup

- A "won't do" is recorded in decisions only (the dated call, with rationale) and removed from TODO; do NOT keep a "won't-do" index in TODO (it duplicates decisions and bloats the queue). When you need the list of rejected items to avoid re-proposing one, grep decisions (and archive) for the dated "won't do" calls before proposing. Under the unit form, a "won't do" is an ordinary unit whose `choice` states the rejection; grep `docs/decisions/units/` (or the path the freeze pointer names) the same way.

## what is not TODO

The same lookup that keeps won't-do off the queue keeps these off it too; they belong in decisions, in another repo's queue, or nowhere:

- A freeze ritual: draft an intent record, grill, "owner ratifies" a standing convention.
- Other-session or other-repo work: "do not edit X from this repo", "lives in skill Y".
- A done-elsewhere pointer: the work already shipped, the line is a reminder.
- A won't-do still sitting on TODO (won't-do lives in decisions; the lookup is the previous section).
- An Active item that says do not start.
- A Deferred item whose trigger is waiting for the owner to approve a default the pass itself should enact or BLOCK on.

A maintenance pass that sees one of these and does not name it has not judged the queue. Surfacing is the job; deleting owner-authored lines is not. Detail of the walk: rika-chan six-role detection in `skills/rika-chan/reference/repo-shape.md` (Six-role detection) and `skills/rika-chan/reference/check_six_roles.py`.

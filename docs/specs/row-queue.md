# row-queue

## Scope

In the row queue (`scripts/todo_v3.py` and the rows under `docs/rows/`) no idea
row waits for another row, and no row has a priority. Work that a Spec puts in
`## Follow-ups` is an ordinary idea row. An adopted row whose Spec has
`## Next step of` still depends on the row that section names, as now.

### 1. A follow-up is an idea row

The owner, 2026-12-03, on rows that wait for the work they follow:
「後続という概念自体やめる。では？ followupとは書くもののtodoというのは変わらないので」.

A Spec states later work in `## Follow-ups` as before. On adoption,
`todo_v3.py admit` makes one row per item, in the admission's commit, with
status `idea`, the admission's date as its `summary_date`, an empty
`depends_on`, and as its `summary` the item's text after the path of the Spec
it came from: `From docs/specs/NAME.md: TEXT`. The path says where to read what
the text leans on, such as "item 6" or "this Spec", and being part of the text
it stays with it through a merge and wherever the text is copied. The
admission's commit is on the
lane's branch, so these rows are on main once the lane's PR has merged, however
that PR was opened, and not before; a lane that never lands brings none.

The status `after` is removed from `scripts/todo_v3.py`: the constant `AFTER`
with its comment, its branches in `validate_rows`, and the step of `reconcile`
that turns `after` rows into idea rows when a row is done. Nothing that happens
to the admitted row, its DONE or its drop, changes the rows made from its
`## Follow-ups`.

An idea row depends on no row. `merge` gives the merged row an empty
`depends_on` instead of its sources' ones. `admit` gives the row it makes open
only the row that `## Next step of` names, and its option `--after` and the
parameter `after` are removed. `check` in `harness/farm/adopt.py` no longer
refuses an adoption over the idea row's dependencies; its other refusal stays,
and `rows_at`, which only that check uses, is removed. The module's docstring
and `skills/adopt/SKILL.md`, which describe the refusal, no longer do.

State records already written are never rewritten. `records.current_rows`, and
so every reader through it, takes a record with status `after` as status
`idea`. Where an idea row's record, such a one included, holds ids in
`depends_on`, the row is read with an empty `depends_on` and with the paths of
those rows' Specs put before its text: `From PATH[, PATH...]: TEXT`, or, for a
row with `merged_from`, whose paragraphs no record pairs with the paths, a first
paragraph `From PATH[, PATH...].` of its own. A row of those ids that has no
Spec gives no path, and when none has one the text stays as it is. So the
fifteen rows
t-ah-20261129-173757 to t-ah-20261129-173811 of agent-harness, which wait for
the dropped row t-ah-20261124-171211, and the rows t-ah-20261201-183832 and
t-ah-20261201-183833 of MSprimary can be investigated, merged, adopted and
dropped as idea rows with no record written for the change.

### 2. Rows have no priority

The owner, 2026-12-01: 「あと多分今後は優先度という仕組み自体廃止すると思うよideaにしておいて。　優先度よりも、並列的にspecを考えるべきかみたいな焦点。」.
A lane starts when its Spec is adopted, and no code that starts one reads the
priority; it only orders the rows `todo_v3.py ready` prints.

The field `p` is removed: from `FIELDS`, `validate_rows`, `new_row`, `idea`
(its `priority` parameter and the `--p` option), `merge`, `admit` and the
ordering in `dump_rows` and `ready_rows`, which order rows by id, oldest first.
A state record written from now on has no `p`. A `p` in a record already
written is ignored when the record is read, and the record is not rewritten.
`update` in `scripts/todo_v3.py`, which has no caller in the code and takes
`p`, is removed.

### 3. Merging idea rows

`todo_v3.py merge` refuses, before it writes anything, when an investigation
started from one of the rows it is given is present, which is when a
`_dev/explore/*/status.json` of the repository's main checkout names that row
as its `idea_row`. The message names the row and the investigation, and says
that words for a running investigation go to its agent with
`investigate.py tell`, and that dropping the row ends the investigation when it
is to be given up. An investigation whose agent no longer runs counts as
present too, since its worktree and its Spec draft are still there. To keep the
matter of a dropped row, its text is recorded again with `todo_v3.py idea` and
its failures, which `todo_v3.py failures` lists again, are merged into that new
row; the message says this too. `merge` refuses the same way a row that an
unclosed lane holds, which main still shows as an idea row until the lane
lands, and the message names the lane. Dropping such a row is unchanged: it ends the
investigation or the lane.

The text given with `--summary` is only what is added. `merge` refuses, before
it writes anything, a `--summary` that contains the whole text of a row it is
given, with or without the date and the `From` path that text begins with, and
says to give only the addition. A `--summary` that already begins with a date in the form
`YYYY-MM-DD: ` is not given a second one.

`harness/global/reference/governance-failures.md`, "Merging failures into an
idea row", states these refusals and that `--summary` is only the addition.

### 4. Listing idea rows

`todo_v3.py ready` lists only adopted rows, so no command shows what could be
investigated next, what could be investigated side by side, or which rows are
about the same matter and could be merged (owner, 2026-12-03: 「idea一覧、を見るってmergeをするときとかにも便利だねー。」).

`todo_v3.py ideas [--root PATH]` prints one JSON line per idea row, ordered by
id, oldest first, and writes nothing. Each line has:

- `id`;
- `date` and `text`: the row's date and text as `idea_text` gives them, the
  text with each paragraph (the parts a blank line separates, as `merge` joins
  them) cut to its first 150 characters, and `…` put where one was cut;
- `failures`: the failure ids the row names, or an empty list;
- `investigation`: the name of the investigation item 3 finds for the row, or
  null;
- `lane`: the unclosed lane that holds the row, or null.

A row whose `investigation` and `lane` are both null is not taken up yet, and
nothing in the queue keeps it from being investigated. Whether two such rows
concern the same matter, or their work would collide, is judged by reading
their texts; the command does not say. With `--row ID`, given once or
more, the command prints only those rows, each with its whole text, and refuses
an id that is not an idea row.

`harness/global/CLAUDE.md`, the "what is next" row of its governance table,
names `todo_v3.py ideas` beside `todo_v3.py ready`, the first for work not
yet adopted and the second for adopted work, and `harness/generated/AGENTS.md`
is rendered from it. `harness/global/reference/governance-failures.md`,
"Merging failures into an idea row", names the command as the way to find the
row to merge into.

### 5. Filing a record from a scratch directory

`scripts/new_decision.py` `unit`, `relation` and `failure`, run without
`--root`, look for the decisions root no higher than the top of the git working
tree that holds the working directory. When git ignores the working directory
in that tree, as it does a worker's scratch under `_dev/farm/rounds/` and
everything under `_dev/explore/`, they refuse before the body is read and before
an id is claimed or anything is created, and the message says to run the command
from the tree itself or to name the decisions root with `--root`. Outside any
git working tree the search is unchanged, and the refusals the commands already
make, that of an investigation's worktree among them, stay. The module's docstring, which
describes how the root is found, states this.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- Changing a state record, a Spec or a decision already written.
- A command that records as done a row whose lane PR was opened by hand. Such a
  row is dropped with the PR named in the reason, as now.
- Ending an investigation while its idea row is kept.
- A lock that keeps an investigation from starting while a `merge` is landing.
- Letting code from before this work read the records written after it, which
  have no `p`.

## Execution notes

Lane 235739-1, 2026-12-03. Items 1 to 5 are implemented. `python3 scripts/check.py`
passed 33/33. The round 2 review added `tests/test_dropped_idea_rows.py`: `idea`
and `merge` read the drops stored in the main checkout, so the text of a dropped
row is recorded again as a new row, and a dropped row is not merged.

Choices the Spec left open:

- A `_dev/explore/*/status.json` that cannot be read or parsed names no row. A
  lane record that cannot be read refuses `merge` and `ideas`.
- `ideas` validates the rows as `ready` does, and names the first investigation
  by name when a row has several.
- A dated `--summary` is still placed by the day of the merge.
- In `new_decision.py` the earlier refusals run before the ignored-directory
  one, so an investigation's worktree still gets its own message.
- `adopt.py check` no longer reads the selected main; `merge`, the next step,
  still does.
- `skills/adopt/scripts/script_ownership.json` follows the `SKILL.md` edit.

Measured on 2026-12-03:

- Read-only, on agent-harness, MSprimary, TDF and sonylife/demo: the rows load
  with no `after` status, no idea row with `depends_on` and no `p`, and `ideas`
  left `git status` unchanged. The fifteen rows of agent-harness and
  t-ah-20261201-183832 and -183833 of MSprimary are among those read this way.
- On a clone of the lane: `merge` of two of the fifteen and `drop` of a third
  succeeded, and `check_records.py` passed.
- In disposable repositories: the follow-up rows made by `admit` and left as
  they were by DONE, the one dependency from `## Next step of`, the `merge`
  refusals (nothing written), and the refusal from an ignored directory.
- From the lane worker's own scratch under `_dev/farm/rounds/`: `unit`,
  `relation` and `failure` refused.

Not measured: an adoption run by the Supervisor, a `merge` landing on main, and
an investigation or adoption of one of the waiting rows. Each needs this work on
main or the owner's `/investigate` and `/adopt`.

Seen and left unchanged, outside this Spec: failure f-ah-20261203-004347 (a
configured main checkout on another branch commits no row).

# idea-flex

## Aim

An idea can be added to, merged, split and taken up again, each by one run of
`scripts/todo_v3.py` after which nothing is left to do by hand. No text once
recorded is changed: a script links the ended row to the rows that took its
place, and a reader who holds the old id is led to them.

The aim is reached when, in the weeks after the work lands, the main session
reshapes ideas with one run each. A row recorded again by hand with
`todo_v3.py idea`, because no command could take its matter over, shows that it
is not.

## Scope

A *row* is an entry of the work queue, kept as state records under
`docs/rows/`: each change of a row is a new file with the whole row, no file is
rewritten, and the newest is the row's state. The main checkout of a repository
with `.agent-harness.json` also holds records under `_dev/farm/records/`, which
git ignores: `drop` writes there, every reader of the main checkout reads them
together with the committed ones, a file that both hold once, and
`records.py carry` takes them to main. Such a record is called *stored*. An *idea
row* is a row with status `idea`: it has text and no Spec. Its *failures* are
the ids of failure records it names. A row's *paragraphs* are the parts of its
text that a blank line separates, numbered from 1.

An *investigation* is what `scripts/investigate.py start` starts from an idea
row, and its *agent* is the one that writes its Spec. Its state is the one
`current` of `scripts/investigation_states.py` gives: *escalation*, *checking*,
*adopting*, *adopted* or *ended*. The *main session* is the one that started it.

1. **Adding to one idea row keeps its id.** `merge` given one `--row`, with
   `--summary`, `--failure` or both, adds to that row instead of making a new
   one.
   - The added text is one more dated piece after the row's own text, as
     `add_to_idea` of `scripts/todo_v3.py` adds one today. The failures are
     added after those the row names, each id once.
   - A `--summary` is not added again when, apart from a date before either, it
     is the same as one whole paragraph of the row's text or as several that
     follow one another there. Neither is a failure the row names. When nothing
     is left to add, the run writes no new state of the row and prints it.
   - The refusals of `merge` over its `--summary` and `--failure` stay for what
     is left to add. A `--summary` of which nothing is left to add is not refused.
2. **Adding to a row under investigation tells its agent.** Item 1 also takes a
   row that investigations were started from, while each of them is in
   *escalation* or *checking*.
   - The agent of each gets a kept message, as `scripts/investigation_states.py`
     keeps and the Supervisor sends one. It begins with `[row] ` and holds the
     added text and each added failure's id, `premise` and `broke`. It says that
     the idea row has gained them, that the Spec is to take them into account
     where they bear on it, and that, when the Spec stays as it is and the owner
     has said to go ahead, the agent runs `approved` with the owner's words.
   - The notice to the main session of such a message that did not arrive says
     that it is what the idea row has gained.
   - An investigation records which state of its row its agent knows: the one it
     was started from, and from then on the one its last message of this kind
     was made from. The message and the state it was made from are recorded in
     one write. A message holds all that the row's newest state has beyond the
     state recorded before. For an investigation started before this work lands,
     the state it was started from is the row's newest at its `started_at`.
   - A run that adds holds the lock of each investigation from the reading of
     its state until its message is recorded, which comes after the addition is
     stored (item 7) and before the landing. The message stays when the landing
     fails.
   - When the request to send a message cannot be handed to the Supervisor, the
     run prints so. The message waits for the next such request of the
     investigation, the start of a Supervisor or the same run again (T9).
   - The table gives what the agent of one investigation knows of its row. It is
     *behind* while the row's newest state has text or failures beyond the state
     recorded, *waiting* while it is not behind and a message of this kind has
     not ended, and *told* otherwise.

   | row | current state | event | condition | next state | action |
   | --- | --- | --- | --- | --- | --- |
   | T1 | told | an addition to the row is stored | — | behind | none |
   | T2 | told | the investigation ends | — | ended | none |
   | T3 | told | `*` | — | told | none |
   | T4 | behind | the run that stored the addition goes on, or a later run of `merge` with this one row does not refuse | — | waiting | the message is recorded and the request to send it handed over |
   | T5 | behind | `approved` in *escalation* | — | waiting | as T4, and `approved` is refused, saying that the agent is first given what its row has gained and that `approved` can be set after that with the same words |
   | T6 | behind | the investigation ends | — | ended | none |
   | T7 | behind | `*` | — | behind | none |
   | T8 | waiting | an addition to the row is stored | — | behind | none |
   | T9 | waiting | `merge` with this one row does not refuse and finds nothing left to add | — | waiting | the request to send the messages that have not ended is handed over again |
   | T10 | waiting | a message of this kind ends, whether or not it arrived | another one has not ended | waiting | none |
   | T11 | waiting | a message of this kind ends, whether or not it arrived | otherwise | told | none |
   | T12 | waiting | `approved` in *escalation* | — | waiting | refused as in T5 |
   | T13 | waiting | the investigation ends | — | ended | none |
   | T14 | waiting | `*` | — | waiting | none |
   | T15 | ended | `*` | — | ended | none |

3. **`merge` of several rows** makes one new row and ends the given ones, as
   today. Neither this nor adding puts a date before the text of a row that begins
   with one, or that has `merged_from` or `split_from`, whose paragraphs hold the
   dates they have.
4. **`split --row ID --parts FILE [--rest | --leave]`** ends an idea row and
   makes a new idea row for each part. FILE, or standard input for `-`, is a
   JSON list with one object for each part, holding at least one of
   `paragraphs`, a list of paragraph numbers of the row, and `text`, a string;
   it may hold `failures`, a list of failure ids of the row.
   - A new row's text is its paragraphs, word for word and in the order they
     have in the split row, and then its `text`. The `text` is dated as
     `merge` dates its `--summary`.
   - A paragraph's date is the one it begins with, or that of the nearest
     paragraph before it in the split row that begins with one. Where none does,
     it is the split row's date, or none when that row has `merged_from` or
     `split_from`. A paragraph that has a date but does not begin with it gets it
     put before it, as a merge puts one, when it is the new row's first or the
     paragraph before it there has another date or none.
   - A new row's `summary_date` is the earliest date of its paragraphs, or the
     split row's when none has one, and the day of the split for a part without
     paragraphs.
   - A paragraph or failure may be given to several parts. For those given to
     none, `--rest` makes one more row of them and `--leave` leaves them to the
     ended row alone, after which `todo_v3.py failures` lists such a failure
     again unless another row names it. With `--rest`, failures without a
     paragraph to go with are refused.
   - It refuses a FILE that has another form or names a paragraph or failure
     the row does not have; a paragraph or failure given to no part when neither
     option is given, naming it; both options together; and a split that would
     make fewer than two rows.
   - This form and that of item 5 refuse a row that the `depends_on` of a row
     neither done nor dropped names.
   - Each new row has the field `split_from`, the id of the split row, which
     `validate` accepts only as the id of another existing row.
5. **`split --row ID --merged`** puts a row with `merged_from` back to the rows
   it was merged from, one merge at a time.
   - Each of them is an idea row again under its old id, with the text and
     failures it had when it was merged.
   - The paragraphs of ID that came from none of them, which were added with
     the merge or after it, become one new row, with the date rule of item 4,
     `split_from`, and the failures of ID that none of them names. When there
     is no such paragraph, no new row is made, and `todo_v3.py failures` lists
     those failures again unless another row names them.
   - A paragraph counts as having come from a row also when the merge put that
     row's date before it.
   - It refuses a row without `merged_from`, and one of whose merged rows the
     newest state is not that merge, or whose text does not hold all the
     paragraphs of the merged rows.
6. **`reopen --row ID --reason TEXT`** makes a dropped row an idea row again, as
   today, and takes it to main in the same run. That it only stores its record,
   and that it must run in the main checkout, is removed.
   - A lane of the row that was closed before an investigation started does not
     end that investigation. `current` and `row_over` of
     `scripts/investigation_states.py` leave out the lanes whose `closed_at` is
     before its `started_at` and count every other lane of the row as today, so a
     row that was dropped with its lane and reopened can be investigated and
     adopted anew.
7. **One run does the whole.** The following holds for each of `merge`, `split`
   and `reopen` and for the addition after a stopped investigation, in a
   repository with `.agent-harness.json` and whatever checkout of it the run is
   given. In another repository a run commits in the checkout it is given, as
   `merge` does today, and its commit counts as the storing.
   - It judges rows by their newest state, read from the main checkout, its
     stored records included, and the checkout it is given together.
   - It writes one commit on a new `records/` branch, made in a temporary
     worktree at the main checkout's HEAD. The commit holds the new state
     records and, of each row in them and each row that their `merged_from`,
     `split_from` and `depends_on` name, followed to the end, every state record
     HEAD lacks.
   - After the commit it stores each state record of the commit that the main
     checkout lacks. From then on every reader of the main checkout reads the new
     states, whether or not the landing succeeds and the main checkout follows
     it. Before the commit it writes no state record outside the temporary
     worktree.
   - New rows are stored before the states that end others. Before the first
     record is stored, a *note* in the repository's common git directory takes
     the names and whole contents of the records to store. It appears there
     complete or not at all. The table at the end of this item gives its states.
   - It holds the main checkout's queue lock (`queue_lock` of
     `scripts/todo_v3.py`), as `drop` does, from the reading of the rows until
     the note is removed. A run that only completes the note of another holds
     the lock for that.
   - Then it lands the branch as `merge` does today from a checkout on main, and
     prints each row it wrote and the landing's result. When the landing fails it
     also prints that `records.py carry` takes the stored records to main.
   - A run that refuses over the rows or what it was given, or finds nothing to
     write, makes no commit and stores nothing of its own.
   - `todo_v3.py idea`, `ideas` and `failures` read rows as the first
     point says, in a repository with `.agent-harness.json`.
   - An adoption (`check` and `admit` of `harness/farm/adopt.py`, and `admit` of
     `scripts/todo_v3.py`) judges the idea row by its newest state in the main
     checkout and the adoption's worktree together. Its commit also holds the
     state records its branch lacks of that row and of the rows reached from it,
     as the second point says for HEAD.
   - The Supervisor does not serve a stored record as a drop when its row was
     ended by `merge` or `split`.
   - Each refusal over a row's state says which run does what was wanted, when
     there is one.
   - In the table a *completing run* is a run of this item, `idea`, `drop`, the
     start of an investigation or `approved`, before it reads a row. `ideas`,
     `failures` and every other reader leave the note alone and read the records
     that are there.

   | row | current state | event | condition | next state | action |
   | --- | --- | --- | --- | --- | --- |
   | T16 | no note | a run of this item has made its commit | the note can be written | noted | the note is written |
   | T17 | no note | a run of this item has made its commit | otherwise | no note | the run fails with the reason, and nothing is stored or landed |
   | T18 | no note | `*` | — | no note | none |
   | T19 | noted | the run that wrote the note goes on, or a completing run begins | the note can be read, each of its records the main checkout lacks can be stored, and the note can be removed | no note | they are stored, the note is removed, and the run goes on |
   | T20 | noted | the run that wrote the note goes on, or a completing run begins | otherwise | noted | the run ends without doing anything else, lands nothing, and prints the note's path, the reason, and that the next completing run tries again; what is stored by then stays |
   | T21 | noted | `*` | — | noted | none |
8. **An old id leads to the rows that took its place.** A row ended by `merge`
   has the reason `Merged into ID`, as today, and one ended by `split` has the
   reason `Split into ID`, with each further id after a comma. The *current
   rows* of an ended row are found by following these reasons until a row that
   neither of them ended.
   - `todo_v3.py ideas --row ID` takes any row. It prints `paragraphs`, each
     whole with its number, in place of `text`, and for a row that is no idea
     row also its `status`, `reason` and `spec`, and, when `merge` or `split`
     ended it, `now`, its current rows with the `id`, `status` and `spec` of
     each. It refuses only an id that is no row.
   - `merge`, `split`, `reopen` and the start of an investigation, given a row
     that `merge` or `split` ended, name its current rows in the refusal.
9. **The states of an idea row** are those of the table after these terms.

    *Investigated* is an idea row that an investigation was started from, as
    `investigations_by_row` of `scripts/todo_v3.py` finds it, each such
    investigation being in *escalation* or *checking*, and that no unclosed
    lane holds. *Held* is one with an investigation in any other state, or that
    an unclosed lane holds. *Merged* and *split* are the ends item 8 names, and
    *dropped* is every other dropped row that never held a Spec. *With Spec* is
    a row that holds a Spec on main, and a row that landed without one.
    *Adding* is `merge` with one row, and also what `stop_investigation` of
    `harness/farm/row_material.py` adds to the row after it has removed a
    stopped investigation, which then no longer counts among the row's
    investigations even when some of its files could not be removed. When that
    addition is refused or fails, its text is reported as today. *Merging* is `merge`
    with several rows, all of which must be in a state that takes it. A run
    that an item refuses for what it was given changes no state.

    | row | current state | event | condition | next state | action |
    | --- | --- | --- | --- | --- | --- |
    | T22 | idea | adding | — | idea | item 1 |
    | T23 | idea | merging | — | merged | item 3 |
    | T24 | idea | `split --parts` | — | split | item 4 |
    | T25 | idea | `split --merged` | — | split | item 5 |
    | T26 | idea | an investigation is started from it | — | investigated | as today |
    | T27 | idea | `drop` | — | dropped | as today |
    | T28 | idea | `*` | — | idea | refused |
    | T29 | investigated | adding | — | investigated | items 1 and 2 |
    | T30 | investigated | an investigation is started from it | — | investigated | as today |
    | T31 | investigated | the adoption of an investigation starts | — | held | as today |
    | T32 | investigated | an investigation is stopped | — | held | as today |
    | T33 | investigated | `drop` | — | dropped | as today |
    | T34 | investigated | an investigation of it goes to the other of *escalation* and *checking*, or is gone | an investigation is left | investigated | as today |
    | T35 | investigated | an investigation of it goes to the other of *escalation* and *checking*, or is gone | otherwise | idea | as today |
    | T36 | investigated | `*` | — | investigated | refused, naming the investigation |
    | T37 | held | an investigation is started from it | — | held | as today |
    | T38 | held | an investigation of it changes its state or is gone, or its lane closes without landing | an unclosed lane holds it, or an investigation is in neither *escalation* nor *checking* | held | as today |
    | T39 | held | an investigation of it changes its state or is gone, or its lane closes without landing | otherwise, and an investigation is left | investigated | as today |
    | T40 | held | an investigation of it changes its state or is gone, or its lane closes without landing | otherwise | idea | as today |
    | T41 | held | its lane lands | — | with Spec | as today |
    | T42 | held | `drop` | — | dropped | as today |
    | T43 | held | `*` | — | held | refused, naming the investigation or lane; for adding, the refusal says to record the matter as an idea of its own, or to give it to the agent with `investigate.py tell` |
    | T44 | merged | `split --merged` of the row it was merged into | — | idea | item 5 |
    | T45 | merged | `*` | — | merged | refused, item 8 |
    | T46 | split | `*` | — | split | refused, item 8; its parts are put together again by merging them |
    | T47 | dropped | `reopen` | its material is still being removed | dropped | refused, as today |
    | T48 | dropped | `reopen` | otherwise | idea | item 6 |
    | T49 | dropped | `*` | — | dropped | refused, naming `reopen` |
    | T50 | with Spec | `drop` | — | with Spec | as today |
    | T51 | with Spec | `*` | — | with Spec | refused |
10. **A new row's id is random.** It is `t-ah-` and 32 hexadecimal digits in
    lower case from the system's source of randomness, with no time in it, for
    every row `scripts/todo_v3.py` makes.
    - An id made before this work stays as it is and is valid wherever a row id
      is read.
    - What finds a free id by the clock is removed from `scripts/todo_v3.py`:
      `claim`, `claim_dir`, `archive_ids`, `ROW_CLAIMS` and `ROW_ID_STEPS`. The
      directory `todo-ids` in a repository's git directory is left as it is.
    - Rows that are printed or worked in the order of their ids today
      (`dump_rows`, `ready_rows` and `idea_listing`) are ordered by each row's
      first state record, oldest first.
    - `contract` of `harness/farm/adopt.py` names a lane by the last part of the
      row's id. For a new id it takes the first 8 of the 32 digits, with the
      number after them as today.
11. **The documents say the same.** No text of the old behaviour stays in
    these:
    - `harness/global/CLAUDE.md`, in the row "what is next" of its governance
      table: an idea is recorded with `todo_v3.py idea` and reshaped with
      `merge`, `split` and `reopen`, and its text is never rewritten.
      `harness/generated/AGENTS.md` is rendered from it.
    - `harness/global/reference/governance-failures.md`, "Merging failures into
      an idea row": adding keeps the id, a row under investigation can be added
      to, `ideas --row` prints numbered paragraphs, and the passage that has a
      dropped row's text recorded again gives way to `reopen`. It names `split`
      with its two forms.
    - `README.md`, "Resident Supervisor": the message of item 2 stands among
      those the Supervisor sends to an investigation's agent.
    - the docstrings and messages of `scripts/todo_v3.py`, the message of
      `refuse_taken_up` among them, and the docstrings of
      `scripts/land_records.py` and `scripts/check_failure_records.py` where
      they name the commands that write rows, and the docstring of
      `scripts/investigation_states.py` where it lists the kept messages.

## Judged by the owner

## Preconditions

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
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.

## Non-goals

- Rewriting or removing text an idea row already holds.
- Making a row that held a Spec an idea row again.
- Keeping two clones of a repository from changing the same row at the same
  time. Their ids do not collide, and the newest state record holds.
- A lock that keeps an investigation from starting while a run of item 7 goes
  on.
- The names of record files and the ids of decisions and failures, which go on
  being taken from the clock.

## Follow-ups

## Execution notes

- Item 7's first point gives `merge`'s behaviour in a repository without
  `.agent-harness.json` as committing in the given checkout. At the base commit
  it refused there (f-ah-20261205-043638). `lanes_by_row` now reads no lane in
  such a repository, so `merge`, `split`, `reopen` and `ideas` run there.
- Row reading, the links of ended rows and the note are in
  `scripts/records.py`; the one run is `run_rows` in `scripts/todo_v3.py`. The
  note is `agent-harness-row-note.json` in the common git directory.
- An investigation records the state its agent knows as `row_state` in its
  `status.json`.
- `spin-off`, which docs/specs/spec-link.md brought to main meanwhile, starts an
  investigation from its row as `start` does, by `idea_of` of
  `scripts/investigate.py`.
- The governance table of `harness/global/CLAUDE.md` is capped at 1200 bytes,
  so its new words are shorter than item 11's.
- A Supervisor that runs when this lands holds the old code, which serves the
  stored record of a row ended by `merge` or `split` as a drop until it is
  restarted.
- No permanent test was added. The common check passed (35 of 35). The rows,
  the note, the messages, the refusal and recorded state at an investigation's
  start, the Supervisor's drop filter and an admission were exercised in
  throwaway repositories with local hosting, with the Supervisor's hand-over,
  the agent's launch, and the admission's form check, review and caller
  identity replaced. Not exercised: GitHub or Bitbucket hosting, a running
  Supervisor, an investigate agent, a real removal of a stopped investigation.

# The owner discards failures by id, and the October failures are discarded

## Scope

A discarded failure is one the owner has said is not worth investigating.
Its record stays where it is, unchanged, and `todo_v3.py failures` never lists
it again. A failure is discarded only on the owner's word. The work adds the
command that discards failures, then uses it on every failure that idea row
`t-ah-20261115-010304` names.

Finished:

1. **A discard record.** `docs/failures/discarded/` holds one JSON file per
   discard. Each file has three fields: `failures`, the discarded failure ids
   in the order given; `reason`, the given reason text; and `date`, the day
   the discard was written. It is a record as `docs/specs/local-main-pr-only.md`
   item 2 defines one: it is named by an id taken from the clock and claimed
   as that item says, it is created once, and no tool rewrites, moves or
   deletes it. `scripts/records.py` lists `docs/failures/discarded` in
   `CLOCK_DIRS`, so `records.write` claims and writes its file, and
   `scripts/check_records.py` checks it as it checks the other record
   directories: a change that rewrites or deletes one already on main fails.
   For that directory, `check_records.py`'s `OWNER_FIELD` names `reason`.
   `scripts/check_repo_shape.py` lists `docs/failures/discarded` among its
   record directories. The failure records themselves, under
   `docs/failures/records/`, are not touched.
2. **The discard command.**
   `python3 scripts/todo_v3.py discard --root <repo> --failure ID [--failure ...] --reason TEXT`
   writes one discard record naming the given ids, and commits and lands it
   as `merge` does (through `record_checkout` and `land_row`), without the
   owner's merge (owner, 2026-11-17: 「自動merge」). `scripts/land_records.py`
   counts `docs/failures/discarded/` among its `RECORD_PREFIXES`, so a
   session branch holding only records, discards among them, is opened and
   merged by the session. Its module docstring and the `## What` sentence of
   `records_body` say that a discard, written only on the owner's word, is
   among the records it lands. This widens part (2) of d-ah-20261111-124815,
   which lets a session branch land without the owner's merge only when it
   touches `docs/rows/`, `docs/decisions/` and `docs/specs/`; its retrigger
   names the record directories gaining a kind of file the owner did not
   write or adopt. d-ah-20261115-025426 partly supersedes that unit: it
   replaces the reason an idea row lands so, and leaves the admission part
   and the path rule standing. The work records the widening as a decision
   unit with a relation to d-ah-20261111-124815. It takes at
   least one `--failure`, and `--reason` is required and must not be empty.
   An id that is not a failure record committed on the repository's main is
   refused before any write, as `merge` refuses one. Nothing else changes:
   no row is written, and every row that names a discarded failure keeps
   naming it.
3. **The listing.** `todo_v3.py failures` (`unmerged_failures`) prints each
   failure on main that no row except a dropped one names in `failures` and
   that no discard record on main names. It reads the discard records at the
   repository's main ref, the same ref it reads the failures at. A discarded
   failure stays off the list whatever later happens to the rows that name
   it. If those rows are dropped, the failure is still not listed.
4. **Everything else reads failures as before.** `merge --failure` accepts a
   discarded id as it accepts any failure on main. `todo_v3.py validate`
   accepts rows that name one. `scripts/investigate.py` hands a row's named
   failures to the start brief and the bare check whether or not any of them
   is discarded.
5. **The October failures are discarded.** Main holds one discard record whose
   `failures` lists every id in idea row `t-ah-20261115-010304`'s
   `failures`, in that order. There are 219 of them: the 211 observed in
   October 2026 and 8 with no observed date and a `date=` of 2026-10-24. One
   of them, `f-ah-20261020-145434`, is also named by idea row
   `t-ah-20261115-005141`. The record's `reason` is the owner's words of
   2026-11-15: 「10月のfailure全部dropしようか。ちょっと産廃すぎるわ」.
   After this lands, `todo_v3.py failures` lists none of them.
6. **Who discards.** `harness/global/reference/governance-failures.md` gets a
   section on discarding. It gives the command. It says a discard record
   keeps the failure record and takes it off the `todo_v3.py failures` list
   for good, and that there is no way to put it back. It says the main
   session and agents discard only failures the owner has said to discard,
   with the owner's words as the reason. Its pointer in
   `harness/global/CLAUDE.md`, which today sends readers there before filing
   a contradicted premise or merging failures, also sends them there before
   discarding failures, and the opening line of `governance-failures.md`
   states the same condition. `harness/generated/AGENTS.md` is regenerated with
   `python3 scripts/render_harness.py`. The text in `governance-failures.md` that describes
   the listing as "no row other than a dropped one holds", and says that a
   failure of a dropped row is listed again, is rewritten so that it also
   leaves out discarded failures.
7. **Text describing the old listing is brought in line.** The
   `unmerged_failures` docstring in `scripts/todo_v3.py` is updated. So are
   the descriptions of
   `todo_v3.py failures` in the Specs `docs/specs/todo-v3.md` and
   `docs/specs/failure-merge.md`.

### Non-goals

- No failure record file is deleted, moved or rewritten, and no field is
  added to one.
- No command takes a discard back or brings a discarded failure back onto
  the list.
- No row's `failures` is rewritten, and no row is dropped or closed by a
  discard.
- No discard selects failures by date or any rule other than their ids.
  Failures observed in November 2026 or later stay where they are unless
  the owner names them for a discard.

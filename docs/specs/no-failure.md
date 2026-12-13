# no-failure

## Aim

Retire the failure record as a governance kind of its own, so that agents stop
filing contradictions that will not recur. A contradiction worth acting on
reaches the owner as an idea row, which the owner already reads, sorts and
starts; one that is not worth acting on is said in the agent's report and
recorded nowhere.

Measured on 2026-12-13 in agent-harness's main checkout:

- 699 records under `docs/failures/records/`, filed from 2026-10-05: 219 in
  October, 326 in November and 154 in the first 13 days of December. TDF holds
  72 and MSprimary 85; ivy holds none.
- 549 of the 699 carry `decision: UNKNOWN`.
- d-ah-20261005-013713, which made the kind, meant a review to turn each
  failure into a check, a global-policy line or an environment change, and no
  prose lesson. What came of it instead is the idea route: a failure changes
  nothing until `todo_v3.py merge --failure` gathers it into an idea row or
  `todo_v3.py discard` sets it aside. 10 decision units of kind check cite a
  failure id.
- Of the 699: 364 are named by a done row (36 done rows name failures at all),
  159 only by idea rows, 106 only by dropped rows, 69 only by discard records,
  and 1 by nothing. Discard records name 432 ids in all.
- d-ah-20261112-132149 told every session to file its own wrong reports too,
  and from then each `/main sort` has discarded failures in bulk (24 of 56 on
  2026-12-13, records PR #1102).

## Scope

1. No session files a failure record from this work on, in any repository on
   this machine. `scripts/new_decision.py failure` is removed, together with
   the "what went wrong" row of `harness/global/CLAUDE.md` (and so of
   `harness/generated/AGENTS.md`), `harness/global/reference/governance-failures.md`,
   and every pointer to them. `scripts/check_doc_roles.py` counts the role
   table without the failures row.
2. In place of the filing rule, the always-loaded layer says: when a premise
   the session relied on is contradicted, the session says so in its report to
   whoever it reports to. It adds an idea row with `todo_v3.py idea` only on
   the owner's word (owner, 2026-12-13: 「a」, to the choice between the
   owner's word, a way to observe it again, and no limit).
3. The records that exist stay where they are, unchanged, in every repository.
   A row that names failures keeps naming them; `scripts/investigate.py` keeps
   putting a named failure's premise and broke into the start brief, and
   `scripts/investigation_states.py` into the message of a row's gain.
   Before this work's lane starts, every record `todo_v3.py failures` lists is
   merged into an idea row or discarded on the owner's word; the lane then
   removes `todo_v3.py failures`, `merge --failure` and `discard` (owner,
   2026-12-13: 「a」). On 2026-12-13 the 16 records then listed and one filed
   that day were settled so: 3 went to two new idea rows
   (t-ah-25e678a0ecbf3df9b20059be18350058 took two of them,
   t-ah-5971545788c451e564af8109a74c0b99 one) and 14 were discarded (records
   PRs #1104 to #1111); after them the list printed nothing.
4. Nothing under `docs/failures/` changes on main again:
   - `scripts/check_failure_records.py` refuses every path under
     `docs/failures/` that is added, modified, deleted or changes type between
     the merge base of HEAD and the main `repo_policy.selected_main_ref`
     names, and HEAD (`main...HEAD`), as well as in the staged changes it
     reads now. It reads the committed branch, since `scripts/check.py` runs
     after a commit and `git diff --cached` compares only the index with HEAD.
   - `docs/failures/` leaves `RECORD_PREFIXES` of `scripts/land_records.py`,
     so a branch that touches it is never landed without the owner's merge.
5. `/main sort` proposes nothing about failures. `scripts/main`'s
   `sort_listing` writes no `failures` into the sort file, `word_sort` prints
   no `--failure` and no `discard` command, and the Sorting part of
   `skills/main/SKILL.md` names no failure.
6. The change is recorded as one decision unit that supersedes
   d-ah-20261005-013713 and d-ah-20261112-132149, citing the owner's words
   of 2026-12-13.

## Verification

- Test: End to end, from agent-harness's main checkout and from a scratch
  clone of it with a branch off main:
  - `python3 scripts/new_decision.py failure` exits non-zero and adds no file
    under `docs/failures/`.
  - The owner's `/main sort`, run through `scripts/main`, writes a sort file
    with no `failures` key and prints no `--failure` and no `discard`.
  - In the scratch clone, a commit on the branch that adds a file under
    `docs/failures/records/` makes `scripts/check.py` fail on
    `check_failure_records.py`, naming that path, and
    `scripts/land_records.py` run on that branch reports it not landed.
  - `scripts/render_harness.py --check` passes, and neither
    `harness/global/CLAUDE.md` nor `harness/generated/AGENTS.md` names
    `docs/failures/`.
  - The start brief `scripts/investigate.py` writes for row
    t-ah-25e678a0ecbf3df9b20059be18350058 holds the premise and broke of its
    two failures.
  The item says what each run printed.
- Test: A property: for paths under `docs/failures/` generated from a fixed
  seed (in `records/`, `discarded/`, `status/`, `events/`, the two `.jsonl`
  files and directories that do not exist yet), each added, modified, deleted
  or changed in type in a commit on a branch off main,
  `check_failure_records.py` refuses it; for the same changes to paths outside
  `docs/failures/`, it refuses none on their account.
- Test: Mutation testing of the branch comparison in
  `check_failure_records.py` and of `RECORD_PREFIXES` in
  `scripts/land_records.py`: each is altered one small change at a time, only
  the fast tests that reach them run, one run at a time, and the altered code
  runs only inside a throwaway clone and reads or signals no process outside
  it. The item says which alterations no test noticed.

## Preconditions

- `todo_v3.py failures --root` agent-harness's main checkout, TDF's and
  MSprimary's print nothing when the lane starts. Sessions go on filing under
  the present rule until the lane lands, so a record filed after 2026-12-13
  is settled with the owner first.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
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

- Deleting or rewriting any existing failure record, discard record, or the
  files under `docs/failures/status/` and `docs/failures/events/`.
- Changing how idea rows are added, merged, split or started.

## Execution notes

Precondition: `todo_v3.py failures --root` on the main checkouts of agent-harness,
TDF and MSprimary printed nothing at the start.

Skill review: `skills/main/SKILL.md` changed (Scope 5). The permission system
denied the worker's first command that rewrote the hash of its prose review; the
owner read the diff and approved the new hash (2026-12-13: 「ok」), and
`skills/main/scripts/script_ownership.json` holds it.

Premises and gaps found:

- `harness/farm/narrow_path.py` took its forbidden paths from `RECORD_PREFIXES`,
  so Scope 4's removal alone would have let a narrow-path item change
  `docs/failures/` and land it without the owner's merge. It now forbids
  `docs/failures/` by name.
- Four local branches hold one failure record each that never reached main, and
  `todo_v3.py failures` lists only main's: `records/failure-20261129-191244-61030`,
  `records/failure-20261130-160007-58576`,
  `records/failure-20261210-030523-71984`,
  `records/failure-20261210-180612-75298`. They are unchanged; the check now
  refuses them. No local `lane/` branch changed `docs/failures/` when measured.
- `scripts/setup_repo.py` still creates `docs/failures/records/` in a new
  repository; the Spec does not name it and it was left.

Runs, in a scratch clone with a branch off its main unless said otherwise:

- `new_decision.py failure`, on main and on the branch: exit 2, `invalid choice:
  'failure'`, 1445 files under `docs/failures/` before and after. It was not run
  in agent-harness's main checkout, which holds the old code until the merge.
- `scripts/main` `sort`, on agent-harness's main checkout and on the clone, with
  this branch's script: the sort file's keys were `idea_rows` and `repository`;
  no line held `--failure` or `discard`.
- A committed record under `docs/failures/records/`: `check_failure_records.py`
  printed `a change committed on this branch under docs/failures/ is refused`
  with its path; `land_records.py` printed `"landed": false` with that path.
  `check.py`'s non-test commands were run through its own `run`, its pytest
  commands were not.
- `render_harness.py --check`: exit 0; neither global file names
  `docs/failures/`.
- `investigate.row_failures` and `brief_text` for
  t-ah-25e678a0ecbf3df9b20059be18350058: the premise and broke of
  f-ah-20261130-170454 and f-ah-20261203-141229 are both in the brief. No agent
  was started.
- Property guard (seed 20261213), in `tests/test_failures_json.py`: passed.

Mutation testing, one alteration at a time in a throwaway clone. Unnoticed in
the branch comparison: rename detection left on (the path filter already shows a
move out as a deletion); `--ignore-submodules=none` dropped; a failing
`git diff` passing instead of refusing; the unborn-HEAD and unconfigured
repository guards dropped. Unnoticed in `RECORD_PREFIXES`: removing
`docs/decisions/`, `docs/specs/`, `docs/lanes/`, `docs/human-input/` or
`contracts/`, and `docs/rows/` losing its slash. A staged addition was unnoticed
at first and has a case now.

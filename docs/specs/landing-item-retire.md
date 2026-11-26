# Retire the LANDING human-input item from the code that still reads it

## Scope

Completion condition: no code in agent-harness selects, routes, withdraws
or answers a human-input item because its type is `LANDING`. `LANDING` is
gone from `scripts/todo_v3.py` `INPUT_TYPES` and its branches, from
`harness/farm/controller.py` (including `withdraw_landing`) and from the
Supervisor's type sets, while the committed `LANDING` item records stay as
they are and `scripts/check.py` passes. `scripts/records.py` still loads
every committed item whatever its type, as it does today; loading a record
is not acting on its type.

Nothing writes a `LANDING` item any more (Preconditions); a lane's PR is
its landing report and the owner's merge of it is the landing approval
(`harness/farm/spec.py`). What still handles the item is listed below.
Each part loses its `LANDING` handling: a function whose only subject is a
`LANDING` item is removed, and in every other part only the `LANDING` test
or branch goes, while the behaviour that does not concern a `LANDING` item
stays as it is.

Finished:

1. `scripts/todo_v3.py` holds no `LANDING` branch. `INPUT_TYPES` holds
   `LANDING` alone today (`ESCALATION` and `LANDED` were never in it; the
   code tests them by name), so it is removed rather than left empty. No
   module outside `scripts/todo_v3.py` reads it, and no test calls
   `close_landing_inputs`, `withdraw_input`, `reopen_unwaited`,
   `stale_inputs` or `withdraw_landing`, or checks the "waiting_owner is
   only LANDING" refusal (`git grep` over the tree on 2026-11-26):
   - `close_landing_inputs`, `withdraw_input` and `reopen_unwaited`, whose
     only subject is a pending `LANDING` request and the rows it holds, are
     removed.
   - `stale_inputs`, which has no caller, is removed. It reports the
     non-`ESCALATION` items `owner_inputs` returns, and `owner_inputs`
     selects a non-`ESCALATION` item only when its type is in
     `INPUT_TYPES`, so `LANDING` is the only type `stale_inputs` ever
     sees; a `LANDED` item, whatever its recipient, never reaches it.
     `scripts/status_view.py` reads every pending item itself and runs its
     own `other_reasons` on the non-`ESCALATION` ones, which is what the
     `LANDED` fixture of item 7 reaches.
   - `owner_inputs`, which the `inputs` mode prints, returns the pending
     `ESCALATION` items by testing that type by name, which is what it
     returns today with no `LANDING` item pending. The `inputs` mode stays.
     The command line has no `withdraw-input` mode to remove: its modes are
     `validate`, `migrate`, `ready`, `contract`, `brief`, `admit`, `drop`,
     `idea`, `merge`, `failures`, `discard`, `reconcile`, `inputs` and
     `acceptance`, and `withdraw_input`'s one caller is the controller's
     `withdraw_landing`.
   - The readmission in `admit` that closes a lane no longer withdraws
     `LANDING` requests or reopens rows that waited on them; it still closes
     the lane and returns the readmitted row to `open` without its `hold`,
     as today.
2. `waiting_owner` is no longer a row status in `scripts/todo_v3.py`. It
   exists only as the wait on a `LANDING` request (`validate_rows` refuses
   it with "waiting_owner is only LANDING" unless its reason starts with
   `LANDING:`), so it leaves `STATUSES` together with that check, and every
   status set that names it (today the set of statuses that need a reason
   in `validate_rows`, `replacement_holds` and `close_replaced_rows` in
   `scripts/todo_v3.py`, and `replacement_questions` in
   `harness/farm/controller.py`) no longer names it. No code sets a row's
   status to `waiting_owner` any more. The code that moves a row out of it
   is `reopen_unwaited`, which sets it back to `open`, and
   `close_replaced_rows`, which drops a replaced row whose status is
   `open`, `waiting_owner` or `blocked`. `update`, which could take any
   status, has no caller and no command-line mode (`git grep` on
   2026-11-26). No test
   fixture builds a row whose status is `waiting_owner`; the one test that
   names the word, in `tests/test_status_view.py`, reads the status view's
   `waiting_owner` section, which stays (Non-goals). Earlier state
   records that hold `waiting_owner` stay under `docs/rows/`; only each row's latest state record is validated
   (`record_rows`), and no row's latest record holds it (Preconditions).
   `STATUSES` is read only by `validate_rows` (`git grep` on 2026-11-26).
   The code that reads earlier state records through `records.row_states`
   (`harness/farm/close_lane.py`, `harness/farm/integrate.py`,
   `harness/farm/row_material.py`, `scripts/check_superseded_citations.py`)
   uses only a row's latest status or whether a record's status is `done`
   or `dropped`, and `scripts/check_records.py` validates rows through
   `todo_v3.load` and compares earlier records byte for byte. None of it
   checks or maps an earlier record's status, so the one earlier
   `waiting_owner` record in agent-harness
   (`docs/rows/20261111-012833.json`, of row t-ah-20261110-004446, whose
   latest record is `done`) is read as it is today.
3. `harness/farm/controller.py` holds no `LANDING` branch: `withdraw_landing`
   is removed together with its calls from `landing_failed`, `rejoin` and the
   answered terminal stop, and `answer_item` accepts an `ESCALATION` or
   `LANDED` item only, so the session check it made for a `LANDING` item
   goes with it. No check is added to `answer_item`. It tests the type
   before the status, so an `answer` naming a committed `LANDING` item,
   which today is refused as "landing ID is already answered" or "already
   withdrawn" (every committed one is answered or withdrawn,
   Preconditions), is refused after this work by the type test it already
   holds, with the message "answer requires an ESCALATION or LANDED item".
   The answer is refused either way; only the message changes. The lane
   state
   `landing` and the PR landing route
   (`landing`, `landing_failed`, `finish_landing`, `recheck`, `rejoin` and
   `harness/farm/integrate.sh`) keep their behaviour.
4. `harness/farm/spec.py` `finish` no longer calls `close_landing_inputs`,
   and its comments no longer speak of a `LANDING` request.
5. `harness/supervisor/supervisor.py` delivers a pending notice whose record
   is an `ESCALATION` or `LANDED` item: both type sets (the new-record
   delivery in `read_queue` and the legacy delivery of the `backup` message
   in `handle`) lose `LANDING`. These sets govern only notices made from
   the repository queue's item records. The `LANE_STOPPED` notice, which
   the Supervisor makes itself and delivers in `watch_lanes`, is not in
   them and keeps its delivery as today.
6. `scripts/status_view.py` places a pending request in its
   `waiting_owner` section by its recipient alone, without the `LANDING`
   type test, and the comment in `other_reasons` no longer points at the
   removed `stale_inputs`. Every other item is placed as today: the test
   reads `type == 'LANDING' or recipient == 'owner'` (recipient defaulting
   to `owner`), so for a non-`LANDING` item, a pending `ESCALATION` to the
   owner included, it already decides by recipient alone, and each item
   goes to exactly one section.
7. No test under `tests/` builds a `LANDING` item, and no test is removed.
   The fixtures that build one use `ESCALATION` or `LANDED`, the item types
   the code still writes (`harness/farm/controller.py` `escalate` and
   `harness/farm/integrate.py`), and each test that uses them keeps checking
   what it checks today:
   - `tests/test_pr_landing.py` `human`, whose two items fill the fixture
     repository's `docs/human-input.jsonl`, uses `ESCALATION`. No test
     reaches `withdraw_landing` through `landing_failed`, `rejoin` or an
     answered terminal stop: no test calls those controller paths. Nor
     does any test reach `close_landing_inputs` through
     `harness/farm/spec.py` `finish`: its one caller is `record_commit` in
     `harness/farm/integrate.py`, which no test calls, and the `pr_env`
     fixture of `tests/test_pr_landing.py` replaces the `spec` module with
     one that holds `preflight` alone. No test asserts that an item is
     withdrawn by either path.
   - `tests/test_status_view.py` `test_foreign_overlap_id_not_named`, whose
     two items are pending non-`ESCALATION` requests to the owner that
     overlap on one row, uses `LANDED` with recipient `owner`, so the items
     keep reaching `other_reasons` and the `waiting_owner` section by
     recipient as item 6 states.
   - `tests/test_supervisor.py`
     `test_runtime_queue_and_opener_are_distinct_identities`,
     `test_migration_is_fixed_once_and_new_missing_origins_never_broadcast`,
     `test_unavailable_queue_keeps_notices_and_other_queues_readable` and
     `test_queue_files_are_read_once_and_a_notice_keeps_only_what_is_used`,
     whose items stand for any pending
     record the Supervisor reads into a notice, use `ESCALATION`, which
     stays in both delivery type sets as `LANDING` was.

The committed `LANDING` items are all answered or withdrawn (Preconditions),
and the readers that remain act only on pending items: `status_view.py`
skips any item that is not pending, `owner_inputs` returns only pending
items, and the Supervisor's `read_queue` makes no notice for a record
already answered or withdrawn when it is first read. So after this work a
committed `LANDING` item is loaded and left alone, apart from the refused
`answer` above.

No Markdown file outside `docs/decisions/`, `docs/specs/` and `_dev/`
describes the `LANDING` item, `waiting_owner` or any removed name, so none
is rewritten. On 2026-11-26 `git grep -i -E --untracked` over `*.md` for
`LANDING (item|request|input)`, `landing requests?`, `waiting[_ ]owner`,
`withdraw[-_]input`, `withdraw_landing`, `close_landing_inputs`,
`reopen_unwaited`, `stale_inputs`, `INPUT_TYPES`, `resolve-input`,
`input mode` and `human-input` found nothing outside those directories. A
case-insensitive search for `landing` alone found eight lines there, each
about landing on main, a lane's `landing` state or a record landing
(`README.md`, `harness/global/CLAUDE.md`, `harness/generated/AGENTS.md`,
`harness/global/reference/governance-failures.md`,
`scripts/investigation-spec.md`, `skills/chatgpt-app/reference/parallel.md`,
`skills/deadcode/reference/consolidation.md`), none about the item.
Text that Python code gives to workers describes neither the item nor the
status either: the worker instructions in
`harness/workers/scripts/_common.py` name neither, the `brief` text of
`scripts/todo_v3.py` speaks only of the owner deciding landing on main,
and the only other mentions are the two docstrings that say a round writes
no `LANDING` item (Non-goals).

## Preconditions

- Commit bfd94665b (2026-11-14, row t-ah-20261112-183545), on main, dropped
  `todo_v3.py`'s input mode and the farm's local landing route, the only
  writers of a `LANDING` item. On 2026-11-26 no code outside `tests/` writes
  one: the item types written are `ESCALATION` (`harness/farm/controller.py`)
  and `LANDED` (`harness/farm/integrate.py`).
- Decision d-ah-20261018-042132 holds that an agent adds no behaviour the
  Spec or an existing contract does not lead to, input limits included; the
  Non-goals that add no reservation or refusal rest on it.
- Decision d-ah-20261108-054540 holds that a kept test is grounded on an
  observed failure, not on a contract such as a Spec, and that a lane is
  judged by the repository's common check; the Non-goal that adds no test
  rests on it.
- On 2026-11-26 no repository on this machine that holds `docs/rows/`
  (agent-harness, `~/Projects/TDF`, `~/Projects/MSprimary`) had a row whose
  latest state record is `waiting_owner`, and none had a pending `LANDING`
  item: agent-harness holds 83 answered and 41 withdrawn `LANDING` items,
  and TDF and MSprimary hold none. The last `LANDING` item in agent-harness
  is `docs/human-input/items/20261111-012938.json`.
- The copies off this machine hold the same. agent-harness's main checkout
  is at GitHub's main, and agent-harness has no CI workflow. TDF's main is
  at its Bitbucket main. MSprimary's Bitbucket main, ahead of its local
  main, holds one row, an `idea` one, and no human-input item. No other
  repository of the owner's GitHub account holds `docs/rows/` on its
  default branch. In the Bitbucket workspace `concierge_tarou`, which the
  TDF and MSprimary remotes name, the five repositories are `cropdoc`,
  `lab_estimate`, `lab_akatsuki_pipeline`, `lab_primarylife` (MSprimary)
  and `lab_tdf_agent` (TDF); only the last two hold `docs/rows/` on main,
  and no row there has `waiting_owner` as its latest status. Every
  Bitbucket remote on this machine names that workspace, and the owner's
  GitHub account belongs to no organisation (all checked 2026-11-26). The
  `agent-harness-bitbucket` credential cannot list workspaces
  (`GET /2.0/user/workspaces` is refused for lacking
  `read:workspace:bitbucket`); the owner answered on 2026-11-27 that no
  `docs/rows/` of agent-harness is kept anywhere else, in another
  workspace, on another machine or in an unpushed clone.
- On 2026-11-26 the Supervisor's registry
  (`~/.local/state/agent-harness/supervisor/registry.sqlite3`) held ten
  notices, five `LANDED` and five `LANE_STOPPED`, and no notice, delivery or
  attempt whose record is a `LANDING` item, and its `inbox/` was empty.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Non-goals

- The committed `LANDING` items, answers and withdrawals under
  `docs/human-input/` and in `docs/human-input.jsonl`, the earlier
  `waiting_owner` state records under `docs/rows/`, and the lane and failure
  records that name them are not changed or removed; `scripts/records.py`
  keeps reading every item type.
- No test is added for the outcomes of this work (the refusal of a
  `waiting_owner` row, the refused `answer`, a `LANDING` item left
  unselected and undelivered): they are grounded on this Spec, not on an
  observed failure, so they are not kept tests (d-ah-20261108-054540). The
  lane is judged by `scripts/check.py`.
- `waiting_owner` is not reserved as a status name: the work adds no rule
  or check that keeps a later status from using it. A later status is
  decided by its own Spec.
- No refusal of a `LANDING` item is added: `scripts/records.py` and
  `scripts/check.py` do not reserve the type or reject a new or pending
  item of it. `scripts/records.py` checks no item's type today, and after
  bfd94665b no code outside `tests/` writes a `LANDING` item (`git grep`
  on 2026-11-26), so the work adds no input limit for a writer that does
  not exist (d-ah-20261018-042132).
- `ESCALATION` and `LANDED` items, `resolve_input`, and the controller's
  `answer` for them keep their behaviour.
- The `waiting_owner` section of `scripts/status_view.py` (私待ち) keeps
  its name; it is a display section for owner requests and investigations,
  not the row status.
- The docstrings of `harness/workers/scripts/_spec.py` and
  `harness/workers/scripts/round.py` that say a round writes no `LANDING`
  item are not changed.

## Execution notes

Item 2's `replacement_holds` and `close_replaced_rows` (`scripts/todo_v3.py`)
and `replacement_questions` (`harness/farm/controller.py`) were removed on
main by 779d1ebd5 (2026-11-27, retiring the Spec section `## Replaces`)
after this Spec was written; the lane took that removal when it merged main
1f2e42989 (babb6273b). No status set in either file names `waiting_owner`,
and the only code that moves a row out of it, `reopen_unwaited`, is removed
here. `rejoin` loses its `failure` parameter, which only `withdraw_landing`
read (13d1e09b0). `scripts/todo_v3.py acceptance --row t-ah-20261126-183930`
passes (33/33 checks).

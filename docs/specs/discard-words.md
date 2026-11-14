# No tool reads the session transcript to tell the owner's words or commands from the session's

## Scope

No tool reads a Claude Code session transcript to establish that a text, or
a slash command's arguments, came from the owner, and no answer is marked as
the owner's. Every text tools record (an idea row's summary, a drop reason,
an answer, a `## Replaces` reason) is the session's own writing. The
arguments of the owner's `/investigate NAME`, `/adopt NAME` and
`/barecheck NAME` reach the scripts as arguments the session passes, as
typed; that only the owner starts an investigation, an adoption or a bare
check is stated by the skills, not checked by code.

Finished:

1. Idea rows. `python3 scripts/todo_v3.py idea --summary TEXT [--p N]`
   records an idea row whose `summary` is TEXT, the session's own sentence
   on the topic stating what the work is asked to do, and whose `summary_date` is the local date it is recorded.
   It takes no `--transcript` or `--owner-words`. An empty TEXT is refused.
   A second call with the same TEXT returns the existing idea row, as the
   same words do today. The row is committed and landed as an idea row is
   today: `scripts/land_records.py` lands it without the owner's merge. In
   a repository with `.agent-harness.json`, run
   in a checkout whose HEAD is main or detached, `idea` commits the row on
   a new branch of its own made from that HEAD, leaving the checkout's HEAD
   where it was, and lands that branch the same way, so the row is on the
   remote's main when `idea` returns, as from a session branch. A
   repository without `.agent-harness.json` keeps committing the row on
   main directly, as today. Its
   docstring and records PR body no longer call idea rows the owner's own
   words or act; they say an idea row is the session's record of a topic
   and an admission follows the owner's `/adopt`. A new decision unit
   records that an idea row, the session's record of a topic, still lands
   without the owner's merge, since the owner merging each records PR is
   the burden d-ah-20261111-124815 rejected, and its relation records that
   it supersedes the idea-row reason of d-ah-20261111-124815.
2. Merging idea rows. `todo_v3.py merge --row ID [--row ...] [--failure ID ...]
   [--summary TEXT]` takes the new piece as `--summary TEXT`, dated by the
   day of the merge, in place of `--transcript` and `--owner-words`. Each
   merged row gives one piece: its `summary` dated by `summary_date`, or,
   for a row recorded before this change, its `owner_words` dated by
   `owner_date`. Pieces are joined and ordered as today, and the new row
   holds them in `summary` with the oldest date as `summary_date`. Merging
   one row needs `--summary` or a `--failure`. The new row is committed and
   landed as item 1 lands an idea row, also from a checkout whose HEAD is
   main or detached.
3. Row fields. An idea row carries `summary` and `summary_date`, or, if
   recorded before this change, `owner_words` and `owner_date`; validation
   accepts either pair and refuses an idea row with neither. No command
   writes `owner_words` or `owner_date` on a new row. Existing records under
   `docs/rows/` are not rewritten.
4. Starting an investigation. `python3 scripts/investigate.py start
   --understanding FILE --args TEXT --idea-row ID` takes TEXT, the
   arguments of the owner's `/investigate` as typed, in place of
   `--transcript`. NAME is TEXT's first word and `yolo` as its second word
   makes the investigation yolo, as they are read from the transcript today.
5. Bare checks. `investigate.py idle --name NAME` takes no `--transcript`
   and behaves for every investigation as it does today for a yolo one: it
   starts the bare check of the current Spec, or answers `unchanged` when
   that Spec is the one already checked and `running` when a check is still
   running, as today. `status.json` no longer records `barecheck_commands`.
6. Adoption. `investigate.py adopt --args TEXT` takes TEXT, the arguments of
   the owner's `/adopt` as typed, in place of `--transcript`; NAME is TEXT's
   first word. It runs `todo_v3.py admit --investigation NAME --adopt-args
   TEXT`. `todo_v3.py admit` takes no `--owner-words` or `--transcript`. A
   new row is admitted in one of two ways:
   - with `--investigation NAME` and `--adopt-args TEXT` whose first word is
     NAME: the admission decision's basis is `/adopt TEXT`, and the row is
     yolo when `yolo` follows NAME in TEXT;
   - with `--hold` and no investigation, as `todo_v3.py admit --spec SPEC
     --why REASON --hold`: the admission decision's basis is REASON, and the
     row is held as today. `--hold` with `--investigation NAME` takes
     `--adopt-args` as the first way does.

   Readmission needs neither, as today. The refusal message in
   `scripts/new_todo.py` names these two forms instead of `--owner-words`.
7. Dropping a row. `todo_v3.py drop --row ROW --reason TEXT` takes the
   session's reason in place of `--owner-words`, refuses an empty TEXT, and
   writes TEXT as the row's reason without calling it the owner's approval.
   The command printed by `drop_command` and the hint in
   `harness/farm/close_lane.py` name `--reason`. A replacement question
   answered `drop` drops the old row with a reason holding that answer.
8. Resolving an input. `todo_v3.py resolve-input --id ID --answer TEXT`
   takes the answer in place of `--owner-words`; the answer file is written
   as today.
9. Who an item is for. Every new item in `docs/human-input/` is the main
   session's: the controller's escalations (a worker's question, the
   replacement question, a lane review item, the item `--owner-question`
   appends) and `todo_v3.py input`'s LANDING, IRREVERSIBLE and RECURRENCE
   requests alike carry recipient `session`, and no tool writes recipient
   `owner`. The main session reads each one and itself decides whether to
   ask the owner. Who decides is unchanged: landing, irreversible acts and
   recurrence are still the owner's to decide, so the main session brings a
   LANDING, IRREVERSIBLE or RECURRENCE request to the owner and closes it
   through `resolve-input` with the owner's decision; the refusal of a
   duplicate RECURRENCE or IRREVERSIBLE request names `resolve-input`
   without saying only the owner runs it. `scripts/status_view.py`, `todo_v3.py`'s pending-input
   listing and the Supervisor's notices show a new item as the main
   session's; an item recorded before this change keeps the recipient it
   was written with and is shown as today.
   Answers to escalations. `harness/farm/controller.py answer --id ID --text W`
   answers every item `--owner-words` answers today, including a replacement
   question. W is delivered to the
   worker as written: no quotation check against tracked files, no `.owner`
   marker, no `Owner's own words:` prefix, and a lane-review judgment records
   no owner/session distinction. `--owner-words` is gone. `answer --id ID
   --owner-question W` stays the way the main session holds a lane while it
   asks the owner (`docs/specs/lane-review.md` item 5): the item it appends
   holds the lane as today, and the main session answers it with `--text`
   once it has the owner's answer. The hint at `controller.py` line 462
   names `--text`, and `--owner-question` for a review item as today.
   `harness/workers/scripts/deliver.py` takes no `--owner-answer` and checks
   no answer for a quotation; an answer that differs from the recorded one
   on replay is recorded as a new answer, as an owner answer is today.
   `harness/workers/scripts/round.py` puts recorded answers into the next
   brief without a quotation check. An answer recorded before this change
   with the `Owner's own words:` prefix is delivered as it is.
   Only answers lose the quotation bound: `new_todo.py add`'s row
   quotation is unchanged. A new decision unit records that an answer to a worker's question
   is the main session's text, delivered as written whether or not the main
   session asked the owner first, and its relation records that it
   supersedes the answer part of d-ah-20261017-022706 and of
   d-ah-20261017-183604.
10. `## Replaces`. In a Spec, the text after the row id in `## Replaces` is
    the session's nonempty reason for the replacement, not the owner's
    words; `todo_v3.py validate` still refuses it empty, with a message that
    does not ask for owner words. The controller's replacement escalation
    carries that text under a name that does not call it the owner's.
11. What the bare check reads. `scripts/investigate.py` passes the bare
    check, as its authority, the idea row's `summary` as what this work was
    asked to do (for an idea row recorded before this change, its
    `owner_words`), and the failure records the idea row gathered, as
    today. Neither is called the owner's words.
    `skills/barecheck/reference/check.md` is unchanged.
    `visible_files` no longer copies any `_dev/explore/*/owner-words.md`
    into the bare check's snapshot as `_dev/owner-words/NAME.md`; the files
    themselves stay where they are.
12. Nothing in `scripts/todo_v3.py` or `scripts/investigate.py` reads a
    transcript: `human_messages`, `idea_words`, `adoption_words`,
    `check_owner_words` and `latest_command` are gone. A new decision unit
    records that the arguments of the owner's `/investigate`, `/adopt` and
    `/barecheck` reach the tools as the session passes them, and its
    relation records that it supersedes the part of d-ah-20261020-133142
    that accepts owner words only from the transcript; that only the owner
    starts an investigation, and that `admit` refuses a new non-held Spec
    without a completed investigation, still stand.
13. Test evidence. `scripts/record_evidence.py NODE_ID --red REV --contract
    TEXT [--source PATH ...]` takes TEXT, the session's statement of the
    contract the test guards, in place of `--owner-words`, refuses an empty
    TEXT, and writes it in the line's `contract` field as today. Its
    docstring and help no longer call TEXT the owner's words. Existing
    lines in any `EVIDENCE.jsonl` are not rewritten.
14. Text that names the old behaviour is brought in line:
    `skills/investigate/SKILL.md`, `skills/adopt/SKILL.md` and
    `skills/barecheck/SKILL.md` (the session passes the owner's typed
    arguments with `--args`, and runs `idle` only on the owner's
    `/barecheck NAME` unless the investigation is yolo; the idea row holds a
    summary of the topic) and each one's `scripts/script_ownership.json`;
    the hint in `harness/hooks/spec_guard.py`; `scripts/land_records.py`
    (item 1);
    `harness/global/reference/governance-failures.md`; and the Specs
    `docs/specs/todo-v3.md`, `docs/specs/idea-merge.md`,
    `docs/specs/failure-merge.md`, `docs/specs/todo-drop.md`,
    `docs/specs/row-end.md`, `docs/specs/row-replacement.md`,
    `docs/specs/controller.md`, `docs/specs/lane-review.md`,
    `docs/specs/status-view.md`, `docs/specs/hand-steps.md`,
    `docs/specs/controller-placeholder-and-answers.md`,
    `docs/specs/herdr-ops-whole-tree-quotes.md`,
    `docs/specs/spec-writing.md`,
    `docs/specs/acceptance-rules.md`, `docs/specs/followup-todo.md`,
    `docs/specs/investigate-session.md`, `docs/specs/spec-bare-check.md`,
    `docs/specs/check-skill2.md`, `docs/specs/branch-lanes.md`,
    `docs/specs/direct-fix.md` and `docs/specs/yolomode.md`.

### Non-goals

- Transcript use unrelated to who said something is unchanged:
  `harness/farm/close_lane.py` reading project transcripts to clean up,
  `harness/hooks/obs_budget.py` counting context tokens, and
  `skills/barecheck/scripts/bare.py` removing its own session's transcript.

## Execution notes

- `admit --hold`, a `resolve-input` command and `todo_v3.py input` with its
  LANDING, IRREVERSIBLE and RECURRENCE requests (items 6, 8 and 9) were
  already removed by code-audit (bfd94665b) when this lane opened; on the
  owner's answer 1 they are not re-added. A new row is admitted only as
  `admit --investigation NAME --adopt-args TEXT`, which the `new_todo.py`
  refusal names; `resolve_input` takes the answer as `answer`; no tool
  writes recipient `owner`.
- `idea` and `merge` from a checkout whose HEAD is main or detached in a
  configured repository make the branch `records/idea-<time>-<pid>` in a
  temporary worktree, commit and land there, then remove the worktree; the
  local branch is kept.
- deliver.py's `--quotation-base` pinning and `_common`'s quotation readers
  served only the answer quotation check and are removed with it.
- A replacement question answered `drop` drops the old row with the reason
  `Replacement by NEW ended unfinished; question ITEM answered: drop`.

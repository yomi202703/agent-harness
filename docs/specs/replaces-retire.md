# Retire the Spec section `## Replaces` and the row replacement it drives

## Scope

Row replacement was built from `docs/specs/row-replacement.md` (adopted
2026-11-07, `d-ah-20261107-042628`). Its one use after adoption failed:
`investigate.py adopt` refused a Spec whose bare check had found nothing,
because `replaces()` takes only a first line that is exactly one backticked
`t-ah-` id. Neither its error message nor SPEC_RULES states that form
(`f-ah-20261117-161653`, `f-ah-20261117-162345`).

### Now (main at `72ba8c6c6`)

- No state record under `docs/rows/` holds a `replaces` field. No item in
  `docs/human-input.jsonl` or `docs/human-input/items/` holds
  `replacement_pair` evidence. So no row is held, closed or asked about as
  replaced today.
- `validate_rows` refuses a row record holding any field outside `FIELDS`
  and `OPTIONAL_FIELDS`. `scripts/check.py` runs `scripts/check_records.py`,
  which loads every row of the tree it checks through `validate_rows`. So
  once this work is in a tree, the common check of that tree fails if the
  tree also holds a row record with a `replaces` field, for example one
  admitted on main while the lane runs. On 2026-11-26 no worktree of this
  repository on this machine held a Spec with `## Replaces` other than the
  admitted ones named below. No check of human-input items reads the keys of an
  item's `evidence`. Outside the code removed below, nothing reads
  `replacement_pair`.
- How the farm modules get `todo_v3`:
  - `controller.py` and `harness/farm/spec.py` import it when they start.
    Each `controller.py run` is its own process, and it ends once the
    queued pass requests are served.
  - The controller loads `harness/farm/integrate.py` into its own process
    later (`follow_main`). There `integrate.py`'s `import todo_v3` returns
    the module the controller already imported.
  - A standalone `integrate.py` process imports `todo_v3` from its own
    checkout on its first `_todo_v3()` call. Python keeps that module for
    the rest of the process.
- The new `integrate.py` and `controller.py` call nothing the old
  `todo_v3.py` lacks. Only an old `integrate.py` meeting the new
  `todo_v3.py` reaches removed code. That happens when a standalone
  `integrate.py` process makes its first `_todo_v3()` call after the
  checkout it runs from has changed. Then its `replacement_holds` call
  raises `AttributeError` and that landing stops. The call is in
  `require_local_lane`, which only `merge_local_lane` reaches, and only
  for service `local`.
- This repository's `.agent-harness.json` names service `github`. For a
  hosted repository the farm trial-merges the lane's record commit with
  current main to check that it merges cleanly. The owner merges the PR,
  or the farm does for a yolo row. The farm runs the common check on the
  exact merge candidate only for service `local`
  (`harness/farm/integrate.py` `check_merge_candidate`). The repository
  has no `.github/workflows/`. On 2026-11-26 GitHub answered HTTP 403
  ("Upgrade to GitHub Pro or make this repository public") to reads of
  main's branch protection and of the repository's rulesets. So no
  required status check and no merge queue run the common check on the
  merged tree before a merge.
- Overlapping topics are gathered into one idea row with `todo_v3.py merge`
  before an investigation. A row the owner no longer wants is dropped with
  `todo_v3.py drop`.
- Two admitted Specs hold a `## Replaces` heading:
  `docs/specs/agent-whoami.md` (row `t-ah-20261104-211852`, `done`) and
  `docs/specs/cross-platform-mac-linux.md` (row `t-ah-20261105-190743`,
  `dropped`). The rows they name, `t-ah-20261021-142655` and
  `t-ah-20261020-022512`, are both `dropped`.
- `read_spec` calls `replaces(text)` for every Spec that `load` reads,
  only to refuse a malformed section. It discards the result, and the
  `Spec` it returns holds the path, the text and the check command, with
  no parsed `## Replaces` value. Replacement pairs come only from the
  rows' `replaces` field: `replacements()` reads `row["replaces"]` and
  no Spec text. `admit` writes that field from the admitted Spec's
  section.
- `scripts/investigate.py` reaches `## Replaces` in two ways. One is
  `todo_v3.py admit`, which `adopt` runs as a subprocess. The other is
  `execution_header`, which `render_spec` calls to prepare a Spec for the
  bare check and for admission; item 1 changes it. `investigate.py` also
  imports `header_positions`, `relativize_own_home`, `git`,
  `main_failures` and `require_reviewed_spec` from `todo_v3`, and this work
  neither removes nor changes any of them. `skills/adopt/` calls only
  `investigate.py adopt`.
- Outside `scripts/todo_v3.py`, Python code calls a function this work
  removes in two places. `harness/farm/controller.py` calls
  `replacements`, `replacement_inputs` and `replacement_answer` from
  `replacement_questions` (item 3). `harness/farm/integrate.py` calls
  `replacement_holds` (item 4). No code outside `scripts/todo_v3.py`
  calls `direct_next_steps`, `next_steps`, `carried_rows`, `held_rows` or
  `holding_lanes`, the functions whose parameters change. Nor does any
  call `lane_next_steps`, which item 2 changes and which keeps its
  parameters. `controller.py`'s own `held_rows` method is a different function.
- The other functions items 1 and 2 change keep their parameters. They are
  called outside `scripts/todo_v3.py` here:
  - `execution_header`: `scripts/investigate.py` `render_spec`.
  - `load`, which reads every Spec through `read_spec` and checks the rows
    through `validate_rows`: `harness/farm/controller.py` (only in
    `replacement_questions`, which item 3 removes), `harness/farm/spec.py`,
    `harness/workers/scripts/_spec.py`, `harness/workers/scripts/round.py`
    and `scripts/check_records.py`.
  - `ready_rows` and `contract_for`: `harness/farm/controller.py` and
    `harness/farm/spec.py`.
  - `validate_lane`: `harness/farm/spec.py` and
    `harness/workers/scripts/round.py`.
  - `worker_brief`: `harness/workers/scripts/round.py`.
  - `next_step_issues` and `reconcile`: `harness/farm/spec.py`.
  - `admit`: `scripts/investigate.py`, as a subprocess.

  None of these callers reads a replacement hold or a `replaces` field, so
  none of them changes because of items 1 and 2. A caller changes only
  where items 3 to 6 say so. No row holds a `replaces` field (above), so `load`
  and the functions item 2 changes return the same results as today. The
  two admitted Specs with `## Replaces` pass `replaces()` today, so `load`
  raises no error for them today and raises none once that check is gone. `admit` and
  `execution_header` behave differently only for a Spec holding a
  `## Replaces` heading, as item 1 states. `harness/workers/scripts/_common.py`
  calls nothing in `todo_v3`.
- The only test that names any of the code removed below is the stub in
  `harness/workers/scripts/tests/test_guards.py` (item 6).
  `tests/test_row_replacement.py` was already deleted and is recorded in
  `tests/DELETED.jsonl`.

### Finished

`## Replaces` is no longer a Spec section anything reads or asks for.
`todo_v3.py admit` and `/adopt` neither require nor act on it. No row is
held, closed or asked about as replaced. The controller has no replacement
pass, and the investigate agent's Spec rules no longer mention it. In a Spec,
a `## Replaces` heading is now ordinary text, like any other heading that no
command reads. The old version is removed as follows:

1. **`scripts/todo_v3.py`, the section and the row field.** `replaces()`,
   `replaces_field()` and `check_replaces()` are removed. `read_spec`,
   `validate --spec`, `admit` and readmission no longer read `## Replaces`.
   Readmission no longer compares the row's `replaces` field with the
   Spec's section, or rewrites that field. Whether a readmitted Spec has
   changed is judged from its text, as it is today, so an edit under a
   `## Replaces` heading counts like an edit under any other heading.
   `admit` no longer refuses a Spec over the row its `## Replaces` names,
   and writes no `replaces` field. `replaces` is removed from
   `OPTIONAL_FIELDS`, and the `replaces` check in `validate_rows` is
   removed with it. A row record that still holds `replaces` is then
   refused as an extra field, like any other field `validate_rows` does
   not know. `"Replaces"` is removed from the authored headings in
   `execution_header`, so a reply whose only heading is `## Replaces` gets a
   supplied Scope like any other reply without an authored heading.
2. **`scripts/todo_v3.py`, the holds and the closing.** `replacements()`,
   `replacement_inputs()`, `replacement_answer()`, `replacement_holds()`
   and `close_replaced_rows()` are removed. `ready_rows`, `contract_for`,
   `worker_brief`, `lane_next_steps`, `next_step_issues`, `validate_lane`,
   `reconcile` and `admit` compute no replacement hold.
   `direct_next_steps`, `next_steps`, `carried_rows`, `held_rows` and
   `holding_lanes` lose their `replaced` parameter. They decide which rows
   are carried and held the way they do today when no replacement hold
   exists. `reconcile` changes no row as replaced. It changes only the rows
   it changes today apart from `close_replaced_rows`.
3. **`harness/farm/controller.py`.** `replacement_questions()` and its call
   at the end of `pass_once` are removed, together with the comment above
   that call. No code writes or reads `replacement_pair` evidence any
   more. `escalate` loses its `replacement_pair` branch: both the
   lookup that reuses an item of the same pair and attempt, and the
   `["replacement", pair, attempt]` identity key. Every item is identified
   by its rows, lane, condition and Spec blob, as non-replacement items are
   today.
4. **`harness/farm/integrate.py`.** The check that refuses to land a row
   `replacement_holds` returns ("held by its replacement"), and its comment,
   are removed. The docstring of `require_local_lane` no longer names the
   replacement hold.
5. **`scripts/investigate.py`.** The SPEC_RULES paragraph beginning "When
   the owner says the work replaces an existing row, the Spec has
   `## Replaces`" is removed. The comment above SPEC_RULES no longer says
   that `scripts/todo_v3.py` enforces the form of `## Replaces`. The
   SPEC_RULES rule that a Spec replacing existing code, text or behaviour
   names its removal is unrelated to this section and stays.
6. **`harness/workers/scripts/tests/test_guards.py`.** The line that stubs
   `driver.replacement_questions` and the comment above it are removed,
   because the method they stub no longer exists.

No `.md` file outside `docs/decisions/`, `docs/specs/` and `_dev/`
describes `## Replaces` or row replacement. A search of the tracked
Markdown at `72ba8c6c6` found none, so no such file is rewritten. The Spec
template `scripts/investigation-spec.md` does not name it either. I also searched
every tracked file outside `docs/` and `_dev/` that is not Markdown for
"Replaces" and "replacement". Row replacement is named in the files of
items 1 to 6: `scripts/todo_v3.py`, `harness/farm/controller.py`,
`harness/farm/integrate.py`, `scripts/investigate.py` and
`harness/workers/scripts/tests/test_guards.py`. Elsewhere it appears only
in records that stay as history:
- lane contracts under `contracts/` and `contracts/lanes.jsonl`, which
  list the path `docs/specs/row-replacement.md`, and in
  `contracts/042628-1.toml` also `tests/test_row_replacement.py`;
- the lines of `tests/DELETED.jsonl` that record the deleted
  `tests/test_row_replacement.py`.

The other matches use the words in other senses. Under `docs/`, outside
`docs/specs/` and `docs/decisions/`, row replacement is named only in
records this work leaves as they are:
- the state records of idea row `t-ah-20261117-163125`, already `dropped`
  with the reason "Merged into t-ah-20261117-163145", and of
  `t-ah-20261117-163145`, the idea row this work is adopted into;
- the failure records `f-ah-20261117-161653` and `f-ah-20261117-162345`,
  which row `t-ah-20261117-163145` holds in its `failures` field;
- human-input records under `docs/human-input.jsonl` and
  `docs/human-input/`;
- one lane record under `docs/lanes/opened/`.

## Preconditions

- The owner chose, on 2026-11-17, about the Spec section `## Replaces` and
  the row replacement it drives: 「廃止する」. Idea row
  `t-ah-20261117-163145` records these words in its summary.
- The owner chose, on 2026-11-26, when asked whether this work links the
  retirement to `d-ah-20261107-042628` with a `supersedes` relation: "No
  ledger write".
- The owner chose, on 2026-11-26, when asked whether this work adds
  regression tests: "No new tests".
- The owner chose, on 2026-11-26, when asked who covers a row with a
  `replaces` field reaching main before this work lands: "Accept, no
  check".

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Non-goals

- No rule takes the place of `## Replaces`. SPEC_RULES gains no rule about
  new work that overlaps an existing row, and `todo_v3.py merge` and
  `todo_v3.py drop` are not changed.
- No decision unit or relation is written beyond the unit `/adopt` writes
  for this Spec. `d-ah-20261107-042628` gains no `supersedes` relation, now
  or as later work.
- `replaces` is not kept as a tolerated or reserved field name, and
  admitting a Spec with `## Replaces` is not frozen while the lane runs.
- The work adds no test. Its only test change is the removal in item 6.
- The lane does not handle a row record with a `replaces` field, or an
  item with `replacement_pair` evidence, that reaches main before it lands.
  No one checks main for such a row before the merge, whether the row is
  landed by the owner or as a yolo row.
- How `controller.py`, `harness/farm/spec.py` and
  `harness/farm/integrate.py` load `todo_v3` does not change.
- `admit` and `validate` do not refuse or warn about a Spec that still holds
  a `## Replaces` heading.
- The admitted Specs that describe or use `## Replaces` stay as they were
  adopted: `docs/specs/row-replacement.md`, `docs/specs/todo-v3.md`,
  `docs/specs/spec-writing.md`, `docs/specs/discard-words.md`,
  `docs/specs/work-placement.md`, `docs/specs/code-audit.md`,
  `docs/specs/agent-whoami.md` and `docs/specs/cross-platform-mac-linux.md`.
- No row's status, dependencies or reason changes, and no human-input item
  is written or closed.

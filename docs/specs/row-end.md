# A row's work ends with the row, and its material leaves however local main advanced

## Scope

The owner's words, 2026-11-13: 「lane を閉じても、行が open のまま残ること
  - git pull で main を進めても、後片付けが動かないこと を原因調査し解決したい.」
Asked what an abandoned lane's row should become, the owner answered:
「このケースは本来起こり得なかったことで,考える必要はない。起こった原因がおこらないような設計にするべきだ」.
An earlier owner word, kept in `docs/specs/controller.md`:
「私がlaneを止めることは絶対にないと思っていい」.
Git cannot refuse a fast-forward before it has rewritten the checkout (the
`reference-transaction` hook aborts only the ref update that follows), so
local main may be advanced by a hand-run `git pull`, by
`scripts/open_session.py close` or by the farm. On learning this, the owner
chose that this work removes an ended row's material from the main last
handled, however local main advanced, and that restricting the main
session to the owner's slash commands is separate work.

Completion condition, observed on agent-harness:

- After a lane is closed, its row does not stay `open` with the controller
  opening a new lane for it. The two closes that hand the row to a fresh
  lane by design are outside this: a readmission (`scripts/todo_v3.py
  admit` of a Spec its row already holds, which closes the lane with
  `--readmit`) and a CONTINUE reconciliation (`scripts/todo_v3.py
  reconcile`), which leave the row `open` so the next lane takes it.
- After a row's ending reaches the main checkout by `git pull` (a merged
  PR), the row's material, an open lane of that row included, is removed by
  the next controller pass, without anyone running
  `harness/farm/row_material.py remove` by hand.

Finished:

1. **A lane of an unfinished row is not closed by hand.** In a repository
   configured by `.agent-harness.json`, `harness/farm/close_lane.py LANE`
   run as a plain close, with `--abandon` or with `--keep-branch`, with or
   without `--check-only`, refuses a lane whose open record names a row
   whose current status in the main checkout is neither `done` nor
   `dropped`. It refuses before abandoning, removing or writing anything,
   and the refusal names the route that ends that row's work: the drop
   command of item 2, which closes the row's open lane itself
   (`docs/specs/work-placement.md` item 3). A configured repository lands
   only by PR (`scripts/repo_policy.py` accepts no other `landing_mode`),
   so the farm closes its lanes only by routes this does not refuse:
   `--after-merge` for a merged PR, a CONTINUE outcome's included,
   `--readmit` and `--row-ended`. A repository without
   `.agent-harness.json`, whose local landing closes the landed lane with a
   plain close (`integrate.close_landed`), is unchanged.
2. **A drop is written where the controller and the removal see it.** In a
   repository configured by `.agent-harness.json`, `scripts/todo_v3.py drop`
   whose root (`--root`, by default the working directory) is any checkout
   other than that repository's main checkout refuses and writes nothing.
   This refusal and that of item 1 name the drop command in full, as it
   runs for any configured repository, whose tree need not hold
   `scripts/todo_v3.py`: `python3 HOME/scripts/todo_v3.py drop --root MAIN
   --row ROW --owner-words WORDS`, with HOME the agent-harness checkout the
   refusing tool runs from and MAIN that repository's main checkout. Run
   with the main checkout as its root, `drop` is unchanged: its state
   record is in the main checkout at once, `ready_rows` no longer offers
   the row, and the row's material, its open lane included, is removed at
   once; the session's records PR carries the record to main as before.
3. **What local main received is handled from the head last handled, not
   from the head before this call's fast-forward.**
   `harness/farm/integrate.py` `follow_remote` keeps, in
   `_dev/farm/controller/main-followed`, the commit it last brought local
   main to. On each call it takes as its base the commit that file names,
   or, when there is no such file, local main's head before its
   fast-forward as today. From that base to the fetched main it computes
   both the lanes whose close records arrived (`closed_by`) and the rows
   whose ending records arrived (`row_material.ended_between`), so commits
   that reached local main by `git pull`, by `scripts/open_session.py
   close` or by any other fast-forward the `reference-transaction` hook
   allows are handled by the next call as if that call had made the
   fast-forward. After its removals it writes the fetched main's commit to
   that file. Every caller of `follow_remote` (the controller's pass,
   `finish_merged`, `scripts/land_records.py`) gets this. Rows that ended
   before this lands are still not traced back
   (`docs/specs/work-placement.md` item 4).
Relevant files: `harness/farm/close_lane.py`, `scripts/todo_v3.py`,
`harness/farm/integrate.py`, `harness/farm/row_material.py`.

## Non-goals

- Refusing a hand-run move of local main, and restricting which commands
  the main session runs; the latter is separate work.
- How the standing repair row of `docs/specs/cross-platform-mac-linux.md`
  closes its lanes: that row and its Spec
  (`docs/specs/cross-platform-main-repair.md`) do not exist yet, and the
  work that creates them decides it.
- Starting a controller pass on a `git pull`; the removal waits for the
  next pass, whatever starts it.

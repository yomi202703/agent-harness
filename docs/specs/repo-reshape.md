# The failure rule lets the markdown failure records of TDF, MSprimary and ivy go

This work is complete when `harness/global/reference/governance-failures.md`
lets the markdown failure records of TDF, MSprimary and ivy go, as Scope
item 1 states. The owner chose on 2026-11-26, in this investigation, that the
work is complete when the rule is rewritten, and that each repository's new
shape is the completion of its own Follow-up.

A repository holds the new shape when:
- its main branch's `.gitignore` begins with the common block, byte for byte
  the `harness/global/gitignore.common` of agent-harness main when its
  Follow-up is done (eight lines at cfb52e166), holds that block once, and
  holds below it no copy of an earlier block, a copy being all of the lines
  of an earlier version of `gitignore.common` in agent-harness main's history
  in their order (today the five lines of 62d123670); a single line a
  repository appends for itself is no copy;
- `.secrets/` exists in its main checkout (`~/Projects/TDF`,
  `~/Projects/MSprimary`, `~/Projects/ivy`) and git ignores it there;
- no markdown failure record remains under `docs/failures/` on its main;
- for ivy, its one row lives under `docs/rows/` on ivy's main;
- `scripts/check_repo_shape.py` run on its main checkout reports nothing
  about these.

The shape check reports a `.gitignore` that does not begin with the
current block and a drawn entry, `.secrets/` among them, that is missing or
not ignored. It does not report a copy of an earlier block below the head, a
markdown record under `docs/failures/` (it reported none of TDF's 214 on
2026-11-28) or where ivy's row lives. Those three conditions are read from
main's tree (`git show main:.gitignore`, `git ls-tree -r --name-only main
-- docs/failures/ docs/rows/`) when each Follow-up is done (owner,
2026-11-27, in this investigation: a main-tree read for what the shape check
does not report).

The lane reaches none of these conditions. An agent-harness lane works only
in its own worktree: "Work and commit only in your assigned worktree; do not
push, merge or rebase, and do not touch any other worktree"
(`WRITER_PROTOCOL`, `harness/workers/scripts/_common.py`). The lane replaces
the rule that stops the deletions today with one that allows them; each
repository is then a
Follow-up, and MSprimary has a second for the records
`deleg/labelfind-20261106002825` adds. This follows the owner's words of
2026-11-25 (「setupってこのtdf, msp, ivyとか別々にそれぞれ対応した方が良い気がするんだよな。汎用化し切る必要はない」)
and the route the owner chose on 2026-11-26, in this investigation.

What the repositories and the rule hold (read 2026-11-26 to 2026-11-28):

- TDF (`~/Projects/TDF`, Bitbucket `concierge_tarou/lab_tdf_agent`) tracks
  214 markdown failure records under `docs/failures/`, MSprimary
  (`~/Projects/MSprimary`, Bitbucket `concierge_tarou/lab_primarylife`) 91
  and ivy (`~/Projects/ivy`, GitHub `yomi202703/ivy`) 50, each named
  `f-ah-YYYYMMDD-HHMMSS.md`. MSprimary's main also tracks three JSON records
  under `docs/failures/records/`; TDF and ivy track none there. Each main
  checkout has that one remote.
- `governance-failures.md` says "Markdown records in other repositories
  remain append-only." and "`scripts/check_failure_records.py` checks every
  form and its staged changes." The checker refuses a staged deletion of a
  markdown record only where `docs/failures/` holds no `records/`; beside a
  `records/` store it reads only that store (`record_store`, `staged_store`):
  in a clone of MSprimary main with its 91 deletions staged it printed
  `FAILURES-OK 3`. It runs as a check only in agent-harness's
  `scripts/check.py`; elsewhere only `new_decision.py failure` runs it, on a
  copy, to validate the record it writes. No hook, check or CI of TDF,
  MSprimary or ivy reads a failure record. TDF's draft explainer build
  `_dev/intro/aws/build_sources.py`, run by hand only, quotes five of TDF's
  records and stops with `FileNotFoundError` once they are gone.
- MSprimary's local branch `deleg/labelfind-20261106002825` is the only
  branch that adds markdown records main has never held: since its merge
  base it adds 34 and changes none of main's. MSprimary's investigation `bandread-land` is landing that
  branch (row t-ah-20261127-010535 on MSprimary's main, `idea` on
  2026-11-27). Besides those, the deleg branch and MSprimary's
  `chore/repo-shape-20261111` hold f-ah-20261103-151817, which main deleted
  on 2026-11-13 (db1e86f). Every other branch's markdown records, in all
  three repositories, are on main unchanged. On 2026-11-28, after a fetch,
  every head on the three remotes (27 on TDF's, 11 on MSprimary's, 1 on
  ivy's, from `git ls-remote --heads`) was compared with its merge base
  with main: none modifies or deletes a markdown record, and the one that
  adds one, TDF's `records/failure-todo-jsonl`, adds
  f-ah-20261116-161303 as main holds it.
- `governance-failures.md` has no rendered copy (`scripts/render_harness.py`
  renders only `harness/global/CLAUDE.md`). In a copy of agent-harness main
  with the sentence replaced by one naming the three repositories by their
  Bitbucket and GitHub names as Scope item 1 does and citing
  d-ah-20261126-183926 with its `show` command,
  `scripts/check_doc_pointers.py` and `scripts/check_doc_roles.py` printed
  `DOC-POINTERS-OK` and `ROLES-OK`, and the commit passed the hooks of
  agent-harness's main checkout (`scripts/git-hooks`), whose leak pre-commit
  refused a probe file holding the global leak denylist's entry in the same
  clone, "ERROR: private content detected (1 hits)" (2026-11-28). Those names
  are already in tracked files of agent-harness main, among them
  `docs/specs/bitbucket-landing.md` and
  `docs/failures/records/f-ah-20261116-145326.json`. In a second clone on
  2026-11-28, with both sentences replaced by text carrying every bullet of
  Scope item 1 (both decision ids, the `show` command, the `git -C … log
  --full-history` command, the three checkout paths and remote names) and
  the checker sentence, the two doc checks printed the same, and the commit
  passed the same hooks.
- The owner's deletion choice of 2026-11-25 is recorded through
  d-ah-20261126-183926: `git log --grep='^Admit
  docs/specs/new-repo-shape.md as t-ah-20261124-185150'` names one commit,
  4437fd337, which adds only that unit. Without `--root`, `new_decision.py
  show` reads the ledger of the repository it is run in, and no ledger of
  TDF, MSprimary or ivy holds that id. The global layer is this machine's
  (`~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` link into agent-harness's
  main checkout, its `AGENTS.md`), and `governance-failures.md` already
  names agent-harness's tools by five `~/harness/agent-harness` paths.
  Run from each of the three main
  checkouts on 2026-11-27, `python3
  ~/harness/agent-harness/scripts/new_decision.py show d-ah-20261126-183926
  --root ~/harness/agent-harness/docs/decisions` printed the unit and
  exited 0.
- Of the tracked files of every repository on this machine under
  `~/Projects/` and `~/harness/`, only agent-harness's own (its main
  checkout and its worktrees) run `check_failure_records.py`, from
  `scripts/check.py`; elsewhere it is named only inside failure records
  (2026-11-27). The shared `scripts/git-hooks/pre-commit` runs
  agent-harness's validators only where `harness/global/CLAUDE.md` exists.
  The owner's `git-hooks` Spec (row t-ah-20261127-120906, in investigation)
  removes every git hook and names `check_failure_records.py` nowhere, so
  whichever lands first, it runs the checker in no other repository.
- TDF's history was rewritten once before (`archive/main-before-cutover`,
  af932de). The Bitbucket branch restrictions of TDF and MSprimary hold a
  `force` and a `delete` restriction on the branching model's development
  branch, `main` in both (`/branch-restrictions`, read with the farm's
  credential on 2026-11-28). ivy's GitHub repository is private on a
  plan that offers no branch protection: the protection and rulesets APIs
  answer 403 "Upgrade to GitHub Pro or make this repository public", so
  nothing on GitHub stops a force-push to ivy's main.
- Setup as it is replaces no earlier common block, deletes no failure record
  and migrates no row. Adoption writes each Follow-up as an `after` row in
  agent-harness's queue (`docs/specs/followups.md`); no part of one is
  deliverable by an agent-harness lane. The owner chose on 2026-11-26, in
  this investigation, that after landing the main session does each
  repository by PR and a setup rerun ("After landing, the main session does
  each repository by PR: replaces the earlier block at the head, git rm's
  the markdown failures, moves ivy's row, then reruns today's setup."), so
  no lane carries a Follow-up. On 2026-11-27, in this investigation, the
  owner changed one step of that route for ivy: its row is written last,
  after setup, not in the PR, because an idea row lands only once setup's
  `.agent-harness.json` is on ivy's main. Each Follow-up's own row in
  agent-harness's queue becomes an `idea` row once this
  Spec's row is done (`reconcile`, `scripts/todo_v3.py`), is taken up only
  through the owner's `/investigate NAME`, and, since no lane lands its
  work, ends by `todo_v3.py drop --row ID --reason TEXT`, which an
  unfinished row accepts in the main checkout (`unfinished_row`). `done`
  is written only by the reconcile of a lane's landed work ("done is
  written only by post-landing reconciliation", `update`,
  `scripts/todo_v3.py`), so no Follow-up row can be `done`. The owner
  chose on 2026-11-27, in this investigation, that each Follow-up row ends
  by that drop with a reason naming the PRs that did its work, the shape
  check's result and what the main-tree read showed, which tells a
  finished reshape from abandoned work.

## Scope

1. **The failure rule lets the markdown failure records of TDF, MSprimary
   and ivy go.** In `harness/global/reference/governance-failures.md` the
   sentence "Markdown records in other repositories remain append-only." is
   replaced. The new text says what the bullets below say; their
   parentheticals naming the owner and a date are this Spec's provenance,
   not words of the rule, which cites the two decisions instead and is
   written in English:
   - The markdown failure records of TDF (Bitbucket
     `concierge_tarou/lab_tdf_agent`), MSprimary (Bitbucket
     `concierge_tarou/lab_primarylife`) and ivy (GitHub `yomi202703/ivy`)
     may be deleted rather than migrated (owner, 2026-11-25: 「これ全部削除でいいや。」,
     then 「A」; the owner chose on 2026-11-27, in this investigation, that
     the rule names the three).
   - It cites decision d-ah-20261126-183926, which records that choice, and
     the decision that adopts `docs/specs/repo-reshape.md`, which records the
     owner's later choices about these deletions. The adoption unit is the
     one file under `docs/decisions/units/` that the commit whose subject
     begins "Admit docs/specs/repo-reshape.md as" adds (`admit`,
     `scripts/todo_v3.py`). For each it gives the command that reads it from
     any repository:
     `python3 ~/harness/agent-harness/scripts/new_decision.py show <id> --root ~/harness/agent-harness/docs/decisions`
     (owner, 2026-11-27, in this investigation).
   - Before its deletion, no such record is edited.
   - Each is deleted only once it is on main, in a commit that is not a
     merge, made after it, so main's history holds the record before its
     deletion (owner, 2026-11-27, in this investigation). A record that a
     branch merged later brings back to main is deleted again the same way
     (owner, 2026-11-28, in this investigation).
   - A deleted record is read at the parent of a commit that deleted it,
     which `git -C <checkout> log --full-history --diff-filter=D
     <remote>/main -- docs/failures/<id>.md` names, run on the main
     checkout of TDF (`~/Projects/TDF`, remote `bitbucket`), MSprimary
     (`~/Projects/MSprimary`, remote `bitbucket`) and ivy
     (`~/Projects/ivy`, remote `origin`) in turn; no id is a record of two
     of them. That command changes nothing and reads main as last fetched
     in that checkout; a `git -C <checkout> fetch` first brings in later
     deletions. To find a deleted record by its content, `git -C
     <checkout> log --full-history --diff-filter=D --name-only
     <remote>/main -- 'docs/failures/*.md'` lists each deleting commit with
     the records it deleted, and `git -C <checkout> grep PATTERN
     <commit>^ -- 'docs/failures/*.md'` searches them as they were before
     that commit (owner, 2026-11-28, in this investigation; both named
     db1e86f and searched its parent in MSprimary's main checkout on
     2026-11-28). The command may name more than one such commit, and the
     parent of each one it names holds a version of the record.
   - Those repositories file from then on as
     `docs/failures/records/<id>.json`, as every repository does.
   - Markdown records in every other repository remain append-only.

   Background for the worker, not words of the rule: with the record's own
   path given, git reports the deletion even in a commit that also adds a
   similar file (in a scratch repository on 2026-11-28, a commit moving a
   record to another name was named by that command with and without
   `--no-renames`). Without `--full-history`, git follows only the parent a
   merge matches, so once a merge has brought a deleted record back, the
   deletion before that merge is not named: in a scratch repository on
   2026-11-28 where main deleted a record, merged a branch that re-added
   another version and deleted it again, the command without the flag named
   only the second deletion, and with it named both, the first one's parent
   holding main's version. Without a revision `git log` reads `HEAD`,
   which in a lane worktree or a branch that forked before the deletion
   holds no deleting commit, so the rule names the fetched remote main. The
   three main checkouts are full clones (`git rev-parse
   --is-shallow-repository` printed `false`), and in MSprimary's that
   command named db1e86f for f-ah-20261103-151817, which main deleted on
   2026-11-13 (2026-11-28). The deleted records are kept by each remote's
   main history, as the owner chose (history alone); the checkouts are only
   where the rule reads it. A shallow checkout fetches that history again
   from its remote with `git fetch --unshallow`, and a partial (`--filter`)
   clone holds every commit and fetches a missing file's content from its
   remote when it is read, so the rule
   says nothing about how a checkout is cloned. On 2026-11-28 no failure id was held, on main or in its
   deletions, by two of TDF, MSprimary, ivy and agent-harness, nor by the
   deleg branch and another of them. Of the ids cited outside
   `docs/failures/` on the three mains, each was a record of the citing
   repository but one: MSprimary cites f-ah-20261026-121150, a TDF record,
   and each such citation writes "TDF" beside it. agent-harness's rows
   cite TDF's f-ah-20261118-145355 eleven times naming only the
   investigation (drive-inputs), not the repository, so the rule has the
   reader search all three rather than the citing one. The append-only rule for other repositories holds by
   the rule alone, since the checker refuses such a deletion only when it
   is run, and the checker sentence below says where it runs.

   The new text does not say who deletes: any session may, and a branch
   that touches only records paths, `docs/failures/` among them, lands
   through `scripts/land_records.py` without the owner's merge
   (`RECORD_PREFIXES`; owner, 2026-11-28, in this investigation: no
   restriction). Read from `land_records.py`: it lists the branch's paths
   with `git diff --name-only` against the fetched main, which lists
   deleted paths too, refuses only when one is outside the records
   prefixes, and then pushes and merges through `merge_branch`, so a
   deletion is judged like an addition. It needs `.agent-harness.json`
   (`repo_policy.settings(..., required=True)`), which TDF and MSprimary
   hold and ivy holds once setup has run. Records branches landed this way
   on both Bitbucket repositories, among them TDF #33 and MSprimary #10.
   TDF's remote branch `records/failure-todo-jsonl`, whose
   work main took in as PR #14 under other commits (2ffc6da), still adds
   f-ah-20261116-161303 against its merge base, so merging it after the
   deletion would bring that record back.

   The new text says nothing about rewriting that history: a rewrite is a
   force-push, which the Authority rule of the global `CLAUDE.md` already
   leaves to the owner (d-ah-20261108-070047), in ivy too, whose main no
   GitHub rule protects (owner, 2026-11-27, in this investigation: the
   history alone keeps the deleted records).

   The sentence "`scripts/check_failure_records.py` checks every form and
   its staged changes." is removed. In its place one sentence says that the
   checker checks a failures directory's records and their staged changes,
   reading only the `records/` store where there is one; that it refuses a
   staged deletion of a markdown record only where there is no `records/`;
   and that it runs as a check only in agent-harness's own
   `scripts/check.py`, so it judges no deletion in another repository.

   The worker words the text so that it stays true both before and after
   the deletions have landed, and it names none of this Spec's Follow-ups.
   The checker is not changed.

   The tracked Markdown outside `docs/decisions/`, `docs/specs/` and `_dev/`
   of agent-harness, TDF, MSprimary and ivy, their `AGENTS.md`, `README.md`
   and `docs/decisions/README.md` included, was searched for text describing
   markdown failure records as kept and for text describing
   `check_failure_records.py` or "every form" (2026-11-26 and 2026-11-27).
   The two sentences of this item are the only text describing the old
   version. These stay true and are not changed:
   - the shape tree of `harness/global/CLAUDE.md` and its rendered
     `harness/generated/AGENTS.md` ("records/, one file per failure (older
     trees: markdown)"), since xlsx-jsf (`~/harness/xlsx-jsf`) still tracks
     one markdown record;
   - the docstring of `scripts/check_failure_records.py` ("one with neither
     keeps the markdown form and its append-only gate");
   - ivy's `docs/decisions/README.md`, whose "failure records keep the paths
     they named when written" is about the paths citations name.

## Preconditions

- The new repository shape is on agent-harness main: row
  t-ah-20261124-185150 (`docs/specs/new-repo-shape.md`) is done, landed at
  cfb52e166. Setup writes the common block at the head, creates `.secrets/`
  and `docs/failures/records/`, and `new_decision.py failure` writes
  `docs/failures/records/<id>.json` in every repository.
- The owner's choices:
  - The markdown failure records of TDF, MSprimary and ivy are deleted
    rather than migrated (2026-11-25), recorded in agent-harness's ledger
    through d-ah-20261126-183926.
  - The three repositories' rule change is designed in this one
    investigation, repo-reshape, rather than in one per repository
    (2026-11-26: 「merge OK」). Each repository is then brought into the
    shape on its own after this lands, with no change to `setup_repo.py`
    (2026-11-26, in this investigation), and the how of each Follow-up is
    settled in the investigation of its own row.
  - The rule names the three repositories and cites this Spec's adoption
    decision beside d-ah-20261126-183926 (2026-11-27, in this
    investigation).
  - A record is deleted only once it is on main (2026-11-27, in this
    investigation), and again if a later merge brings it back; the rule
    does not restrict who deletes (2026-11-28, in this investigation).
  - This work is complete when the rule is rewritten (2026-11-26, in this
    investigation).
- The Authority decision d-ah-20261108-070047 is in agent-harness's ledger.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Non-goals

- The lane changes no file in TDF, MSprimary or ivy and runs `setup_repo.py`
  on none of them.
- The work does not change `scripts/setup_repo.py`,
  `scripts/check_failure_records.py`, `scripts/check_repo_shape.py`,
  `scripts/records.py`, `scripts/todo_v3.py` or `scripts/new_decision.py`
  (owner, 2026-11-26).
- The work migrates no markdown failure record and discards none.
- The work leaves xlsx-jsf and its markdown failure record as they are.
- The work rewrites no citation of a failure id in the three repositories.
- The work adds no tag or other ref for the deleted records beyond main's
  history (owner, 2026-11-27, in this investigation).
- The work deletes and retires no branch that still carries a record, such
  as TDF's `records/failure-todo-jsonl` or MSprimary's
  `chore/repo-shape-20261111` (owner, 2026-11-28, in this investigation).
- The work rewrites no history in TDF, MSprimary or ivy; a force-push is
  the owner's (d-ah-20261108-070047).
- The lane writes no decision unit and ends no Follow-up row.
- The work adds nothing that watches for a markdown record a later merge
  brings back to main after a Follow-up row has ended (owner, 2026-11-28,
  in this investigation).
- The work leaves `deleg/labelfind-20261106002825` and MSprimary's
  `bandread-land` investigation as they are.
- The work does none of the owner's `git-hooks` Spec (row
  t-ah-20261127-120906).

## Follow-ups

- Bring TDF into the new shape stated at the head of this Spec, by a PR the
  owner merges and a rerun of setup; its draft explainer build under
  `_dev/intro/` is left to fail on the five records it quotes (owner,
  2026-11-27). How is settled in its own investigation.
- Bring MSprimary into the new shape, by a PR the owner merges and a rerun
  of setup, without waiting for `deleg/labelfind-20261106002825`; the PR
  also replaces the global leak denylist's words in its tracked `_dev/plan/`
  files with placeholders, since the leak check refused setup's move of
  them (f-ah-20261127-121049; owner, 2026-11-27). How is settled in its own
  investigation.
- Once the row carrying `bandread-land`'s work (t-ah-20261127-010535) has
  ended in MSprimary's queue, landed or abandoned, bring MSprimary into the
  new shape again, deleting the markdown records that branch brought to
  main (owner, 2026-11-27). How is settled in its own investigation.
- Bring ivy into the new shape, by a PR the owner merges and a rerun of
  setup: the PR deletes the 50 records and `docs/TODO.jsonl` and rewrites
  the lines of `README.md` that call that file the queue to name
  `docs/rows/`, and after setup its one v2 row is written as an idea row
  with `todo_v3.py idea`, its v2 `body` as the summary and `p` 3, its
  `done` not kept (owner, 2026-11-26 and 2026-11-27). How is settled in its
  own investigation.

## Execution notes

- Round 1 replaced the two sentences of Scope item 1 in
  `harness/global/reference/governance-failures.md` (52b523559, 78c98f128);
  the checker, the shape check and the global `CLAUDE.md` are unchanged.
- The head's statement that the shape check reports a `.secrets/` that is
  "not ignored" does not hold: `check_repo_shape.py` reports a drawn entry
  only when it is absent, and tests ignore for `.env` alone, as
  `docs/specs/new-repo-shape.md` chose ("The shape check adds no violation
  for an unignored `.secrets`"). Two scratch repositories holding
  `.secrets/`, one ignoring it and one not, got the same report
  (f-ah-20261128-032529). Whether git ignores `.secrets/` in a main
  checkout is read with `git -C <checkout> check-ignore -q .secrets/probe`.

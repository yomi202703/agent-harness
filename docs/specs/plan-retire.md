# The plan drafts directory is retired in every repository; what it held moves into the frozen drafts archive

## Scope

### The owner's words (verbatim)

- 2026-11-12 (idea row t-ah-20261112-185828):
  「あそういや_dev/planってもう全廃止でいいと思うんだよね。たまにまだ使っているrepoがあるけど。引用とかしているやつは仕方ないからarchiveに入れるべきかもしれないが」
  「いや/dev/specに一本化する、って感じだね。investigateの」
- 2026-11-13: 「どちらもやりましょう」
- 2026-11-13, answering whether an entry no tracked file cites is deleted
  or archived too; whether this covers agent-harness only or every
  repository through the shape check and `setup_repo.py`; whether living
  documents that name a `_dev/plan/` path are rewritten; whether a new
  file under `_dev/plan/` is refused by a check; and what 「investigateの」
  meant: 「1b 2b 3c 4b 5関係ない」 (everything is archived, cited or not;
  every repository, the shape check reporting `_dev/plan/` and
  `setup_repo.py --root` moving it; no document is rewritten to the new
  path, a reader finds `_dev/plan/X` at `_dev/archive/plan/X`; no check refusing new files
  beyond that; 「investigateの」 adds nothing to this Spec).
- 2026-11-13, answering whether this work runs `setup_repo.py --all` so
  every repository's `_dev/plan/` is moved, or only changes the tools, and
  whether `docs/specs/work-placement.md` item 5 and its non-goal are brought
  in line with this retirement: 「2a 3a」 (this work runs `--all`; the
  commits in the other repositories are made there; work-placement is
  updated).
- 2026-11-13, told that `--all` also creates every drawn entry a tree
  lacks (vault 23, lab_akatsuki_pipeline 20, xlsx-jsf 14, ivy 11,
  MSprimary 3), asked whether that is in this work, a move-only path is
  used instead, or nothing outside agent-harness is moved: 「a」 (`--all`
  runs as it is, creating those entries too).
- 2026-11-13, answering whether the main session runs `--all` once the
  merged move has been followed or the owner runs it, and, told that
  `--all` also creates 3 entries in `~/Projects/sonylife/demo` and 23 in
  `~/Projects/sonylife/mcp_v2`, whether it still runs as it is or only
  `--root` runs in the five repositories holding `_dev/plan/`: 「1a 2a」
  (the main session runs it and reports; `--all` runs as it is).

### Now

- `docs/specs/work-placement.md` item 5 makes `docs/specs/` the place for
  designs in every repository: the global repository shape and
  `scripts/check_repo_shape.py` `REQUIRED` no longer name `_dev/plan/`, and
  `scripts/setup_repo.py` no longer creates it. Item 5 keeps what
  `_dev/plan/` holds where it is, and its non-goals leave the tools that
  read it alone. `scripts/check_repo_shape.py` reports nothing about a
  `_dev/plan/` that exists. Item 5 landed on 2026-11-11 (b06a89a41), after
  the last file was added to `_dev/plan/` anywhere (2026-11-06), and since
  then a new decision citing a `_dev/` path is refused; nothing in the tree
  creates `_dev/plan/` or tells an agent to write there.
- `scripts/check_repo_shape.py` refuses a staged change that modifies,
  deletes or renames a file already under `_dev/archive/`; adding one is
  allowed.
- `scripts/setup_repo.py --root PATH` creates every missing drawn entry,
  keeps every existing file and stages nothing; `--all` does the same for
  every git repository under `~/Projects` and `~/harness` and prints each
  tree's remaining shape violations.
- Repositories on this machine tracking `_dev/plan/`, with the files
  tracked there:

  | repository | files | last commit there |
  | --- | --- | --- |
  | agent-harness | 806 in 72 entries | 2026-11-06 |
  | MSprimary | 43 | 2026-11-06 |
  | TDF (its worktrees under `~/Projects` share it) | 14 | 2026-11-06 |
  | lab_akatsuki_pipeline | 5 | 2026-07-31 |
  | xlsx-jsf | 3 | 2026-07-30 |
  | vault | 2 | 2026-08-09 |

  agent-harness's `_dev/archive/plan/` already holds 32 files; no other
  repository has `_dev/archive/plan/`, and no entry name collides.
- Code in agent-harness that reads `_dev/plan/`:
  - `scripts/check_plan_citations.py` reads only `_dev/plan/*.md` that
    have a companion directory, and today reports `0 cited`;
    `scripts/check.py` runs it.
  - `scripts/check_test_evidence.py` `RESET_SPEC =
    "_dev/plan/evidence-driven-review-spec.md"`: that file's presence turns
    on this repository's adopted reset; where it is absent the original
    check holds.

### Finished behaviour

1. **`scripts/check_repo_shape.py` reports a repository whose working
   tree has a `_dev/plan/` directory**, one violation per tree naming the
   directory and saying that `setup_repo.py --root` moves it to
   `_dev/archive/plan/`. Its docstring states the retirement in place of
   "what a `_dev/plan/` already holds stays where it is".
2. **`scripts/setup_repo.py --root PATH` moves every entry under
   `_dev/plan/` to the same name under `_dev/archive/plan/`**, with its
   whole subtree, whether or not anything cites it, and removes the empty
   `_dev/plan/`. It stages nothing, as for the rest of setup; `--all` does
   the same in every repository it sets up.
3. **No repository `setup_repo.py --all` sets up holds `_dev/plan/` when
   this work is done.** Those are the git repositories under `~/Projects`
   and `~/harness`, worktrees and clones nested inside a repository
   excluded (`docs/specs/setup-command.md`): on 2026-11-13 the nine
   `~/Projects/{ivy,TDF,MSprimary,lab_akatsuki_pipeline,vault}`,
   `~/Projects/sonylife/{demo,mcp_v2}` and
   `~/harness/{agent-harness,xlsx-jsf}`. In agent-harness the move is
   committed by this work, so the shape check holds there. `--all` runs
   once, after that commit has reached agent-harness's local main and its
   main checkout has followed it, so the main checkout no longer holds
   `_dev/plan/` when `--all` visits it; the main session runs it then and
   reports what it printed. It moves
   `_dev/plan/` in MSprimary, TDF, lab_akatsuki_pipeline, xlsx-jsf and
   vault on disk, unstaged, and creates every drawn entry a repository it
   sets up lacks, as `--all` does today (on 2026-11-13: vault 23,
   sonylife/mcp_v2 23, lab_akatsuki_pipeline 20, xlsx-jsf 14, ivy 11,
   MSprimary 3, sonylife/demo 3, TDF and agent-harness none). What it
   changes in each of those repositories is committed there, not by this
   work.
4. **The reset of `scripts/check_test_evidence.py` stays on in
   agent-harness:** `RESET_SPEC` names
   `_dev/archive/plan/evidence-driven-review-spec.md`.
5. **`scripts/check_plan_citations.py` is removed** with its entry in
   `scripts/check.py`, since `_dev/plan/` no longer holds a plan.
6. **`docs/specs/work-placement.md` states the retirement.** Item 5's
   last sentence, that what `_dev/plan/` already holds stays where it is,
   says instead that `setup_repo.py` moves it to `_dev/archive/plan/`
   (`docs/specs/plan-retire.md`). The non-goal "Moving or removing what
   `_dev/plan/` already holds, and changing the tools that read it" is
   removed whole: this Spec moves the contents and changes the tools, and
   the `scripts/todo_v3.py` exclusion it names no longer exists
   (`todo_v3.py` names no `_dev/plan/`).

## Non-goals

- Rewriting any file that names a `_dev/plan/` path to the new one:
  decision units, relations, row and failure records, Specs, contracts,
  READMEs and code comments (such as `harness/workers/scripts/pin_check.py`
  and `harness/global/reference/governance-failures.md`) keep the old
  path; the file a citation of `_dev/plan/X` names is at
  `_dev/archive/plan/X` in the same repository, whether the citation is
  written relative or absolute.
- Committing in the other repositories.
- Worktrees and the clones under `_dev/explore/`, which `--all` does not
  visit; whatever `_dev/plan/` they hold stays as it is.

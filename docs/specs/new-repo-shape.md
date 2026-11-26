# A new repository's shape: a place for credential files, one file per record

## Scope

A repository that `scripts/setup_repo.py --root PATH --hosting local|github|bitbucket`
sets up has a named, ignored place for credential files at its root. It
starts in the one-file-per-record form that agent-harness uses for rows,
lanes and failures. TDF and MSprimary already keep their rows that way, and
still keep their failures as markdown. `.env`, `data/` and `.secrets/` are ignored entries, and they stay
local to the checkout that made them. A linked worktree passes the shape
check without them, and a fresh clone lacks them until they are created
there, as `.env` and `data/` already are. The record directories
`docs/rows/`, `docs/lanes/opened/` and `docs/failures/records/` are empty
in a new repository, so git holds none of them, nor `docs/failures/`.
`contracts/`, which no longer holds `contracts/lanes.jsonl`, is empty too
until a lane's TOML is committed; `docs/` keeps `docs/sources.md` and
`docs/decisions/README.md`. A lane worktree or a clone lacks them, and the
shape check reports `docs/rows/`, `docs/lanes/opened/`, `docs/failures/`
and `contracts/` missing there until a file in each is committed. It
already reports `docs/decisions/relations/`, `docs/specs/`, `_dev/` and
`_dev/archive/` missing in a linked worktree of a repository set up today
(scratch repository, 2026-11-25). A new repository's common check
(`.agent-harness-check`, which setup writes as a `pytest` run of
`tests/`) does not run the shape check, so a lane is not stopped by it. `REQUIRED` keeps `docs/failures/` and does
not gain `docs/failures/records/`, so a repository whose failures are
still markdown or `failures.jsonl` satisfies it as it does today.

Why, from what the investigation found on 2026-11-24 (agent-harness
4c57d9695, scratch repositories set up with `--hosting local`):

- The shape names only `.env` for secrets, and `harness/global/gitignore.common`
  holds `/.env` but no `/.secrets/`. A test Postgres connection note sat in
  TDF's `data/raw/20261019/` and was about to go to the shared Drive and a
  ZIP. TDF's handoff ZIP packs `data/` but excludes `.env` and `.secrets/`
  (TDF `README.md`), so a credential file in `.secrets/` stays out of it.
  The owner, 2026-11-18: 「.secretをglobalmdに追加した方が良いかもな？」,
  then 「OK」.
- Setup writes `docs/TODO.jsonl` and `contracts/lanes.jsonl`, which
  `todo_v3.py` and `records.py` no longer read ("`docs/TODO.jsonl` is read
  by no tool", `scripts/todo_v3.py`; "Nothing reads them but migrate",
  `scripts/records.py`).
- `new_decision.py`'s missing-namespace error suggests `--prefix d-ah-`
  for every kind, and the failure command refuses that prefix
  (f-ah-20261117-124933).
- `scripts/new_todo.py add` writes a new `docs/TODO.jsonl` in a tree that
  holds none, `docs/rows/` or not, so the v2 scripts could bring the old
  file back into a new repository. The owner, 2026-11-25: 「過去に作った
  legacyスクリプトは先に掃除した方が良さそうだな」, then 「ここでやってよくね？」.

Finished:

1. **Credential files go in `.secrets/`.** The shape tree of
   `harness/global/CLAUDE.md` draws `.secrets/` beside `.env`:
   - `.env` is annotated as KEY=value environment variables, gitignored, never committed.
   - `.secrets/` is annotated as credential files such as keys, JSON and connection
     notes, gitignored, never committed.

   `harness/generated/AGENTS.md` is rendered from it by
   `scripts/render_harness.py`. `harness/global/gitignore.common` gains
   `/.secrets`, which, like `/.env`, matches the root entry only, whether it
   is a directory, a file or a symlink. It also gains `/.env.*` followed by
   `!/.env.example`, so a root dotenv variant such as `.env.local`,
   `.env.production` or TDF's untracked `.env.zip` is ignored and
   `.env.example` stays tracked (owner, 2026-11-25). In a scratch
   repository on 2026-11-25 that block ignored `.env`, `.env.local`,
   `.env.production` and `.env.zip`, and not `.env.example`, `.envrc` or
   `sub/.env.local`. No repository on this machine tracks a `.env.*` other
   than `.env.example` (agent-harness, TDF, MSprimary, ivy; 2026-11-25). agent-harness's own `.gitignore`
   starts with the block as changed, and no line below it re-includes
   `.secrets` or a `.env.*` (scratch repository, 2026-11-25). `REQUIRED` in
   `scripts/check_repo_shape.py` gains `.secrets/`, so the shape check
   requires it on disk as it requires the other drawn directories, and a
   linked worktree that lacks it passes when git ignores it there, as
   `missing_entries` decides for every drawn directory today by asking git
   whether a path inside it is ignored (`ignores_contents`). So in a
   linked worktree of TDF, MSprimary or ivy, whose `.gitignore` lacks
   `/.secrets` until their Follow-ups, an absent `.secrets/` is reported
   missing; their common checks (`.agent-harness-check`) do not run the
   shape check, so no lane is stopped by it (2026-11-25). agent-harness's
   main checkout holds no `.secrets/` when this lands, since a lane cannot
   carry an ignored empty directory, and only a shape check run by hand
   there reports it missing: the farm's integration and a local PR's merge
   candidate run `scripts/check.py` in a linked worktree
   (`harness/farm/integrate.py` `run_common_check`), where an absent
   ignored entry passes, and no git hook runs the shape check. Beyond that
   exemption the shape check does not report whether git ignores
   `.secrets/`, since the pre-commit refusal below stops the commit
   whatever the repository's `.gitignore` holds (owner, 2026-11-25). `setup_repo.py` creates it as it creates the other drawn
   directories. The drawn-entry kind check is unchanged: a `.secrets` that
   is a file, such as the dotenv file `act` reads by default, is the wrong
   kind, refused by setup before writing anything and reported by the
   shape check (owner, 2026-11-25), and a symlink is treated as any drawn
   entry's symlink is today. `act` takes `.secrets` as its default secret
   file and exits with "Error loading from .secrets" when it is a
   directory, so every `act` run in a repository holding setup's
   `.secrets/` aborts unless `--secret-file` names another file; no
   repository on this machine runs GitHub Actions and `act` is not
   installed (2026-11-25).

   A repository's `.gitignore` is the common block, the same minimal lines
   in every repository, followed by the blocks that repository appends for
   itself (owner, 2026-11-25: 「とりあえず最小限だけは共通化し同じものにする、
   でそれ以降にappendするブロックがあるという感じの方が良いと思いました。」).
   An appended line that undoes a common-block ignore, such as an
   allow-list `!*/` that re-includes `.secrets`, is that repository's to
   fix. TDF, MSprimary and ivy, whose head blocks are older or absent, are each
   handled in their own Follow-up rather than by a general route (owner,
   2026-11-25: 「setupってこのtdf, msp, ivyとか別々にそれぞれ対応した方が
   良い気がするんだよな。汎用化し切る必要はない」). Setup writes only the
   common block, at the head, and does not edit the lines after it.

   The commit is also stopped, by the common block itself rather than by a
   list of names. `scripts/repo_policy.py pre-commit`, which the common
   hooks run in every repository on this machine, linked worktrees
   included, reads the `harness/global/gitignore.common` of the install it
   runs from, not the repository's `.gitignore`. It reads the block only
   when the index adds a path; when it then cannot read it, it refuses the
   commit, as it already refuses one when the install's leak pre-commit
   hook is missing (`required leak pre-commit hook missing`). A commit that
   adds no path, such as a `git rm --cached` of a committed secret, is not
   refused for an unreadable block. The install is agent-harness's main
   checkout: the global wrappers in
   `~/.local/share/agent-harness/git-hooks-global`, a read-only copy
   holding no Python, run the `scripts/repo_policy.py` they find first in
   `agent-harness.installRoot` (unset on this machine), the repository's
   own common directory's parent, or `~/harness/agent-harness`, and
   `repo_policy.py` reads the block beside itself; the local
   `core.hooksPath` of agent-harness, TDF and MSprimary names the main checkout's
   `scripts/git-hooks` by an absolute path,
   `~/harness/agent-harness/scripts/git-hooks`, which
   agent-harness's own linked worktrees share through its common config,
   so a lane's commit runs the main checkout's hooks and block, not its
   branch's. None of the repositories on the global wrappers
   (agentic-rag-harness, lab_akatsuki_pipeline, vault, xlsx-jsf, ivy)
   holds a `scripts/repo_policy.py` of its own that the wrappers would run
   first, and every `scripts/repo_policy.py` under the home directory, to
   eight levels down, belongs to agent-harness's main checkout or one of
   its linked worktrees, so no separate clone of agent-harness exists
   (2026-11-26). A repository that holds its own `scripts/repo_policy.py`,
   such as a later separate clone of agent-harness, runs that copy and
   its block, which may predate the refusal (Non-goals)
   (owner, 2026-11-26). So the changed block and refusal take
   effect once the main checkout's working tree holds the landed commit,
   with no reinstall, and the wrappers stay as they are (Non-goals). The block
   is read from that working tree, as `repo_policy.py` and the leak-check
   hooks are run from it, not from a committed ref, so a branch checked out
   or an uncommitted edit there changes what every repository refuses
   (owner, 2026-11-26). Both hook
   sets reach it: the global
   `core.hooksPath` (`~/.local/share/agent-harness/git-hooks-global`) and
   the repository-local `core.hooksPath` that agent-harness, TDF and
   MSprimary set to agent-harness's `scripts/git-hooks`; every other
   repository on this machine uses the global one (2026-11-26). A repository wired to another
   tool's hooks, such as husky's, runs neither, and `git_gate.py`'s
   hooks-absent rule already refuses an agent's commit there because its
   pre-commit is not a leak-check hook. A repository wired by
   `leak_scan.sh install` to leak-check's `hooks/` alone runs the leak
   scan but not this refusal; no repository on this machine is wired that
   way, and aligning that route is a Follow-up (owner, 2026-11-25). It
   refuses a commit when a path is in both of two lists and names those
   paths: the paths the index
   adds, `git diff -z --cached --name-only --no-renames --diff-filter=A`,
   and the index paths the block matches, `git ls-files -z --cached
   --ignored --exclude-from=<block>`. Both are read NUL-separated and
   compared as strings, so no path is passed back to git as a pathspec: a
   non-ASCII name is not quoted, a name holding `*`, `?` or `[` is not a
   glob, and a large commit hits no argument-length limit; in a scratch
   repository on 2026-11-25 the two lists named `.secrets/鍵[1].json` and
   left out a tracked `data/README.md`. When no path is added, it refuses
   nothing. When either git command fails, `repo_policy.py`'s `git` helper
   raises `PolicyError` and `main` exits 1, so the commit is refused, as
   every failed git call in the hook is today. Both commands run through
   that helper, which drops `GIT_DIR` and `GIT_WORK_TREE` but keeps the
   `GIT_INDEX_FILE` that `git commit` exports to the hook
   (`repo_policy.py` `git`), so they read the index being committed,
   including the temporary index of `git commit -a`, `git commit <paths>`,
   `--include` and `--only`, as the leak scan does today. So it stops a new path under `.env`, a `.env.*` other than
   `.env.example`, `.secrets`, `data/` and `_dev/explore/` at the root and under `__pycache__/` and
   `.pytest_cache/` anywhere, and a line later added to the block is
   stopped the same way. No repository can declare an exception, and the
   refusal has no override of its own; a commit made with `--no-verify`
   skips the whole pre-commit, the leak scan of its content included, and
   an agent cannot commit a matched path with `git commit` in the forms
   the gate below refuses (owner, 2026-11-25). A framework's default env
   file such as `.env.test` or `.env.production` is matched by `/.env.*`
   too; no repository on this machine tracks one, and the owner keeps
   `/.env.*` (2026-11-25).
   It works in TDF, MSprimary and ivy before their
   Follow-ups, whose `.gitignore` lacks the changed block or any block
   (owner, 2026-11-25: 「てかprecommitとagentharnessをちゃんと紐付けたら
   解決するくないか?」, then new paths only). None of them has added such
   a path since 2026-10-18: across all their refs the last added were
   `data/README.md` in TDF (2026-10-18) and MSprimary (2026-10-02), and
   MSprimary's `data/MTG文字起こし/` files (to 2026-08-31), no longer
   tracked; ivy has added none, and `.env.example` is not matched
   (2026-11-25). Every other git repository under `~/Projects` and
   `~/harness` (agentic-rag-harness, lab_akatsuki_pipeline, vault,
   xlsx-jsf and agent-harness with its worktrees) tracks no path the
   changed block matches at HEAD, and since 2026-09-01 none has added one
   on any ref except agent-harness's `_dev/explore/.gitignore` of
   2026-10-14, no longer tracked (2026-11-26). Of the git repositories
   elsewhere under the home directory, to seven levels down, the only ones
   that track a path the changed block matches at HEAD are copies of TDF
   and MSprimary (clones, worktrees and CI exports under `~/.cache`,
   `~/.claude/jobs` and `~/.local/state/herdr-ops`, each holding
   `data/README.md`) and lazy.nvim's clone of `plenary.nvim`
   (`data/plenary/filetypes/`), which lazy.nvim updates without
   committing (2026-11-26). The refusal stays on in every repository the
   common hooks reach that holds no `scripts/repo_policy.py` of its own,
   including an outside project cloned later that
   tracks files under a root `data/`, such as an R package; a new path
   there is committed as any other matched path is (Preconditions)
   (owner, 2026-11-26). In a scratch repository on
   2026-11-25 it named `.Secrets/k`, `.env`, `data/README.md`,
   `_dev/explore/z` and `x/__pycache__/a.pyc` and passed `.env.example`
   and `sub/data/f`; `.Secrets` is matched because that repository's
   `core.ignoreCase` is true, as `/.secrets` in `.gitignore` also ignores
   it there. `core.ignoreCase` is a per-repository value that `git init`
   and `git clone` set when they create a repository on a case-insensitive
   volume; every git repository under `~/Projects` and `~/harness` holds
   it as true in its own config, and none sets it globally (2026-11-26),
   so the refusal folds case in each of them and would not in a
   repository whose config holds it false. When HEAD is unborn, as in a
   repository's first commit or after `git checkout --orphan`, every
   staged path is an added path, so a copy of TDF's or MSprimary's tree
   committed into a fresh repository is refused for its `data/README.md`;
   the refusal makes no exception for it (owner, 2026-11-26). Such copies
   exist: `~/.cache/tdfci-051d0f553afd488983e6fa5ef42de357/export`, one
   root commit "export" by `ci` (2026-11-06), and
   `~/.claude/jobs/83a5c094/tmp/dock3/tree`, one root commit "Export main
   b417d15" (2026-11-04), each made in an agent session; no script of
   TDF, MSprimary or agent-harness makes them (2026-11-26). A rename into one of those places is an added path and is
   refused (`key.json` moved to `.secrets/key.json`). A modification of a
   path already tracked passes, such as TDF's and MSprimary's tracked
   `data/README.md`, and so does a deletion, so a file already committed
   can be taken out with `git rm --cached`. It runs at `git commit`, not at
   `pre-merge-commit` or push (owner, 2026-11-25). Neither hook set holds
   a `pre-merge-commit` hook: the global wrappers hold `pre-commit` and
   `pre-push` only, and `scripts/git-hooks` holds `pre-commit`,
   `post-commit`, `post-merge`, `pre-push` and `reference-transaction`,
   none of which runs pre-commit or `repo_policy.py pre-commit`; every
   repository under `~/Projects` and `~/harness` sets `core.hooksPath` to
   one of the two, so git's own `.git/hooks` is not used (2026-11-26).
   This work adds no `pre-merge-commit` hook, so a merge that completes on
   its own runs no pre-commit. A merge whose conflicts
   are resolved and concluded with `git commit` runs pre-commit, and so
   does a conflicted cherry-pick, revert, squash or rebase step concluded
   that way; the refusal compares the index with HEAD only and makes no
   exception for them, so it refuses a matched path the incoming commits
   already hold (owner, 2026-11-25). A commit made with
   `git commit --no-verify` skips it; `harness/hooks/git_gate.py`
   refuses that flag, its short form `-n` and a `core.hooksPath` set for
   one call, through `-c`, `--config-env` or `GIT_CONFIG_COUNT` with
   `GIT_CONFIG_KEY_<n>`, to agents, and leaves `--no-verify` to the owner
   at the keyboard. The gate is not complete: a probe on 2026-11-25 passed
   a bundled `-n` (`-nm x`, `-an`), an abbreviated `--no-veri`,
   `GIT_CONFIG_GLOBAL=/dev/null`, which drops the global `core.hooksPath`
   that installs the common hooks, and a `git config core.hooksPath`
   change earlier on the same line. This work leaves the gate as it is;
   closing those is a Follow-up (owner, 2026-11-25). The leak
   scan it runs today looks at content patterns and not at these paths.
   The block names places, not credential file names: a key file put
   elsewhere, such as `config/server.pem` or `id_rsa`, is not refused by
   its path and rests on that content scan alone (owner, 2026-11-26). TDF
   tracks the public certificate bundle
   `structured/pg/rds-global-bundle.pem`, and MSprimary two public `.pem`
   files under `demo/certs/`, which name patterns such as `*.pem` would
   have matched (2026-11-26).
   No test or tool of agent-harness commits a new path the block matches:
   the tests under `tests/` commit with `core.hooksPath=/dev/null`
   (`tests/git_fixtures.py`), the barecheck suites make empty commits only,
   no script or test runs `git add -f`, and the tests that write under
   `_dev/explore/` commit none of it (2026-11-25). Setup's own commit adds
   none either: it writes no file under `data/` or `_dev/explore/`, only
   the drawn directories there, and it stages only the entries that
   `git status` lists from its candidates (`setup_files`), which leaves out
   what `.gitignore` ignores, `.env` among it, after setup has put the
   install's block at the head of `.gitignore` (2026-11-26).

2. **A new repository starts in the one-file-per-record form.** The shape
   tree and `REQUIRED` draw `docs/rows/` in place of `docs/TODO.jsonl` and
   `docs/lanes/opened/` in place of `contracts/lanes.jsonl`. A tree that
   still holds the old file satisfies that entry, as `RECORD_STORES` lets
   either form satisfy it today. `contracts/` stays drawn as one TOML per
   farm lane. The failures line of the tree names `records/`, one file per
   failure, as the form, with markdown for older trees. `setup_repo.py`
   creates `docs/rows/`, `docs/lanes/opened/` and `docs/failures/records/`,
   and no longer writes `docs/TODO.jsonl` or `contracts/lanes.jsonl`. The
   writers of rows and lanes do not choose their form by whether the
   directory exists: `todo_v3.py` writes every row with `records.write`
   under `docs/rows/`, and `harness/farm/registry.py` writes every opened
   lane with `records.write` under `docs/lanes/opened/`; `records.write`
   creates the directory when it is absent. So a first row or lane written
   in a worktree made from main lands in the new form. Human-input items
   are already in that form: setup writes no `docs/human-input.jsonl`, and
   `todo_v3.py` `write_input`, which `harness/farm/integrate.py` and
   `harness/farm/controller.py` also call, writes every item, answer and
   withdrawal with `records.write` under `docs/human-input/`; only
   `records.py migrate` reads the old file. The
   docstring of `setup_repo.py` loses "The farm registry at
   contracts/lanes.jsonl starts empty" and states what it creates instead.

3. **The missing-namespace error names a prefix the command accepts.** When
   `new_decision.py` finds no record to read a namespace from, its example
   prefix carries the letter of the kind being written: `f-ah-` for
   `failure`, `r-ah-` for `relation`, `d-ah-` for `unit`. The namespace
   `ah` stays, as every failure and unit on main in TDF, MSprimary and ivy
   uses it (owner, 2026-11-25).

4. **A failure record is always written as `docs/failures/records/<id>.json`.**
   On 2026-11-24 a failure filed from the main checkout of a fresh scratch
   repository was written as `docs/failures/<id>.md`. That happened even
   with an empty `docs/failures/records/` on the main checkout's disk,
   because the record is written in a worktree made from main, where the
   empty directory is absent. The command finds its decisions root by
   walking up from the working directory (`find_root`, unchanged), so it is
   run from the main checkout, where setup's `docs/decisions/units/` and
   `relations/` are on disk; run from a linked worktree of a new
   repository it stops before writing with "no decisions root", because
   git holds no `relations/` there (scratch repository set up today,
   2026-11-25). This item covers filing from the main checkout; filing from
   a lane's or an investigation's worktree is the first Follow-up's
   question. The writer's choice of form is replaced:
   - `new_decision.py failure` writes `docs/failures/records/<id>.json`
     holding the six original fields in every repository, whatever else
     `docs/failures/` holds, and creates `docs/failures/records/` in the
     tree it writes in when it is absent. The markdown writer and the
     `failures.jsonl` append, with its shared failure lock, are removed.
     The `records/` writer's id allocation stays as it is
     (`allocate_store`). It first claims the id in the repository's common
     git directory, which every worktree shares. It then creates the file
     only if no file has that name. When either step finds the id taken, it
     moves to the next free second. So two failures filed in the same
     second, in the same or different worktrees, never share an id.
     Separate clones of one repository, such as
     `~/.cache/msp-ci-docker`, a clone of MSprimary, do not share that
     directory, so two failures filed in the same second in two clones
     can take one name; when their branches meet, git reports an
     add/add conflict on that file rather than losing either. The markdown
     failures and decision units of those clones are named the same way
     today, and the owner keeps it so (2026-11-25).
   - No old failure is migrated. The readers read only `records/` once it
     exists, so in a repository that still holds markdown failure records
     or a `failures.jsonl`, those are no longer read once `records/` exists
     there. The owner chose on 2026-11-25 to delete the markdown failure
     records of TDF (211 on main), MSprimary (91) and ivy (50) rather than
     migrate them. On
     agent-harness main (dbdaee4a3) every one of the 362 lines of
     `docs/failures/failures.jsonl` is already in `records/` with the same
     six fields, and `docs/failures/` holds no markdown file, so nothing is
     lost there. A scratch repository holding TDF's 211 markdown files
     beside 211 `records/` files, all staged, passes
     `check_failure_records.py` ("FAILURES-OK 211"): once `records/` exists
     the check reads only `records/`, and the markdown files beside it are
     neither read nor refused.
   - `setup_repo.py` creates the empty `docs/failures/records/` (item 2)
     and migrates nothing. No route that runs in a new repository runs
     `check_failure_records.py` on it: its pre-commit is the common
     `repo_policy.py pre-commit`, as `scripts/git-hooks/pre-commit` runs
     agent-harness's own validators only where
     `harness/global/CLAUDE.md` exists; its `.agent-harness-check` is
     setup's pytest line (`CHECK_LINE`); and `scripts/check.py`, which runs
     it, is agent-harness's own check. `new_decision.py failure` validates
     a copy holding the new record, and `todo_v3.py` reads committed
     records through `committed_failures`, which an empty directory, held
     by no commit, leaves with none (2026-11-26).
   - The docstring paragraph of `new_decision.py` on the three forms ("When
     the failures directory keeps one file per record ... Other
     repositories keep the markdown writer.") is rewritten to the one form.
   - The line `docs/failures/failures.jsonl merge=union` and the comment
     above it are removed from agent-harness's `.gitattributes`, since
     nothing appends to that file any more.

5. **The v2 TODO scripts are removed.** `scripts/new_todo.py`,
   `scripts/run_todo_done.py` and `scripts/check_todo.py` are deleted. They
   write, complete and validate v2 rows in `docs/TODO.jsonl`, which no
   other tool reads. `new_todo.py add` takes its v2 path in any tree with
   no `docs/TODO.jsonl`, `docs/rows/` or not, and writes a new
   `docs/TODO.jsonl` for a valid v2 row (scratch repository, 2026-11-25),
   so a new repository could get the old file back. No other repository on
   this machine, and no skill or hook, calls the three scripts, and no test
   imports them. Within agent-harness, the only code that reaches them is
   `todo_v3.py`'s imports of `new_todo` and `run_todo_done`, moved below:
   `scripts/check.py`'s route runs `scripts/check_records.py`, which
   replaced `check_todo.py` there, and runs none of the three, and
   `harness/verify/run.sh` and `harness/verify/receipt_run.py` name none of
   them outside a comment. The sentence of `governance-decisions.md` that
   has `run_todo_done.py` run in that route is stale and is removed below.
   - What `todo_v3.py` takes from them moves into `todo_v3.py`, unchanged
     in behaviour:
     - from `new_todo.py`, the row id allocation `allocate_id` uses:
       `claim_dir` (`<git common dir>/todo-ids`), `claim`, the `t-ah-` id
       form and its step limit, and the ids of `docs/archive/TODO.v2.jsonl`
       (each parseable line's string `id`, as `check_todo._rows_by_id`
       reads them);
     - from `run_todo_done.py`, `run_in_group`, which `run_acceptance`
       uses, with `end_group` and its grace, and its routing through
       `harness/verify/run.sh` when `HARNESS_VERIFY_NESTED` names the
       checkout.
   - `docs/TODO.policy.json`, read by no tool once they are gone, leaves
     the shape tree of `harness/global/CLAUDE.md` and `REQUIRED`, and
     `setup_repo.py` no longer writes it; its docstring loses
     "TODO.policy.json uses the queue validator's empty grandfathered
     list". A tree that holds it still passes, as `DOCS_FILES` keeps the
     name.
   - The shape tree's `docs/rows/` line loses "(older trees:
     TODO.jsonl)". The documentation-governance table's "what is next" row
     names `docs/rows/`, read through `todo_v3.py ready`, and loses
     "`docs/TODO.jsonl` in a tree without `docs/rows/`".
     `EXPECTED_ROLE_FILES` in `scripts/check_doc_roles.py` names
     `docs/rows/` in place of `docs/TODO.jsonl`, so the rewritten row
     still satisfies rule 2.
   - `harness/global/reference/governance-todo.md` is deleted (owner,
     2026-11-25). It describes v2 and legacy queues, and its two other
     sections, the won't-do lookup and what is not TODO, go with it. The
     rule that a row needs an observation showing it is finished stays in
     the table's "what is next" row. Its pointer line in
     `harness/global/CLAUDE.md` ("Read ... governance-todo.md before
     reading a TODO queue ...") and its entry in `ROLE_DOCS` of
     `scripts/governance_docs.py` are removed. Those are its only live
     references: in agent-harness, outside `docs/decisions/`,
     `docs/specs/`, `_dev/` and the record stores, only
     `harness/global/CLAUDE.md`, its rendered `harness/generated/AGENTS.md`
     and `scripts/governance_docs.py` name it, and no skill or agent file
     under `~/.claude` or `~/.codex` does (2026-11-25). Outside
     agent-harness only two comments in ivy's `scripts/todo_to_json.py`
     mention "governance-todo" by name, and this work does not change ivy.
   - Comments that name the removed scripts are rewritten to what holds
     without them: `scripts/check.py` ("Replaces check_todo.py over
     docs/TODO.jsonl"), the docstring in `scripts/check_decision_records.py`
     ("`check_todo.py` excludes it") and `harness/verify/receipt_run.py`
     ("run_todo_done then routes ...", which becomes `todo_v3.py`).

The tracked Markdown files outside `docs/decisions/`, `docs/specs/` and
`_dev/` were searched for each behaviour this work replaces: what setup
writes, `.env` as the one place for secrets, the `d-ah-` example of the
missing-namespace error, `docs/TODO.jsonl`, `docs/TODO.policy.json` and
`contracts/lanes.jsonl`, the markdown and `failures.jsonl` failure writers,
and the v2 TODO scripts.

These passages describe the old version and are rewritten in this work:
- `harness/global/CLAUDE.md`, with its rendered `harness/generated/AGENTS.md`:
  - its shape tree, per items 1 and 2, whose failures line names `records/`,
    one file per failure;
  - its documentation-governance table's "what went wrong" row, whose
    "`docs/failures/records/` here; markdown elsewhere" becomes
    `docs/failures/records/` in every repository;
  - its "what is next" row and its `governance-todo.md` pointer, per
    item 5.
- `harness/global/reference/governance-todo.md`, deleted per item 5.
- `harness/global/reference/governance-decisions.md`, the `confirmation`
  paragraph: "`check_todo.py` excludes it" and the sentences from "So the
  executable claim lives where it already has a shape something checks"
  to the end of the paragraph, which describe `docs/TODO.jsonl` rows with
  a `done` needle run by `scripts/run_todo_done.py` in `scripts/check.py`'s
  route, are removed. "A decision that needs enforcement gets a check in
  the repository" stays, without "and a queue row that runs it, and its
  `confirmation` names that row".
- `harness/global/reference/governance-failures.md`, the Filing section:
  - "In agent-harness it creates one record file" becomes every repository.
  - The sentences on a repository that keeps `failures.jsonl` and on
    repositories with neither, which create a markdown file, are removed.
  - The sentence on `failures.jsonl`'s union merge driver is removed, with
    the `.gitattributes` line of item 4.

The others stay true and are not changed:
- `harness/leak-check/reference/new-repository.md` says setup writes the
  common ignore block.
- `harness/global/reference/governance-decisions.md` says an empty ledger
  is asked for its prefix.
- `README.md` names the setup command only.
- `harness/leak-check/reference/new-repository.md` says the installed
  pre-commit hook scans the staged setup files, which stays true; no
  tracked Markdown file says the common pre-commit checks content
  patterns only, so the added path refusal replaces no description.

No tracked Markdown file describes the `d-ah-` example. Beyond those
passages, the only rewrites are the docstrings and comments named in
items 2, 4 and 5.

## Preconditions

- The owner's choices of 2026-11-24 and 2026-11-25 in this investigation:
  - `.secrets/` is a directory, required at the root and gitignored; the
    owner kept it a required directory on 2026-11-25. No permissions are
    set on it. Nothing links it into worktrees, stops agents reading it or
    guards it against `git clean`.
  - A new repository uses the one-file-per-record form.
  - Failure records are written as JSON under `records/` with no condition
    on the repository's form. No old shared file, failures included, is
    migrated.
  - The markdown failure records of TDF, MSprimary and ivy are deleted in
    their repositories' Follow-ups rather than migrated (owner,
    2026-11-25: 「これ全部削除でいいや。」, then 「A」), so `failure` does
    not refuse where they remain.
  - A `.secrets` that exists as a file, as `act` reads by default, is
    refused as the wrong kind by setup and reported by the shape check.
  - A user of `act` in a repository holding setup's `.secrets/` passes
    `--secret-file` (owner, 2026-11-25).
  - A path the common block matches that is to be tracked anyway is
    committed by the owner at the keyboard with `--no-verify`, after
    checking its content by hand with `leak_scan.sh`, rather than through a
    path-only override, and so is a merge, cherry-pick, revert, squash or
    rebase step concluded with `git commit` that brings one in (owner,
    2026-11-25).
  - The missing-namespace example keeps `ah`.
  - ivy is brought into the new shape by a setup rerun, in one Follow-up.
  - The v2 TODO scripts are removed in this work, and what `todo_v3.py`
    takes from them moves into it (owner, 2026-11-25).
  - `docs/TODO.policy.json` leaves the shape; `governance-todo.md` is
    deleted whole, its won't-do and what-is-not-TODO sections included.
  - ivy's row migration belongs to its Follow-up.
  - The `confirmation` paragraph of `governance-decisions.md` keeps "A
    decision that needs enforcement gets a check in the repository" and
    loses the queue row that runs it, the `confirmation` naming that row,
    and the account of `run_todo_done.py` (owner, 2026-11-25: 「OK」).
  - The common ignore line is `/.secrets`, root only. The block also
    gains `/.env.*` and `!/.env.example`.
  - `harness/hooks/git_gate.py` is left as it is; its gaps are one
    Follow-up.
  - `/.env.*` stays, framework default env files included.
  - A `.gitignore` is the common block, minimal and the same in every
    repository, followed by the repository's own appended blocks, which
    the repository fixes itself. TDF, MSprimary and ivy are handled one by
    one in their Follow-ups.
  - The common pre-commit refuses a commit that adds a path the common
    block `harness/global/gitignore.common` matches, read from the
    install rather than the repository's `.gitignore`; modifications and
    deletions of tracked paths pass. It guards `git commit` only;
    `git commit-tree` is not stopped.
  - The shape check reports no violation for an unignored `.secrets`; the
    pre-commit refusal is the guard. The `.env` test (`is_ignored`) stays
    as it is.
  - The union merge line for `failures.jsonl` is removed.
  - No guard keeps a failure or row from being written in ivy before its
    Follow-up runs `records.py migrate`; the owner accepts that risk.
  - A teammate without agent-harness gets nothing extra.
  - `check_failure_records.py`'s empty-store guard stays as it is.
  - Setup keeps prepending the common block.
  - Whether agents in lane and investigate worktrees record units,
    relations or failures is left to a Follow-up. Until that is decided,
    nothing is committed to make empty drawn directories survive a clone
    or a worktree.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Non-goals

- The work commits no marker or placeholder file into the drawn directories
  setup leaves empty. It does not change `find_root` in `new_decision.py`
  or the shape check's report of empty drawn directories absent from a
  linked worktree or a clone (owner, 2026-11-24).
- The work does not change how `check_failure_records.py` and
  `todo_v3.py failures` read a repository's failures, including the
  markdown and `failures.jsonl` forms of a repository with no `records/`.
- Setup migrates no old shared file: `docs/TODO.jsonl`,
  `docs/human-input.jsonl`, `contracts/lanes.jsonl` and the old failure
  forms are left as they are (owner, 2026-11-24 and 2026-11-25).
- The work removes no old failure file and changes no rule of
  `governance-failures.md` on removing committed failure records.
- The work discards no failure through `todo_v3.py discard` (owner,
  2026-11-25).
- The work migrates no repository's `docs/TODO.jsonl` and removes no
  `docs/TODO.jsonl`, `docs/TODO.policy.json` or `docs/archive/TODO.v2.jsonl`.
- The work does not change the shape check's `.env` test (`is_ignored`),
  which also counts `.git/info/exclude` and `core.excludesFile` (owner,
  2026-11-25).
- The work copies no governance reference file or tool into a repository
  for a teammate without agent-harness (owner, 2026-11-24, on
  f-ah-20261107-213449).
- The work does not change `check_failure_records.py`'s failure on an empty
  failure store, which a new repository's empty `docs/failures/records/`
  meets (owner, 2026-11-24).
- The work does not make the refusal run in a repository wired to
  leak-check's `hooks/` alone, and adds no owner override that skips only
  the path refusal (owner, 2026-11-25).
- The work commits no path the common block matches.
- The work changes nothing for `act`.
- The work does not create `.secrets/` in agent-harness's main checkout,
  which an ignored empty directory cannot carry from a lane.
- The work adds no credential file-name pattern, such as `*.pem`, `*.key`
  or `id_rsa`, to the common block (owner, 2026-11-26).
- The work does not change the global wrappers in
  `~/.local/share/agent-harness/git-hooks-global` or the order in which
  they look for `scripts/repo_policy.py`, so a repository holding its own
  copy keeps running that copy (owner, 2026-11-26).
- The work does not change `harness/hooks/git_gate.py` (owner,
  2026-11-25).
- The work does not touch the leak-check root-commit warning that a
  `.gitignore` is not allow-list shaped (f-ah-20261117-130108).
- The work does not change the first decision unit's prefix `d-ah-`.
- The work scans no existing history for paths the common block matches and rewrites
  none; the pre-commit refusal covers new commits only.
- The work stops no merge that completes on its own, fast-forward or farm
  landing (`git commit-tree`, `merge --ff-only`) of a branch that already
  carries a path the common block matches, such as one made on a machine without these
  hooks (owner, 2026-11-25).
- The work adds no exception for a merge, cherry-pick, revert, squash or
  rebase step concluded with `git commit` (owner, 2026-11-25), nor for a
  commit on an unborn HEAD (owner, 2026-11-26).
- The work does not re-assert the common block after a repository's
  appended blocks, and does not change leak-check's allow-list advice in
  this work; that change is a Follow-up (owner, 2026-11-25).
- The work stops no commit that `git rebase`, `git cherry-pick` or
  another command replays without running pre-commit, as it stops no
  merge that completes on its own (owner, 2026-11-25: the guard is at
  `git commit` only).
- The work adds no way for a repository to declare a path the common
  block matches as allowed (owner, 2026-11-25).
- The work stops no commit made with `git commit-tree`, by the farm or by
  hand, and adds no refusal of it to `harness/hooks/git_gate.py` (owner,
  2026-11-25).
- The shape check adds no violation for an unignored `.secrets` (owner,
  2026-11-25).
- The work ignores no `.secrets/` below the root (owner, 2026-11-24).
- The work sets no permissions on the `.secrets/` setup creates (owner,
  2026-11-24: 「ignoreだけで十分そうだね」).
- The work brings `.secrets/` into no fresh clone or worktree, and does not
  change `LINKED` in `harness/workers/scripts/_worktree.py` (owner,
  2026-11-24).
- The work adds no setting that stops agents from reading `.secrets/`
  (owner, 2026-11-24).
- The work adds no guard of `.secrets/` against `git clean -x` or `-X`
  (owner, 2026-11-24).
- The work adds, changes or rules on no route that builds something to
  share from the working tree, such as a Drive upload or a ZIP (owner,
  2026-11-24).
- The work changes no repository other than agent-harness.
- The work adds no guard that stops `new_decision.py failure` or
  `todo_v3.py` from writing a record in a repository whose v2
  `docs/TODO.jsonl` is not yet migrated (owner, 2026-11-25).
- The work does not make `setup_repo.py` replace an earlier version of the
  common block at the head of a `.gitignore` (owner, 2026-11-24).

## Follow-ups

- Decide whether agents working in lane and investigate worktrees should
  record decision units, relations or failures at all, or leave recording
  to the main checkout. Then make the tools and the governance text match
  that decision. The text includes `harness/global/reference/governance-failures.md`'s
  account of a record written in a lane's or an investigation's worktree.
  Evidence for that investigation:
  - In a new repository's worktree, `new_decision.py` stops with "no decisions
    root" because the empty `docs/decisions/relations/` is not in git
    (f-ah-20261124-185840). The same command run in the main checkout
    writes and lands the record.
  - Most of the roughly 30 records written by lane workers and reviewers
    read as test findings or guards that worked rather than contradicted
    premises.
  - A worker writing a failure inside its lane stopped the round
    (f-ah-20261020-153352, f-ah-20261020-184343).
- Make investigations find the existing decisions that constrain a piece of
  work, by recording and following relations (especially `constrained-by`),
  before the work reaches a lane. Lane records such as f-ah-20261114-032003
  (a Spec citing a superseded unit) and f-ah-20261104-015022 (a Spec
  requiring a change to append-only records) show constraints found only
  when a lane's check or hook stopped it. The ledger holds 1093 units and
  350 relations.
- Bring TDF into the new shape once this lands. Its `.gitignore` should start
  with the changed common block, and its 211 markdown failure records are
  to be deleted, as the owner chose on 2026-11-25. Committed failure
  records are never removed under `governance-failures.md`, and
  `check_failure_records.py` refuses a staged deletion of a markdown
  record while `docs/failures/` holds no `records/`, so that investigation
  settles how the deletion stands with them. Until then those records are
  no longer read once `records/` exists there. Rerunning `setup_repo.py`
  on it is the expected route. Its `.gitignore` starts with the earlier five-line block,
  which a rerun leaves below the new block as duplicated lines. That
  investigation decides how to treat them.
- Bring MSprimary into the new shape once this lands, in the same way. Its
  `.gitignore` also starts with the earlier block, and its 91 markdown
  failure records are to be deleted.
- Bring ivy into the new shape once this lands by rerunning `setup_repo.py`
  on it. Its `.gitignore` does not start with the common block, so git
  does not ignore a `.secrets/` there until the changed block heads it. The
  rerun puts the block first and creates `.secrets/`, and its 50 markdown
  failure records are to be deleted, as for TDF. ivy keeps its rows only in a v2 `docs/TODO.jsonl` (one row on
  main) and holds no `docs/rows/`. Once item 5 lands no tool writes that
  v2 row. `todo_v3.py` already writes new rows there under `docs/rows/`,
  creating it beside the v2 file: `todo_v3.py idea` in a scratch clone of
  ivy on 2026-11-25 wrote and committed `docs/rows/` and only its landing
  was refused for the missing `.agent-harness.json`. `records.py migrate`
  moves the v2 row into `docs/rows/` and refuses once `docs/rows/` or
  `docs/failures/records/` holds a record, so it runs before any
  `todo_v3.py` row or `new_decision.py failure` record is written there.
  This work adds no guard for that order: a failure filed in ivy before
  this Follow-up leaves the v2 row unmigratable, as a `todo_v3.py` row
  written there already does today, and the owner accepts that
  (2026-11-25). ivy holds no `.agent-harness.json`, and
  that investigation decides how setup treats it.
- Remove what is left of the `LANDING` human-input item, which nothing
  writes any more: commit bfd94665b (2026-11-14, t-ah-20261112-183545)
  dropped `todo_v3.py`'s input mode and the farm's local landing route,
  and the last `LANDING` item in agent-harness was written on 2026-11-11.
  `INPUT_TYPES` and the `LANDING` branches of `scripts/todo_v3.py`, the
  `withdraw_landing` path and answer handling of `harness/farm/controller.py`,
  and the `LANDING` entries of the type sets in
  `harness/supervisor/supervisor.py` still read it. No `LANDING` item
  in agent-harness is pending.
- Change leak-check's root-commit allow-list advice so that a repository
  following it keeps the common block's ignores. The warning "この root
  commit の .gitignore が allow-list 形ではない" leads a repository to
  append `*` and `!` lines after the common block, and a line such as
  `!*/` there re-includes `.secrets/` and `data/` in `git status` and
  `git add`, leaving only the pre-commit refusal as the guard (owner,
  2026-11-25: 「leackcheckに修正を入れるとfollowupにしておいて」).
- Create `.secrets/` in agent-harness's main checkout once this lands, so
  a shape check run there by hand stops reporting it missing. An ignored
  empty directory cannot come from a lane, so the owner or the main
  session makes it in the main checkout rather than a lane (owner,
  2026-11-26).
- Close the ways an agent's commit passes `harness/hooks/git_gate.py`
  with the common hooks off, which a probe of the gate found on
  2026-11-25: a bundled short `-n` such as `-nm x` or `-an` (its
  `COMMIT_SHORT_N_RE` matches only a separate `-n`), a unique prefix of
  the long bypass flag, `GIT_CONFIG_GLOBAL` or `GIT_CONFIG_SYSTEM`
  dropping the global `core.hooksPath` that installs the common hooks, and
  a `git config core.hooksPath` change earlier on the same command line.
  The pre-commit refusal of paths the common block matches relies on the
  gate (owner, 2026-11-25).
- Make the pre-commit refusal of paths the common block matches run in a
  repository wired by `harness/leak-check/leak_scan.sh install` (or its
  `--copy` form) to leak-check's `hooks/` alone, which runs the leak scan
  but not `scripts/repo_policy.py pre-commit`. That wiring is the one
  `harness/leak-check/reference/new-repository.md` step 3 and
  `git_gate.py`'s hooks-absent message recommend; no repository on this
  machine used it on 2026-11-25 (owner, 2026-11-25).

## Execution notes

- Lane 185150-1, commits c23825c97 (implementation) and the guard commit
  after it; acceptance (`todo_v3.py acceptance`, the `scripts/check.py`
  route) passed 33/33.
- Shape tree: `.secrets/` drawn beside `.env`; `docs/rows/` and
  `docs/lanes/opened/` each on one line, and the failures line reads
  "records/, one file per failure (older trees: markdown)", so the tree
  draws what `REQUIRED` holds and no `docs/failures/records/` or
  `docs/lanes/` entry. `RECORD_STORES` now maps each drawn directory to
  the older shared file that satisfies it.
- Common block order: `/.env`, `/.env.*`, `!/.env.example`, `/.secrets`,
  then the earlier lines.
- Setup creates `docs/failures/records/` through its own
  `RECORD_FORM_DIRS`, beside the drawn entries, since `REQUIRED` does not
  gain it.
- The pre-commit refusal runs before the leak scan, and a missing block is
  refused as "required common ignore block missing", as the leak hook's
  absence is. Paths are compared as bytes from the two `-z` lists.
- `failure_lock` in `scripts/check_failure_records.py` had no caller once
  the `failures.jsonl` append was removed, and is removed with it. The
  sentence "Filings share an exclusive lock in the Git common directory"
  in `governance-failures.md`, which described that lock, goes with the
  union-merge sentence.
- `new_todo`'s step limit and claim directory name move into `todo_v3.py`
  as `ROW_ID_STEPS` and `ROW_CLAIMS`, and the archive's ids are read by
  `archive_ids`.
- Three kept guards in `tests/test_failures_json.py` tested the removed
  writers, which the Scope did not name. The union-merge guard and the
  legacy-markdown guard are removed, recorded in `tests/DELETED.jsonl`
  under this Spec's adoption unit d-ah-20261126-183926, as earlier Spec
  removals were. The worktree id guard reads `records/` now, and
  `test_defective_filing_costs_no_id_and_every_repository_gets_a_record_file`
  guards item 4 (RED at 436edc0dc, GREEN at the guard commit).

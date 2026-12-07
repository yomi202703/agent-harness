# ops-skills

## Aim

The skill list on this machine holds only skills an agent chooses to use:
`codex-ops`, `claude-ops`, `opencode-ops` and `explainer` are gone, and the
Codex client the harness runs is a part of `harness/workers` (item 1), and
the machine's setup no longer asks for the commands only the removed skills
ran (item 5). In use
this shows when no session started on this machine after the install of
item 4 that follows the landing is offered one of the four, and the harness
still starts, wakes, updates, tries and reviews with Codex as before, while
`scripts/harnessctl.py probe --check-binaries` on a machine without
`opencode`, `drawio` or `docker` reports none of them missing.

## Scope

1. `harness/workers/scripts/codex_client.py` is a real file, no longer a
   symlink, holding the content of `skills/codex-ops/scripts/client.py` but
   for the lines item 6 changes. The scripts of `harness/workers/scripts` import it by the name
   `codex_client`, as on main. `harness/supervisor/wake_codex.py` and
   `scripts/render_harness.py` load it from
   `harness/workers/scripts/codex_client.py` where on main they load
   `skills/codex-ops/scripts/client.py`. The Supervisor's Codex steps are
   the Codex wake, its queue of a message to a recorded Codex thread through
   `harness/supervisor/wake_codex.py`; the Codex usage read, its read of the
   Codex account's rate limits through `harness/supervisor/usage_codex.py`;
   and three steps of its hourly model pass in
   `harness/supervisor/models_job.py`: the update, which runs
   `update_codex()`, the try, which runs one turn on a Codex model and effort
   a role may choose, and the Codex model-list read. On main and after the
   work alike, the Supervisor loads `harness/supervisor/wake_codex.py` from
   disk at each Codex wake and Codex usage read, and runs each update, try
   and Codex model-list read as a child process that loads
   `harness/workers/scripts/providers.py` from disk. A Supervisor started
   before the landing and not restarted runs each of these steps that starts
   after the landing is in the main checkout through
   `harness/workers/scripts/codex_client.py`.
2. `harness/workers/reference/codex-manual.md` holds the content of
   `skills/codex-ops/reference/codex-manual.md`, and
   `harness/workers/scripts/remeasure.py` the content of
   `skills/codex-ops/scripts/remeasure.py`, each but for the lines item 6
   changes.
3. The tracked files of `skills/codex-ops/scripts/tests/` other than
   `conftest.py` and `EVIDENCE.jsonl` are in `harness/workers/scripts/tests/`,
   each holding its content on main but for the lines item 6 changes. Their
   lines of `skills/codex-ops/scripts/tests/EVIDENCE.jsonl` are lines of
   `harness/workers/scripts/tests/EVIDENCE.jsonl`, each naming in its `guard`
   field its test at the new place and otherwise as on main. Each moved test
   runs with git isolated for it as every test of
   `harness/workers/scripts/tests/` runs, and writes no state of the client
   outside the temporary folders it makes. Of the four folders of item 4,
   only `skills/codex-ops/scripts/tests/` holds tests, and the work removes
   no test.
4. Every tracked file under `skills/codex-ops/`, `skills/claude-ops/`,
   `skills/opencode-ops/` and `skills/explainer/` is removed, the old places
   of the files items 1 to 3 move and
   `skills/codex-ops/scripts/tests/conftest.py` included, so that these four
   folders hold no tracked file; files git ignores may stay in them, and
   every path under them that git ignores on main it still ignores. `registry.toml` drops the
   tables `[skills.codex-ops]`, `[skills.opencode-ops]`,
   `[skills.claude-ops]` and `[skills.explainer]` and the line
   `requires = ["codex-ops"]` of `[skills.investigate]`. `SPEC_SKILLS` of
   `scripts/non_grill_inventory.py` holds `chatgpt-app`, `investigate` and
   `xlsx-router` and no other. Each `scripts/harnessctl.py install` run on
   this tree without `--dry-run` that completes removes the links of the
   four in `~/.claude/skills` and `~/.agents/skills` that an install
   recorded, keeps the links of the skills `registry.toml` still lists, and
   does with every other entry of those folders what the same install run
   from main before the work does with it. This holds for twelve
   sets of options: no `--machine`, `--machine default` and
   `--machine mac-main`, each with and without `--replace` and with and
   without `--retire-legacy`. It holds as well when these four folders hold
   files git ignores, and in such a tree the repository's common check, every
   step of it included, gives the same result as in the same tree without
   those files. On main and after the work alike, the common check runs the
   tests of a folder `skills/<name>/scripts/tests/` only when that folder
   holds a `test_*.py` file. On this machine the install that follows the
   landing is the one `integrate.follow_remote` of
   `harness/farm/integrate.py` runs, with `--machine` naming
   `$AGENT_HARNESS_MACHINE` or else `mac-main`, `--replace` and
   `--retire-legacy`, as on main.
5. `harness/config/Brewfile` drops the entries `opencode`, `docker`,
   `colima` and `drawio` and the comment lines `# skills/opencode-ops,
   skills/explainer`, `# skills/explainer/scripts/workspace.py runs
   structurizr/structurizr; colima runs the engine` and
   `# skills/explainer/scripts/drawio_figs.py`. Its comments on `poppler`
   and `libreoffice` name `skills/xlsx-router/scripts/xlsx_visual.py` and no
   other script. `REQUIRED_COMMANDS` of `scripts/harnessctl.py` drops
   `opencode`, `drawio` and `docker`, and the comment on `SOFFICE_APP` there
   names `xlsx_visual.py` and no other script. These comments are otherwise
   worded freely. The
   setup steps of `README.md` and `harness/global/reference/HARNESS.md` hold
   no `colima start` line.
6. Of the files items 1 to 3 move, the lines that change are these, and no
   other:
   - each moved test: `import client` reads `import codex_client as client`,
     and `import client as cx` reads `import codex_client as cx`.
   - `harness/workers/scripts/remeasure.py`: `import client as cx` reads
     `import codex_client as cx`; its argument parser's description names
     `codex_client.py` where it named `client.py`; its docstring's first
     line.
   - `harness/workers/scripts/codex_client.py`: the text
     `in client.py and remeasure` reads `in codex_client.py and remeasure`;
     the docstring's paragraph saying that `harness/workers` reaches the file
     through a relative symlink is removed; the docstring's first line.
   - `harness/workers/reference/codex-manual.md`: the link
     `../scripts/client.py` reads `../scripts/codex_client.py`; the command
     `python3 skills/codex-ops/scripts/remeasure.py` reads
     `python3 harness/workers/scripts/remeasure.py`; the line that records a
     resume launched from `skills/codex-ops/scripts/`; the line that names
     `codex-ops` among the skills a run listed in its context.
   A changed line this item gives no new text for is worded freely and names
   nothing item 8 forbids.
7. Of the tracked files on main outside the four folders of item 4 and the
   exclusions of item 8, the lines that change are these and no other:
   - the file `harness/workers/scripts/codex_client.py` of item 1 and the
     lines of `harness/supervisor/wake_codex.py` and
     `scripts/render_harness.py` that load the client;
   - the four tables and the `requires` line of `registry.toml` and the
     `SPEC_SKILLS` lines of `scripts/non_grill_inventory.py` that item 4
     changes;
   - the entries and comments of `harness/config/Brewfile`, the
     `REQUIRED_COMMANDS` and `SOFFICE_APP` comment lines of
     `scripts/harnessctl.py` and the `colima start` lines that item 5
     changes;
   - the lines of a kept skill's `scripts/script_ownership.json` that
     record a file this item changes, brought up to that file's new
     content;
   - the lines of each comment, docstring or paragraph of prose that on main
     names what item 8 forbids. Each such comment, docstring or paragraph is
     reworded or removed freely and names nothing item 8 forbids, and where
     on main it cites a section of the manual of `codex-ops`, it cites that
     section of `harness/workers/reference/codex-manual.md`;
   - any other line that on main names what item 8 forbids, or that, in a
     test or in prose about setting up this machine, expects or names as
     installed, listed or run a command or setup step item 5 drops; such a
     line changes only so that it names nothing item 8 forbids and expects or
     names as installed, listed or run none of those commands and steps.
8. No tracked file names `codex-ops`, `claude-ops`, `opencode-ops` or
   `explainer`, or a file or folder items 1 to 4 remove, outside these
   exclusions: `docs/decisions/`, `docs/failures/`, `docs/rows/`,
   `docs/lanes/`, `docs/specs/`, `docs/archive/`, `docs/human-input*`,
   `contracts/`, `tests/DELETED.jsonl`, every `EVIDENCE.jsonl` and `_dev/`.
   A text names one of the four skills when it holds one of these four
   strings, written with its `-` where it has one, in any letter case, alone
   or inside a longer word, name or path, but for a path that has `_dev` as
   one of its parts; a form with `_` in place of `-` is not one of them.
   A text names a removed file or folder when it is written as a path of two
   or more parts joined by `/` whose parts, read from the end, are the last
   path parts of that file or folder and of no file or folder the finished
   tree tracks; a single name with no `/` names no removed file or folder.
   The values the client runs with stay as on main and fall under neither
   rule, wherever a file writes them, the moved files, their tests and the
   manual included: the variable `CODEX_OPS_STATE`, the folder
   `~/.local/state/codex-ops`, the `codex-ops` prefixes of its temporary
   files and the name it gives Codex's app server. What the files under the exclusions hold on main stays as
   written, but for the evidence lines item 3 moves, the evidence file of
   `skills/codex-ops/scripts/tests/` they leave, and the Execution notes of
   this Spec.
9. The tracked `.md` files outside `docs/specs/` and `_dev/` that describe
   the old shape are those of the four folders of item 4, which are removed,
   and `README.md`, `harness/global/reference/HARNESS.md` and the manual,
   which change as items 5 to 7 state.
10. In this Spec, "main" and "main before the work" name the commit of main
    that the lane's branch took in last.

## Verification

- Test: Started from the lane's worktree, a comparison of its tracked files
  with main before the work, run for real, shows each file Scope items 1 to
  3 move differing from the file it came from only as Scope item 6 states,
  each moved evidence line as Scope item 3 states, the four folders of Scope
  item 4 holding no tracked file, no tracked `.gitignore` file changed or
  removed, every test of main before the work present,
  those Scope item 3 moves at their new place and every other one at its
  path on main, every other file of main before the work outside the exclusions
  of Scope item 8 differing only in the lines Scope item 7 lists and as it
  states, the citations of the manual included, the comments of Scope
  item 5 as that item states, and
  what the files under those exclusions hold on main kept as Scope item 8
  states.
- Test: Started from a clone of the lane's branch, with a git directory of
  its own, and with a home of its own,
  the repository's common check runs for real, with stand-ins first on
  `PATH` for `codex`, `brew` and `git`, the last of which records the
  repository each call acts on and then runs the real `git`. No recorded
  call acts on a repository other than that clone and the temporary folders
  made during the run, and the home holds no `.local/state/codex-ops` after
  the run.
- Test: Started from the lane's worktree, with stand-ins first on `PATH` for
  `codex`, which records its argv and answers as Codex answers, and for
  `herdr`, `claude` and every other outside command these calls run, so that
  none of these runs for real and no pane opens, the harness code of each of
  these calls runs for real and gives
  the same argv, working directory, environment and input to `codex`, and
  the same value returned to and record written by the harness code that
  made it, as the same call on main before the work. A path inside the
  checkout or inside a temporary folder made for the call is compared by its
  place inside that checkout or folder, and a time a record carries is not
  compared. The calls are the start of a Codex pane worker for a role's
  choice of model and effort through `harness/workers/scripts/_start.py`, up
  to its finding the new session's thread with the client's `find_thread()`;
  the start of a Codex investigate agent, whose arguments
  `guarded_codex_args()` of `harness/workers/scripts/providers.py` builds and
  checks with the client's `hooks_list()`; a queue message to a thread; the
  Codex wake, Codex usage read, try and Codex model-list read of Scope
  item 1; and a review run by `harness/barecheck/scripts/bare.py` with Codex
  as its provider.
- Test: Started from the lane's worktree, with a stand-in `brew` first on
  `PATH`, `update_codex()` and `check_version()` of
  `harness/workers/scripts/codex_client.py` run for real; `update_codex()`
  runs the same `brew` commands, gives the same
  result and raises on the same failures as on main before the work, and
  `check_version()` reads the same version. The update takes its lock in the
  folder `$CODEX_OPS_STATE` names, and in `~/.local/state/codex-ops` of the
  run's home when that variable is unset.
- Test: A Supervisor, run for real, started from a tree that holds main
  before the work,
  with stand-ins first on `PATH` for `codex`, `brew`, `claude`, `herdr` and
  every other outside command its passes run, so that none of these runs
  for real, and with each step of Scope item 1 brought due, goes on running while that tree changes to the lane's work. Without
  a restart, each of those steps that starts after the change runs through
  `harness/workers/scripts/codex_client.py` of that tree.
- Test: Started from the lane's worktree, in which each folder under the
  four folders of Scope item 4 that held a tracked file on main, those
  folders themselves and `skills/codex-ops/scripts/tests/` included, holds a
  `__pycache__` folder and a `.pytest_cache` folder, each with one file the
  test writes there and git ignores, with a
  home of its own that holds the links an install from main before the work
  made there, `scripts/harnessctl.py install`, run for real with each set of
  options of Scope item 4, each in a fresh copy of that home, completes and leaves that
  home's `.claude/skills` and `.agents/skills` as Scope item 4 states, and
  the repository's common check, run for real there, gives the same result as in the
  lane's worktree without those files.
- Test: Started from the lane's worktree, `scripts/harnessctl.py probe
  --check-binaries`, run for real, with a `PATH` that lacks the commands Scope item 5 drops
  from `REQUIRED_COMMANDS` reports none of them as missing, and with a
  `PATH` that lacks `codex` reports `codex` as missing.
- Test: Started from the lane's worktree, Homebrew's bundle command, run
  for real on `harness/config/Brewfile` and listing entries of every kind,
  formulae and casks included, without updating Homebrew or installing
  anything, lists the entries it lists for main's `harness/config/Brewfile`
  but for those Scope item 5 drops, and no other.
- Test: Started from the lane's worktree, with a stand-in `codex` first on
  `PATH`, `harness/workers/scripts/remeasure.py` runs for real its checks
  that start no live turn, loading the client from
  `harness/workers/scripts/codex_client.py`, and reports for each check the
  same result as `skills/codex-ops/scripts/remeasure.py` of main before the
  work reports with the same stand-in.
- Test: Started from the lane's worktree, a search of its tracked files, run
  for real, finds no name or path Scope item 8 forbids outside its
  exclusions, and no `colima start` line in `README.md` or
  `harness/global/reference/HARNESS.md`.
- Test: Started from the lane's worktree, `scripts/non_grill_inventory.py`,
  run for real on that worktree's `registry.toml` and `skills/`, lists the
  skills Scope item 4 states and no other.
- Test: Started from the lane's worktree, `scripts/render_harness.py --check`,
  run for real, passes, and the `AGENTS.md` it renders is the same as on main before the
  work.

## Preconditions

- The owner has chosen to remove `explainer` and the three ops skills and to
  keep the Codex client in `harness/workers`.
- On this machine, `~/.local/state/agent-harness/managed/surfaces.json`
  records the links of the four in `~/.claude/skills` and `~/.agents/skills`
  as made by `scripts/harnessctl.py install`, and no other place a Claude
  Code or Codex session on this machine reads skills from holds one of the
  four.
- In the main checkout of this machine, the four folders of Scope item 4
  hold no file that git neither tracks nor ignores.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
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

- Removing any part of the Codex client, any fact of its manual, or
  `remeasure.py`.
- Uninstalling `opencode`, `docker`, `colima`, `drawio` or anything else
  from this machine.
- Listing in `harness/config/Brewfile`, `REQUIRED_COMMANDS` or the setup
  steps a command that only another repository's code runs.
- Changing how the Claude workers are launched, or how the harness runs
  Codex: the argv, working directory, environment and input of each Codex
  call the harness makes, and what the harness makes of its answer.
- Changing `chatgpt-app`, `investigate` or `xlsx-router` beyond the lines
  Scope items 4 and 7 change, or the `requires` mechanism of
  `scripts/skillctl.py`.
- Deleting, in the lane, anything outside the lane's worktree that the lane
  did not make, the explainer projects in the main checkout, the folders
  under `skills/` that hold no tracked file and the links of Scope item 4
  included.
- Changing any other repository.
- What a session started before the install that follows the landing, and
  still running after the landing, is offered or meets through the links in
  `~/.claude/skills` and `~/.agents/skills` to the four removed folders.
- What an install that does not complete leaves in `~/.claude/skills` and
  `~/.agents/skills`.
- What a call of the Codex client that starts while the main checkout is
  being changed to the landing meets, whoever starts it.

## Follow-ups

- t-ah-20261205-120523: After this work lands on main, delete from the
  agent-harness main checkout the folder of explainer projects under
  `_dev/explainer/`.
- t-ah-b1f6c418d11bf70e15d31f46d4bee8e4: After this work lands on main, write through an investigation a Spec that removes from harness/workers/scripts/codex_client.py every part the harness does not call (the access levels READ_ONLY, READ_ONLY_NETWORK, WEB_NO_SHELL, WORKSPACE_WRITE and BYPASS, resuming a thread, the public prompt_only(), exec runs and tui_args() without a choice, and the load_user_config switch), together with the tests and the manual facts that only those parts rest on, and harness/workers/scripts/remeasure.py.
- t-ah-f8fb4ae097c1c10a25185fe293fcc870: After this work lands on main, delete every folder under skills/ of the agent-harness main checkout that holds no tracked file.
- t-ah-ce472df309171b4c29a6d717b1289b74: After this work lands on main, delete the file ~/.local/state/codex-ops/admitted.json.
- t-ah-b8b877e418d0b443f91ccadc432b9300: After this work lands on main and integrate.follow_remote has run the install that Scope item 4 names as following the landing, confirm that ~/.claude/skills and ~/.agents/skills hold no link for codex-ops, claude-ops, opencode-ops or explainer; that the start of a Codex pane worker with its thread found, the start of a Codex investigate agent and a bare review on Codex each run through harness/workers/scripts/codex_client.py as before; and that, on the Supervisor that was already running before the landing and has not been restarted since, its next hourly update_codex() and Codex model-list read run through that file, as does each Codex wake, Codex usage read and try it runs between the landing and this confirmation.

## Execution notes

- Moved with `git mv`: `skills/codex-ops/scripts/client.py` to `harness/workers/scripts/codex_client.py` (replacing the symlink), the manual, `remeasure.py` and the four test files; the five guard lines of the old `EVIDENCE.jsonl` were appended to `harness/workers/scripts/tests/EVIDENCE.jsonl` with their `guard` path changed. Only Scope item 6's lines differ.
- `scripts/render_harness.py` puts `harness/workers/scripts` on `sys.path` for the import of `codex_client` and leaves it there, as main left `skills/codex-ops/scripts`: no module of `scripts/` or of anything imported after it shares a name with a script of that folder (review, round 1).
- Line 173 of the manual named the skill `codex-ops` among 13 skills a run listed; Scope item 8 forbids that name, which first went unlisted in item 6 (failure f-ah-20261207-144057); the owner's amendment 1437cd66f added the line to item 6, and it now says "the ops skills among them". The three other `codex-ops` strings left in the moved files are the state folder, the temporary-file prefixes and the app-server name, which item 8 keeps.
- The `scripts/check.py` comment on why each skill's suite runs in its own process no longer names `codex-ops` or `test_client.py`, since only `chatgpt-app` holds that file now.
- Measured here: the twelve installs of Scope item 4 (home built by main's `--replace --retire-legacy` install, then each option set run from the work and from main before it at one checkout path, with ignored `__pycache__` and `.pytest_cache` files in the four folders) all complete; the four links go, every other entry equals main's. `scripts/check.py` passes 35 of 35 in the worktree; `harness/workers/scripts/tests` passes with a home that stays empty; `probe --check-binaries` without `codex` reports only `codex`; `brew bundle list --all` lists herdr, gh, node, poppler, python, uv, codex and libreoffice; `remeasure.py` with a stand-in `codex` reports what main's reports, but for the temporary folder names; `render_harness.py --check` passes.
- Not measured: the clone-with-stand-ins common check, the argv comparison of the Codex calls against main, and the running-Supervisor transition (Verification items 2, 3 and 5).

# comment-gate

## Aim

A change to a repository listed in `_dev/farm/repositories` is refused when
it adds prose about the code to a Python or shell file: a `#` comment other
than the line-1 `#!` line, a docstring of a module, class or function, or a
`description` or `help` of an argparse parser, subparser or argument. Only
what the change adds is judged, so the gate holds in every listed repository
from the day it lands, before that repository's existing comments are
removed. A text a program prints to its user is not refused. No rule text
about comments is added to the global layer; the gate alone enforces it. In
use this shows as a lane, narrow path or local session PR whose change adds such
prose failing its check with one line per added item naming the file, the
line and the kind.

## Scope

1. `scripts/comment_gate.py --root ROOT [--base REV] [--skip PATH]...`
   judges the change from REV to the working tree of ROOT. REV defaults to
   the merge base of `HEAD` and the selected main as ROOT holds it
   (`selected_main_ref` of `scripts/repo_policy.py`), as `validate_lane` of
   `scripts/todo_v3.py` judges a lane's change; the gate fetches nothing and
   calls no hosting service.
   - The judged paths are the paths of covered files, as
     `docs/specs/no-comments.md` Scope defines them, at REV or in the working
     tree, outside every PATH given with `--skip`, whose bytes differ between
     the two or that exist on one side only.
   - The items of a file are read by the gate with the finders
     `scripts/remove_comments.py` uses: its comments as `tokenize` gives
     them for Python and `shfmt --to-json` for shell, but the line-1 `#!`
     line; its docstrings of a module, class or function; and the
     `description` and `help` keywords of the calls item 1 of
     `docs/specs/no-comments.md` names, a `help=argparse.SUPPRESS` aside.
     A comment a tool reads, `noqa`, `type: ignore`, `shellcheck`, the
     `leak-ok` mark of `harness/leak-check/leak_scan.py` after code or on a
     line of its own, and a coding declaration among them, is an item like
     any other; the gate does not refuse a file for a `leak-ok` mark as
     `remove_comments.py` does.
   - The gate counts, for each kind and text, the items the judged paths
     hold at REV and in the working tree, no file of one side paired with a
     file of the other. Each item in the working tree of a kind and text
     whose count is higher there than at REV is added.
   - The gate prints one line per added item holding the path, the line and
     the kind, and exits 1 when it printed any; it exits 0 otherwise. A
     judged file of the working tree that does not parse, or whose encoding
     is not UTF-8, is named and makes it exit 1.
2. The check command `scripts/todo_v3.py` gives for a repository
   (`check_command` and `main_check_command`) is the repository's own line
   followed by the gate run on the tree the check runs in, from agent-harness's
   main checkout, and in agent-harness from the tree itself with `--skip
   skills/xlsx-router/converter`. `python3 scripts/todo_v3.py acceptance`
   reads that command each time it runs, so from the time this lands the
   acceptance of every lane, one opened before it included, the farm's
   common check at landing, the narrow-path check and
   the local session PR merge each run it through that command, which stays
   the one route the gate is run by.
3. The fifth rule `scripts/setup_repo.py` writes into a repository's
   `CONTRIBUTING.md` (`CHECK_RULE`) adds that agent-harness runs the comment
   gate after that command in every repository, the one check added to it
   from outside the repository. `setup_repo.py` puts the new rule in place
   of the old one where a `CONTRIBUTING.md` holds the old one. The decision
   is recorded with `scripts/new_decision.py unit`, its basis the owner's
   choice of 2026-12-14 in this investigation and the owner's choice of
   "one entry point" of 2026-11-17 in `docs/specs/setup.md`.
4. Before the change of item 2, the lane runs `python3
   scripts/remove_comments.py --root . --skip skills/xlsx-router/converter`
   on agent-harness and commits what it changed, in a commit of its own.
   `scripts/comment_gate.py` holds no comment or docstring of its own.

## Verification

- Test: in a repository `scripts/setup_repo.py` sets up with local hosting,
  a lane whose change adds a comment, a docstring or an argparse `help`
  fails its acceptance and is not landed, and the same lane with the item
  taken out lands.
- Test: over many reproducibly generated Python and shell files, the gate
  run with the file at REV equal to the working tree prints nothing; adding
  any one item makes it name that item and exit 1; removing items, moving
  an item within its file or to another judged file, reordering the file's
  code, and renaming the file, with or without rewriting its code and in a
  change of more files than git's `diff.renameLimit`, print nothing.
- Test: on a clone of agent-harness at 56fb30f80, `scripts/comment_gate.py
  --root . --base 097f64f4a --skip skills/xlsx-router/converter` names the
  same items `scripts/remove_comments.py --root . --skip
  skills/xlsx-router/converter` removes from that clone. Measured
  2026-12-14: that removal changes 46 files, removing 181 comments and 172
  docstrings added since no-comments landed in 097f64f4a, and refuses no
  file, so no `leak-ok` mark after code is among them.
- Test: a change that adds a `# leak-ok` mark after code to a file has that
  mark named, and every other added item of that file named as well.
- Test: a `#` inside a string, a heredoc, `$#` or `${#name}`, a
  `help=argparse.SUPPRESS`, the `epilog` of
  `harness/workers/scripts/send_back.py`, and `help_text` and
  `cli_help_text` of `skills/chatgpt-app/scripts/` added by a change are
  not named; a `# noqa`, a `# type: ignore`, a `# shellcheck` directive, a
  `# leak-ok` mark after code and a coding declaration added by a change are
  each named.
- Test: a lane whose contract was written before the change of item 2 and
  whose change adds a comment fails `python3 scripts/todo_v3.py acceptance`
  once that change is on main.
- Test: in a hosted test repository whose remote main has moved past
  `selected_main_ref`, the gate run without `--base` judges from the merge
  base with `selected_main_ref` and leaves every ref and the remote's
  objects in the repository as they were.
- Test: the check command `scripts/todo_v3.py` gives for each repository
  listed in `_dev/farm/repositories` ends with the gate, and no other
  script of agent-harness runs the gate.
- Test: `scripts/setup_repo.py` run on a repository whose
  `CONTRIBUTING.md` holds the old fifth rule leaves it holding the new one
  once and the old one nowhere, and run on one with no `CONTRIBUTING.md`
  writes the new one.
- Test: on the lane's tree, `scripts/remove_comments.py --root . --skip
  skills/xlsx-router/converter` changes nothing, `scripts/comment_gate.py
  --root . --skip skills/xlsx-router/converter` exits 0, and `python3
  scripts/check.py` passes.

## Preconditions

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

- No repository's existing comments but agent-harness's are removed here.
  Row t-ah-f85973e461759e4ed465eb0605826aa8, which held their removal, was
  merged into this investigation's row t-ah-0984d3739be22607408b16ecdc383b12
  on 2026-12-12; the owner started that removal on 2026-12-14 in each
  repository's own work, ahead of this gate. MSprimary's landed in merge
  d7f7076 (its `docs/specs/strip-comments.md`); measured 2026-12-14 on a
  clone of MSprimary main d7f7076, `remove_comments.py --root .` changes
  nothing and exits 0.
- Files other than Python and shell (the `.mjs`, `.js` and `.swift` files of
  ivy and sonylife/demo among them) are not judged.
- A commit made on a repository's main without a lane or PR is not judged,
  and neither is a session PR of a hosted repository, which no check
  command judges today.
- The `CONTRIBUTING.md` of a repository other than agent-harness is not
  changed here; it gets the new fifth rule when `scripts/setup_repo.py`
  next runs on it.

## Execution notes

- Item 4 is commit 61f5b60bf: `remove_comments.py` changed 55 files of the lane's tree, and a second run changed nothing.
- On a clone of agent-harness at 56fb30f80 the gate with `--base 097f64f4a --skip skills/xlsx-router/converter` names 181 comments, 172 docstrings and one `help` (`harness/supervisor/supervisor.py`, the `forget` subparser), in the same 46 files `remove_comments.py` changes there; after that removal the gate exits 0 on the clone. The Verification's measured sentence counts only comments and docstrings, and the removal also takes that one `help`.
- Each added item is printed as `PATH:LINE: KIND` on stdout with KIND one of `comment`, `docstring`, `description`, `help`; a file that cannot be judged is named on stderr. A call that passes a parser description positionally is such a file, as in `remove_comments.py`.
- The gate reads items through functions `remove_comments.py` now shares (`python_comments`, `docstring_nodes`, `shell_comment_texts`, `covered_kind`), split out of its rewriting code with no change to what it removes. The argparse analysis (`Parsers`, which reads every covered Python file of a side) is built only when a judged file holds a call with a `description` or `help` keyword, a parser method, or a call `parser_calls` of `scripts/check_error_text.py` finds with the side's `parser_names`, so a change without one runs in seconds; on the lane's own change, which touches such files, the gate takes about 30 s.
- Without `--base` the gate needs the root's `.agent-harness.json` (it reads `selected_main_ref` through `repo_policy.settings(required=True)`), so a check run in a root with no such file, none being a repository setup leaves, fails with that reason.
- A repository is taken as agent-harness when `records.main_checkout(root)` is `harness/farm/home.py`'s `home_checkout()`; every other repository gets the gate from `$HOME/harness/agent-harness/scripts/comment_gate.py`. Every test that runs a check command in a temporary repository reaches it through the private home of `tests/run_guard.py`, where `harness/agent-harness/scripts` now links to the `scripts` of the tree under test (only that directory, so that what a test writes into the home checkout stays in its temporary home); `tests/test_run_leftovers.py` gives its fixture repository the `.agent-harness.json` the gate needs, and `tests/test_test_kinds.py` expects the gate after the command it names.
- Not tested as written: "a lane whose contract was written before the change of item 2 fails acceptance once that change is on main" can only be seen after landing; `acceptance_command` returns `check_command(root)` on each run, and the tests above hold what that returns. The landing and setup tests run `check_merge_candidate` on a fixture lane and the check command of a repository `setup_repo.py` set up with local hosting, not a live farm.
- Decision recorded: d-ah-20261214-130335, with its supersedes relation to d-ah-20261118-144927.
- After the merge of main 767c0015d into the lane (3985db16a), `remove_comments.py` changed 4 files main had brought in, in commit cb94d29bb, and a second run changed nothing; on that tree the gate without `--base` exits 0, the lane tests pass (24), and `scripts/check.py` passed 90 of 91 with `tests/test_run_leftovers.py` failing one case under the load of the full run and passing 18 of 18 alone.
- After the farm's merge of main d81d0cce8 into the lane (0e64aed74), `remove_comments.py --root . --skip skills/xlsx-router/converter` changes nothing, the gate exits 0 both without `--base` and with `--base d81d0cce8`, and `scripts/check.py` passed 91 of 91, `tests/test_run_leftovers.py` included, whose two failures stopped the landing check of round 2.

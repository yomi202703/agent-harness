# stale-integrate

## Aim

A landing that changes the Python code of agent-harness no longer breaks the
`integrate.py` or `follow.py` process that is already running when local main
takes it: the part of the follow that runs after local main moved runs the
code main now holds. In use this shows as a lane whose PR changes
`harness/farm/integrate.py` together with a module it loads after the merge,
whose landing step finishes with exit 0 and no escalation. The owner,
2026-12-15, had it recorded as an idea (「ideaにはします」), and on
2026-12-17 had it fixed by the narrow path (`/main narrow stale-integrate`).

What stands today, read on main f0c68ac11:

- `follow_remote` of `harness/farm/integrate.py` reads the selected main,
  fast-forwards local main to it on a hosted service (on the local service
  the merge already moved it), and then, in the same process, deletes the
  merged branches, writes the landed items, tells the board, removes the
  closed lanes and the ended rows' material, installs the harness and
  records the followed commit. For this it loads modules from the tree on
  disk at that moment: `row_material` through `_load`, `board_service`,
  `harness.supervisor.supervisor`, `registry`, and `records` and `todo_v3`
  when they were not yet imported, while the functions of `integrate.py`
  itself are those the process read when it started. When the tree holding
  `integrate.py` is the main checkout being followed, the old functions run
  against the new modules. It is called by `finish_merged` of
  `integrate.py` (the landing step), by `follow_main` of
  `harness/farm/follow.py` (the Supervisor's `follow-main` step), by
  `scripts/land_records.py` and by `harness/farm/narrow_path.py`.
- On 2026-12-15 lane 647e5575-1 of agent-forum (PR #1184, head 76f2661f3)
  changed both `harness/farm/integrate.py` and
  `scripts/investigation_links.py` and removed `tell_landed`; the
  `integrate.py` already running called it after the merge, the step exited
  6, and the main session answered the escalation to run the follow again.
  Failure f-ah-20261209-194544 records the same for lane ac318269-1
  (`tell_landed()` missing its fifth argument).
- The merged tree fits together, so the merged-tree gate of merge-check does
  not catch it; `docs/specs/merge-check.md` lists it among its Non-goals
  (M6).
- The Supervisor already restarts itself onto the landed code when a
  `landing` or `follow-main` step moves its checkout's HEAD by a `.py` file
  under `harness/` or `scripts/` (`restart_if_landed` of
  `harness/supervisor/farm.py`); the steps it runs had no counterpart.

## Repository

~/harness/agent-harness

## Scope

What is, with item N1 of `## Narrow path` landed:

1. `harness/farm/integrate.py` reads, when it is loaded, the commit of the
   tree that holds it (`LOADED_AT`, through `git rev-parse` in that tree;
   empty when the tree is no git repository). `code_moved` is true when that
   tree's commit now differs from `LOADED_AT` and `git diff --name-only
   --no-renames -z` between the two, which prints each path as it is and
   names a renamed file by both its old and its new path, names a `.py`
   file under `harness/` or `scripts/`, or cannot be read.
2. `follow_remote` reads the selected main and the followed commit and, on a
   hosted service, fast-forwards local main as before. Then, when
   `code_moved` is true, `follow_in_landed_code` runs
   `harness/farm/follow.py follow-landed` of that tree in a new process with
   the same Python, the followed commit, the selected main and the lanes
   given to `follow_remote`, after flushing the caller's standard output and
   error, the new process's standard output and error going where the
   caller's go, so its lines follow what the caller printed before; it
   returns the list of what was left unfinished
   that the new process wrote, or, when that process exits non-zero or
   writes no list, one problem naming its exit status. Otherwise it calls
   `follow_landed` in the same process. `follow_landed` is what
   `follow_remote` did after the fast-forward, unchanged: deleting the
   merged branches on a hosted service, the landed items, the board, the
   removal of closed lanes and ended rows' material, the install and the
   record of the followed commit.
3. The command `follow-landed` of `harness/farm/follow.py` takes the
   repository (`--repo`), the followed commit (`--old`), the selected main
   (`--main`), the path to write to (`--problems`) and each lane
   (`--also`, repeated); it loads `integrate.py` of its own tree, calls its
   `follow_landed` with the repository's settings, writes the returned list
   as JSON to that path and exits 0. It takes no integration lock; the
   process that runs it holds that lock.
4. Nothing else changes.

## Verification

- Test: From the lane's worktree, in a scratch git repository whose tree is
  a copy of the lane's worktree, a Python process that has loaded that
  tree's `harness/farm/integrate.py`: `code_moved` is false before the tree
  moves; true after the tree fast-forwards to a commit that changes a `.py`
  file under `harness/farm/`; false after it moves instead to a commit that
  changes only files outside `harness/` and `scripts/` or no `.py` file.
  With the moved commit's `follow_landed` of `follow.py` changed to write a
  list it chose, `follow_in_landed_code` returns that list, and that
  `follow.py` received the followed commit, the selected main and each lane
  given; with it changed to exit non-zero, `follow_in_landed_code` returns
  one problem naming that exit status.
- Test: From the lane's worktree, with `HOME`, `AGENT_SUPERVISOR_STATE_DIR`
  and every other place the harness finds from the machine pointed at
  directories of the test's own for the whole test, its setup included, in
  a scratch repository on the local service set up by
  `scripts/setup_repo.py --hosting local` whose tree is a copy of the
  lane's worktree, with a closed lane recorded by a commit of a branch that
  also renames `ended_between` of `harness/farm/row_material.py` and
  changes its call in `integrate.py` to match: a Python process that
  loaded that repository's `integrate.py` before the branch merged into its
  main runs `follow_remote` with that lane, and it returns no problem
  naming `ended_between`, the lane's worktree and branch are removed, and
  the live Supervisor and the harness the machine has installed under the
  real home are unchanged. The same run on a copy of main as it stood
  before N1 landed, set up the same way, raises an `AttributeError` naming
  `ended_between` or returns a problem naming it.
- Test: The repository's common check, `.agent-harness-check`, passes.

## Preconditions

## Narrow path

### N1

- change: `follow_remote` of `harness/farm/integrate.py` runs the part of
  the follow after local main moved, now `follow_landed`, in a new process
  of the moved tree's `harness/farm/follow.py follow-landed` when the tree
  holding `integrate.py` moved by a `.py` file under `harness/` or
  `scripts/` since `integrate.py` was loaded, and in the same process
  otherwise. Adds 48 lines to `harness/farm/integrate.py`, and adds 17
  lines to `harness/farm/follow.py` and changes one.
- reason: When the tree holding `integrate.py` has not moved by Python
  code, which is every call but the one after such a landing, the same
  function bodies run in the same order in the same process as before.
  When it has moved, the work runs from the moved tree with the same
  arguments, and what it could not finish comes back as the problems
  `follow_remote` returns today, so the step still exits 6 and answering
  runs the follow again, as today. The investigate agent ran the script on
  a copy of main f0c68ac11 on 2026-12-17: a second run refused to change
  the copy again; in a scratch repository a process that loaded
  `integrate.py` saw `code_moved` false, then true after a fast-forward to
  a commit changing `harness/farm/follow.py`, and `follow_in_landed_code`
  returned the list that commit's `follow.py` wrote; a commit changing
  only `docs/` gave false; and `.agent-harness-check` passed in a detached
  worktree of main f0c68ac11 holding the change.
- script: _dev/explore/stale-integrate/n1_follow_in_landed_code.py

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

- What the running process does before local main moves, and after
  `follow_remote` returns: the merge, the report of `finish_merged`, the
  report and findings of `follow.py follow-main`, and the rest of
  `scripts/land_records.py` and `harness/farm/narrow_path.py`, which still
  run the code the process loaded.
- The Supervisor's own process, which `restart_if_landed` already moves
  onto the landed code.
- A repository other than the tree that holds the running `integrate.py`,
  whose code the process does not load.
- Keeping the command line of `follow.py follow-landed` fit to an
  `integrate.py` of an earlier main: a later change of it fails once, as a
  problem `follow_remote` returns, and answering runs the follow again.
- Catching the mismatch before the merge, which `docs/specs/merge-check.md`
  leaves out (M6).

## Execution notes

- N1 landed on main by the narrow path before the lane opened (PR #1258, 8bc0f118c), as Scope's "with item
  N1 of `## Narrow path` landed" expects. `harness/farm/integrate.py` (`LOADED_AT`, `code_moved`,
  `follow_remote`, `follow_in_landed_code`, `follow_landed`) and `harness/farm/follow.py` (`follow-landed`) at
  the lane's base 2ff43fc95 hold what Scope items 1 to 3 describe. This lane changed no code.
- Measured, with the investigation's lane tests (`t1_code_moved.py`, `t2_landing.py` in
  `~/harness/agent-harness/_dev/explore/stale-integrate/lane-tests/`) run from this worktree:
  - `t1_code_moved.py`: all 9 checks ok. `code_moved` is false before the tree moves, true after a commit
    changing a `.py` file under `harness/farm/`, false after a commit changing only files outside `harness/`
    and `scripts/` or no `.py` file. `follow_in_landed_code` returns the list the moved `follow.py` wrote, which
    received the followed commit, the selected main and each lane. A non-zero exit gives one problem naming
    that exit status.
  - `t2_landing.py`: all 7 checks ok. With N1, `follow_remote` raises nothing and no problem names
    `ended_between`; the lane's worktree and branch are removed. Before N1, the same run raises
    `AttributeError: module 'farm_row_material' has no attribute 'ended_between'` and leaves the worktree and
    branch. The harness under the real home and the live Supervisor state are unchanged.
  - `bash .agent-harness-check` exits 0 (53 tests passed).
- Seen, not part of this Spec: in the scratch run with N1, `follow_remote` still returned one problem, a
  failed `harnessctl install` (exit 2, PyYAML missing for the skill frontmatter check in the scratch
  environment). It does not name `ended_between`.
- Re-run by the fixing reviewer at 9eb47f2d3 from this worktree: `t1_code_moved.py` 9 checks ok,
  `t2_landing.py` 7 checks ok (before N1: `AttributeError: module 'farm_row_material' has no attribute
  'ended_between'`, worktree and branch left), `bash .agent-harness-check` exits 0 (53 passed).

# agent-review

## Aim

A Spec whose Scope removes, renames or rewrites something names each kept
test and each check of the repository that a trial of the change showed
failing, and the owner settles before adoption any choice one of them
raises. Until now these were found by the lane's worker when the
repository's check failed: the worker fixed one itself
(f-ah-20261205-140643), and the lane stopped for the owner's choice on
another (f-ah-20261129-164132, answered 2026-11-29) and on a third
(f-ah-20261129-164133). Before the owner's `/inv discussed`, the
investigate agent reproduces in a disposable worktree the state the
Scope sets out, as far as kept tests and checks can observe it, runs the
repository's check there, and tells the owner what the trial could not
reproduce or observe. The trial finds what it observes; it does not
prove that nothing else fails.

An investigation is given up by dropping its idea row, and nothing else
gives one up. The code that gave one up by the `stop-investigation`
request, which nothing submits any more, is removed, so a reader of the
farm, the row material and the idea rows finds one way an investigation
ends, not two.

## Scope

1. Remove the give-up path that nothing reaches:
   - `harness/supervisor/farm.py`: the request kind `stop-investigation`
     (in `request_origin` and where requests are served), `serve_stop`,
     and the step `investigate-stop` (in `CARRIERS` and
     `on_investigate_stop`).
   - `harness/farm/row_material.py`: the class `GivenUp`, the module-level
     function `stop_investigation` and the subcommand `stop-investigation`.
     The method `Removal.stop_investigation`, which the removal of a
     dropped row's material uses to stop an investigation's bare check,
     stays.
   - `scripts/investigate.py`: `stopping_rows`, and its use that refuses
     because an investigation of the row is being removed.
   - `scripts/todo_v3.py` `material_left`: its check of `stopping_rows` and
     of a Supervisor entry whose kind is `stop-investigation` or whose
     name is `investigate-stop`.
   - The test `tests/test_main_skill.py::test_stop_investigation_saves_the_investigations_work`
     and its line in `tests/EVIDENCE.jsonl`; the removed test is recorded
     in `tests/DELETED.jsonl` as removed tests are.
2. A mode `trial` of `scripts/investigate.py`, which the agent runs as
   `scripts/inv NAME trial WORD`, each word a separate run:
   - `start` makes the trial worktree at `trial/` in the investigation's
     directory (`_dev/explore/NAME/` of the main checkout the agent works
     in), where both a Claude agent in auto mode and a Codex agent under
     spec_guard may write. It is a detached `git worktree add` of the
     investigated repository at the commit its main then points to, into
     which `_worktree.link_untracked` links the main checkout's gitignored
     inputs, as a lane's worktree and the narrow path's disposable
     worktree get them. It records that commit as the trial's base and
     prints the worktree's path and the base. A `start` while a trial
     worktree exists is refused.
   - `check` runs, in the trial worktree, the check that worktree defines
     (`todo_v3.check_command` of the worktree), writes the check's whole
     output to a new file in the investigation's directory, numbered by
     run so that earlier runs stay, and prints the base, the check's exit
     status and that file's path. It runs as often as the agent asks, each
     time on the worktree as it then stands. It exits 0 when the check ran
     and its output was written, whatever the check's exit status, and
     non-zero only when it could not do that.
   - `end` removes the trial worktree as `remove_directories` of
     `harness/farm/narrow_path.py` removes the narrow path's: `git
     worktree remove --force --force`, then `git worktree prune`.
   The removal of an investigation's material when its idea row is
   dropped removes a trial worktree that is left, in the same way, before
   it removes the investigation's directory.
3. `ROLE` of `scripts/investigate.py` tells the agent, for a Scope that
   removes, renames or rewrites something, before telling the owner that
   the Spec is ready for `/inv discussed`:
   - Reproduce in a trial the state the Scope sets out. Internals may be
     simplified, but what a kept test or check observes (paths, contents,
     values, behaviour) matches the Scope. Do not adapt a kept test or
     check before its failure is recorded.
   - Name in the Scope each kept test and check the trial shows failing,
     and bring to the owner each choice that fixing one of them raises.
   - When a failure keeps other tests' or checks' results from being
     seen, record it, fix in the trial worktree what hides them, and run
     the check again.
   - When the Scope changes after a trial in a way that bears on what the
     trial observes, run it again.
   - Tell the owner what the trial could not reproduce or observe.
4. pytest runs with `-rfEs` in place of `-rs` in `.agent-harness-check` of
   agent-harness and in `CHECK_LINE` of `scripts/setup_repo.py`, so the
   short test summary of the check's output holds a `FAILED` or `ERROR`
   line for each failed test, as well as the skipped ones it lists today.
   A repository's `.agent-harness-check` that `setup_repo.py` has already
   made is not rewritten.

## Verification

- Test: After Scope 1, the Supervisor's farm serves no request of the kind
  `stop-investigation`, `row_material.py` has no subcommand
  `stop-investigation`, and the repository's check passes.
- Test: An investigation whose idea row is dropped still ends, and its
  directory, tab and lanes are removed, as before Scope 1.
- Test: In a repository made by the test, with a check of its own that
  fails when a file the test names is removed: `trial start` makes the
  worktree under the investigation's directory with the links
  `_worktree.link_untracked` makes; a second `start` is refused; `trial
  check` after that file is removed in the worktree exits 0, prints a
  failing exit status and a file holding the check's output; a second
  `check` writes a second file and leaves the first; `trial end` removes
  the worktree, and `git worktree list` no longer shows it. No kept test
  runs a trial of agent-harness itself, whose check would run that test
  again.
- Test: A trial worktree left when the investigation's idea row is
  dropped is removed by the removal of its material, and `git worktree
  list` no longer shows it.
- Test: spec_guard lets a Codex investigate agent write in its trial
  worktree.
- Test: A repository that `setup_repo.py` sets up after Scope 4 gets a
  `.agent-harness-check` whose pytest runs with `-rfEs`, and one it set
  up before keeps its file unchanged.
- Test: Once, by hand, recorded in the lane's report: in an investigation
  of agent-harness after Scopes 2 and 4, a trial in which
  `skills/inv/SKILL.md` and its entry in `registry.toml` are removed
  writes an output whose short test summary holds `FAILED` lines naming
  `tests/test_inv_toolkit.py::test_the_skill_runs_only_on_the_owners_word_in_both_runtimes`
  and
  `tests/test_review_rethink.py::test_the_texts_tell_of_four_states_and_the_owners_adopt_and_not_of_a_review`
  (these two failed when those tests were run with `-rfEs` on that change
  at 56fb30f80 on 2026-12-14).

## Preconditions

- Nothing on main writes `stopping` into an investigation's
  `status.json`, and nothing under `scripts/`, `harness/` or `skills/`
  submits a `stop-investigation` request or runs `row_material.py
  stop-investigation`; only a run by hand reaches that subcommand. No
  investigation's `status.json` holds `stopping`, and the Supervisor
  holds no `stop-investigation` request and no `investigate-stop` step
  (checked at 56fb30f80 on 2026-12-14).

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

- Keeping an investigate agent, by a mechanism, from using the credentials
  in the main checkout's gitignored paths for a deploy, a change to a
  production system or another act that cannot be undone: by
  d-ah-20261212-013312 such an act is the agent's own on the owner's word,
  as it is the main session's.
- Holding the agent's edits of its draft Spec to the runtime's file-edit
  tool, and refusing `/inv discussed` until the agent has read the whole
  draft since it last changed: `discussed` is the owner's command now, so
  the failure that asked for them (f-ah-20261207-204539) no longer arises.
- Checking by code that the owner typed the `/inv` line a `tool` run
  answers, or that the agent showed a review's findings to the owner
  before changing the Spec: these stay stated by the role and the skill,
  as docs/specs/agent-supervisor2.md item 9 and docs/specs/discard-words.md
  have it.
- A mechanism that compares a trial's check with the check on a clean
  checkout of the same main: where the agent cannot tell whether a
  failure is the Scope's or was already on main, it runs the check in a
  trial that changes nothing, or tells the owner it could not tell.
- Keeping the removal of a row's untracked contracts of unopened lanes,
  which only `GivenUp` does: it goes with Scope 1, and the removal of a
  dropped row's material is not given it.
- The adopted Specs `docs/specs/inv-toolkit.md` and
  `docs/specs/main-skill.md`, which name `stop-investigation`, are left
  as written.

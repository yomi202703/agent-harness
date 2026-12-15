# trial-once

## Aim

An investigation makes and checks no trial. The trial that
docs/specs/agent-review.md Scope 2 and 3 set out (d-ah-20261214-034311),
a disposable worktree in which the investigate agent reproduced the Scope
and ran the repository's check before `/inv discussed`, is removed with its
role text. A kept test that a Spec's change makes fail is found by the
lane's own check, as before the trial: the worker fixed one itself
(f-ah-20261205-140643), and the lane stopped for the owner's choice on
others (f-ah-20261129-164132, f-ah-20261129-164133), as
docs/specs/agent-review.md's Aim records.

The owner's words:

- 2026-12-14: 「マジでtrialを何度も作り直すの不快だな。adopt前に見せるとかでも良さそうなのに」.
- 2026-12-14, in this discussion, the trial was first reshaped to run once
  at `/inv adopt` (「adoptで1回、落ちたら止める形で」, then 「adoptの時にそもそも作るワークフローに変えたらいいんじゃないのか？」).
- 2026-12-15, in the main session, sent on to this investigation:
  「てか別にtrialいらないよな。テスト側に不備があるとわかったらそっちを調整し再送も最小限でやれば良いだけだし。」
  (no trial is needed; when a test turns out wrong, adjust it and keep
  re-runs minimal). Offered removing the trial whole, keeping the removal
  of a left trial worktree and pytest's `-rfEs`: 「はい、丸ごと削除で」.
- 2026-12-15, told that the bare check found the worker rule first cited
  here to be about lane tests, and offered leaving a kept test's failure
  to the lane as before the trial or adding a worker rule, then asked
  whether a re-test after such a failure could run only the scripts
  concerned: 「じゃあ入れんで以前と同じでええわ」 (leave it as before; no
  limited re-run in this Spec).

Measured:

- T1 (2026-12-14): agent-harness trials took 43 min 54 s to 1 h 12 min per
  run, TDF trials 2 min 17 s to 10 min 26 s. The main session counted 66
  trial runs over 16 investigations from 10:45 on 2026-12-14 to
  2026-12-15; some failures were the load-flaky
  `tests/test_run_leftovers.py`, not the change.
- T2 (2026-12-14): a trial run followed each bare-check review (pr-close
  0003 at 17:46 and 0004 at 18:48 after the reviews of 17:44 and 18:45);
  `ROLE` asks for a re-run whenever the Scope changes.
- T3: test-prune's narrow path (PR #1152, e5ad1211a) left `tests/` with 11
  files and 37 `finding` tests; `scripts/check_test_evidence.py` refuses a
  `contract` line. The whole check took 1 min 59 s in this investigation's
  trial (`_dev/explore/trial-once/trial-check-0001.log`) and 1 min 43 s in
  test-prune's (its `trial-check-0010.log`).
- T4: a lane's acceptance runs the repository's whole check
  (`todo_v3.acceptance_command` returns `check_command`), and the landing
  check runs it again before the lane lands (`run_common_check` of
  `harness/farm/integrate.py`).
- T5: on main at c897331e9 the trial is reached from
  `scripts/investigation_trial.py`, `ROLE` and the `trial` mode of
  `scripts/investigate.py`, `MODES` of `scripts/inv`, and `Removal.trial_material` of
  `harness/farm/row_material.py`; no kept test names it
  (`tests/test_agent_review.py` was deleted by test-prune). Trial worktrees
  were open on 2026-12-15 in agent-harness inv-timeout, split-narrow and
  test-prune, TDF input-format and html-spec-gate, and name-that-llm
  baseline.
- T6 (2026-12-15): a trial of Scopes 1 and 2 on main at c897331e9 was
  stopped on the owner's word to stop running trials, sent by the main
  session; before it stopped, Ruff and `check_test_evidence.py` had passed
  (`_dev/explore/trial-once/trial-check-0002.log`). The later checks
  (`check_error_text.py`, `check_doc_pointers.py` and the others),
  pytest and `comment_gate.py` were not observed on that change; the
  lane's check observes them.

## Repository

~/harness/agent-harness

## Scope

1. Remove the trial:
   - `scripts/investigation_trial.py`.
   - `scripts/investigate.py`: the mode `trial` (its parser entry and its
     dispatch), and in `ROLE` the paragraph that begins "When the Scope
     removes, renames or rewrites something, run a trial" and its five
     bullets. The rest of `ROLE` is unchanged.
   - `scripts/inv`: the word `trial` in `MODES`, the list of modes its
     usage text names.
2. `Removal.trial_material` of `harness/farm/row_material.py` keeps
   removing a worktree left at `trial/` in a dropped row's investigation
   directory as it does today, with no import of `investigation_trial`:
   the body of today's `investigation_trial.remove_worktree` (`git worktree
   remove --force --force` if the path is a registered worktree, then
   removing what is left at that path, then `git worktree prune`,
   returning the reason when one fails) moves into `row_material.py`, and
   `trial_material` keeps the path with that reason as it does today.
3. pytest's `-rfEs` in `.agent-harness-check` of agent-harness and in
   `CHECK_LINE` of `scripts/setup_repo.py` stays.

## Verification

- Test: After Scope 1, `scripts/inv NAME trial check` exits non-zero,
  refused as an unknown mode, `ROLE` rendered for an investigation holds
  no "trial", and the repository's check passes.
- Test: In a repository made by the test, an investigation whose directory
  holds a registered worktree at `trial/` and whose idea row is dropped:
  the removal of its material removes that worktree, and `git worktree
  list` no longer shows it.

## Preconditions

- test-prune has landed (merge f44c6fe25): `tests/` holds 12 test files and
  `tests/EVIDENCE.jsonl` no `contract` line; no kept test names
  `investigation_trial`, the `trial` mode or the role's trial text; the
  trial is reached only from the places T5 names, and `-rfEs` is in
  `.agent-harness-check` and `CHECK_LINE` of `scripts/setup_repo.py`
  (checked with `git grep` on f44c6fe25, 2026-12-15).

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

- The adopted Spec `docs/specs/agent-review.md` is left as written.
- The trial worktrees and `trial-check-NNNN.log` files open investigations
  hold now: each goes with its investigation's directory when the idea row
  is dropped (Scope 2), and otherwise stays until its directory goes as
  it does today.
- Re-running only the failed tests in a lane after a kept test fails: the
  owner left lanes as they are (Aim).
- Telling the agents of investigations open when this lands that their
  role's trial is gone: a `trial` run they make is refused as an unknown
  mode.

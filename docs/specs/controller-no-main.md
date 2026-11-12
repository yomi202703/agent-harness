# controller-no-main: the controller commits nothing on main

## Scope

### The owner's words (verbatim)

「やっぱ今の課題はmainに未追跡のものがわんさか出ていくことだな」

「controllerはmainにcommitを入れない、を規則としたい。ideaに追加しておいて」

The idea row is `t-ah-20261111-111326`.

「1A」

This answers which of two readings the rule has. It chooses A: the controller
makes no commit on local main, and also leaves nothing new in the main
checkout's working tree. It rejects B: commits only, with untracked files left
as now. The owner later chose, with 「Aだ」 below, to keep records in a place
git ignores. A thus means that nothing the controller writes shows in the main
checkout's `git status`, and a file under an ignored directory is allowed.

「lane上でcommitする分には問題ないよね？mainでcommitするのが問題なんだよね。　別のlaneに置くのって根本的問題を解決していないように見えるんだよな。　もちろん,将来的にcommitをしたいものではある、ただその時にcommitをする必要があるのか,と言うのは疑問だ.」

This answers the proposal to write the controller's records in a worktree and
branch of the controller's own and land them by a records PR. The owner
rejects it.

「Aだ」

This answers when a record that belongs to no lane is committed. It chooses A:
nothing decides that here. Such a record stays uncommitted in a place git
ignores, and the plan to move records out of the repository decides when and
how it is kept. Row state records written by `release`, `after` and `drop` were
not named in the question, so `docs/specs/local-main-pr-only.md` item 7 still
governs them.

「A」

The question had also named the close record of a lane closed without a merge
among the records of 「Aだ」. This answer narrows that. It chooses A: the
records of a lane closed without a merge (its close record, contract, open
record, items and answers) are carried to main by the session's records PR,
as the earlier answer in `docs/specs/local-main-pr-only.md` round 3 item 4
says. It rejects B: leaving them uncommitted. So 「Aだ」 covers only the
human-input items, answers and withdrawals that belong to no lane.

「検査は作らない。私が気づいたらその都度確認する.」

This answers whether a check should fail when a controller record is left
untracked in the main checkout. It chooses no check.

「未追跡で溜まっているものについては考える必要なし」

This answers what happens to the record files already left untracked in the
main checkout when this lands. Nothing is decided for them.

### Now

In a repository configured by `.agent-harness.json` with a GitHub main
(`docs/specs/local-main-pr-only.md`):

- Local main only fast-forwards to GitHub's main. `harness/farm/integrate.py`
  `fast_forward_remote` runs `git merge --ff-only` and, when local main cannot
  fast-forward, changes nothing and reports why; `follow_remote` runs it from
  `finish_merged` and from every controller pass. The reference-transaction
  hook (`scripts/git-hooks/reference-transaction`, `scripts/repo_policy.py`)
  refuses any other move of local main.
- The controller and the tools it runs write record files untracked into the
  main checkout's working tree and commit them nowhere there:
  - `harness/farm/controller.py` `starting` writes the lane's contract
    `contracts/LANE.toml`; `harness/farm/open_lane.py` writes the lane's open
    record under `docs/lanes/opened/` and commits both only on the lane
    branch ("farm: open LANE");
  - `harness/farm/controller.py` `escalate` writes each human-input item under
    `docs/human-input/items/`;
  - the controller's `answer`, `scripts/todo_v3.py` `resolve-input` and
    `withdraw-input` write answers and withdrawals under
    `docs/human-input/answers/` and `docs/human-input/withdrawals/`;
  - `harness/farm/close_lane.py` writes a close record under
    `docs/lanes/closed/`;
  - `release`, `after` and `drop` write a row state record under `docs/rows/`;
  - when the controller reconciles a lane as REMAINDER or CONSOLIDATE, it
    writes the derived Spec under `docs/specs/`, and `integrate.py`
    `record_commit` copies it from there into the lane's record commit.
- Such a file leaves the main checkout only when a fast-forward brings in the
  same file: `integrate.py` `clear_added_untracked` removes an untracked copy
  whose content equals the incoming file. A lane's PR carries the lane's own
  records; every other one waits for a session to copy it onto its records
  branch (`docs/specs/local-main-pr-only.md` item 7), and one that no session
  carries stays untracked in the main checkout indefinitely.
- The controller, `scripts/todo_v3.py` `lane_records`, `ready_rows`,
  `active_contracts`, `readmitted_rows`, `input_records`, `integrate.py`
  `gather_issues` and `lane_input_files`, and `open_lane.py`'s collision gate
  read these files from the main checkout's working tree, committed or not.
  So a lane, an item or an answer takes effect before the PR that carries it
  merges (`docs/specs/local-main-pr-only.md` items 2 and 5). `open_lane.py`
  loads, hashes and checks the new lane's contract from `--repo` before it
  cuts the worktree.
- `readmitted_rows` holds a row whose lane `close_lane.py --readmit` closed
  until that close record is on local main (`scripts/todo_v3.py`). The session's records PR carries
  the close record there together with the rewritten Spec.
- `harness/farm/open_lane.py` does not count an untracked file under the
  record directories as dirty work in the main checkout.

### Finished behaviour

This holds in a repository configured by `.agent-harness.json` with a GitHub
main.

1. The controller and every tool it runs make no commit, merge or other ref
   move on local main other than `fast_forward_remote`'s `git merge --ff-only`
   to GitHub's main. What refuses any other move is the reference-transaction
   hook's existing rule (`docs/specs/local-main-pr-only.md` item 1): an update
   of local main is allowed only when its current value is an ancestor of the
   new one and the new one is GitHub's main or an ancestor of it. The hook
   judges the values, not the command that makes the move.
2. Nothing the controller or the tools it runs write shows in the main
   checkout's `git status`. Each file they write in the main checkout's
   working tree is under a directory `.gitignore` ignores: the farm's existing
   runtime directories under `_dev/farm/` (`controller/`, `rounds/`,
   `candidates/`, `attest/`) and the record directory of item 3.
3. `.gitignore` ignores `/_dev/farm/records/`. Every file listed under Now is
   written there instead of at its repository path, keeping the relative path
   it has in the repository, uncommitted. That covers the
   contract, the open record, items, answers, withdrawals, close records,
   state records and the derived REMAINDER or CONSOLIDATE Spec. For example,
   the controller's `starting` writes `_dev/farm/records/contracts/LANE.toml`,
   and `escalate` writes `_dev/farm/records/docs/human-input/items/ID.json`.
   `open_lane.py` loads, hashes and checks the new lane's contract there.
   In the new worktree it writes the contract and the open record at their
   repository paths and commits them on the lane branch ("farm: open LANE"),
   as now.
4. `scripts/records.py` gains one place that decides where a record or
   contract of the main checkout is read from. When the root a reader is given
   is the main checkout itself (`records.main_checkout(root)` is that root),
   a repository-relative path resolves to the committed file at that path
   when it exists, and otherwise to the same path under `_dev/farm/records/`.
   A directory listing there is the union of both, and a name present in both
   is read once, from the committed file. Any other root (a lane's worktree,
   the temporary checkout of the judged head that `record_commit` builds and
   on which `registry.close`, `spec.preflight`, `spec.finish` and
   `scripts/check.py` run) is read exactly as now, from that tree alone.
   Every read that today opens a record or a contract at
   `<main checkout>/<path>` goes through it. That covers `records.listing`
   and the readers built on it (`current_rows`, `input_items`, `lanes`,
   `lane_closed`), `records.lane_open_record`, which globs
   `docs/lanes/opened/` itself and so changes on its own,
   `harness/farm/registry.py` `read` and
   `find`, the contract loads of `integrate.py` `gather_issues` check (b),
   `_publish_ready` and `land_once`, `scripts/todo_v3.py` `active_contracts`,
   `open_lane.py`'s collision gate, and
   `skills/herdr-ops/scripts/_worktree.py` `lane_rows` and `farm_lane`, which
   glob `docs/lanes/opened/` and `docs/lanes/closed/` themselves. So a
   running lane is still found there, `spawn.py` still records the lane on a
   worker's ledger entry, `scratch.py` still removes its runs at the close,
   and `deliver.py` still pins quotations to its base commit. So `close_lane.py` (also for
   `--abandon` and `--readmit`) and `scripts/status_view.py` follow without a
   change of their own. A caller that turns a found file into a repository
   path, such as `integrate.py` `lane_own_files`, gets the path without the
   `_dev/farm/records/` prefix. So the lane's own contract and open record are
   still left out of the diff check (c) judges. A lane, an item, an answer or
   a state record therefore still takes effect on the next read, before any PR
   carries it. A running or landing lane still keeps its row out of
   `ready_rows`, its contract still hashes to its anchor, and
   `record_commit` takes the lane's items, answers and withdrawals
   (`lane_input_files`) and the derived Spec from `_dev/farm/records/`, so
   they reach main in the lane's PR, as now.
5. A human-input item, answer or withdrawal that belongs to no lane stays
   uncommitted under `_dev/farm/records/`. When and how it is committed is
   left to the plan to move records out of the repository
   (`docs/specs/local-main-pr-only.md` round 2 item 5), and sessions no longer
   copy such files onto their records branch.
6. Three kinds of record are still carried by the session's records PR, as
   `docs/specs/local-main-pr-only.md` items 2 and 7 and the owner's earlier
   answer (round 3 item 4) say:
   - the records of a lane closed without a merge, that is, by any close
     other than the removal after a merge (`close_lane.py --abandon`,
     `--readmit`, `--keep-branch` or `--row-ended`): its close record and,
     since its branch never reaches main, its open record, contract, items,
     answers and withdrawals;
   - an item, answer or withdrawal of a lane whose PR merged without it,
     because it was written after the lane's last push;
   - the row state records written by `release`, `after` and `drop`,
     including the controller's own drop in `replacement_questions`. So a
     lane's record commit, judging against GitHub's main through its
     overlay, still sees them once that records PR has merged, as now.

   `scripts/records.py carry --worktree PATH`, which will be created, is how
   the session finds and copies them. It fetches GitHub's main and takes
   every file under `_dev/farm/records/` whose repository path GitHub's main
   does not hold, under `contracts/` and the record directories
   (`scripts/records.py` `ALL_DIRS`) only. A contract names its lane by its
   file name, `contracts/LANE.toml`. A derived REMAINDER or CONSOLIDATE Spec
   under `docs/specs/` is never taken: the lane's PR carries it, and one of a
   lane closed without a merge is not carried. It leaves out the items,
   answers and withdrawals that
   belong to no lane (item 5), and the records of a lane that is still open,
   that is, one with an open record and no close record, since that lane's
   PR carries them. It copies each remaining file, unchanged, to its
   repository path in the session's worktree PATH, and prints the copied
   paths. The session commits them there, in place of copying untracked
   files from the main checkout's working tree. A copy under
   `_dev/farm/records/` whose file is already on GitHub's main stays where
   it is: `carry` skips it, and readers take the committed file (item 4).
   `readmitted_rows` is unchanged: it holds the row until the `--readmit`
   close record is on local main, which that records PR brings in with the
   rewritten Spec.

## Non-goals

- A repository with no `.agent-harness.json`, which lands locally, is
  unchanged: its tools keep committing records on main.

- The record files already left untracked in the main checkout before this
  change are not moved, carried or removed by this work.
- No check, in the controller's pass or in `scripts/check.py`, looks for
  controller records left in the main checkout. The owner checks this when
  they notice it.

## Owned paths

- `.agent-harness.json`
- `.gitignore`
- `README.md`
- `_dev/demo/stage4-violation.log`
- `_dev/demo/stage5-violation.log`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/branch-lanes.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-skill.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failure-group-f-ah-20261005-012844.md`
- `docs/specs/failure-group-f-ah-20261005-013018.md`
- `docs/specs/failure-group-f-ah-20261005-013019.md`
- `docs/specs/failure-group-f-ah-20261005-013020.md`
- `docs/specs/failure-group-f-ah-20261005-015947.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/hand-steps.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/idea-merge.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/lane-review.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/ops-clients.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/review-recheck.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-commands.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/team-repo.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `docs/specs/work-placement.md`
- `harness/config/hooks.toml`
- `harness/farm/close_lane.py`
- `harness/farm/collision_check.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/registry.py`
- `harness/farm/row_material.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/git_gate.py`
- `harness/hooks/spec_guard.py`
- `harness/supervisor/supervisor.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks-global/pre-push`
- `scripts/git-hooks-global/reference-transaction`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/pre-push`
- `scripts/git-hooks/reference-transaction`
- `scripts/investigate.py`
- `scripts/land_records.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/prune_tests.py`
- `scripts/records.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/setup_repo.py`
- `scripts/skillctl.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `scripts/try_failure.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/conftest.py`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_scratch.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/hooks/pre-commit`
- `skills/leak-check/leak_scan.py`
- `skills/leak-check/leak_scan.sh`
- `skills/leak-check/reference/gitignore-allowlist.md`
- `skills/leak-check/reference/operating-notes.md`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `skills/leak-check/tests/test_guards.py`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_pr_landing.py`
- `tests/test_status_view.py`
- `tests/test_supervisor.py`
- `tests/test_supervisor_integration.py`


## Execution notes

Lane 111326-1: `scripts/records.py` holds the one place (`STORE`,
`is_main_checkout`, `stores`, `target`, `locate`, `files`, `has_dir`,
`repo_path`). A main checkout is a tree whose `.git` is a directory; it stores
when it also holds `.agent-harness.json`. `records.write` sends the row,
human-input and lane kinds there; failure records are written as before.
Readers given a main checkout take the committed file at a path when it exists
in the working tree, else the stored one; `listing` and `lane_open_record` are
the union. The controller's `starting` writes the contract through `target`,
and `open_lane.py`, `integrate.py` (checks (b), `land_once`,
`finish_landing_records`, `_publish_ready`, `record_commit`), `spec.py`
`binding`, `todo_v3.py` `active_contracts`,
`_worktree.py`, `scratch.py`, `receipt_run.py` and the Supervisor's watched
input directories read through it. `_worktree.py` keeps its own copy of the
union, since the skill does not import agent-harness's `scripts/`.
`carry --worktree PATH` treats a lane as open when it has an open record and
no close record. `tests/test_supervisor_integration.py`'s admission fixture
admitted in the main checkout on main, which this Spec rules out; it now admits
in a session worktree and fast-forwards the clone's main to it.
The merge of main 5aa0088d5 removed the REMAINDER and CONSOLIDATE outcomes
(d-ah-20261112-144903), so no derived Spec is written or carried any more; the
Spec's mentions of it describe nothing in the code.

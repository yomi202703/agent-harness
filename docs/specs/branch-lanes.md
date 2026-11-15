# Branch lanes: an investigation's branch becomes its lane

## Scope

This covers a repository whose `.agent-harness.json` configures a GitHub main
(`landing_mode` `pr`), where a row reaches main only through a PR.

An investigation runs on its own branch and worktree. When the owner adopts
it, the admission is committed on that branch and the same branch becomes the
row's lane, so one lane PR carries the Spec, the admission records, the lane's
open records and the implementation. An adoption no longer lands a records PR.

1. `scripts/investigate.py start` creates the branch `investigate/NAME` from
   the configured remote's main, fetched at start (the local main where the
   repository has no `.agent-harness.json`, as in docs/specs/main-sync.md
   item 6), and checks it out in the
   worktree `investigate-NAME` beside the main checkout (the same parent
   directory `harness/farm/controller.py` puts `lane-LANE` in). The prepared
   Spec `docs/specs/NAME.md` is written in that worktree, not in the main
   checkout, and the investigate agent's herdr pane starts with that worktree
   as its working directory. `_dev/explore/NAME/status.json` records the
   branch and the worktree path; that directory, with the brief, the report,
   the ledger and the bare-check history, stays in the main checkout.
2. `idle` and `bare` read the Spec from the investigation's worktree, and the
   bare check snapshots that worktree's tree and uncommitted Specs, so the
   check reads the Spec against the investigation branch's tree at the time of
   the check. The snapshot adds no earlier investigation's `owner-words.md`
   (docs/specs/discard-words.md item 11). Both find
   `_dev/explore/NAME/` in the main checkout when run from the investigation's
   worktree. `harness/hooks/spec_guard.py` is unchanged: it guards only the
   main checkout, and the agent writes the Spec in its own worktree.
3. `scripts/investigate.py adopt` takes no `--worktree`. It checks the Spec in
   the investigation's worktree against the bare check's `spec_sha256`, merges
   the configured remote's main, fetched now (the local main without
   `.agent-harness.json`), into `investigate/NAME`, so the
   branch holds main's current rows and their states, runs
   `scripts/todo_v3.py admit` in that worktree, so the row's state record, the
   decision unit and the Spec are committed on `investigate/NAME`, and does not
   run `scripts/land_records.py`. The same commit holds one `after` row per
   item of the Spec's `## Follow-ups`, each depending on the admitted row
   (docs/specs/todo-v3.md section 3.7), so they reach main with the lane's
   pull request. That `admit` starts no controller pass of
   its own (`trigger_controller`); the pass in item 4 is the only one
   `adopt` starts. `/adopt NAME yolo` still sets `"yolo": true`
   on the row.
   After that merge, and before admitting, when a dependency the row would be
   admitted with (the idea row's `depends_on`) is not done in the branch's merged state records, `adopt` refuses and
   admits nothing, naming the unfinished rows; the investigation's worktree
   and tab stay as they are, and the owner types `/adopt NAME` again once
   those rows are done on main. That later `/adopt` merges main again, so the
   branch then reads them done and the lane's open sees the row ready.
4. After the admission, `adopt` closes the agent's tab, and only then starts
   a registered controller pass the way `harness/farm/controller.py`
   `detach` does, whose request names the admitted row and the investigation's
   worktree; that pass starts the row's lane from the investigation's branch.
   The lane name is chosen as for any other row. `harness/farm/open_lane.py`
   uses the existing branch and worktree instead of cutting new ones: once
   every open check has passed, the branch `investigate/NAME` is renamed
   `lane/LANE`, and the worktree stays
   at `investigate-NAME`, which the open record stores as the lane's worktree,
   so every later step, the lane's close and the removal of the row's material
   (with that worktree's Claude Code project directory) use it as for any
   lane; the open record and the contract are committed on it
   ("farm: open LANE") as for any lane. The lane's recorded base commit is the
   main commit the investigation's branch last joined, so `validate_lane`
   moves the judged base up to where the lane last joined main, as for every
   lane. The admission commit's row state record and decision unit are the
   admission's, not the worker's change: `validate_lane` and
   `harness/farm/integrate.py` judge them as they judge the lane's own
   contract and open record. The Spec, which the admission commit adds, is
   judged against its content at the
   admission commit instead of at the base or at the lane's merge-base with
   main, by `validate_lane` and by the `notes_only_issue` check
   `scripts/todo_v3.py acceptance` runs: as for every lane's Spec, only its
   Execution notes may differ. The lane then runs, is driven and
   lands like every other lane.
5. The row's open state record, the Spec and the decision unit reach main only
   through that lane's PR. Until then main holds the row as the idea row it was
   at `/investigate`, so no other controller pass dispatches it. Until the lane
   lands, every read the farm and herdr-ops make of this lane's row and Spec
   takes them from the lane's branch (the investigation's worktree, which
   becomes the lane's), not from the main checkout; the set of
   open lanes, the lane registry and the open records are still read from the
   main checkout, as for every lane. The reads this covers are:
   - `scripts/todo_v3.py` `contract_for`, whose committed check reads that
     branch's HEAD (the admission commit);
   - `harness/farm/spec.py` `check_open`, `binding`, `check_lane` and
     `preflight`: the row bound to its Spec, the row ready, the contract
     regenerated and compared, the row's dependencies at landing;
   - `harness/farm/controller.py` `queue_row`, `row_origin` and `spec_blob`,
     so the lane is registered with the admitting session's origin and its
     escalations name that session and runtime;
   - `skills/herdr-ops/scripts/round.py` `main_status`, so the lane's rounds
     see the row open;
   - `harness/farm/integrate.py` `yolo_row` and the landing's row read, so a
     row adopted with `/adopt NAME yolo` has its lane PR merged by the farm
     like any yolo row;
   - `harness/farm/integrate.py` `pr_body`, so the lane PR's "Depends on"
     section shows the dependencies the admission recorded.
6. `adopt` reports the row id; the lane's start is reported by that
   controller pass as for any lane.
7. When the idea row of an investigation that was never adopted ends,
   `harness/farm/row_material.py` also removes the investigation's branch
   `investigate/NAME` and its worktree, with that worktree's Claude Code
   project directory, which `status.json` records, together with the
   investigation's other material.
8. `skills/adopt/SKILL.md` and `skills/investigate/SKILL.md` describe this: the
   adopt command needs no session worktree and lands no records PR, and the
   investigate agent works in its own worktree.

Recording an idea row (`scripts/todo_v3.py idea`) and its records PR through
`scripts/land_records.py` are unchanged.

## Non-goals

A refused lane open after an adoption is not handled: no route back to a
lane is given for it. A Spec with `## Next step of` is not covered by this
adoption.

## Owned paths

- `.agent-harness.json`
- `.gitignore`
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
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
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
- `docs/specs/ops-clients.md`
- `docs/specs/outside-check-oversized-file.md`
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
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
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
- `harness/config/infrastructure-monitor.md`
- `harness/farm/close_lane.py`
- `harness/farm/collision_check.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/registry.py`
- `harness/farm/row_material.py`
- `harness/farm/spec.py`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/spec_guard.py`
- `harness/supervisor/supervisor.py`
- `harness/verify/receipt_run.py`
- `scripts/check_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/git-hooks-global/reference-transaction`
- `scripts/git-hooks/reference-transaction`
- `scripts/investigate.py`
- `scripts/land_records.py`
- `scripts/new_todo.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_pr_landing.py`
- `tests/test_status_view.py`
- `tests/test_supervisor.py`
- `tests/test_supervisor_integration.py`
- `tests/test_supervisor_whoami.py`


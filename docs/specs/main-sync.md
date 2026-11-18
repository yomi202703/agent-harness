# main-sync: integrate.py and the controller judge against GitHub's main, fetched each time

## Scope

The owner said: 「main-sync 手元とGitHubのmainがずれる問題。integrate.pyとcontrollerは毎回GitHubのmainを取ってきて使い、取れなければ止める。controllerの記録は将来リポジトリの外に移す。その方式を採用します。」

Answering whether a failed fetch also asks the owner, and whether the
controller's other reads of main move too, the owner said: 「main-sync 1 止めてログに書くだけ。2 記録を外に移すまでは手元のmainのまま。」

Asked whether, after a failed fetch, the controller should only wait for its
next pass or also retry on its own after a pause, the owner said: 「main-sync 1 あえて決めない。起こることを想定しない。」

Today the local main and GitHub's main drift apart. The controller commits its
own records (escalations in `docs/human-input.jsonl`, lane contracts) directly on
local main and does not push them, and only the PR landing in
`harness/farm/integrate.py` (`pr_land`, `publish_answer`) fetches the configured
remote main. Other readers use the local branch: `integrate.py --check-only`
takes main from `refs/heads/<main_branch>`, the PR body's merge base is taken
against the local branch, and `harness/farm/controller.py` saves the local main
commit as the `--rejoin-main` target when it sends a lane back.

Finished, in a repository whose `.agent-harness.json` is read by
`scripts/repo_policy.py`:

1. **integrate.py fetches GitHub's main each time it needs main.** Every
   decision in `harness/farm/integrate.py` that uses main (the `--check-only`
   trial merge, earlier rows' acceptance and readiness verdict, the PR body's
   merge base, and the existing PR landing steps) uses the commit just fetched
   from the configured remote's main branch by the existing `fetch_main`,
   not the local `refs/heads/<main_branch>`. No path falls back to the local
   branch.
2. **integrate.py stops when GitHub's main cannot be fetched.** A failed fetch or
   unreadable remote main refuses with a message naming the failure: no ready,
   stale-ready or send-back verdict, no PR publication and no merge. The lane's
   state and the recorded owner answer are unchanged. Today a failed `git`
   call exits 1, the same status as a refusal by the six checks; under
   `--check-only` a failed fetch instead exits with a status of its own, listed
   with the other exit codes in the module docstring, so a caller can tell it
   from a refusal.
3. **The controller fetches GitHub's main each time it needs main.** When
   `harness/farm/controller.py` sends a lane back to rejoin main, the commit it
   saves for `--rejoin-main` is GitHub's main as just fetched, not
   `scripts/todo_v3.py`'s local `main_ref`. Its landing preparation and idle
   recheck take their verdict from `integrate.py --check-only` as in item 1.
4. **When the controller cannot fetch GitHub's main, it only stops and writes the
   failure to its log.** This covers its own fetch for `--rejoin-main` and the
   fetch-failure status from `integrate.py --check-only` in landing preparation
   and the idle recheck. The lane is not sent back and not marked
   landing-ready, and it keeps its current state. The controller writes no
   ESCALATION to `docs/human-input.jsonl`, withdraws no pending LANDING item, and
   commits nothing for this stop. When the controller tries again after this
   stop is deliberately left open: the owner does not expect a failed fetch to
   happen. Landing-preparation failures other than a failed fetch are escalated as they
   are today.
5. **The controller's other reads of main stay on local main.** In
   `scripts/todo_v3.py`, the lane registry (`lane_records`) and lane contracts
   (`active_contracts`) are still read from local `main_ref`, and so are the
   ready rows and lane starts that depend on them. This lasts until the
   controller's records move out of the repository.
6. A repository with no `.agent-harness.json` has no configured GitHub main and
   keeps its present behaviour of using the local main.

## Non-goals

- Moving the controller's records out of the repository. The owner named that
  as a later change; this work leaves where those records are written as it is.
- Moving the reads in item 5 to GitHub's main before those records move.
- A retry rule for a failed fetch. Neither waiting for the next pass nor a
  timed retry is required. (The 60-second `INFRASTRUCTURE_PAUSE_S` pause once
  used for an `infrastructure_hold` round is removed: such a round is
  escalated to the main session, docs/specs/escalation.md item 5.)

## Owned paths

- `.agent-harness.json`
- `.gitignore`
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
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/chatgpt-issue-wait.md`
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
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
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
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/hookcheck.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/faults.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks-global/commit-msg`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks-global/pre-push`
- `scripts/git-hooks-global/reference-transaction`
- `scripts/git-hooks/commit-msg`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/pre-push`
- `scripts/git-hooks/reference-transaction`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/adopt/scripts/script_ownership.json`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_pr_landing.py`

Generated by `scripts/todo_v3.py admit`.

## Execution notes

Reconciliation 03caaab15ec271b92a09e296d39c66e4271688a5 t-ah-20261109-011231 DONE: Landed PR #25 for 011231-1 at dbdb68f55eca4fdd823cc602d14bd141761c6d4a


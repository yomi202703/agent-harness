# Readmitting a Spec whose row has an open lane

## Scope

The owner's words (verbatim):

- 2026-11-07, after `/adopt agent-supervisor2` was refused because row
  t-ah-20261103-150258 had an open lane: 「てかlaneがなんで開いていある状態なのか気になるな。そもそもadoptする前にlaneが閉じられるのも気になるが。本来adopt→lane閉じるtodostatus変更自動実行じゃないのかい？」, then 「todoに入れておいて.」
- This investigation, round 1: 「readmit-open-lane レーンが開いている行のSpecを取り込み直すとき、レーンとそのcommitをどうするか決める。」
- This investigation, round 2, answering five questions in order: 「1 adoptがそのまま自分で閉じる。人間がやるのはskill commandを打つこととmergeだけ。2
  別に考える必要はない。閉じたlaneのcommitは捨ててよい。3 holdではない。openにしてcontrollerがすぐ動く。4
  あえて考えない、決めない設計にしたい。5 拒否。」 The questions were: 1 should
  adopt close the open lane itself; 2 what happens to the lane's commits not on
  main; 3 should the row's status change on readmission; 4 does the same rule
  apply when the open lane belongs to another row that carries this row as a
  next step; 5 should adoption wait for, stop, or be refused by a worker that
  is still working.
- This investigation, round 3, answering two questions in order: 「1
  コミットしていない変更も捨てる。2 取り下げる。」 The questions were: 1 when
  the closed lane's worktree holds uncommitted changes, should adopt refuse or
  discard them too; 2 if the row is `waiting_owner` with a pending LANDING
  request, should adopt withdraw that request when it sets the row back to
  open.
- This investigation, round 4, answering two questions in order: 「1
  あえて決めない。2 あえて決めない。」 The questions were: 1 if the row is
  `waiting_owner` on an IRREVERSIBLE or RECURRENCE request, should adopt
  leave that request and the status alone or refuse the readmission; 2 if the
  pending LANDING request also names other rows, should withdrawing it reopen
  those rows as well, or should adopt touch only the readmitted row.

What happens now, in `scripts/todo_v3.py` and `harness/farm/close_lane.py`:

- `scripts/todo_v3.py admit` on a Spec a row already holds refuses with
  "ROW has an open lane or is carried by one; close it before readmission"
  when the readmission would rewrite the Spec (its re-derived Owned paths
  differ from the file, or it has `## Next step of`) and the row is the row of
  an open lane or a next step an open lane carries. A readmission that would
  rewrite nothing is not refused and writes nothing. The code cites the rule
  that an open lane's Spec/contract pair is not extended
  (`docs/specs/todo-v3.md` sections 3.8 and 5.4).
- The refusal names no way forward other than closing the lane. A lane whose
  commits are not on main closes only through `close_lane.py --abandon`, used
  on the owner's word for that lane. It refuses while one of the lane's worker
  tabs is working, and it refuses a worktree holding uncommitted changes
  outside the receipt tree `_dev/farm/`; otherwise it removes the worktree, deletes the branch at its
  recorded tip, and keeps each abandoned commit's hash and subject in
  `contracts/lanes.jsonl` and in the close commit message. No script carries
  a lane's commits onto the readmitted Spec or onto a later lane.
- Closing a lane does not change the row's status. A row that is `open`
  stays `open`, and a later controller pass can open a new lane for it from
  main. `close_lane.py --abandon` does not trigger the controller; an
  ordinary close does.
- A pending LANDING request in `docs/human-input.jsonl` names rows, not a
  lane, and holds those rows in `waiting_owner`. Readmission does not touch
  it. `scripts/todo_v3.py withdraw-input` withdraws one pending LANDING
  request with a reason, keeps it in the file as `withdrawn`, and sets back to
  `open` each row that waited only on it. IRREVERSIBLE and RECURRENCE
  requests are closed only by the owner.

The 2026-11-07 case: lane 150258-1 (opened 2026-11-03T06:05:48Z) was closed by
abandonment at 2026-11-06T20:06:31Z, and the registry lists 38 abandoned
commits. Lane 150258-2 opened for the same row at 2026-11-07T05:32:00Z and has
no close recorded, so the next readmission of `docs/specs/agent-supervisor2.md`
that rewrites it will be refused in the same way.

Finished behaviour:

- When `scripts/todo_v3.py admit` readmits a Spec, would rewrite it, and the
  row is the row of an open lane or a next step an open lane carries, admit
  closes that lane itself and then readmits. It no longer refuses with "close
  it before readmission". The owner's `/adopt` is the owner's word for closing
  that lane; no further owner command, confirmation or answered input is
  needed. The owner types the skill command and merges; nothing else.
- The closed lane's commits that are not on main are discarded, as
  `harness/farm/close_lane.py --abandon` does now: the worktree is removed,
  the branch is deleted at its recorded tip, and each discarded commit's hash
  and subject stay in `contracts/lanes.jsonl` and in the close commit message.
  A lane with no commits outside main is closed as an ordinary close. Nothing
  carries the old commits onto the readmitted Spec or onto the next lane.
- Uncommitted changes in the closed lane's worktree are discarded with it.
  They are not a reason to refuse. Unlike commits, they have no hash, so
  they cannot be recovered after the close.
- A pending LANDING request naming the row is withdrawn, as
  `scripts/todo_v3.py withdraw-input` does now: it stays in
  `docs/human-input.jsonl` as `withdrawn` with a reason naming the
  readmission, and every row that waited only on it goes back to `open`,
  including other rows the request names. Admit adds no rule of its own for
  those other rows; `withdraw-input`'s existing behaviour applies unchanged.
- A pending IRREVERSIBLE or RECURRENCE request is handled by no rule of its
  own. Admit neither withdraws it nor refuses because of it, as now: only the
  owner closes those requests, and a row they hold stays `waiting_owner`.
- After readmission the row is `open`, unless a pending IRREVERSIBLE or
  RECURRENCE request still holds it, and carries no `hold`. The controller is
  triggered at once, so a controller pass can open a new lane for an `open`
  row from main with a fresh contract made from the readmitted Spec.
- The row carried as a next step is not handled as a separate case: the lane
  that holds the row, as `held_rows` in `scripts/todo_v3.py` finds it, is the
  lane admit closes.
- If one of that lane's worker tabs is still working, or the lane cannot be
  closed for any other reason `close_lane.py` already refuses on except
  unlanded commits and uncommitted changes, admit refuses the readmission,
  names that reason, and writes nothing: the Spec, the queue, the input
  requests and the lane stay as they were.
- A readmission that would rewrite nothing still closes no lane and writes
  nothing.

`docs/specs/todo-v3.md` sections 2.6, 3.8 and 5.4 and
`docs/specs/spec-writing.md` state that an open lane's contract is not
extended. They stay true, because the lane is closed, not extended. Where they
or `skills/adopt/SKILL.md` describe a refusal on an open lane at readmission,
they describe this behaviour instead.

## Owned paths

- `.agent-harness.json`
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
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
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
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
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
- `docs/specs/main-sync.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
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
- `docs/specs/t-ah-20261001-233739.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261014-163314.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-122804.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/t-ah-20261017-032330.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/open_lane.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/adopt/scripts/script_ownership.json`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `tests/DELETED.jsonl`
- `tests/test_pr_landing.py`

## Execution notes

Owned paths re-derived on readmission: Readmitting a Spec whose row has an open lane

Implemented (lane 025822-1): `harness/farm/close_lane.py --readmit` is the close
admit makes. It abandons unlanded commits as `--abandon` does, or closes as an
ordinary close when there are none, and removes the worktree with `--force` so
uncommitted changes go with it. A working worker tab and every other refusal still
stand, and it does not trigger the controller. `scripts/todo_v3.py admit` finds
the holding lanes with `holding_lanes` (the `held_rows` rule). Under the queue
lock it runs `--readmit --check-only` for each lane, then withdraws pending
LANDING requests naming the row through `reopen_unwaited`. The row is set `open`
without `hold` unless a pending owner input still names it. After `validate_rows`
the lanes are closed for real, and only then are Spec, queue and inputs written
and committed in one `Readmit` commit, so a refused close writes nothing. The
queue's write receipt is checked before the close. Only a readmission that closes
a lane withdraws a LANDING request; a write refused after the close is not
specially handled: a rerun writes the Spec, and `withdraw-input` withdraws a
request still pending. The CLI's
existing trigger then starts the controller. A readmission that rewrites nothing
closes no lane. Disposable trials in a clone covered
unlanded commits, none, IRREVERSIBLE pending, a working tab (refused, nothing
written), a carried next step and a no-rewrite readmission (no close, no write).
Acceptance: 20/20 passed. Not fixed, outside this Spec: `check_spec_tests`
refuses the readmission of every open Spec whose derived Owned paths list a
`tests/` file, this one included.

Reconciliation 73cdf5c83fae4eb97f3d312cd2d1934684d4639f t-ah-20261107-025822 DONE: Landed PR #37 for 025822-1 at 2bcdc582e3ebd901316f712a1728ceeaf9f25643


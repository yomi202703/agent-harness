# Merge idea rows into a new idea row

## Scope

`scripts/todo_v3.py` gains a `merge` command that gathers the owner's words of
one or more idea rows, and optionally the owner's further words, into one new
idea row, so that one topic is held by one row. Adding words to a single idea
row is the same command with one row.

- `python3 scripts/todo_v3.py merge --row ID [--row ID ...] [--transcript PATH
  [--owner-words WORDS]]` takes idea rows only (`status: "idea"`); a row holding
  a Spec is not merged. There is no upper limit on the number of rows, and a
  row made by `merge` may itself be merged again. With one `--row`, new words through
  `--transcript` are required.
- New words are taken exactly as `idea` takes them (`idea_words`: WORDS
  verbatim inside one human message of the transcript, dated by it; without
  WORDS the latest human message whole).
- The command writes one new idea row with a new id (`allocate_id`), `spec:
  null`, `status: "idea"`, a new field `merged_from` listing the merged rows'
  ids in the order given (a repeated id counts once, at its first place),
  `depends_on` the union of the merged rows' `depends_on` less the merged rows
  themselves, and `p` the smallest `p` among the merged rows. Each merged row
  becomes `dropped`, keeping its `owner_words` and `owner_date`, its reason
  `Merged into NEW_ID`. Every other unfinished row (not `done` or `dropped`)
  whose `depends_on` names a merged row names NEW_ID in its place, as
  `reconcile` moves unfinished dependants to a surviving row. Every row change is one new state record under `docs/rows/`.
- No words are lost. The new row keeps the present shape, one `owner_words`
  string and one `owner_date`. Each merged row gives one piece, and the new
  words, if any, one more piece. A piece from a row without `merged_from` is
  that row's `owner_words` prefixed by its `owner_date` (`YYYY-MM-DD: `); the
  new words' piece is those words prefixed by their message's date the same
  way; a piece from a row with `merged_from` is its `owner_words` unchanged,
  since its pieces already carry their dates. No `owner_words` text is parsed.
  Each piece is placed by one date: a merged row's `owner_date`, or the new
  words' message date. `owner_words` is the pieces ordered by that date, equal
  dates in the order of `--row` with the new words last, separated by one
  blank line. `owner_date` is the oldest of those dates.
- An unknown row, a row that is not an idea row, one row without new words,
  or new words no human message holds is refused before any write.
- `merge` takes no words of approval; a merged row's reason is
  `Merged into NEW_ID` alone. Like `idea`, it commits the change on the
  checkout's branch and lands it through `scripts/land_records.py`
  `land_quietly`, without the owner's merge.
- `todo_v3.py validate` accepts `merged_from` as an optional field: a nonempty
  list of ids of existing rows, not naming the row itself. The idea-row rule
  (`owner_words` a nonempty string, `owner_date` a date) is unchanged and the
  new row satisfies it.
- The new row is started and adopted like any idea row: `/investigate` takes
  it as `--idea-row`, and `scripts/investigate.py` passes its whole
  `owner_words` to the bare check.
- `docs/specs/todo-v3.md` states `merge` in the `idea` section among the ways
  an idea row leaves its status (with adoption, drop and `land`). Its field
  table adds `merged_from`, and states that on a row with `merged_from`,
  `owner_words` is the merged pieces as above, each the owner's verbatim words
  behind its date prefix, and `owner_date` the oldest piece's date.

## Owned paths

- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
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
- `docs/specs/chatgpt-app-uncertain-after-click.md`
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
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/hand-steps.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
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
- `docs/specs/outside-check-material-size.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/review-recheck.md`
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
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/open_lane.py`
- `harness/farm/row_material.py`
- `harness/farm/spec.py`
- `harness/hooks/spec_guard.py`
- `harness/supervisor/supervisor.py`
- `harness/verify/receipt_run.py`
- `scripts/check_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/land_records.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/DELETED.jsonl`
- `tests/test_pr_landing.py`
- `tests/test_supervisor_integration.py`


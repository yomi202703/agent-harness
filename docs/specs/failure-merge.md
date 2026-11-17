# Merge failure records into an idea row

## Scope

A failure record is only a record. In each repository, the owner and the main
session read the list of that repository's failure records that none of its
rows other than dropped ones holds and no discard record names
(`docs/specs/october-failures.md`), and gather the ones they want
investigated together into one idea row with `scripts/todo_v3.py merge`, the
command that already gathers idea rows (`docs/specs/idea-merge.md`). The idea
row is then started and adopted like any idea row. Same-failure links and the
candidate groups built from them are removed.

- `python3 scripts/todo_v3.py merge --row ID [--row ID ...] [--failure ID ...]
  [--summary TEXT]` also takes failure records
  through `--failure`, by id. Like every `todo_v3.py` command it works on the
  repository named by `--root`: a failure is a record of that repository, in
  the place and form `scripts/check_failure_records.py` reads there (its
  failures directory, `FAILURE_DIRS`, holding record files under `records/`,
  `failures.jsonl`, or markdown records), and the new idea row is a row of that repository. A failure is
  merged once it is committed on that repository's main, where the rows that
  name it are; `failures` lists only those, and `merge` refuses an id that is
  not there before any write. A failure filed in the session reaches main
  through the session's own PR, as now, and is merged after. A merge
  takes at least one `--row`: failures are always gathered into idea rows,
  never into a row of their own. One `--row` with one or more `--failure`
  needs no `--summary`; one `--row` alone still needs it.
- The new idea row gains a field `failures`: the failure ids given, in the
  order given, followed by the ids in the merged rows' `failures`, a repeated
  id counting once at its first place. When that list is empty, the row has
  no `failures` field, as an idea-row merge writes today. `merged_from` lists the merged rows as
  now.
- `summary`, `summary_date` and `p` are made from the merged rows and the
  new summary exactly as `merge` makes them now; a failure gives no piece, so
  `summary` holds only the rows' text and the new summary.
- `todo_v3.py validate` accepts `failures` as an optional field: a nonempty
  list of ids of failures in that sense. The idea-row rule (`summary` a
  nonempty string and `summary_date` a date, or, recorded before them,
  `owner_words` and `owner_date`) is unchanged.
- `scripts/investigate.py` gives the bare check, besides the idea row's
  `summary` as what the work was asked to do, each failure the row's
  `failures` names, with its id, `premise` and `broke`, as the failure records
  the work started from. The investigate agent's start brief
  (`brief_text`) holds the same failures, each with its id, `premise` and
  `broke`, after the main session's understanding.
- `python3 scripts/todo_v3.py failures` prints, oldest observed first, each
  failure of the `--root` repository that none of that repository's rows
  other than `dropped` ones names in `failures` (a row dropped by `merge`
  passes its failures to the new row, which names them; a failure of a row
  dropped otherwise is listed again) and no discard record on that
  repository's main names (`docs/specs/october-failures.md` item 3: a
  discarded failure is never listed again, whatever happens to the rows that
  name it), with its id, its observed date, `premise` and
  `broke`. This is the list the owner and the main session check
  before a merge.
- A failure record changes nothing when it is merged, and may be named by
  more than one row. No tool reads anything of a failure but its six original
  fields.
- `docs/failures/links` leaves the record directories of `scripts/records.py`
  (`ALL_DIRS`) and the store directories of
  `scripts/check_failure_records.py`. `docs/failures/status` and
  `docs/failures/events` stay record directories, so their files stay
  excluded from derived Owned paths and never rewritten or deleted, as
  `scripts/check_records.py` checks them now; nothing reads their contents
  as failure data. `scripts/records.py`'s migration of the old shared files writes
  failure records only, no status, link or event.
- `scripts/new_decision.py failure` writes the six original fields only.
- Removed:
  - status (`recorded`, `enforced`, `check`, `tried`, `prevented`) and
    `scripts/try_failure.py`, with their reading and validation in
    `scripts/check_failure_records.py` and `scripts/records.py`; the
    `protected <id>` marker in
    `skills/codex-ops/scripts/tests/test_error_message.py`,
    `skills/codex-ops/scripts/tests/test_f_ah_20261005_013018.py` and
    `skills/codex-ops/scripts/tests/test_resume_cwd.py`, which stay ordinary
    tests;
  - the tests of `tests/test_failures_json.py` whose subject is removed here
    (trials, status and proof, links and groups, collection), the tests of
    filing and validating the six fields staying;
  - collection and review: `skills/leak-check/scripts/collect.py` (`collect`,
    `review`, `reject`, `digest`, `groups`, `gate`) and
    `skills/leak-check/scripts/tests/test_collect.py`, with the events and
    their validation in `check_failure_records.py`; the Collect section of
    `skills/leak-check/SKILL.md` and the collection half of its description,
    and the collection and review caller choices of
    `skills/leak-check/scripts/script_ownership.json`, leak-check keeping its
    scan;
  - same-failure links: the `failure-link` kind of `scripts/new_decision.py`,
    the `docs/failures/relations.jsonl` form and its line in `.gitattributes`;
  - `docs/failures/links/**` in the derivation exclusions of
    `docs/specs/spec-writing.md`.
- `harness/global/reference/governance-failures.md` states the record as its
  six fields, filing as now except that it writes no status, and this merge
  in place of its Recording protection, Same-failure groups, Collection and
  Review sections: failures to
  investigate together are gathered into an idea row by the owner and the main
  session from `todo_v3.py failures`. The what-went-wrong row of
  `harness/global/CLAUDE.md` drops status, the marker and `try_failure.py`,
  and its read column says failures are read through `todo_v3.py failures`
  before a merge, not by collection. Its pointer to `governance-failures.md`, and that file's
  opening line, say to read it before filing a contradicted premise or
  merging failures. `harness/generated/AGENTS.md` is rendered from
  `harness/global/CLAUDE.md`.
  `docs/specs/todo-v3.md` adds `failures` to its field table, `--failure` to
  `merge` and the `failures` command.

## Non-goals

- Deleting the files under `docs/failures/status/` and
  `docs/failures/events/`: a lane cannot own a record directory's files, and
  taking the two directories out of the record directories while their files
  remain would let derivation read them and lanes rewrite them. The files
  and the two directories' places in `ALL_DIRS`, `check_failure_records.py`
  and `spec-writing.md` are removed together in one later change, the main
  session's own PR after this work lands, merged by the owner.

## Owned paths

- `.gitattributes`
- `AGENTS.md`
- `README.md`
- `WINDOWS.md`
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
- `docs/specs/branch-lanes.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/check-skill.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-no-main.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-judge-backends.md`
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
- `docs/specs/guard-removal.md`
- `docs/specs/hand-steps.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/idea-merge.md`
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
- `harness/farm/registry.py`
- `harness/farm/row_material.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/render_guard.py`
- `harness/hooks/spec_guard.py`
- `harness/supervisor/supervisor.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/check_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/git-hooks/pre-commit`
- `scripts/governance_docs.py`
- `scripts/investigate.py`
- `scripts/land_records.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/records.py`
- `scripts/render_harness.py`
- `scripts/run_todo_done.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `scripts/try_failure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/codex-ops/scripts/tests/test_error_message.py`
- `skills/codex-ops/scripts/tests/test_f_ah_20261005_013018.py`
- `skills/codex-ops/scripts/tests/test_resume_cwd.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/SKILL.md`
- `skills/leak-check/leak_scan.py`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/script_ownership.json`
- `skills/leak-check/scripts/tests/test_collect.py`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/KEEP.jsonl`
- `tests/test_failures_json.py`
- `tests/test_harnessctl.py`
- `tests/test_pr_landing.py`
- `tests/test_supervisor.py`
- `tests/test_supervisor_integration.py`


## Execution notes

- `scripts/check_failure_records.py` keeps the six-field check for every form and the staged rewrite/delete refusal over `records/`, `status/` and `events/`; `committed_failures(root, revision)` reads a repository's failures at a revision, and `todo_v3.py` reads them at its main ref. A JSON line's other keys (an old `status`) are ignored, not refused.
- `todo_v3.py validate` accepts a `failures` id found on main or at the checkout's HEAD; `merge` accepts only ids on main.
- `todo_v3.py failures` prints one JSON line per failure: `id`, `observed` (provenance `observed=`, else `date=`), `premise`, `broke`; ties by id.
- `scripts/check_repo_shape.py` also drops `docs/failures/links` from its record directories.
- Removed tests are in `tests/DELETED.jsonl` under d-ah-20261112-154603; their `tests/EVIDENCE.jsonl` and `tests/KEEP.jsonl` lines are gone.

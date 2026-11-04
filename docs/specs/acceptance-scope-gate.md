# Admission refuses an Acceptance that runs more than its own work

## Scope

On 2026-11-04 the owner saw lanes run the whole test suite from their
Acceptance and said: 「Acceptanceに変なやつが紛れ込んでるのが原因だな。」,
「今後はacceptanceに入らないようにtodoに残しておこうか」 and, asked whether a
mechanical refusal at admission should be kept as a held row, 「todoに残す」.

`docs/specs/acceptance-rules.md` (row t-ah-20261104-182021) writes the rule
into `docs/specs/spec-writing.md` and `docs/specs/todo-v3.md` section 2.4: an
Acceptance does not run `scripts/check.py`, a whole `tests/` or
`skills/*/scripts/tests` suite, or `scripts/check_test_evidence.py` with guard
execution, and is not a program inlined in `python3 -c`. That rule is text an
investigator reads; nothing refuses an Acceptance that breaks it. Today
`command_line` in `scripts/todo_v3.py` refuses only chaining, pipes,
redirection, backgrounding and command substitution. At this writing the
Acceptance of `docs/specs/failures-json.md` runs `scripts/check.py` inside
`python3 -c`, and that of `docs/specs/chatgpt-issue-wait.md` runs the whole
`skills/chatgpt-app/scripts/tests` suite.

When this work is finished, `scripts/todo_v3.py admit` and `scripts/todo_v3.py
validate` refuse, for a new admission, an Acceptance whose command:

- names `scripts/check.py`;
- runs `scripts/check_test_evidence.py` with the option that executes every
  registered guard (the option `docs/specs/acceptance-rules.md` adds; its
  related-change and node-id options stay allowed);
- passes `tests`, `tests/`, or a `skills/<name>/scripts/tests` directory itself
  (not a file or `file::test` under it) to `pytest` or `unittest`;
- runs `python`, `python3` or a versioned Python with `-c`.

The refusal names the piece it found and points to the rule in
`docs/specs/spec-writing.md`. This is a fixed-string check of the command's
words, not a judgement of what the Acceptance means
(`docs/specs/todo-v3.md` sections 9.3 and 14.5). Rows already admitted keep
their Acceptance; `validate` does not refuse them.

`tests/test_acceptance_scope_gate.py` will be created, with one line per test
in `tests/EVIDENCE.jsonl`. In a temporary repository it admits a Spec for each
refused form and checks the refusal names the piece, admits a Spec whose
Acceptance runs one named test file and checks it passes, and checks that
`validate` still passes a queue holding an earlier row with a refused form.

This row is held until `docs/specs/acceptance-rules.md` has landed, because the
guard-execution option it refuses is added there.

## Owned paths

- `README.md`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-012150.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-003132.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/guard-removal.md`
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
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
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
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_test_evidence.py`
- `scripts/check_todo.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/setup_repo.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/tests/EVIDENCE.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_acceptance_scope_gate.py`
- `tests/test_evidence_guards.py`
- `tests/test_failure_guards.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`

Written by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -m pytest -q tests/test_acceptance_scope_gate.py`

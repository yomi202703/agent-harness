# Resolve failure group f-ah-20261005-013020

## Scope

### The owner's words (verbatim)

- 2026-11-09, quoted in `docs/specs/failure-auto-resolve.md`: 「1 全部対象。ただし先に過去の失敗と同じものかをチェックする段階を通す。2 mainではなくworkerの方が良い。controllerが失敗ごとにworkerを立てる。」
- 2026-11-09, quoted there too: 「4 そのまとまりに入れて直し直す。statusはrecordedに戻す。私には報告だけ。」「4 まとまりで1つの確かめと試しで足りる。」

### Now

- `harness/farm/controller.py` started this lane for one candidate group
  that `skills/leak-check/scripts/collect.py groups` formed from the records'
  premise shape in `docs/failures/failures.jsonl` and the links in
  `docs/failures/relations.jsonl`:

  - `f-ah-20261005-013020` (recorded): When the codex API refuses a request, the `error` event's `message` string is the API's message, so printing it is the ERROR line.
    Source: skills/codex-ops/scripts/client.py, outcome() as first written on 2026-10-03

- Where the work lands: a `stop` check is a hook declared in
  `harness/config/hooks.toml`; when no existing hook fits, the worker may
  create `harness/hooks/f_ah_20261005_013020.py` for it. A `fix` is made in the files the listed records
  name as their source, and its check beside the code it changes.

### Finished

1. The worker decides which listed records are the same failure. Each
   decision is one link appended with
   `python3 scripts/new_decision.py failure-link --subject <id> --object <id> --actor <lane>`;
   when no link exists yet, `docs/failures/relations.jsonl` will be created
   by the first one;
   a listed record judged a different failure gets no link and is not
   changed here, and the report names it.
2. When a listed `enforced` record is the same failure and that failure
   reproduces, it joins the group: it is set back to `recorded` and its
   `prevented` is removed in `docs/failures/failures.jsonl`, and the group is
   fixed again. The report and Execution notes name each such record as
   reopened; this is told to the owner, not asked.
3. In this order: check that the failure reproduces, analyse the cause, write
   the check, see it fail, fix, see it pass.
4. The group is resolved by one check and one trial: one record of the group
   carries `check` and `tried` (`stop` with its earlier commit, or `fix`), and
   `python3 scripts/try_failure.py <id>` run once makes every record of the
   group `enforced`. `python3 scripts/check_failure_records.py` passes. The
   cause and the fix are not written into any failure record.
5. A failure that does not reproduce and whose condition is not known stays
   `recorded`: the worker appends
   `blocked: [key=not-reproduced] <ids>: <what was tried>` to its status file,
   which escalates it to the owner. No network check or link to other
   metadata is added.

## Owned paths

- `.gitattributes`
- `README.md`
- `_dev/measure/2026-08-12-seats-first-real-panel/README.md`
- `_dev/measure/2026-08-12-seats-first-real-panel/briefs.json`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `_dev/skill-policy-handoff.md`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/failures/relations.jsonl`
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
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-skill.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failure-group-f-ah-20261005-012844.md`
- `docs/specs/failure-group-f-ah-20261005-013018.md`
- `docs/specs/failure-group-f-ah-20261005-013019.md`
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
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/main-sync.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/skill-commands.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `harness/config/hooks.toml`
- `harness/config/settings.toml`
- `harness/farm/controller.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/f_ah_20261005_013020.py`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/render_harness.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `scripts/try_failure.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/codex-ops/scripts/tests/test_resume_cwd.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/leak-check/SKILL.md`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_harnessctl.py`

## Execution notes

- Group: `f-ah-20261005-013020` alone; no other record was listed, so no
  same-failure link was appended and no record was reopened.
- Reproduced offline: a live `codex exec --output-schema` with `allOf` on
  codex-cli 0.167.0 was stopped by the plan's usage limit before the API saw
  the schema, so the recorded event shape (the API's pretty-printed JSON
  error inside the `error` event's `message`) was fed to `outcome()`. With
  `_error_text`'s nested unwrap removed the ERROR line is the JSON dump.
- Check (`fix`): `skills/codex-ops/scripts/tests/test_error_message.py`. The
  trial's before is `da72ca6a8`, `client.py` without the nested unwrap (red);
  its commit is `0d3121fa2`, which restores it and adds the test (green). The
  unwrap entered `client.py` in `733f08d6a`, the rewrite that also introduced
  `outcome()`; its parent has no `outcome()`, so a red there would only be an
  AttributeError, and the reconstructed base reproduces the recorded dump.
  `try_failure.py` recorded the record `enforced`; `check_failure_records.py`
  passes.

Reconciliation 15059e3fc4a6051d8b61810285057b66e67de9a7 t-ah-20261109-183916 DONE: Landed PR #46 for 183916-1 at a047c4a2b58562767574eae7091cfeb41c1f503a


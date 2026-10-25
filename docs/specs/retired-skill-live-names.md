## Scope

Lane 182517-1 (row t-ah-20261015-182517) reported live mentions of the retired seats and grill-run skills outside its Owned paths. The session answered that they get their own row. seats was retired by d-ah-20261014-142644 and grill-run by d-ah-20261016-171129.

The mentions:

- `harness/config/settings.toml:60-68`: the `SEATS_DEFAULT_RUNTIME` setting and its comment. Remove both.
- `harness/global/CLAUDE.md:53`: the clause "starting a seats run requires the owner". Remove only that clause. Then regenerate `harness/generated/AGENTS.md` with `python3 scripts/render_harness.py`.
- `scripts/run_todo_done.py:255`: a comment naming grill-run. Reword it without the name.
- `skills/herdr-ops/scripts/round.py:1123`: the `--round-offset` help text naming grill-run's controller. Reword it without the name, and keep the option.
- `skills/leak-check/leak_scan.sh:243`: a comment naming seats replay. Reword it without the name.

`scripts/check_todo.py` keeps its legacy-v2 mention.

Do not add kept tests.

## Owned paths

- `AGENTS.md`
- `README.md`
- `WINDOWS.md`
- `_dev/demo/stage3-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-015947.md`
- `docs/failures/f-ah-20261005-111717.md`
- `docs/failures/f-ah-20261005-112323.md`
- `docs/failures/f-ah-20261005-120320.md`
- `docs/failures/f-ah-20261006-121138.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261010-113020.md`
- `docs/human-input.jsonl`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/controller.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/leak-scan-no-writes.json`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `harness/config/hooks.toml`
- `harness/config/settings.toml`
- `harness/farm/controller.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/global/reference/governance-todo.md`
- `harness/hooks/obs_budget.py`
- `harness/hooks/render_guard.py`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/git-hooks/pre-commit`
- `scripts/governance_docs.py`
- `scripts/harnessctl.py`
- `scripts/hook_probe.py`
- `scripts/new_todo.py`
- `scripts/render_harness.py`
- `scripts/rika/rika.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/deadcode/reference/protocol.md`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/leak-check/hooks/pre-commit`
- `skills/leak-check/hooks/pre-push`
- `skills/leak-check/leak_scan.py`
- `skills/leak-check/leak_scan.sh`
- `skills/leak-check/reference/gitignore-allowlist.md`
- `skills/leak-check/reference/operating-notes.md`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `skills/leak-check/tests/EVIDENCE.jsonl`
- `skills/leak-check/tests/no_writes.py`
- `skills/leak-check/tests/test_guards.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`

## Acceptance

`python3 -c 'import subprocess as s,sys;f=["harness/config/settings.toml","harness/global/CLAUDE.md","harness/generated/AGENTS.md","scripts/run_todo_done.py","skills/herdr-ops/scripts/round.py","skills/leak-check/leak_scan.sh"];o=s.run(["git","grep","-n","-i","-E","seats|grill-run|grill_run","--"]+f,capture_output=True,text=True).stdout;print(o);sys.exit(1 if o else s.run([sys.executable,"scripts/render_harness.py","--check"]).returncode)'`

## Execution notes

Reconciliation 7f6ad132835d8ce9caf562cd14ed52f0de17807a t-ah-20261020-024348 DONE: Landed on owner word 取り込み

## Source text

# Remove the remaining live mentions of retired seats and grill-run

## Scope

Lane 182517-1 (row t-ah-20261015-182517) reported live mentions of the retired seats and grill-run skills outside its Owned paths. The session answered that they get their own row. seats was retired by d-ah-20261014-142644 and grill-run by d-ah-20261016-171129.

The mentions:

- `harness/config/settings.toml:60-68`: the `SEATS_DEFAULT_RUNTIME` setting and its comment. Remove both.
- `harness/global/CLAUDE.md:53`: the clause "starting a seats run requires the owner". Remove only that clause. Then regenerate `harness/generated/AGENTS.md` with `python3 scripts/render_harness.py`.
- `scripts/run_todo_done.py:255`: a comment naming grill-run. Reword it without the name.
- `skills/herdr-ops/scripts/round.py:1123`: the `--round-offset` help text naming grill-run's controller. Reword it without the name, and keep the option.
- `skills/leak-check/leak_scan.sh:243`: a comment naming seats replay. Reword it without the name.

`scripts/check_todo.py` keeps its legacy-v2 mention.

Do not add kept tests.

## Owned paths

## Acceptance

## Execution notes

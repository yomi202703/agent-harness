# Guard removal: keep exec-guard, git-gate and the append-only guard

## Scope

Apply d-ah-20261019-010950. The owner said: 「じゃあ残すべき場所を残して,他は片付けましょうか.まずは片付けからやりたい.」

Finished behaviour:

- The skill-lifecycle Stop hook no longer exists: `harness/hooks/skill_lifecycle_guard.py` is deleted and no hook configuration or generated output registers it.
- `scripts/git-hooks/pre-commit` no longer runs `check_skill_lifecycle.py` or `check_doc_script_gate.py`.
- The doc-script gate no longer exists: `scripts/check_doc_script_gate.py` is deleted and nothing runs or imports it.
- `scripts/check_todo.py` no longer refuses or fails on expired rows; the expiry rule and its `--expired` audit are gone.
- The global dispatcher's governance gate (`scripts/git-hooks-global/pre-commit`, `scripts/governance_gate.py`) runs only the decision-record check; it no longer runs `check_always_loaded.py`, `check_todo.py` or `check_failure_records.py`.
- exec-guard, `harness/hooks/git_gate.py` and the decision-record append-only check in `scripts/git-hooks/pre-commit` keep their current behaviour.
- `scripts/check_skill_lifecycle.py` and `scripts/check_todo.py` remain as scripts for their other callers.
- Documentation, tests and evidence lines that describe a removed guard as present are updated or removed.

## Owned paths

- `harness/hooks/skill_lifecycle_guard.py`
- `harness/config/**`
- `harness/global/reference/**`
- `harness/farm/integrate.py`
- `scripts/git-hooks/**`
- `scripts/git-hooks-global/**`
- `scripts/governance_gate.py`
- `scripts/governance_docs.py`
- `scripts/check.py`
- `scripts/check_todo.py`
- `scripts/check_doc_script_gate.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/new_todo.py`
- `tests/test_harness_guards.py`
- `README.md`

## Acceptance

`bash -c '! test -e harness/hooks/skill_lifecycle_guard.py && ! test -e scripts/check_doc_script_gate.py && ! grep -rq "skill_lifecycle_guard\|check_doc_script_gate" harness/config harness/generated scripts && ! grep -q check_skill_lifecycle scripts/git-hooks/pre-commit && ! grep -q EXPIRY_DAYS scripts/check_todo.py && ! grep -q "check_todo.py\|check_always_loaded.py\|check_failure_records.py" scripts/governance_gate.py && grep -q check_decision_records.py scripts/governance_gate.py && grep -q check_decision_records scripts/git-hooks/pre-commit && test -e harness/hooks/git_gate.py && python3 scripts/check_todo.py docs/TODO.jsonl && python3 scripts/render_harness.py --check'`

## Non-goals

No change to exec-guard, git-gate, or the decision-record checks themselves. No change to `docs/decisions/**`, `contracts/**` or another repository.

## Execution notes

Reconciliation 4611d0f266672f4016a0c42f794941f822591de5 t-ah-20261019-011011 DONE: Removed guards per d-ah-20261019-010950; round 4 reviewer ok


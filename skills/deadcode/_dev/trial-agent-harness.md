# agent-harness trial — 2026-10-06

Command: `python3 skills/deadcode/scripts/deadcode.py scan . --json skills/deadcode/_dev/trial-scan.json`.
Exit: 0. Branch: `lane/deadcode-harness-1`. Base revision: `020846fe8fef1a402c6a0390fbdef6b481a53647`.
The scan includes the uncommitted new skill and excludes all `_dev/` directories.
The JSON/stdout files were temporary local measurements; the status/count/top-ten
receipt below is the committed trial artifact. No candidate was deleted.

## Detector status

| Detector | Observed version | Status | Reason |
|---|---|---|---|
| vulture | vulture 2.16 | ran | completed |
| deadcode | 2.4.1 | ran | completed |
| ruff | ruff 0.15.11 | ran | completed |
| knip | 6.13.1 | not_run | no package.json in scan inventory |
| references | 1 | ran | completed |

## Counts

| Unit | Findings |
|---|---:|
| symbol | 133 |
| unreachable | 0 |
| export | 0 |
| file | 2 |
| script | 51 |
| dependency | 0 |

Zeros are findings within the executed adapters, not proof of complete coverage.
In particular Knip did not run; exports/dependencies are uncovered. Symbol
counts include imports and locals. Files/scripts use literal references and
remain low-confidence candidates. Empty Python files may also be reported by
deadcode. The merge keeps each detector's confidence evidence, even when another
detector supplies the overall higher confidence.

## Ten highest-confidence findings

Order is confidence descending, then path, line, symbol and unit. These are the
literal top ten, rather than a selection of more appealing candidates.

| # | Subject | Unit | Detector / confidence | Triage | Evidence and disposition |
|---|---|---|---|---|---|
| 1 | `skills/codex-ops/scripts/tests/test_client.py:86` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 2 | `skills/codex-ops/scripts/tests/test_client.py:105` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 3 | `skills/codex-ops/scripts/tests/test_client.py:123` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 4 | `skills/codex-ops/scripts/tests/test_client.py:136` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 5 | `skills/codex-ops/scripts/tests/test_client.py:141` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 6 | `skills/codex-ops/scripts/tests/test_client.py:156` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 7 | `skills/codex-ops/scripts/tests/test_client.py:174` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 8 | `skills/codex-ops/scripts/tests/test_client.py:305` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 9 | `skills/codex-ops/scripts/tests/test_client.py:325` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |
| 10 | `skills/codex-ops/scripts/tests/test_client.py:339` — `tested` | symbol | vulture; high (100%) | framework or hook entrypoint | Pytest injects the `tested` fixture by argument name; its body monkeypatches `client.check_version`. Retain. |

The inspected `skills/codex-ops/scripts/tests/test_client.py:33–36` declares
`@pytest.fixture` and `tested(monkeypatch)`, which replaces `client.check_version`
with the admitted test version. The listed test arguments request that fixture
for its side effect; removing them would change test execution even when the
parameter value is unread. Vulture's 100% means lexical variable non-use, not
100% confidence that fixture removal preserves behavior. This is concrete
framework wiring, not a speculative excuse to discard scanner evidence.


## Distinct high-confidence subjects — round 2

A fresh scan on 2026-10-06 after the round-2 parser/test changes retained counts
of symbol 133, file 2 and script 51. The literal top ten above remain one
pytest-fixture pattern. The following are the next five high-confidence subjects
in scan order with a different file, followed by a distinct unused-local pattern
later in the same report. They expand triage without replacing the top ten or
turning lexical confidence into deletion permission.

| Subject | Unit | Detector / confidence | Triage and disposition |
|---|---|---|---|
| `skills/deadcode/scripts/tests/test_deadcode.py:56` — `canned` | symbol | vulture; high (100%) | Framework entrypoint. The `canned` fixture monkeypatches `run_adapter`; pytest requests its side effect by argument name. Retain. |
| `skills/docops/scripts/verify_migration.py:27` — `option_string` | symbol | vulture; high (100%) | Framework callback. `Literal.__call__` implements the `argparse.Action` callback signature; the optional argument is unread but is part of that interface. Retain. |
| `skills/herdr-ops/scripts/pending.py:12` — `Path` | symbol | Ruff F401; high | Unused import candidate. The module imports `pathlib.Path` but uses `os.path` for its paths; no `Path` read appears in the inspected source. Keep for an isolated import-removal batch with the herdr-ops checks; outside this worker's edit scope. |
| `skills/herdr-ops/scripts/tests/test_review_summary.py:1` — `json` | symbol | Ruff F401; high | Unused import candidate. The test delegates report parsing to `F.run` and never reads `json`. Keep for a separately verified cleanup batch; outside this worker's edit scope. |
| `skills/herdr-ops/scripts/tests/test_spawn.py:7` — `flags` | symbol | Ruff F401; high | Imported module with unread binding. The only `flags` token is the import. Import-time side effects remain unproved; inspect that module before proposing removal. Retain pending that check. |
| `tests/test_docops_fleet_readonly.py:91` — `payload` | symbol | Ruff F841; high | Unused local candidate. `payload = self.sweep()` precedes the subprocess check of the recorded file but the value is never read. Preserve the `self.sweep()` call: it creates the record being checked. A future batch may remove only the binding and run this test. Outside this worker's edit scope. |

No candidate in this table was changed. The callback, unused import and unused
local cases give the owner additional patterns to review, with concrete limits
on what a possible cleanup would remove.

No cleanup batch was attempted, so there is no deletion verification receipt.
The scanner's acceptance suite is recorded in the worker report. Re-running
against another revision or after added documentation can change literal-reference
counts. This first cut intentionally leaves dynamic/external use to triage.

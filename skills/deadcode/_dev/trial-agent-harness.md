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

No cleanup batch was attempted, so there is no deletion verification receipt.
The scanner's acceptance suite is recorded in the worker report. Re-running
against another revision or after added documentation can change literal-reference
counts. This first cut intentionally leaves dynamic/external use to triage.

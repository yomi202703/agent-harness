# Codex runs receive their prompt on stdin, so large prompts start

## Scope

On 2026-10-31 the owner chose 「直して」 for this question: 「source-json2 を完了させるため、Codex の外部チェックが大きな資料（1MB超）で起動できない不具合を、ハーネス側で直してよいですか？（プロンプトをコマンド引数ではなく標準入力で渡すよう修正します）」

`skills/codex-ops/scripts/client.py` builds `codex exec` with the prompt as the last argv element (`exec_argv`), and `run_exec` runs it with stdin closed. On macOS the argv and environment together are limited to 1048576 bytes (ARG_MAX), so a prompt near or over 1 MB fails before codex starts with `[Errno 7] Argument list too long: 'codex'`. The herdr-ops outside check (`skills/herdr-ops/scripts/outside_check.py`) calls `run_exec`, and its material for the sonylife demo lane source-json2 includes `spec/input-format.json` (1.18 MB), so every Codex outside check on that lane stops as `outside_incomplete`. Because a clean check is always confirmed by the other family, that lane cannot complete.

`codex exec [PROMPT]` and `codex exec resume [SESSION_ID] [PROMPT]` both read the prompt from stdin when PROMPT is `-` (codex `--help`, measured 2026-10-31).

When this work is finished, `run_exec` passes `-` as the prompt argument on both the fresh and the resume form and writes the prompt, UTF-8 encoded, to the process's stdin, which is then closed. A prompt larger than ARG_MAX starts codex. The prompt text that reaches codex is byte-identical to the one the caller passed. `exec_argv` called without the new option still returns the prompt as the last argv element, so callers that own their process keep working. Every existing check in `skills/codex-ops/scripts/tests` still passes.

`skills/codex-ops/scripts/tests/test_prompt_stdin.py` will be created. With a fake runner it checks that `run_exec`, fresh and with `resume=`, passes `-` in argv and hands the exact prompt as stdin input; with a fake `codex` executable on PATH (a script that records its stdin and prints a minimal valid `--json` stream and answer file, with the version check satisfied the way the existing tests satisfy it) it checks that a 1.5 MB prompt reaches the process intact.

## Owned paths

- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-013019.md`
- `docs/failures/f-ah-20261005-013020.md`
- `docs/failures/f-ah-20261023-012151.md`
- `docs/failures/f-ah-20261023-020448.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-035125.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261026-132650.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/human-input.jsonl`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182517.md`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/codex-ops/scripts/tests/test_prompt_stdin.py`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `tests/test_failure_guards.py`

## Acceptance

`python3 -m pytest -q skills/codex-ops/scripts/tests`

## Execution notes

- `run_exec` uses `prompt_stdin=True` to place `-` in fresh and resumed argv and passes the exact UTF-8 prompt bytes to `subprocess.run(input=...)`, which closes stdin after writing. `exec_argv` retains prompt-in-argv behavior by default.
- Added six regression cases in `test_prompt_stdin.py`; before the fix, both 1.5 MiB process cases reproduced `[Errno 7] Argument list too long`. After the fix, both processes received all 1572864 bytes, including Unicode and CRLF, through EOF. RED/GREEN evidence is recorded in the test directory's `EVIDENCE.jsonl`.
- Existing checks changed with the transport: the codex-ops cwd guard's fake runner (`test_guard.py`) only gained the `input` parameter, its assertions unchanged; the herdr-ops outside-check guard (`test_guards.py::test_even_outside_check_resumes_without_shell_and_supplies_whole_material`) now asserts `argv[-1] == '-'` and reads the prompt from `input`; the fake codex in `docs/specs/inv-outside-codex4.md` Acceptance now asserts `a[-1]=='-'` and reads the prompt from stdin.
- `python3 scripts/todo_v3.py acceptance --row t-ah-20261031-153526` ran the Acceptance command successfully: 13 passed.

Reconciliation 3e525ff1b191b5e8c5bae83ed5760599078bd688 t-ah-20261031-153526 DONE: Landed PR #1 for 153526-1 at 500c316084b447a90a2e82ed2de3d997666c9b79


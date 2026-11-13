# Outside check: split ChatGPT material only above about 1 MB

## Scope

The owner said: 「ちょっとあまりにも切り出してchatgptに送りすぎでは？閾値が低そう」, then 「1mbあたりでも良さそうだよね.」

`skills/herdr-ops/scripts/outside_check.py:70` sets `CHATGPT_PROMPT_TARGET_BYTES = 200_000`. On 2026-10-19 an investigation (read-only) found that every ChatGPT outside check since splitting landed was split into 3 or 4 conversations (materials of 386,848 to 603,909 bytes), that the only recorded ground for 200,000 is one 873,578-byte send that timed out after 1800 s, and that `skills/chatgpt-app` refuses a prompt only above about 100 MiB.

Finished behaviour:

- `CHATGPT_PROMPT_TARGET_BYTES` is `1_000_000`, and the comment above it states the owner's choice instead of presenting 200,000 as practical.
- Splitting otherwise behaves as `docs/specs/outside-check-split-material.md` describes.

## Owned paths

- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/tests/**`

## Acceptance

`bash -c '/usr/bin/grep -qx "CHATGPT_PROMPT_TARGET_BYTES = 1_000_000" skills/herdr-ops/scripts/outside_check.py && python3 -m pytest -q skills/herdr-ops/scripts/tests'`

## Non-goals

No change to how parts are packed, to the Opus check, or to `skills/chatgpt-app`. No send to ChatGPT as part of the work or its checks.

## Execution notes

Reconciliation ed8223dc641d4e07da6c21dd6246c1e8b2cd090d t-ah-20261019-132503 DONE: Committed on main at the owner's word to change the threshold first; acceptance passed


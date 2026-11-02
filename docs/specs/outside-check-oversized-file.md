# The outside check answers a file too large for any conversation as unavailable

## Scope

On 2026-10-31 the owner chose 「直して」 when the session asked whether the harness may fix the Codex outside check failing to start on material over 1 MB. t-ah-20261031-153526 moved the prompt to stdin; the same failure remains one layer further in.

`skills/herdr-ops/scripts/outside_check.py` serves files the outside reviewer requests in `need`. A request over the conversation budget (`CONVERSATION_BUDGET_BYTES`, 1,000,000) splits into separate conversations, each starting with shared context plus whole files, and an indivisible section may exceed the packing target. A single tracked file larger than the budget therefore becomes one conversation larger than any client accepts. On 2026-10-31, in the sonylife demo lane source-json2 (round directory srcj2b, round 3), the Codex reviewer asked for `spec/input-format.json` (about 1.2 MB). The split part holding it was 1,343,843 bytes, and Codex refused the turn: `Input exceeds the maximum length of 1048576 characters ... input_too_large`. The check stopped as `outside_incomplete`. Any lane whose tree holds a file over the budget can be stopped this way, so the lane can never complete. Bare Opus has a finite context too.

When this work is finished, a requested tracked file whose own text cannot fit in one conversation with its shared context within `CONVERSATION_BUDGET_BYTES` is not sent. It is answered in the conversation that asked, in the same way as a path that is not tracked text at the commit. The answer names the path, its size in bytes and the budget, and says it is too large to send whole. The `rally.json` turn records the path as answered unavailable with that reason. Such a path counts as answered for split progression. The check continues and can complete with the other material. `skills/herdr-ops/SKILL.md` and `skills/herdr-ops/reference/ops/readers-writers.md`, which describe the budget and splitting, say so. Files that fit are still sent whole and never truncated, for both clients. Initial material (the changed files) follows the same rule: a changed file too large for any conversation is listed with its size as too large to send instead of being packed.

`skills/herdr-ops/scripts/tests/test_outside_oversized.py` will be created. With fake clients and a temporary repository, a request for a tracked file over the budget gets the unavailable answer and the check completes. A request for a file under the budget is still sent whole. A changed file over the budget is listed and not packed.

## Owned paths

- `docs/failures/f-ah-20261005-153842.md`
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261023-012151.md`
- `docs/failures/f-ah-20261023-020448.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-035125.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261024-150249.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261028-213359.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/t-ah-20261013-210908.md`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/operations.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `tests/test_failure_guards.py`

## Acceptance

`python3 -m pytest -q skills/herdr-ops/scripts/tests/test_outside_oversized.py`

## Execution notes

Implemented UTF-8 whole-file fit checks against shared conversation context.
Oversized requests receive an unavailable answer in the asking conversation,
recorded on the asking turn in `rally.json`; other requested files continue in
a later turn or through splitting. Material and further turns leave
`NOTICE_RESERVE_BYTES` (16,384) of the budget so that notice normally fits in
the asking conversation; a file fits only with that reserve left. Notices
that no longer fit in what remains (a batch longer than the reserve, or notice
turns that spent it) travel with the split, recorded there, instead of
overflowing. The authority is checked beside the whole header too and listed
when it cannot fit. Oversized
changed files, including a changed authority file, are listed with their size
instead of including their text; a non-authority file's own diff stays in the
shared diff while it fits (a one-line edit to a large file stays reviewable),
and is left out only when it cannot fit; a changed file that is not UTF-8
text is judged by its own diff and listed with its stored size; every fit check counts the whole
shared header, deleted file names, the PR-body check's RECORDS and PR BODY and the Opus list of documents the authority names included; a changed
authority's text is counted once. Both client prompts and the
budget/splitting documentation describe this behavior.

Acceptance: `python3 -m pytest -q skills/herdr-ops/scripts/tests/test_outside_oversized.py`
passes all 34 cases with fake clients and temporary repositories; no live
client was called. Each guard's RED/GREEN evidence is in the skill test ledger.

The new SKILL.md paragraph was reviewed as prose: it describes behavior that
`outside_check.py` enforces and adds no rule left to move, so
`skills/herdr-ops/scripts/script_ownership.json` stays `reviewed-clear` with
its fingerprint refreshed to the current SKILL.md (commit b7a9b4ad1).

Reconciliation a68a2e9d4659a745c6e78c6ed483d018cfd0ff4d t-ah-20261031-173648 DONE: Landed PR #2 for 173648-1 at 19469de19b6925379f4205b7abf8fa00a36e2eeb


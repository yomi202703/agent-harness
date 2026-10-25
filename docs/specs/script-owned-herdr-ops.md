# herdr-ops: script-owned rules

## Scope

Apply the policy in Source text to the herdr-ops skill, working from its inventory record `skills/herdr-ops/scripts/script_ownership.json` (landed by t-ah-20261015-213020). For each remaining rule, either move it into code, so a script detects, enforces or refuses it and a failure prints an ERROR line and a NEXT line naming the move, or, if only the calling agent can make that choice, keep it in `skills/herdr-ops/SKILL.md` as an English caller choice. Then remove the moved prose from `skills/herdr-ops/SKILL.md`, review the skill again, and update its record: the new `reviewed_sha256`, no `remaining_rules`, `status` `reviewed-clear`. 

Files this row works in: `skills/herdr-ops/SKILL.md`, `skills/herdr-ops/scripts/script_ownership.json`, `skills/herdr-ops/scripts/_common.py`, `skills/herdr-ops/scripts/_reports.py`, `skills/herdr-ops/scripts/_worker_failure.py`, `skills/herdr-ops/scripts/deliver.py`, `skills/herdr-ops/scripts/deny_delegation.py`, `skills/herdr-ops/scripts/deny_herdr_commands.py`, `skills/herdr-ops/scripts/outside_check.py`, `skills/herdr-ops/scripts/pin_check.py`, `skills/herdr-ops/scripts/review_summary.py`, `skills/herdr-ops/scripts/round.py`, `skills/herdr-ops/scripts/spawn.py`.

Remaining rules from the inventory:

- `controller-boundary` (SKILL.md lines 18-18, mixed-choice-and-mechanics): Keep controller task judgment; inspect actual hooks before removing enforceable restrictions and rely on pin_check for the pin.
- `held-by-code` (SKILL.md lines 22-26, already-in-code-or-interface): Remove the Held by code catalogue; preserve JSON stdout while adding the required ERROR/NEXT stderr contract at common error boundaries.
- `answer-report-boundary` (SKILL.md lines 30-32, needs-enforcement-review): Keep session authority choices; verify the no-send-keys boundary and generated brief/report checks in code before reducing these instructions.
- `rounds-answers` (SKILL.md lines 42-96, already-in-code-or-interface): Move deterministic process descriptions to executable help; remove stale v2 quotation/owner-answer descriptions while preserving current Spec behavior.
- `readers-writers` (SKILL.md lines 103-121, already-in-code-or-interface): Remove repeated orchestration implementation; retain decisions about the meaning of a defect.
- `material-recovery` (SKILL.md lines 122-124, needs-enforcement-review): Review overlapping recovery/material prose by paragraph before removing it; code owns transport/retry behavior.
- `outside-material` (SKILL.md lines 125-141, already-in-code-or-interface): Use outside_check.py for the request/budget protocol and remove the duplicated material transport narrative.
- `closures-repeats` (SKILL.md lines 142-169, mixed-choice-and-mechanics): Keep the judgment whether a defect holds and what approach to take; leave syntax, labels and recovery flag refusal to the scripts.
- `read-next` (SKILL.md lines 181-190, needs-enforcement-review): Retain only pointers requiring caller judgment; put detectable error-specific reading instructions in runtime NEXT messages.

## Owned paths

- `docs/failures/f-ah-20261005-153841.md`
- `docs/failures/f-ah-20261005-153842.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261009-161132.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261021-172152.md`
- `docs/failures/f-ah-20261021-194815.md`
- `docs/failures/f-ah-20261021-201356.md`
- `docs/failures/f-ah-20261023-010012.md`
- `docs/failures/f-ah-20261023-012151.md`
- `docs/failures/f-ah-20261023-020448.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-035125.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261023-145551.md`
- `docs/failures/f-ah-20261024-015334.md`
- `docs/failures/f-ah-20261024-032428.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261024-143010.md`
- `docs/failures/f-ah-20261024-150249.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/controller.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/contract-0.9.0.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/mid-task-restart.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_run_state.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_delegation.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/measure.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/pin_check.py`
- `skills/herdr-ops/scripts/publish_report.py`
- `skills/herdr-ops/scripts/review_summary.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/script_ownership.json`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`

## Acceptance

`python3 -c 'import json,subprocess,sys; k=sys.argv[1]; p="skills/"+k+"/scripts/script_ownership.json"; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]==k]; a=subprocess.run(["git","log","--diff-filter=A","--format=%H","--",p],capture_output=True,text=True).stdout.split(); o=json.loads(subprocess.run(["git","show",a[-1]+":"+p],capture_output=True,text=True,check=True).stdout) if a else {}; t=open("skills/"+k+"/SKILL.md",encoding="utf-8").read(); left=[x["id"] for x in o.get("remaining_rules",[]) if x["excerpt"] in t]; print(r.stderr.strip(), "status:", s and s[0]["status"], "verbatim:", left); sys.exit(r.returncode or not a or not s or s[0]["status"]!="reviewed-clear" or bool(left))' herdr-ops`

## Non-goals

Do not change another skill, `skills/herdr-ops/scripts/non_grill_inventory.py`, or any other skill's inventory record. Do not record the final decision unit.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Only landing, irreversible acts and recurrence require the owner.

## Execution notes

Reconciliation c736c27f1d0ea60b1214a8587567744a9ab22162 t-ah-20261025-160311 DONE: Landed on owner word 取り込み

## Source text

Child of t-ah-20261015-213020, split by the owner's answer 「仕様を分ける」 (2026-10-25) to escalation e8a675acb7fffce00df5. Parent Source text (excerpt): Apply the chatgpt-app and codex-ops principle to every skill outside the grill family (owner 2026-10-05 「同じ方針を当てはめましょう grill系以外の全てのskillで」; d-ah-20261003-092159, d-ah-20261003-101812): whatever a script can detect, enforce or refuse leaves SKILL.md for code; a failure prints an ERROR line and a NEXT line naming the move; SKILL.md keeps only the choices the calling agent alone makes, in English. ... each skill then gets its own lane row from that inventory.

# chatgpt-app: script-owned rules

## Scope

Apply the policy in Source text to the chatgpt-app skill, working from its inventory record `skills/chatgpt-app/scripts/script_ownership.json` (landed by t-ah-20261015-213020). For each remaining rule, either move it into code, so a script detects, enforces or refuses it and a failure prints an ERROR line and a NEXT line naming the move, or, if only the calling agent can make that choice, keep it in `skills/chatgpt-app/SKILL.md` as an English caller choice. Then remove the moved prose from `skills/chatgpt-app/SKILL.md`, review the skill again, and update its record: the new `reviewed_sha256`, no `remaining_rules`, `status` `reviewed-clear`. 

Files this row works in: `skills/chatgpt-app/SKILL.md`, `skills/chatgpt-app/scripts/script_ownership.json`, `skills/chatgpt-app/scripts/agent.py`, `skills/chatgpt-app/scripts/ask.py`, `skills/chatgpt-app/scripts/client.py`, `skills/chatgpt-app/scripts/outcomes.py`, `skills/chatgpt-app/scripts/tests/test_e2e_reply.py`, `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`.

Remaining rules from the inventory:

- `launcher` (SKILL.md lines 8-8, already-in-code-or-interface): Retain a minimal entrypoint example; remove repeated launcher/owner-boundary implementation prose.
- `invocation` (SKILL.md lines 13-16, already-in-code-or-interface): Keep caller judgment about a separate submission; move deterministic status/sequence explanations into launcher help.
- `durability` (SKILL.md lines 27-27, already-in-code-or-interface): Remove duplicated implementation narrative after verifying the durable supervisor path.
- `prompt-input` (SKILL.md lines 31-31, already-in-code-or-interface): Rely on executable input validation and CLI help; retain only prompt-content choices.
- `deadline` (SKILL.md lines 33-33, already-in-code-or-interface): Remove numeric defaults and timing mechanics from SKILL.md; retain choosing effort keep when meaningful.
- `outcomes` (SKILL.md lines 35-37, already-in-code-or-interface): Use runtime ERROR/NEXT diagnostics and inspection output instead of repeating codes and record fields.
- `fetch-reply` (SKILL.md lines 39-41, already-in-code-or-interface): Expose interface facts in executable help; keep the question/follow-up choice in SKILL.md.
- `allocation` (SKILL.md lines 45-49, already-in-code-or-interface): Remove repeated managed-runtime configuration and owner-command refusal prose; retain whether to show an issued conversation.
- `maintenance` (SKILL.md lines 55-57, already-in-code-or-interface): Keep repair references conditional; point code callers at client docstrings and remove lifecycle details.
- `repair-verification` (SKILL.md lines 61-63, needs-enforcement-review): Give repair verification a script entrypoint that selects the required existing checks and emits ERROR/NEXT on refusal; do not create conversations during inventory.

## Owned paths

- `docs/failures/f-ah-20261020-165211.md`
- `docs/failures/f-ah-20261021-194649.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261026-014340.md`
- `docs/failures/f-ah-20261026-022907.md`
- `docs/failures/f-ah-20261026-041029.md`
- `docs/human-input.jsonl`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-replace-held-draft.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261017-032330.md`
- `skills/chatgpt-app/SKILL.md`
- `skills/chatgpt-app/reference/faq.md`
- `skills/chatgpt-app/reference/owner-view.md`
- `skills/chatgpt-app/reference/parallel.md`
- `skills/chatgpt-app/reference/ui-contract.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/scripts/outcomes.py`
- `skills/chatgpt-app/scripts/render_check.py`
- `skills/chatgpt-app/scripts/script_ownership.json`
- `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`
- `skills/chatgpt-app/scripts/tests/test_e2e_reply.py`
- `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`
- `skills/chatgpt-app/scripts/tests/test_send_guards.py`
- `skills/herdr-ops/scripts/outside_check.py`

## Acceptance

`python3 -c 'import json,subprocess,sys; k=sys.argv[1]; p="skills/"+k+"/scripts/script_ownership.json"; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]==k]; a=subprocess.run(["git","log","--diff-filter=A","--format=%H","--",p],capture_output=True,text=True).stdout.split(); o=json.loads(subprocess.run(["git","show",a[-1]+":"+p],capture_output=True,text=True,check=True).stdout) if a else {}; t=open("skills/"+k+"/SKILL.md",encoding="utf-8").read(); left=[x["id"] for x in o.get("remaining_rules",[]) if x["excerpt"] in t]; print(r.stderr.strip(), "status:", s and s[0]["status"], "verbatim:", left); sys.exit(r.returncode or not a or not s or s[0]["status"]!="reviewed-clear" or bool(left))' chatgpt-app`

## Non-goals

Do not change another skill, `skills/herdr-ops/scripts/non_grill_inventory.py`, or any other skill's inventory record. Do not record the final decision unit.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Only landing, irreversible acts and recurrence require the owner.

## Execution notes

Owned paths re-derived on readmission: Owner lifted the 2026-10-24 stop on ChatGPT rows

Reconciliation 8bd83e9d9489031d9968a8e6b71908138178b232 t-ah-20261025-160258 CONTINUE: Owner 2026-10-27 「再開してOK」 lifts the hold 「chatgpt系のtodoは全部停止にしてほしい」 recorded in 8bd83e9d; the off file is gone

Lane `160258-1`, attempt `41dfd864deeb49b2ac6b1de40024c361`: reviewed all
ten inventory groups against the runtime. SKILL.md now retains caller choices,
a minimal launcher example and conditional repair/API references. Launcher and
direct CLI help expose invocation sequencing, durable supervisor behavior,
input/options, fetch schema and managed/owner interfaces; client docstrings
describe the fetch contract. Existing runtime outcome formatting now includes
an ERROR summary before the final NEXT for every nonzero direct outcome,
including unsettled fetches; the existing fetch guard and its evidence were
updated for that adopted diagnostic requirement.

`agent.py verify --area AREA [--real-app]` selects retained checks. The repairer
classifies the changed behavior: prompt loading, insertion, sending or
stored-prompt/completion verification requires both existing real-app suites;
documentation/help and other maintenance selects guards only. Missing/invalid
areas and missing explicit live opt-in refuse with ERROR/NEXT before running
checks. Guard subprocesses clear CHATGPT_APP_E2E even when inherited. Live checks
stream the existing conversation-id receipts and stop on failure; no new
permanent tests were added.

Acceptance passed (`reviewed-clear`, `verbatim: []`). The verification entrypoint
passed with 102 guards and three opt-in real-app tests skipped. Disposable probes
covered check selection, refusals, inherited opt-in removal, subprocess failure,
private invocation/log permissions, detached launch, one supervisor child and
durable inspection. The updated unsettled-fetch guard was RED against baseline
ask.py and GREEN with the new diagnostics. Skill validation and diff whitespace
checks passed. No real conversations were created during this inventory; prompt
loading/insertion/click/proof logic was not changed. The inventory fingerprint
was recomputed after reviewing the final caller-only prose. TODO, decisions,
other skills and landing remain with the controller/owner.

Reconciliation c48cb6d6160e8c5fad33a530e419a039fdfb5269 t-ah-20261025-160258 DONE: Landed 160258-1 at dbc2632d6737f2b333549fb6dd3e60c37f8fcd04

## Source text

Child of t-ah-20261015-213020, split by the owner's answer 「仕様を分ける」 (2026-10-25) to escalation e8a675acb7fffce00df5. Parent Source text (excerpt): Apply the chatgpt-app and codex-ops principle to every skill outside the grill family (owner 2026-10-05 「同じ方針を当てはめましょう grill系以外の全てのskillで」; d-ah-20261003-092159, d-ah-20261003-101812): whatever a script can detect, enforce or refuse leaves SKILL.md for code; a failure prints an ERROR line and a NEXT line naming the move; SKILL.md keeps only the choices the calling agent alone makes, in English. ... each skill then gets its own lane row from that inventory.

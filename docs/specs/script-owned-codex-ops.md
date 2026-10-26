# codex-ops: script-owned rules

## Scope

Apply the policy in Source text to the codex-ops skill, working from its inventory record `skills/codex-ops/scripts/script_ownership.json` (landed by t-ah-20261015-213020). For each remaining rule, either move it into code, so a script detects, enforces or refuses it and a failure prints an ERROR line and a NEXT line naming the move, or, if only the calling agent can make that choice, keep it in `skills/codex-ops/SKILL.md` as an English caller choice. Then remove the moved prose from `skills/codex-ops/SKILL.md`, review the skill again, and update its record: the new `reviewed_sha256`, no `remaining_rules`, `status` `reviewed-clear`. 

Files this row works in: `skills/codex-ops/SKILL.md`, `skills/codex-ops/scripts/script_ownership.json`, `skills/codex-ops/scripts/client.py`.

Remaining rules from the inventory:

- `shared-client` (SKILL.md lines 8-15, already-in-code-or-interface): Retain one client example; remove implementation facts and review call sites for bypasses rather than relying on the prose prohibition.
- `access-mechanics` (SKILL.md lines 17-20, mixed-choice-and-mechanics): Keep why to choose an access mode; leave allowed values, profile restrictions and API defaults to client documentation and refusals.
- `error-format` (SKILL.md lines 26-26, already-in-code-or-interface): Keep only following the runtime NEXT action; remove the duplicated exception/output contract.
- `admission-update` (SKILL.md lines 31-32, already-in-code-or-interface): Replace admission/configuration descriptions with a conditional maintenance pointer; code owns pin checks and upgrade mechanics.

## Owned paths

- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-013019.md`
- `docs/failures/f-ah-20261005-013020.md`
- `docs/failures/f-ah-20261021-160118.md`
- `docs/failures/f-ah-20261021-163826.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/script_ownership.json`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/flags.py`

## Acceptance

`python3 -c 'import json,subprocess,sys; k=sys.argv[1]; p="skills/"+k+"/scripts/script_ownership.json"; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]==k]; a=subprocess.run(["git","log","--diff-filter=A","--format=%H","--",p],capture_output=True,text=True).stdout.split(); o=json.loads(subprocess.run(["git","show",a[-1]+":"+p],capture_output=True,text=True,check=True).stdout) if a else {}; t=open("skills/"+k+"/SKILL.md",encoding="utf-8").read(); left=[x["id"] for x in o.get("remaining_rules",[]) if x["excerpt"] in t]; print(r.stderr.strip(), "status:", s and s[0]["status"], "verbatim:", left); sys.exit(r.returncode or not a or not s or s[0]["status"]!="reviewed-clear" or bool(left))' codex-ops`

## Non-goals

Do not change another skill, `skills/herdr-ops/scripts/non_grill_inventory.py`, or any other skill's inventory record. Do not record the final decision unit.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Only landing, irreversible acts and recurrence require the owner.

## Execution notes

Reconciliation 49898a17c9e6ecd32de4f99090684b2f189d22f9 t-ah-20261025-160302 DONE: Landed on owner word 取り込み

## Source text

Child of t-ah-20261015-213020, split by the owner's answer 「仕様を分ける」 (2026-10-25) to escalation e8a675acb7fffce00df5. Parent Source text (excerpt): Apply the chatgpt-app and codex-ops principle to every skill outside the grill family (owner 2026-10-05 「同じ方針を当てはめましょう grill系以外の全てのskillで」; d-ah-20261003-092159, d-ah-20261003-101812): whatever a script can detect, enforce or refuse leaves SKILL.md for code; a failure prints an ERROR line and a NEXT line naming the move; SKILL.md keeps only the choices the calling agent alone makes, in English. ... each skill then gets its own lane row from that inventory.

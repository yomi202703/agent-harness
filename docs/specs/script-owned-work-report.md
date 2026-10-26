# work-report: script-owned rules

## Scope

Apply the policy in Source text to the work-report skill, working from its inventory record `skills/work-report/scripts/script_ownership.json` (landed by t-ah-20261015-213020). For each remaining rule, either move it into code, so a script detects, enforces or refuses it and a failure prints an ERROR line and a NEXT line naming the move, or, if only the calling agent can make that choice, keep it in `skills/work-report/SKILL.md` as an English caller choice. Then remove the moved prose from `skills/work-report/SKILL.md`, review the skill again, and update its record: the new `reviewed_sha256`, no `remaining_rules`, `status` `reviewed-clear`. 

Files this row works in: `skills/work-report/SKILL.md`, `skills/work-report/scripts/script_ownership.json`, `skills/work-report/scripts/fill_report.py`, `skills/work-report/scripts/gather.sh`.

Remaining rules from the inventory:

- `interface` (SKILL.md lines 8-8, already-in-code-or-interface): Keep minimal entrypoint discovery; use executable help rather than repeating form and refusal behavior.
- `source-reading` (SKILL.md lines 14-14, mixed-choice-and-mechanics): Keep weighing work areas as judgment; make mechanically verifiable source completeness explicit in gather/fill output rather than a prose checklist.
- `body-style` (SKILL.md lines 15-15, mixed-choice-and-mechanics): Retain manager-oriented content judgment; verify structural rules in code and remove the already-enforced style/field grammar from SKILL.md.
- `fixed-fields` (SKILL.md lines 16-17, mixed-choice-and-mechanics): Keep special-notes/output choices; defaults, override and overwrite behavior stay in CLI help and validation.
- `completion` (SKILL.md lines 27-27, mixed-choice-and-mechanics): Consider a printable full-body/path receipt from the writer; keep audience assessment and source-limitation explanation with the caller.

## Owned paths

- `docs/specs/t-ah-20261015-213020.md`
- `skills/work-report/SKILL.md`
- `skills/work-report/scripts/fill_report.py`
- `skills/work-report/scripts/gather.sh`
- `skills/work-report/scripts/script_ownership.json`

## Acceptance

`python3 -c 'import json,subprocess,sys; k=sys.argv[1]; p="skills/"+k+"/scripts/script_ownership.json"; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]==k]; a=subprocess.run(["git","log","--diff-filter=A","--format=%H","--",p],capture_output=True,text=True).stdout.split(); o=json.loads(subprocess.run(["git","show",a[-1]+":"+p],capture_output=True,text=True,check=True).stdout) if a else {}; t=open("skills/"+k+"/SKILL.md",encoding="utf-8").read(); left=[x["id"] for x in o.get("remaining_rules",[]) if x["excerpt"] in t]; print(r.stderr.strip(), "status:", s and s[0]["status"], "verbatim:", left); sys.exit(r.returncode or not a or not s or s[0]["status"]!="reviewed-clear" or bool(left))' work-report`

## Non-goals

Do not change another skill, `skills/herdr-ops/scripts/non_grill_inventory.py`, or any other skill's inventory record. Do not record the final decision unit.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Only landing, irreversible acts and recurrence require the owner.

## Execution notes

Reconciliation c456c65a2ac487d55447be5ec62ab47d2acdc9e5 t-ah-20261025-160322 DONE: Landed on owner word 取り込み

## Source text

Child of t-ah-20261015-213020, split by the owner's answer 「仕様を分ける」 (2026-10-25) to escalation e8a675acb7fffce00df5. Parent Source text (excerpt): Apply the chatgpt-app and codex-ops principle to every skill outside the grill family (owner 2026-10-05 「同じ方針を当てはめましょう grill系以外の全てのskillで」; d-ah-20261003-092159, d-ah-20261003-101812): whatever a script can detect, enforce or refuse leaves SKILL.md for code; a failure prints an ERROR line and a NEXT line naming the move; SKILL.md keeps only the choices the calling agent alone makes, in English. ... each skill then gets its own lane row from that inventory.

# deadcode: script-owned rules

## Scope

Apply the policy in Source text to the deadcode skill, working from its inventory record `skills/deadcode/scripts/script_ownership.json` (landed by t-ah-20261015-213020). For each remaining rule, either move it into code, so a script detects, enforces or refuses it and a failure prints an ERROR line and a NEXT line naming the move, or, if only the calling agent can make that choice, keep it in `skills/deadcode/SKILL.md` as an English caller choice. Then remove the moved prose from `skills/deadcode/SKILL.md`, review the skill again, and update its record: the new `reviewed_sha256`, no `remaining_rules`, `status` `reviewed-clear`. `skills/deadcode/reference/protocol.md` also carries workflow rules; review it with SKILL.md and move its checkable steps into code too.

Files this row works in: `skills/deadcode/SKILL.md`, `skills/deadcode/scripts/script_ownership.json`, `skills/deadcode/scripts/deadcode.py`, `skills/deadcode/reference/protocol.md`.

Remaining rules from the inventory:

- `coverage` (SKILL.md lines 14-14, mixed-choice-and-mechanics): Keep uncertainty/triage choices; derive coverage status in the emitted report and give unrun adapters actionable ERROR/NEXT diagnostics.
- `capabilities` (SKILL.md lines 18-18, already-in-code-or-interface): Remove repeated capability facts from SKILL.md; use executable help for limits and keep semantic reachability judgments with the caller.
- `protocol` (SKILL.md lines 16-16, needs-enforcement-review): Review the linked protocol as well as SKILL.md; add code for checkable cleanup/report steps instead of hiding prose rules behind the link.

## Owned paths

- `docs/specs/investigate-tool.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-213020.md`
- `skills/deadcode/SKILL.md`
- `skills/deadcode/_dev/trial-agent-harness.md`
- `skills/deadcode/reference/protocol.md`
- `skills/deadcode/scripts/deadcode.py`
- `skills/deadcode/scripts/script_ownership.json`

## Acceptance

`python3 -c 'import json,subprocess,sys; k=sys.argv[1]; p="skills/"+k+"/scripts/script_ownership.json"; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]==k]; a=subprocess.run(["git","log","--diff-filter=A","--format=%H","--",p],capture_output=True,text=True).stdout.split(); o=json.loads(subprocess.run(["git","show",a[-1]+":"+p],capture_output=True,text=True,check=True).stdout) if a else {}; t=open("skills/"+k+"/SKILL.md",encoding="utf-8").read(); left=[x["id"] for x in o.get("remaining_rules",[]) if x["excerpt"] in t]; print(r.stderr.strip(), "status:", s and s[0]["status"], "verbatim:", left); sys.exit(r.returncode or not a or not s or s[0]["status"]!="reviewed-clear" or bool(left))' deadcode`

## Non-goals

Do not change another skill, `skills/herdr-ops/scripts/non_grill_inventory.py`, or any other skill's inventory record. Do not record the final decision unit.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Only landing, irreversible acts and recurrence require the owner.

## Execution notes

Reconciliation 033040b50f70ef096b28a3789cc0fb3a46def682 t-ah-20261025-160306 DONE: Landed on owner word 取り込み

## Source text

Child of t-ah-20261015-213020, split by the owner's answer 「仕様を分ける」 (2026-10-25) to escalation e8a675acb7fffce00df5. Parent Source text (excerpt): Apply the chatgpt-app and codex-ops principle to every skill outside the grill family (owner 2026-10-05 「同じ方針を当てはめましょう grill系以外の全てのskillで」; d-ah-20261003-092159, d-ah-20261003-101812): whatever a script can detect, enforce or refuse leaves SKILL.md for code; a failure prints an ERROR line and a NEXT line naming the move; SKILL.md keeps only the choices the calling agent alone makes, in English. ... each skill then gets its own lane row from that inventory.

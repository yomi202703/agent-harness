# xlsx-router: script-owned rules

## Scope

Apply the policy in Source text to the xlsx-router skill, working from its inventory record `skills/xlsx-router/scripts/script_ownership.json` (landed by t-ah-20261015-213020). For each remaining rule, either move it into code, so a script detects, enforces or refuses it and a failure prints an ERROR line and a NEXT line naming the move, or, if only the calling agent can make that choice, keep it in `skills/xlsx-router/SKILL.md` as an English caller choice. Then remove the moved prose from `skills/xlsx-router/SKILL.md`, review the skill again, and update its record: the new `reviewed_sha256`, no `remaining_rules`, `status` `reviewed-clear`. The converter is an external checkout (XLSX_JSF_HOME); enforce at the owned wrapper and reader.

Files this row works in: `skills/xlsx-router/SKILL.md`, `skills/xlsx-router/scripts/script_ownership.json`, `skills/xlsx-router/scripts/xlsx_artifact.sh`, `skills/xlsx-router/scripts/xlsx_read.py`.

Remaining rules from the inventory:

- `converter` (SKILL.md lines 8-8, already-in-code-or-interface): Keep one entrypoint example and semantic limitations; move schema/capability details into executable help and report output.
- `destination` (SKILL.md lines 12-12, mixed-choice-and-mechanics): Keep choice of exceptional location and replacement authority; leave deterministic defaults and overwrite checks to the wrapper.
- `manifest-routing` (SKILL.md lines 13-14, needs-enforcement-review): Provide a manifest/format-aware reader with bounded JSONL access rather than depending on a never-load-whole prose instruction; keep deciding whether layout matters.
- `all-sheets` (SKILL.md lines 15-15, needs-enforcement-review): Derive all-sheet inventory mechanically and check multi-sheet reader coverage; relationships still need caller judgment.
- `hygiene-report` (SKILL.md lines 16-17, needs-enforcement-review): Add an actionable error/summary boundary that retains all unsupported/unrepresented names and the original-needed verdict; review data exposure constraints before reducing the prose.

## Owned paths

- `docs/specs/t-ah-20261015-213020.md`
- `skills/xlsx-router/SKILL.md`
- `skills/xlsx-router/docs/artifact.md`
- `skills/xlsx-router/docs/multi_sheet.md`
- `skills/xlsx-router/scripts/script_ownership.json`
- `skills/xlsx-router/scripts/xlsx_artifact.sh`
- `skills/xlsx-router/scripts/xlsx_read.py`
- `skills/xlsx-router/scripts/xlsx_to_html.py`

## Acceptance

`python3 -c 'import json,subprocess,sys; k=sys.argv[1]; p="skills/"+k+"/scripts/script_ownership.json"; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]==k]; a=subprocess.run(["git","log","--diff-filter=A","--format=%H","--",p],capture_output=True,text=True).stdout.split(); o=json.loads(subprocess.run(["git","show",a[-1]+":"+p],capture_output=True,text=True,check=True).stdout) if a else {}; t=open("skills/"+k+"/SKILL.md",encoding="utf-8").read(); left=[x["id"] for x in o.get("remaining_rules",[]) if x["excerpt"] in t]; print(r.stderr.strip(), "status:", s and s[0]["status"], "verbatim:", left); sys.exit(r.returncode or not a or not s or s[0]["status"]!="reviewed-clear" or bool(left))' xlsx-router`

## Non-goals

Do not change another skill, `skills/herdr-ops/scripts/non_grill_inventory.py`, or any other skill's inventory record. Do not record the final decision unit. Do not modify the external converter checkout.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Only landing, irreversible acts and recurrence require the owner.

## Execution notes

Reconciliation ae34a699a3cd8187313d5a292efe762a1d86a562 t-ah-20261025-160326 DONE: Landed 160326-1 at 45388fb80a8ad9e9df3707c4fd7e58c8661485a6

## Source text

Child of t-ah-20261015-213020, split by the owner's answer 「仕様を分ける」 (2026-10-25) to escalation e8a675acb7fffce00df5. Parent Source text (excerpt): Apply the chatgpt-app and codex-ops principle to every skill outside the grill family (owner 2026-10-05 「同じ方針を当てはめましょう grill系以外の全てのskillで」; d-ah-20261003-092159, d-ah-20261003-101812): whatever a script can detect, enforce or refuse leaves SKILL.md for code; a failure prints an ERROR line and a NEXT line naming the move; SKILL.md keeps only the choices the calling agent alone makes, in English. ... each skill then gets its own lane row from that inventory.

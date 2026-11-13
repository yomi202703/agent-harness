# leak-check: script-owned rules

## Scope

Apply the policy in Source text to the leak-check skill, working from its inventory record `skills/leak-check/scripts/script_ownership.json` (landed by t-ah-20261015-213020). For each remaining rule, either move it into code, so a script detects, enforces or refuses it and a failure prints an ERROR line and a NEXT line naming the move, or, if only the calling agent can make that choice, keep it in `skills/leak-check/SKILL.md` as an English caller choice. Then remove the moved prose from `skills/leak-check/SKILL.md`, review the skill again, and update its record: the new `reviewed_sha256`, no `remaining_rules`, `status` `reviewed-clear`. The scan CLI is `skills/leak-check/leak_scan.sh` with `skills/leak-check/leak_scan.py`; the inventory's hand-off asks this row to own them.

Files this row works in: `skills/leak-check/SKILL.md`, `skills/leak-check/scripts/script_ownership.json`, `skills/leak-check/hooks/pre-commit`, `skills/leak-check/leak_scan.py`, `skills/leak-check/leak_scan.sh`, `skills/leak-check/scripts/collect.py`, `skills/leak-check/leak_scan.sh`, `skills/leak-check/leak_scan.py`, `skills/leak-check/hooks/pre-commit`.

Remaining rules from the inventory:

- `scan-contract` (SKILL.md lines 8-16, mixed-choice-and-mechanics): Keep scan target/privacy choices; remove duplicated mechanics and make scan failures print ERROR/NEXT in addition to the existing GATE contract.
- `collect-order` (SKILL.md lines 20-20, mixed-choice-and-mechanics): Keep owner authorization and premise interpretation; enforce mechanical review prerequisites rather than restating the order.
- `collect-format` (SKILL.md lines 29-29, already-in-code-or-interface): Expose withheld/unknown actions in runtime output; remove collection/storage implementation prose.
- `review-values` (SKILL.md lines 31-31, already-in-code-or-interface): Keep the semantic choice of outcome; remove option/value grammar and ensure every review refusal includes NEXT.

## Owned paths

- `WINDOWS.md`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-015947.md`
- `docs/failures/f-ah-20261005-111717.md`
- `docs/failures/f-ah-20261005-112323.md`
- `docs/failures/f-ah-20261006-121138.md`
- `docs/human-input.jsonl`
- `docs/specs/leak-scan-no-writes.json`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `harness/global/reference/governance-failures.md`
- `scripts/check_leak_wiring.py`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks/pre-commit`
- `scripts/rika/rika.py`
- `skills/leak-check/SKILL.md`
- `skills/leak-check/hooks/pre-commit`
- `skills/leak-check/hooks/pre-push`
- `skills/leak-check/leak_scan.py`
- `skills/leak-check/leak_scan.sh`
- `skills/leak-check/reference/gitignore-allowlist.md`
- `skills/leak-check/reference/operating-notes.md`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/script_ownership.json`
- `skills/leak-check/scripts/tests/test_collect.py`
- `skills/leak-check/tests/EVIDENCE.jsonl`
- `skills/leak-check/tests/no_writes.py`
- `skills/leak-check/tests/test_guards.py`

## Acceptance

`python3 -c 'import json,subprocess,sys; k=sys.argv[1]; p="skills/"+k+"/scripts/script_ownership.json"; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]==k]; a=subprocess.run(["git","log","--diff-filter=A","--format=%H","--",p],capture_output=True,text=True).stdout.split(); o=json.loads(subprocess.run(["git","show",a[-1]+":"+p],capture_output=True,text=True,check=True).stdout) if a else {}; t=open("skills/"+k+"/SKILL.md",encoding="utf-8").read(); left=[x["id"] for x in o.get("remaining_rules",[]) if x["excerpt"] in t]; print(r.stderr.strip(), "status:", s and s[0]["status"], "verbatim:", left); sys.exit(r.returncode or not a or not s or s[0]["status"]!="reviewed-clear" or bool(left))' leak-check`

## Non-goals

Do not change another skill, `skills/herdr-ops/scripts/non_grill_inventory.py`, or any other skill's inventory record. Do not record the final decision unit.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Only landing, irreversible acts and recurrence require the owner.

## Execution notes

Reconciliation 138d1231d784f4398de9431af19413905d9fa305 t-ah-20261025-160315 DONE: Landed on owner word 取り込み

## Source text

Child of t-ah-20261015-213020, split by the owner's answer 「仕様を分ける」 (2026-10-25) to escalation e8a675acb7fffce00df5. Parent Source text (excerpt): Apply the chatgpt-app and codex-ops principle to every skill outside the grill family (owner 2026-10-05 「同じ方針を当てはめましょう grill系以外の全てのskillで」; d-ah-20261003-092159, d-ah-20261003-101812): whatever a script can detect, enforce or refuse leaves SKILL.md for code; a failure prints an ERROR line and a NEXT line naming the move; SKILL.md keeps only the choices the calling agent alone makes, in English. ... each skill then gets its own lane row from that inventory.

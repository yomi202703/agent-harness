# opencode-ops: script-owned rules

## Scope

Apply the policy in Source text to the opencode-ops skill, working from its inventory record `skills/opencode-ops/scripts/script_ownership.json` (landed by t-ah-20261015-213020). For each remaining rule, either move it into code, so a script detects, enforces or refuses it and a failure prints an ERROR line and a NEXT line naming the move, or, if only the calling agent can make that choice, keep it in `skills/opencode-ops/SKILL.md` as an English caller choice. Then remove the moved prose from `skills/opencode-ops/SKILL.md`, review the skill again, and update its record: the new `reviewed_sha256`, no `remaining_rules`, `status` `reviewed-clear`. The skill is disabled in registry.toml; it is still in scope.

Files this row works in: `skills/opencode-ops/SKILL.md`, `skills/opencode-ops/scripts/script_ownership.json`, `skills/opencode-ops/scripts/client.py`.

Remaining rules from the inventory:

- `client-interface` (SKILL.md lines 8-27, mixed-choice-and-mechanics): Keep choices and a minimal client example; remove fixed input constraints and argv/pin descriptions from SKILL.md.
- `permission-defaults` (SKILL.md lines 31-35, needs-enforcement-review): Verify unattended permission enforcement, including nested ask rules and inherited defaults; permission_env currently only serializes the map. Keep path/tool policy judgments with callers.
- `stream-failures` (SKILL.md lines 37-46, already-in-code-or-interface): Rely on the parsed outcome and error report; remove measured exit examples and classification table prose.
- `subagents` (SKILL.md lines 48-57, needs-enforcement-review): Implement or refuse checkable unattended permission gaps; do not rely on the caller remembering JSON deny grammar.
- `outcomes` (SKILL.md lines 59-67, mixed-choice-and-mechanics): Keep process-ownership choice and task postcondition judgment; script owns output parsing and actionable error formatting.

## Owned paths

- `README.md`
- `docs/human-input.jsonl`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/todo-v3.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/absorbed-agency-agents.md`
- `registry.toml`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/harnessctl.py`
- `scripts/seams.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/script_ownership.json`
- `skills/opencode-ops/SKILL.md`
- `skills/opencode-ops/reference/opencode-manual.md`
- `skills/opencode-ops/scripts/client.py`
- `skills/opencode-ops/scripts/script_ownership.json`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_skillctl.py`

## Acceptance

`python3 -c 'import json,subprocess,sys; k=sys.argv[1]; p="skills/"+k+"/scripts/script_ownership.json"; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]==k]; a=subprocess.run(["git","log","--diff-filter=A","--format=%H","--",p],capture_output=True,text=True).stdout.split(); o=json.loads(subprocess.run(["git","show",a[-1]+":"+p],capture_output=True,text=True,check=True).stdout) if a else {}; t=open("skills/"+k+"/SKILL.md",encoding="utf-8").read(); left=[x["id"] for x in o.get("remaining_rules",[]) if x["excerpt"] in t]; print(r.stderr.strip(), "status:", s and s[0]["status"], "verbatim:", left); sys.exit(r.returncode or not a or not s or s[0]["status"]!="reviewed-clear" or bool(left))' opencode-ops`

## Non-goals

Do not change another skill, `skills/herdr-ops/scripts/non_grill_inventory.py`, or any other skill's inventory record. Do not record the final decision unit. Do not change registry.toml or enable the skill.

## Agent discretion

Apply docs/specs/todo-v3.md: decide implementation details, follow existing code, and report choices. Only landing, irreversible acts and recurrence require the owner.

## Source text

Child of t-ah-20261015-213020, split by the owner's answer 「仕様を分ける」 (2026-10-25) to escalation e8a675acb7fffce00df5. Parent Source text (excerpt): Apply the chatgpt-app and codex-ops principle to every skill outside the grill family (owner 2026-10-05 「同じ方針を当てはめましょう grill系以外の全てのskillで」; d-ah-20261003-092159, d-ah-20261003-101812): whatever a script can detect, enforce or refuse leaves SKILL.md for code; a failure prints an ERROR line and a NEXT line naming the move; SKILL.md keeps only the choices the calling agent alone makes, in English. ... each skill then gets its own lane row from that inventory.

# A path the Spec owns is not forbidden to its lane

## Scope

The owner said: 「禁止をやめる」, choosing this option: 「仕様で触ってよいと決めたファイルなら、lane で触れるようにします。仕組みを直す作業が要ります。直したあと、この lane は閉じて新しい lane でやり直します。」

On 2026-10-24 lane 130217-1 (row t-ah-20261020-130217, `docs/specs/investigate-tool.md`) passed its round but was refused landing: `registry.toml: touches forbidden_paths`. Its Spec owns `registry.toml` and its Acceptance requires the file to change. `contract_for` in `scripts/todo_v3.py` writes `forbidden_paths = ["contracts/**", "registry.toml"]` into every v3 contract, and `harness/farm/scope.py` lets a forbidden path win over an owned one.

Finished:
- `contract_for` in `scripts/todo_v3.py` leaves `registry.toml` out of `forbidden_paths` when one of the contract's `owned_paths` matches it under `harness/farm/scope.py` glob rules.
- `contracts/**` stays in every generated contract's `forbidden_paths`, owned or not. `registry.toml` stays forbidden when no owned path matches it.
- `docs/specs/todo-v3.md` section 5.1 says this: a lane never writes `contracts/**`, and a path the Spec owns is not otherwise forbidden.
- `harness/farm/scope.py` and the contracts of open lanes are unchanged.

Do not add kept tests.

## Owned paths

- `README.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145437.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261001-233739.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261014-163314.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-122804.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/t-ah-20261017-032330.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/collision_check.py`
- `harness/farm/controller.py`
- `harness/farm/fixgate.py`
- `harness/farm/scope.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/absorbed-agency-agents.md`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `registry.toml`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_todo.py`
- `scripts/harnessctl.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/seams.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/scripts/client.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_skillctl.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,tomllib,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);sys.path.insert(0,"scripts");sys.path.insert(0,".");import todo_v3 as V;B=chr(96);from harness.farm import scope as S;q=t.joinpath("docs/TODO.jsonl");w=lambda i,o:(t.joinpath(f"docs/specs/{i}.md").write_text("## Scope\n\nProbe.\n\n## Owned paths\n\n"+"".join(f"- {B}{x}{B}\n" for x in o)+"\n## Acceptance\n\n"+B+"python3 scripts/todo_v3.py validate"+B+"\n"),q.write_text(q.read_text()+json.dumps(dict(id=i,spec=f"docs/specs/{i}.md",status="open",p=1,depends_on=[],reason=""))+"\n"));R=[("t-ah-20990101-000001",["registry.toml","scripts/todo_v3.py"]),("t-ah-20990101-000002",["scripts/todo_v3.py"]),("t-ah-20990101-000003",["*.toml"]),("t-ah-20990101-000004",["contracts/**","scripts/todo_v3.py"])];[w(i,o) for i,o in R];C=[tomllib.loads(V.contract_for(t,i,"probe-1",committed=False)) for i,o in R];F=[c["forbidden_paths"] for c in C];assert all("contracts/**" in f for f in F),F;assert "registry.toml" not in F[0] and "registry.toml" in F[1] and "registry.toml" not in F[2],F;c=C[0];assert S.check_scope(["registry.toml"],c["owned_paths"],c["forbidden_paths"])==[],c;assert S.check_scope(["contracts/lanes.jsonl"],C[3]["owned_paths"],C[3]["forbidden_paths"])[0].endswith("touches forbidden_paths"),C[3]'`

## Execution notes

Reconciliation 52e09775ab61de9b765aae198771d7c1c1608b8b t-ah-20261025-155003 DONE: Landed on owner word 取り込み


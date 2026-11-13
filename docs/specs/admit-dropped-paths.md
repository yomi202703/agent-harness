## Scope

The owner said: 「ファイルを書く場所を間違えた→これは違反検知できるよね.」

On 2026-10-20 the session wrote file names only under a spec's `## Owned paths`, not in its `## Scope`. `todo_v3.py admit` in `scripts/todo_v3.py` replaces Owned paths with the list it derives from Scope, so those files silently left the list (docs/specs/infra-failure-phase2.md, docs/specs/infra-failure-phase3.md). The session then wrote them back by hand, against the derivation rule.

Finished:
- When the spec handed to `admit` already lists Owned paths, and a listed path is missing from the derived list, `admit` refuses before writing or committing anything. The error names each such path and says to name it in Scope.
- A spec with no hand-written Owned paths, or whose listed paths are all derived, is admitted as today.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-135301.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/test_failure_guards.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);q=chr(96);(t/"docs/specs/zz-probe.md").write_text("# z\n\n## Scope\n\nChange "+q+"scripts/check.py"+q+".\n\n## Owned paths\n\n- "+q+"scripts/check.py"+q+"\n- "+q+"scripts/render_harness.py"+q+"\n\n## Acceptance\n\n"+q+"python3 scripts/check.py"+q+"\n");g=t/"_dev/explore/zz-inv";g.mkdir(parents=True);(g/"status.json").write_text(json.dumps({"state":"completed"}));(g/"report.md").write_text("x\n");X=["--investigation","zz-inv"] if "--investigation" in s.run([sys.executable,"scripts/todo_v3.py","admit","-h"],cwd=t,capture_output=True,text=True).stdout else [];r=s.run([sys.executable,"scripts/todo_v3.py","admit","--root",str(t),"--spec","docs/specs/zz-probe.md","--owner-words","x","--why","x",*X],cwd=t,capture_output=True,text=True);assert r.returncode and "render_harness.py" in r.stdout+r.stderr,r;assert s.run(["git","-C",str(t),"status","--porcelain","docs/TODO.jsonl"],capture_output=True,text=True).stdout==""'`

## Execution notes

Owned paths re-derived on readmission: The Acceptance probe called admit without --investigation, which main now requires for a new Spec, so it failed on the landing candidate of lane 040111-1 before reaching the behaviour it checks. That lane's work is kept on branch keep/040111-1 at 02d91aec (net of a commit and its revert).

Reconciliation 4a30a27adce6953c70675939986c4a4c7b47c266 t-ah-20261020-040111 CONTINUE: Lane 040111-1 was abandoned 2026-10-25 and the Acceptance probe and Owned paths were re-derived on main (91666c6e, 4a30a27a); reopen for a new lane on the owner's word to land it first.

Lane 040111-2: admission compares the original Owned paths bullets, including
annotated bullets, with the derived list before replacing the section or
creating the queue lock. A refusal names every dropped path and says to name
each in Scope. Ownership derivation is unchanged. The supplied Acceptance
passes against commit 6233cdd2. Disposable probes reproduced the previous silent
drop and checked refusal without filesystem changes, multiple dropped paths,
readmission, absent/empty/subset/complete lists, annotated bullets, escaped
filenames and opaque Source text. The existing failure guards pass (36 tests),
and the TODO validator passes. No kept tests, TODO edits or decisions were added.

Review fix ada8172d: listed paths are compared by spelling (./name names its
file) rather than validated as globs, so a listed ./ spelling of a derived
file no longer fails with a normalization error.

Review fix 6b293e04: on readmission only bullets absent from the committed
Spec are checked, so readmission still narrows a migrated `**` list or an
earlier derived list (todo-v3.md 2.3, 2.6); uncommitted hand-added bullets
are still refused.

Review fix a70c7ab3: when Scope derives no files, the derivation error is
deferred until listed bullets are compared, so hand-written paths are still
named with the instruction to name each in Scope.

Review fix e9cba5e5: on readmission only bullets in the Spec as the last
`Admit`/`Readmit` commit wrote it are exempt (or a never-admitted migrated
list), so bullets committed by hand after admission are refused too.

Reconciliation 589e7b5b29590c33189edd650397612de1a45781 t-ah-20261020-040111 DONE: Landed 040111-2 at ad74c0ebf417d8b3ecb7f3554835622dc0e6a15a

## Source text

# Admit refuses hand-written owned paths that Scope does not name

## Scope

The owner said: 「ファイルを書く場所を間違えた→これは違反検知できるよね.」

On 2026-10-20 the session wrote file names only under a spec's `## Owned paths`, not in its `## Scope`. `todo_v3.py admit` in `scripts/todo_v3.py` replaces Owned paths with the list it derives from Scope, so those files silently left the list (docs/specs/infra-failure-phase2.md, docs/specs/infra-failure-phase3.md). The session then wrote them back by hand, against the derivation rule.

Finished:
- When the spec handed to `admit` already lists Owned paths, and a listed path is missing from the derived list, `admit` refuses before writing or committing anything. The error names each such path and says to name it in Scope.
- A spec with no hand-written Owned paths, or whose listed paths are all derived, is admitted as today.

Do not add kept tests.

## Owned paths

## Acceptance

## Non-goals

Changing how ownership is derived.

## Execution notes

## Source text

「ファイルを書く場所を間違えた→これは違反検知できるよね.」

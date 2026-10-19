## Scope

The owner said: 「ファイルを書く場所を間違えた→これは違反検知できるよね.」

On 2026-10-20 the session wrote file names only under a spec's `## Owned paths`, not in its `## Scope`. `todo_v3.py admit` in `scripts/todo_v3.py` replaces Owned paths with the list it derives from Scope, so those files silently left the list (docs/specs/infra-failure-phase2.md, docs/specs/infra-failure-phase3.md). The session then wrote them back by hand, against the derivation rule.

Finished:
- When the spec handed to `admit` already lists Owned paths, and a listed path is missing from the derived list, `admit` refuses before writing or committing anything. The error names each such path and says to name it in Scope.
- A spec with no hand-written Owned paths, or whose listed paths are all derived, is admitted as today.

Do not add kept tests.

## Owned paths

- `docs/human-input.jsonl`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`

## Acceptance

`python3 -c 'import sys,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);q=chr(96);(t/"docs/specs/zz-probe.md").write_text("# z\n\n## Scope\n\nChange "+q+"scripts/check.py"+q+".\n\n## Owned paths\n\n- "+q+"scripts/check.py"+q+"\n- "+q+"scripts/render_harness.py"+q+"\n\n## Acceptance\n\n"+q+"python3 scripts/check.py"+q+"\n");r=s.run([sys.executable,"scripts/todo_v3.py","admit","--root",str(t),"--spec","docs/specs/zz-probe.md","--owner-words","x","--why","x"],cwd=t,capture_output=True,text=True);assert r.returncode and "render_harness.py" in r.stdout+r.stderr,r;assert s.run(["git","-C",str(t),"status","--porcelain","docs/TODO.jsonl"],capture_output=True,text=True).stdout==""'`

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

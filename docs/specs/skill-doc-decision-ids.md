## Scope

The owner said: 「skill.md本体にdecision unitの番号を記載するのを違反検知してほしい。これちょっと冗長だわ。加えてskillのreadmeも.」

Today `skills/herdr-ops/SKILL.md` cites 8 decision unit ids in parentheses, for example `(d-ah-20261003-084907)`. No other skill's SKILL.md and no README.md under `skills/` contains one. Nothing checks for them.

Finished behaviour:

1. In `scripts/skillctl.py`, add `decision_id_errors(path) -> list[str]`. It returns one error per decision unit id or relation id in the file, matched by `\b[dr]-[a-z]+-[0-9]{8}-[0-9]{3,6}\b`, naming the file, line and id. `validate_skill` applies it to the skill's `SKILL.md` and to every `README.md` under the skill directory, so `skillctl validate` and `skillctl validate --all` fail on a violation.
2. `scripts/git-hooks/pre-commit` runs `python3 scripts/skillctl.py validate --all` when a staged path is under `skills/`, and blocks the commit when it fails, in the same style as its other checks.
3. Remove the 8 ids from `skills/herdr-ops/SKILL.md`. Remove only the citation; keep the sentence it was attached to.
4. Do not add kept tests.

## Owned paths

- `README.md`
- `docs/failures/f-ah-20261005-153842.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/controller.md`
- `docs/specs/guard-removal.md`
- `docs/specs/t-ah-20261015-182517.md`
- `harness/global/reference/HARNESS.md`
- `scripts/check.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/pre-push`
- `scripts/git-hooks/reference-transaction`
- `scripts/harnessctl.py`
- `scripts/hook_probe.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/deadcode/reference/protocol.md`
- `skills/herdr-ops/SKILL.md`
- `tests/EVIDENCE.jsonl`
- `tests/test_harness_guards.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_skillctl.py`

## Acceptance

`python3 -c 'import sys,tempfile,subprocess as s,pathlib as p;sys.path.insert(0,"scripts");import skillctl as k;t=p.Path(tempfile.mkdtemp())/"SKILL.md";t.write_text("x (d-ah-20261003-084907)\n");assert k.decision_id_errors(t);assert not k.decision_id_errors(p.Path("skills/herdr-ops/SKILL.md"));assert "skillctl.py validate --all" in p.Path("scripts/git-hooks/pre-commit").read_text();sys.exit(s.run([sys.executable,"scripts/skillctl.py","validate","--all"]).returncode)'`

## Execution notes

Reconciliation 7df157802938dc0f7995883afd02abbbddbe883f t-ah-20261020-010451 DONE: Landed 010451-1 at 6da791277d29c932caa1335b4934c7b1688b0253

## Source text

# Skill SKILL.md and README files carry no decision ids

## Scope

The owner said: 「skill.md本体にdecision unitの番号を記載するのを違反検知してほしい。これちょっと冗長だわ。加えてskillのreadmeも.」

Today `skills/herdr-ops/SKILL.md` cites 8 decision unit ids in parentheses, for example `(d-ah-20261003-084907)`. No other skill's SKILL.md and no README.md under `skills/` contains one. Nothing checks for them.

Finished behaviour:

1. In `scripts/skillctl.py`, add `decision_id_errors(path) -> list[str]`. It returns one error per decision unit id or relation id in the file, matched by `\b[dr]-[a-z]+-[0-9]{8}-[0-9]{3,6}\b`, naming the file, line and id. `validate_skill` applies it to the skill's `SKILL.md` and to every `README.md` under the skill directory, so `skillctl validate` and `skillctl validate --all` fail on a violation.
2. `scripts/git-hooks/pre-commit` runs `python3 scripts/skillctl.py validate --all` when a staged path is under `skills/`, and blocks the commit when it fails, in the same style as its other checks.
3. Remove the 8 ids from `skills/herdr-ops/SKILL.md`. Remove only the citation; keep the sentence it was attached to.
4. Do not add kept tests.

## Owned paths

## Acceptance

## Execution notes

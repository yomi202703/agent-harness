# Move investigate's records out of `_dev/explore/`

## Scope

`scripts/investigate.py` keeps an investigation's `owner-words.md` and `brief.md` in `_dev/explore/<name>/` and reads them back (duplicate-/investigate refusal in `owner_words()`, the snapshot in `visible_files()`). `_dev/explore/` is drawn as disposable, so `scripts/explore_sweep.py` has to keep every directory holding either file, and 26 such directories in agent-harness are never swept (f-ah-20261104-203317, d-ah-20261104-203331). Move those records to a place of their own (for example `_dev/investigations/<name>/`), move the existing records there, and drop the record exception from the sweep so `_dev/explore/` is disposable as drawn. The change touches `scripts/investigate.py`, `skills/investigate/SKILL.md`, `tests/test_investigate_rounds.py`, `scripts/explore_sweep.py` and `tests/test_explore_sweep.py`.

## Owned paths

- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-185440.md`
- `docs/failures/f-ah-20261026-150752.md`
- `docs/failures/f-ah-20261028-033905.md`
- `docs/failures/f-ah-20261028-222449.md`
- `docs/failures/f-ah-20261029-150830.md`
- `docs/failures/f-ah-20261030-040950.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261104-154927.md`
- `docs/failures/f-ah-20261104-200327.md`
- `docs/failures/f-ah-20261104-203317.md`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/commit-auto.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/todo_v3.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_explore_sweep.py`
- `tests/test_failure_guards.py`
- `tests/test_investigate_rounds.py`

## Acceptance

`python3 -m pytest -q tests/test_explore_sweep.py`

## Non-goals

Do not change what investigate records or how /adopt reads a Spec; only where the records live. Do not change the sweep's age, lsof or symlink rules.

## Agent discretion

Choose the new location and the migration of existing records; the location is a change to d-ah-20261014-120258 and takes a superseding decision unit. Only landing, irreversible acts and recurrence require the owner.

## Execution notes

Held at admission: the owner asked to keep it on the queue, not to start it.

## Source text

Session 2026-11-04 explained option 3 of the explore cleanup: investigate's records sit in `_dev/explore/`, so the sweep needs an exception; moving them out ends the mismatch at its root but changes a settled rule. Owner 2026-11-04: 「これagentharnessのtodoに残しておいて」.

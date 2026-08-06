# Repository instructions

This package supplies one canonical skill, `self-harness`. Idea seeds, session-log reviews, attention telemetry, and investigations have no owner here: `stream` and its `personal-ops` alias were retired on 2026-07-23 and nothing inherited those roles (`docs/decisions/2026-07-23-retire-stream.md`). User-tendency inference has no owner either: `self-model` was retired on 2026-08-07 (`docs/decisions/2026-08-07-retire-self-model.md`) and nothing inherited it. Shaping belongs to `superpowers:brainstorming`; tasks, plans, status, and decisions scoped to a repository belong to that repository. The `~/personal-ops` data root is frozen, and its `FROZEN.md` names the one path that still has a writer. Do not add storage logic for a retired role, and do not restore either skill without a decision that supersedes its retirement.

`self-harness` evaluates agent and skill behavior and owns nothing else. Nothing infers user tendencies, and nothing proposes reversible behavioral experiments; `skills/self-harness/references/ownership.md` states which routes have no owner, so each gap is recorded rather than left as a dangling name. A role that owns no data of its own is not a skill; fold it into the owner of the data it reads.

Keep raw transcripts and telemetry under `~/.local/share/personal-ops-*`. Write only bounded derived records under `~/personal-ops`; never commit either data root to this repository.

Run `/usr/bin/python3 -m unittest discover -s tests` after changing Python or skill behavior. Validate each changed skill with `/usr/bin/python3 ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/<skill>`.

Update `SETUP.md` whenever canonical skill names, install surfaces, link targets, or scheduled automation change. Update `docs/STATUS.md` and `docs/TODO.md` when the repository's operational state changes; record durable architecture changes under `docs/decisions/`.

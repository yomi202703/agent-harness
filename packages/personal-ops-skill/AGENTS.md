# Repository instructions

Use `stream` as the canonical owner of idea seeds, session-log reviews, attention telemetry, and investigations. Shaping belongs to `superpowers:brainstorming`; tasks, plans, status, and decisions scoped to a repository belong to that repository. Legacy commitment and decision records under `20-work/` stay readable but take no new writes. Keep `personal-ops` as a compatibility alias whose launchers delegate to `stream`; put new storage logic only under `skills/stream/`.

Keep each analytical role separate: `self-model` discovers falsifiable tendencies, `stream` proposes reversible behavioral experiments through its investigation route, and `self-harness` evaluates agent and skill behavior. A role that owns no data of its own is not a skill; fold it into the owner of the data it reads.

Keep raw transcripts and telemetry under `~/.local/share/personal-ops-*`. Write only bounded derived records under `~/personal-ops`; never commit either data root to this repository.

Run `/usr/bin/python3 -m unittest discover -s tests` after changing Python or skill behavior. Validate each changed skill with `/usr/bin/python3 ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/<skill>`.

Update `SETUP.md` whenever canonical skill names, install surfaces, link targets, or scheduled automation change. Update `docs/STATUS.md` and `docs/TODO.md` when the repository's operational state changes; record durable architecture changes under `docs/decisions/`.

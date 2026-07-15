# Repository instructions

Use `stream` as the canonical owner of idea, commitment, task, decision, and review state. Keep `personal-ops` as a compatibility alias whose launchers delegate to `stream`; put new storage logic only under `skills/stream/`.

Keep each analytical role separate: `self-model` discovers falsifiable tendencies, `pattern-coach` proposes reversible behavioral experiments, and `self-harness` evaluates agent and skill behavior.

Keep raw transcripts and telemetry under `~/.local/share/personal-ops-*`. Write only bounded derived records under `~/personal-ops`; never commit either data root to this repository.

Run `/usr/bin/python3 -m unittest discover -s tests` after changing Python or skill behavior. Validate each changed skill with `/usr/bin/python3 ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/<skill>`.

Update `SETUP.md` whenever canonical skill names, install surfaces, link targets, or scheduled automation change. Update `docs/STATUS.md` and `docs/TODO.md` when the repository's operational state changes; record durable architecture changes under `docs/decisions/`.

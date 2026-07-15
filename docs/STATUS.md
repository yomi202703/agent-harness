# Current status

- The canonical harness contains exact Claude global guidance and a generated Codex adapter.
- Seven Claude typed agents generate seven Codex custom-agent TOML files.
- Twenty-seven shared skills pass strict skill-creator validation.
- Sixteen skill `_dev/` directories and other declared runtime-local paths are protected by pre-install hash gates.
- Codex personal-ops lifecycle hooks are implemented and the personal-ops suite has 36 passing tests.
- Runtime surfaces remain on the pre-migration layout until the final transactional cutover.

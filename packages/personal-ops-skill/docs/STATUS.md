# Current status

- Four canonical skills are implemented: stream, self-model, pattern-coach, and self-harness.
- personal-ops delegates to stream as a compatibility alias.
- The package is integrated into `~/Projects/agent-harness`; the parent registry owns Claude and Codex installation.
- Codex and Claude Code trajectory collection, daily self-model compilation, ChatGPT prompt collection, and daily harness evaluation have macOS installers.
- Raw evidence stays machine-local; bounded derived state uses the personal-ops data root.
- The test suite contains 35 passing tests.
- The parent repository has no configured remote.
- The next operational edge is sustained dogfood across natural sessions and a second machine.

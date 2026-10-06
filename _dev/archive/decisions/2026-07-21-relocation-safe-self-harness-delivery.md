# 2026-07-21 Relocation-safe self-harness delivery

- Moving the canonical checkout from `~/Projects/agent-harness` to
  `~/harness/agent-harness` left the Codex daily-delivery automation bound to
  the deleted project directory. Codex could not create a terminal process, so
  the delivery command never started.
- The script already derives its repository root from its resolved file path.
  Scheduled callers must therefore omit `--canonical-root`; the stable
  `~/.agents/skills/self-harness` link follows the installed canonical source.
- The live automation now targets the `~/harness` Codex project. Setup and
  automation documentation use the runtime skill links where relocation would
  otherwise make an absolute checkout path stale.
- Regression coverage asserts that `deliver-next` keeps the resolved-script
  repository root as its default. The package test suite passed, and a
  post-change delivery run returned the expected quiet `no_candidate` result.

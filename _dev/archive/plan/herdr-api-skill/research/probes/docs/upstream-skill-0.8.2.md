# Source: https://raw.githubusercontent.com/herdrdev/herdr/master/skills/herdr/SKILL.md
# Captured 2026-09-02 during herdr-api-skill investigation. Matches GitHub master / docs pointing at v0.8.2.
# This file is an INPUT snapshot, not edited.

See live fetch in orchestrator transcript. Canonical URL:
https://github.com/herdrdev/herdr/blob/v0.8.2/skills/herdr/SKILL.md
https://herdr.dev/docs/agent-skill/

Key 0.8.2 skill rules (copied from fetch, for workers who should not re-fetch):

- Requires HERDR_ENV=1; stop if not inside Herdr.
- Learn CLI from --help. Do not run bare `herdr` (attaches TUI). Do not probe mutating nested commands by omitting arguments. `herdr workspace create` executes with defaults.
- Never run `herdr server stop` unless the user explicitly intends to stop the server and pane processes.
- Agent commands accept unique live name or pane ID, not kind labels. Names `[a-z][a-z0-9_-]{0,31}`.
- `idle` = ready for input AND tab has been seen in focused Herdr UI. `done` = same underlying idle after unseen background work finishes. Focusing tab/pane/agent marks seen. CLI reads do not mark seen.
- `agent start` requires existing available shell pane; never creates layout. CLI start returns only after interactive ready. Default timeout 30s. Blocked during startup returns `agent_not_ready` immediately.
- `agent prompt --wait` waits for first settled idle/done/blocked. Do not also pass those as --until. Prompt from non-working must observe lifecycle change within 5s or `agent_prompt_stalled`. Rejects blocked with `agent_blocked` without sending input.
- Default to sibling pane, --no-focus, preserve cwd. Do not close what you did not create.
- File-output is a FALLBACK after alt-screen read fails, not the primary completion protocol.
- `herdr --skill` prints the release-matched copy (0.8.0+). 0.7.5 help has no --skill flag.

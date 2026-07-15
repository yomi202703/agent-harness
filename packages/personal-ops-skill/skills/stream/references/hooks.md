# Claude Code and Codex hooks

Run `hook_collect.py` as deterministic collection infrastructure. Keep it free of LLM calls and project-repository writes, and let collection failures exit successfully.

Use absolute paths in Claude settings. Point `--home` at a synced personal-ops root, `--telemetry-home` at machine-local storage, and set a stable device name per computer.

```json
{
  "hooks": {
    "SessionStart": [{"hooks": [{"type": "command", "command": "python3 /Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/hook_collect.py --event SessionStart --home /Users/<user>/personal-ops --telemetry-home /Users/<user>/.local/share/personal-ops-telemetry --device mac-main", "timeout": 5}]}],
    "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python3 /Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/hook_collect.py --event UserPromptSubmit --home /Users/<user>/personal-ops --telemetry-home /Users/<user>/.local/share/personal-ops-telemetry --device mac-main", "timeout": 5}]}],
    "Notification": [{"matcher": "permission_prompt", "hooks": [{"type": "command", "command": "python3 /Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/hook_collect.py --event Notification --home /Users/<user>/personal-ops --telemetry-home /Users/<user>/.local/share/personal-ops-telemetry --device mac-main", "timeout": 5}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "python3 /Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/hook_collect.py --event Stop --home /Users/<user>/personal-ops --telemetry-home /Users/<user>/.local/share/personal-ops-telemetry --device mac-main", "timeout": 10}]}],
    "SessionEnd": [{"hooks": [{"type": "command", "command": "python3 /Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/hook_collect.py --event SessionEnd --home /Users/<user>/personal-ops --telemetry-home /Users/<user>/.local/share/personal-ops-telemetry --device mac-main", "timeout": 10}]}]
  }
}
```

`Stop` and `SessionEnd` consume only bytes after the saved cursor. The first `SessionStart` after a day with telemetry deterministically creates that day's `EVIDENCE.md` and `EVIDENCE.json` without an LLM. When `COMPLETION.json` changes, it announces the ready review path and cumulative source-event count once. It independently continues to warn when late pending shards remain, even if a valid review already exists.

The lifecycle hook never runs the model. Install the stream-owned 03:00 LaunchAgent separately:

```sh
python3 /Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/install_automation.py install
python3 /Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/install_automation.py status
```

The label is `com.ivymee.personal-ops-stream.daily`; logs stay machine-local under `~/.local/share/personal-ops-stream/logs`. Ready and pending notices intentionally inspect yesterday only. Older backlog reviews remain available at their manifest paths but are not announced by lifecycle hooks, keeping hooks bounded and avoiding a second automation surface.

When the automatic self-model compiler writes a new weekly summary, the next `SessionStart` prints it once and records a digest marker. This notice does not ask for approval and does not create a task.

Do not install this snippet by overwriting an existing `settings.json`. Merge the three event arrays with existing hooks after concurrent configuration work has settled. On the second PC, change only `--device` and the absolute script path; each pending shard remains device-specific.

Claude Desktop does not emit these Claude Code lifecycle hooks. Feed its export or adapter output through `personal_ops.py scan-jsonl` with a separate `--surface` and device cursor. Do not make the daily review scan Desktop databases wholesale.

`hook_collect.py` writes lifecycle metadata before transcript ingestion. It never stores prompt text in telemetry. `UserPromptSubmit -> Stop` pairs are observational agent-turn intervals; they are not evidence of human attention or productive work.

Codex supports the shared `SessionStart`, `UserPromptSubmit`, `Stop`,
`SubagentStart`, and `SubagentStop` events. Pass `--surface codex` so Codex and
Claude trajectories remain distinguishable. Install the repository-owned
`harness/hooks/codex/hooks.json` as `~/.codex/hooks.json`; do not merge it into
`config.toml`, because Codex warns when both hook representations exist in one
layer.

## ActivityWatch bridge

ActivityWatch is optional. Export JSON and import it without full URL paths:

```bash
python3 /Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/attention_events.py \
  --ops-home /Users/<user>/personal-ops \
  --telemetry-home /Users/<user>/.local/share/personal-ops-telemetry \
  --device mac-main \
  import-activitywatch /path/to/activitywatch-export.json
```

The importer accepts ActivityWatch bucket exports, keeps active-window and AFK events, reduces URLs to hostnames, and deduplicates repeated imports.

# personal-ops package setup

This package lives inside `~/Projects/agent-harness` and supplies three canonical skills to Codex and Claude Code:

- `stream`: idea seeds, daily session-log reviews, attention feed, and investigations;
- `self-model`: evidence-gated recurring user tendencies;
- `self-harness`: trajectory evaluation and reversible skill-improvement proposals.

`personal-ops` is a compatibility alias for `stream`. Keep the data root named `~/personal-ops` until a separate storage migration is approved.

## First machine

Create a private remote for the parent repository, then publish it:

```sh
cd ~/Projects/agent-harness
git remote add origin https://github.com/<github-user>/agent-harness.git
git push -u origin main
```

Install links through the parent repository's transactional manager:

```sh
cd ~/Projects/agent-harness
python3 scripts/harnessctl.py install --replace --retire-legacy
```

Install the scheduled collectors on macOS:

```sh
python3 ~/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/install_automation.py install
python3 ~/Projects/agent-harness/packages/personal-ops-skill/skills/self-model/scripts/install_automation.py install
python3 ~/Projects/agent-harness/packages/personal-ops-skill/skills/self-harness/scripts/self_harness.py install
```

The stream job runs at 03:00 with `RunAtLoad`, before self-model at 03:10 and self-harness at 03:25. It reviews pending ingress through yesterday, writes only daily-review and reviewed-ingress state, and keeps logs under `~/.local/share/personal-ops-stream/logs`.

Follow the "Lifecycle collection" section below to install Claude Code lifecycle hooks. Substitute the local absolute user path and a stable device name.

## Additional machine

Clone the private repository and recreate the links and automations locally:

```sh
mkdir -p ~/Projects
git clone https://github.com/<github-user>/agent-harness.git ~/Projects/agent-harness
cd ~/Projects/agent-harness
```

Run the same link and installation commands from the first-machine section. Use a different stable device name. Each device writes its own shard; sync `~/personal-ops` through the chosen private transport, but keep `~/.local/share/personal-ops-*` machine-local.

## Lifecycle collection

`hook_collect.py` is deterministic collection infrastructure. Keep it free of LLM calls and project-repository writes, and let collection failures exit successfully. It writes lifecycle metadata before transcript ingestion and never stores prompt text in telemetry.

Use absolute paths in Claude settings. Point `--home` at a synced personal-ops root, `--telemetry-home` at machine-local storage, and set a stable device name per computer. Abbreviating `<hook>` for the command below:

```text
python3 ~/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/hook_collect.py
  --event <EVENT> --home ~/personal-ops
  --telemetry-home ~/.local/share/personal-ops-telemetry --device mac-main
```

```json
{
  "hooks": {
    "SessionStart": [{"hooks": [{"type": "command", "command": "<hook> --event SessionStart", "timeout": 5}]}],
    "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "<hook> --event UserPromptSubmit", "timeout": 5}]}],
    "Notification": [{"matcher": "permission_prompt", "hooks": [{"type": "command", "command": "<hook> --event Notification", "timeout": 5}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "<hook> --event Stop", "timeout": 10}]}],
    "SessionEnd": [{"hooks": [{"type": "command", "command": "<hook> --event SessionEnd", "timeout": 10}]}]
  }
}
```

Expand `<hook>` to the full absolute command; Claude settings do not interpolate. Do not install this snippet by overwriting an existing `settings.json`: merge the event arrays with existing hooks after concurrent configuration work has settled. On a second PC, change only `--device` and the absolute script path; each pending shard stays device-specific.

The lifecycle hook never runs the model. Install the stream-owned 03:00 LaunchAgent separately:

```sh
python3 ~/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/install_automation.py install
python3 ~/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/install_automation.py status
```

Its label is `com.ivymee.personal-ops-stream.daily`; logs stay machine-local under `~/.local/share/personal-ops-stream/logs`. Ready and pending notices intentionally inspect yesterday only, keeping hooks bounded and avoiding a second automation surface. Older backlog reviews remain available at their manifest paths but are not announced. When the automatic self-model compiler writes a new weekly summary, the next `SessionStart` prints it once and records a digest marker; it asks for no approval and creates no task.

Codex supports the shared `SessionStart`, `UserPromptSubmit`, `Stop`, `SubagentStart`, and `SubagentStop` events. Pass `--surface codex` so Codex and Claude trajectories stay distinguishable. Install the repository-owned `harness/hooks/codex/hooks.json` as `~/.codex/hooks.json`; do not merge it into `config.toml`, because Codex warns when both hook representations exist in one layer.

Claude Desktop does not emit Claude Code lifecycle hooks. Feed its export or adapter output through `personal_ops.py scan-jsonl` with a separate `--surface` and device cursor. Do not make the daily review scan Desktop databases wholesale.

### ActivityWatch bridge

ActivityWatch is optional. Export JSON and import it without full URL paths:

```bash
python3 ~/Projects/agent-harness/packages/personal-ops-skill/skills/stream/scripts/attention_events.py \
  --ops-home ~/personal-ops \
  --telemetry-home ~/.local/share/personal-ops-telemetry \
  --device mac-main \
  import-activitywatch /path/to/activitywatch-export.json
```

The importer accepts ActivityWatch bucket exports, keeps active-window and AFK events, reduces URLs to hostnames, and deduplicates repeated imports.

## Verify

```sh
readlink ~/.agents/skills/stream
readlink ~/.claude/skills/stream
python3 -m unittest discover -s ~/Projects/agent-harness/packages/personal-ops-skill/tests
launchctl print gui/$(id -u)/com.ivymee.personal-ops-stream.daily
launchctl print gui/$(id -u)/com.ivymee.personal-ops-self-model.daily
launchctl print gui/$(id -u)/com.ivymee.personal-ops-self-harness.daily
```

Start new Codex and Claude Code sessions after changing skill links so their skill catalogs refresh.

## Update

Commit and push changes from one machine, then pull them on the others. The links remain valid. Keep user logs, raw telemetry, credentials, and private datasets outside this repository. Windows may require Developer Mode for symlinks or directory junctions as a local substitute.

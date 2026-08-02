# personal-ops package setup

This package lives inside the canonical agent-harness checkout and supplies two canonical skills to Codex and Claude Code:

- `self-model`: evidence-gated recurring user tendencies;
- `self-harness`: trajectory evidence base, and the replay and mutation machinery that acts on a proposal once one exists.

A third skill, `stream`, and its `personal-ops` compatibility alias were retired on 2026-07-23 (`docs/decisions/2026-07-23-retire-stream.md`). Its skill directory, its 03:00 LaunchAgent, its Claude Code lifecycle collection hooks, and its ActivityWatch importer all went with it, so none of them appear below. The `~/personal-ops` data root keeps the name and is frozen rather than deleted; `FROZEN.md` inside it names the two paths that still have a writer.

## First machine

Create a private remote for the parent repository, then publish it:

```sh
cd ~/harness/agent-harness
git remote add origin https://github.com/<github-user>/agent-harness.git
git push -u origin main
```

Install links through the parent repository's transactional manager:

```sh
cd ~/harness/agent-harness
python3 scripts/harnessctl.py --machine <this-machine> install --replace --retire-legacy
```

Install the scheduled collectors on macOS:

```sh
python3 ~/.agents/skills/self-model/scripts/install_automation.py install
python3 ~/.agents/skills/self-harness/scripts/self_harness.py install
```

That writes four LaunchAgents. `com.ivymee.personal-ops-self-model.chatgpt` runs the loopback ChatGPT collector, `.self-model.daily` at 03:10 with `RunAtLoad`, `.self-model.weekly` on Tuesdays at 03:40, and `com.ivymee.personal-ops-self-harness.daily` at 03:25 with `RunAtLoad`. Logs stay machine-local under `~/.local/share/personal-ops-self-model/logs` and `~/.local/share/personal-ops-harness/logs`.

Each installer writes the absolute path of its own script into the plist. Moving or renaming the checkout therefore leaves every plist pointing at a path that no longer exists, and `launchctl` reports nothing about it. Re-run both installers after any move.

## Additional machine

Clone the private repository and recreate the links and automations locally:

```sh
mkdir -p ~/harness
git clone https://github.com/<github-user>/agent-harness.git ~/harness/agent-harness
cd ~/harness/agent-harness
```

Run the same link and installation commands from the first-machine section. Use a different stable device name. Each device writes its own shard; sync `~/personal-ops` through the chosen private transport, but keep `~/.local/share/personal-ops-*` machine-local.

## Trajectory collection

Collection is owned by `self-harness` and reads the agents' own on-disk transcripts directly. There is no lifecycle hook to install: the Claude Code hook collector belonged to `stream` and was removed from `~/.claude/settings.json` when the skill was retired, with a backup at `~/.claude/settings.json.bak-pre-stream-retire`.

```sh
python3 ~/.agents/skills/self-harness/scripts/self_harness.py run \
  --local-root ~/.local/share/personal-ops-harness \
  --ops-home ~/personal-ops
```

`collect` walks `~/.claude/projects/**/*.jsonl` and `~/.codex/sessions/**/rollout-*.jsonl` incrementally, keeping a per-file cursor, so the two surfaces stay distinguishable by the `surface` field on every turn. Raw and normalized trajectories stay under `--local-root`; only bounded derived events are written under `--ops-home`, into `90-system/harness/events/`. `run` then derives events and calls `review`, which returns a disabled marker: `review` and `verify` need missed-trigger evidence that stopped being collected with `stream`, and `MEASURE_STREAM_AUTOROUTE` in `scripts/self_harness.py` is false. That is documented in the skill rather than hidden, and the dormant path is tracked in `docs/TODO.md`.

`self-model` collects separately. It reads `~/.claude/history.jsonl` through `scripts/collect_claude_sessions.py` and ChatGPT prompts through a loopback collector plus an unpacked browser extension that must be loaded once by hand; see `skills/self-model/SKILL.md`. Assistant messages are out of scope, and no prompt text is stored in telemetry.

Claude Desktop emits none of this. Feeding its export in is not wired up, and the daily collectors must not scan Desktop databases wholesale.

## Verify

```sh
readlink ~/.agents/skills/self-model
readlink ~/.agents/skills/self-harness
readlink ~/.claude/skills/self-model
readlink ~/.claude/skills/self-harness
/usr/bin/python3 -m unittest discover -s ~/harness/agent-harness/packages/personal-ops-skill/tests
launchctl print gui/$(id -u)/com.ivymee.personal-ops-self-model.daily
launchctl print gui/$(id -u)/com.ivymee.personal-ops-self-harness.daily
```

Codex reads the shared `~/.agents/skills` surface, not `~/.codex/skills`, so the two `readlink` calls above cover both runtimes. Start new Codex and Claude Code sessions after changing skill links so their skill catalogs refresh.

## Update

Commit and push changes from one machine, then pull them on the others. The links remain valid. Keep user logs, raw telemetry, credentials, and private datasets outside this repository. Windows may require Developer Mode for symlinks or directory junctions as a local substitute.

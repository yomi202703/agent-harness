# personal-ops package setup

This package lives inside the canonical agent-harness checkout and supplies one canonical skill to Codex and Claude Code:

- `self-harness`: trajectory evidence base, and the replay and mutation machinery that acts on a proposal once one exists.

Two skills were retired. `stream` and its `personal-ops` compatibility alias went on 2026-07-23 (`docs/decisions/2026-07-23-retire-stream.md`), taking their skill directory, 03:00 LaunchAgent, Claude Code lifecycle collection hooks, and ActivityWatch importer. `self-model` went on 2026-08-07 (`docs/decisions/2026-08-07-retire-self-model.md`), taking its three LaunchAgents, its device-local store, and its `30-reviews/self-model/` output tree. Neither appears below. The `~/personal-ops` data root keeps the name and is frozen; `FROZEN.md` inside it names the one path that still has a writer.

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
python3 ~/.agents/skills/self-harness/scripts/self_harness.py install
```

That writes one LaunchAgent, `com.ivymee.personal-ops-self-harness.daily`, at 03:25 with `RunAtLoad`. Logs stay machine-local under `~/.local/share/personal-ops-harness/logs`.

The installer writes into the plist the path by which its own script was resolved. Point it at the stable `~/.agents/skills/self-harness` link rather than at an absolute checkout path, so that moving or renaming the checkout does not strand the job. This is not hypothetical: the three retired `self-model` plists were written against `~/Projects/agent-harness`, stopped running when the checkout moved on 2026-07-21, and `launchctl` reported nothing about it for the fifteen days until the skill was retired.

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

`self-harness` is the only collector. The separate `self-model` line, which read `~/.claude/history.jsonl` and ChatGPT prompts through a loopback collector plus a hand-loaded browser extension, was retired on 2026-08-07 along with its store and its unpacked extension. Nothing reads `~/.claude/history.jsonl` on a schedule any more.

Claude Desktop emits none of this. Feeding its export in is not wired up, and the daily collectors must not scan Desktop databases wholesale.

## Verify

```sh
readlink ~/.agents/skills/self-harness
readlink ~/.claude/skills/self-harness
/usr/bin/python3 -m unittest discover -s ~/harness/agent-harness/packages/personal-ops-skill/tests
launchctl print gui/$(id -u)/com.ivymee.personal-ops-self-harness.daily
```

Codex reads the shared `~/.agents/skills` surface, not `~/.codex/skills`, so the two `readlink` calls above cover both runtimes. Start new Codex and Claude Code sessions after changing skill links so their skill catalogs refresh.

## Update

Commit and push changes from one machine, then pull them on the others. The links remain valid. Keep user logs, raw telemetry, credentials, and private datasets outside this repository. Windows may require Developer Mode for symlinks or directory junctions as a local substitute.

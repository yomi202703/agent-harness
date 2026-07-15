# personal-ops package setup

This package lives inside `~/Projects/agent-harness` and supplies four canonical skills to Codex and Claude Code:

- `stream`: ideas, walling, commitments, decisions, and reviews;
- `self-model`: evidence-gated recurring user tendencies;
- `pattern-coach`: behavioral hypotheses and reversible experiments;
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

Follow `skills/stream/references/hooks.md` to install Claude Code lifecycle hooks. Substitute the local absolute user path and a stable device name.

## Additional machine

Clone the private repository and recreate the links and automations locally:

```sh
mkdir -p ~/Projects
git clone https://github.com/<github-user>/agent-harness.git ~/Projects/agent-harness
cd ~/Projects/agent-harness
```

Run the same link and installation commands from the first-machine section. Use a different stable device name. Each device writes its own shard; sync `~/personal-ops` through the chosen private transport, but keep `~/.local/share/personal-ops-*` machine-local.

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

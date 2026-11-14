# Harness layout under ~/harness

Orientation for a fresh machine, and the reasoning behind the shape. Read this
before installing anything or before adding another harness-looking repo.

Invariants only. Do not turn this into a directory listing: a stale map is worse
than no map.

## The model

`~/.claude` is a composition point, not a project's output directory. Nobody owns
it. Measured on this setup (2026-07-20): `~/.claude/settings.json` carries 16
top-level keys with at least three independent writers.

- agent-harness writes `hooks`, `permissions`, `model`, `statusLine`.
- Claude Code itself writes `theme`, `effortLevel`, skill presentation modes,
  `autoMemoryEnabled`, `showThinkingSummaries`, and the rest of the UI
  toggles, at the moment the user flips them.
- Managed skills' ON/OFF state in `skillOverrides` is projected from
  `registry.toml` by `scripts/skill_policy.py`. Foreign entries and enabled
  presentation modes are retained. Native ON/OFF changes are drift, detected
  by `scripts/check_skill_lifecycle.py --live` and reconciled on install. Claude SessionStart also enrolls and reconciles previously unvisited projects; a policy repair blocks that session until restart because native settings were already cached. Later prompt, skill, and ConfigChange hooks reject drift. Historical ownership remains available after retirement.
- The plugin install flow writes `enabledPlugins`.
- Hand registration adds hook groups that carry no harness marker (there is one
  today: a `PostToolUse Edit|Write` hook pointing at `_dev/hook_check.sh` in
  xlsx-router; the ai-wiki one was removed on 2026-09-19, d-ah-20260919-007).

Two consequences, and they are the reason for everything below.

First: exactly one repo may install. Composition happens in `~/.claude`, so if
two installers both believe they own it, the later one wins silently. That repo
is agent-harness.

Second: it installs by declaration plus marker merge, never by overwrite. This is
not a capability gap that a smarter model closes. The other writers are Claude
Code and the plugin system; they will keep writing no matter how good the model
gets, and a theme the user picked five minutes ago cannot be regenerated from any
source declaration.

## Roles

**agent-harness** is the only installer. It declares in `registry.toml` (shared
skill sources, common enabled state, all targets, `protected_runtime_paths`)
and `harness/config/*.toml` (hooks,
settings, mcp, surfaces), renders per machine profile
(`harness/machines/<name>.toml`), and installs skills into `~/.claude/skills`
and `~/.agents/skills`, the latter shared by Codex and Pi. Every skill
inherits all targets; `scripts/skillctl.py validate --all` rejects partial
coverage. Installs are transactional and reversible: `rollback <transaction_id>`.

**Harness sources** are every other harness-shaped repo under `~/harness`. They
are read, borrowed from, and tracked. They never install. Example:
`maul-team-mirror` (private mirror of `sohei56/maul-team`, `upstream` remote with
push disabled, absent from `registry.toml`).

Absence from `registry.toml` is the statement that a repo is not a harness. That
is why a reference copy needs no other marking.

**`~/.claude`** is output plus other writers' live state. It is never a source of
truth. Do not hand-edit anything the harness declares; change the declaration and
reinstall.

## Adding a harness source

1. Clone it under `~/harness`. For a third-party repo, prefer a private mirror
   with `upstream` set and `git remote set-url --push upstream DISABLED`, so its
   ongoing commits stay reachable without risk of pushing back.
2. Do not run its own installer. Third-party harness installers routinely
   overwrite the target's `settings.json` wholesale. maul-team's
   `setup-user.sh` does exactly that with an unconditional heredoc, and its own
   history contains the scar: a `jq del(.hooks)` written to spare its repo's
   settings deleted the very guard registration it was meant to protect.
3. Read it before deciding. Vocabulary is not coupling: on maul-team, counting
   domain nouns suggested 92% was domain-bound; reading the files put ~87% of
   lines in code where the mechanism survives removing the domain. Test fixtures
   are the cheaper proxy, because coupling and fixture weight move together.
4. Declare the parts you want in agent-harness (`registry.toml`,
   `harness/config/hooks.toml`) and install through agent-harness.
5. Leave the rest undeclared. Do not vendor a third-party tree into agent-harness
   just to have it nearby: an actively developed donor (maul-team ran ~196
   commits in a single month) becomes a permanent merge tax.

## Fresh machine setup

Order below installs the tools first, then runs the read-only probe and doctor
before anything writes into `~/.claude`. Not every step has been exercised from a
truly empty `~/.claude`; treat the first `install` on a new box as the one place
to go slowly and use `--dry-run` first.

Homebrew (https://brew.sh/), `claude` and ChatGPT.app come from their own
installers; install them first. The steps below install every other tool this
repository's code runs, then `probe --check-binaries` reports what is still
missing.

```
git clone <agent-harness>            ~/harness/agent-harness
cd ~/harness/agent-harness

brew bundle --file=harness/config/Brewfile
python3 -m pip install --user --break-system-packages PyYAML pytest openpyxl
uv tool install vulture
uv tool install deadcode
uv tool install ruff
npm install -g knip
colima start                                           # docker's engine
skills/xlsx-router/scripts/setup_converter.sh          # builds the xlsx converter

python3 scripts/harnessctl.py probe --check-binaries   # what is missing
python3 scripts/harnessctl.py doctor                   # renders, then audits
python3 scripts/harnessctl.py install --dry-run
python3 scripts/harnessctl.py install
python3 scripts/harnessctl.py audit                    # confirm

python3 scripts/skillctl.py inventory                  # what is installed
python3 scripts/skillctl.py validate
python3 scripts/harnessctl.py audit
python3 scripts/check_skill_lifecycle.py --live
```

Machine-specific values live in `harness/machines/<name>.toml`; select with
`--machine`. `default.toml` holds the fallbacks (`device`, `python`,
`personal_ops_home`, `telemetry_home`).

If an install goes wrong: `git revert` the change and install again. A
committed install keeps no journal; retired surfaces are recoverable from Git
history, not from `~/.local/state`.

## Reading an audit

`harnessctl.py audit` emits one row per declared surface.

- `ok-link` — installed as a symlink into the repo, matching the declaration.
- `ok-merge` — a settings key the harness owns, merged into a file it shares.
- `ok-disabled` — a skill declared OFF has no discovery entry on that target.
- `ok-policy` — the native ON/OFF setting matches the shared declaration.
- `drift` — the installed state does not match what the declaration renders.
  Either something outside the harness edited it, or a declaration changed
  without a reinstall. Investigate before reinstalling; drift is sometimes a
  foreign writer you want to keep.
- `not-managed` — declared as present but not under harness management.

Live example from this machine on 2026-07-20:
`drift=2 not-managed=1 ok-link=82 ok-merge=2`, where the drift rows are
`codex/hooks` and `claude/settings-hooks`, and `mcp` is not-managed.

`skillctl.py inventory` stamps each installed skill with the registry entry it
came from, or `None` when it traces to no declaration. A `None` is an orphan:
either installed by hand, or left behind by a retirement that only cleaned one
surface. There are 5 today.

## Invariants

These are what must stay true. Everything above is how, these are what.

- One installer. Agent-harness manages all declared skill discovery roots.
- Declaration is the only route. If it is installed, something declares it; if
  nothing declares it, it should not be installed.
- `settings.json` is merged by marker, never overwritten. Foreign groups survive.
- A third-party harness never runs its own installer on this machine.
- Every installed skill traces to a registry declaration. Currently violated:
  5 orphans, including one actively developed skill installed to only one surface
  and declared nowhere. Retirement must clean every surface, not just the one you
  were looking at.
- Installs are reversible. Anything that cannot be rolled back does not go
  through the installer.

## Where the reasoning is recorded

- Working rules: `~/.claude/CLAUDE.md`; repositories do not need resident instruction files when their invariants are enforced or routed from ordinary documentation.

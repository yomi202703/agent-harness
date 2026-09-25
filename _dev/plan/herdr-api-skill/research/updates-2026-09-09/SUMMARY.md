# Update survey 2026-09-09 (window 2026-08-25 → 2026-09-09)

Five grok-4.7 workers (`dispatch.sh`, web-only, deny Write/Edit/Bash). 166 findings; raw envelopes `w*.json`, extracted `w*.findings.json`. Local versions at survey time: herdr 0.8.2 (brew stable 0.9.0), grok 1.0.24, claude 2.1.266, codex 0.153.4.

## Deltas that change the herdr-skill design

### herdr 0.9.0 (2026-09-07) — w1
- Protocol 20 → 22. A 0.8.2 server is pre-endpoint-generation-1, so 0.9.0 requires one more owner-run `herdr server stop` + relaunch. After that, brew upgrades can live-handoff (claim; unverified until the first 0.9.x → 0.9.y upgrade).
- `events.subscribe` does not replay history: subscribe first, then snapshot (`agent list` / `pane list`), never the reverse.
- `agent prompt --wait` now returns only after an observed `working` or `blocked`; delivery ambiguity narrowed but a file report is still the completion signal.
- `done` = "idle and not yet seen" by the server seen-state; TUI badges are per client. Still not a completion signal.
- `--no-session` removed. `workspace_group_close_required` new error. `herdr machine` new leaf. Bundled skill master == v0.9.0 (`skill-v0.9.0.md`; diff vs 0.8.2 in `skill-v0.8.2.md`).
- Codex detection fixes (#3301 #3632 #3517): quoted confirmation prompts no longer read as blocked; startup update dialog reads blocked; explicitly resumed sessions saved before first prompt.

### grok CLI 1.0.24 — w2
- `--json-schema` does NOT suppress tools (source contract: tools first, then schema). Manual §4.6 claim must be re-measured on 1.0.24 before the skill relies on either behaviour.
- `--no-subagents` / `GROK_SUBAGENTS=0` documented disable; wire name `spawn_subagent`. Keep `--disallowed-tools Agent` and add `--no-subagents` after a live check.
- `--permission-mode dontAsk` + `--sandbox strict` documented as headless containment. House rule (no `--permission-mode`) was measured on 1.0.0; re-measure on 1.0.24 before adopting.
- `grok -p --worktree` (1.0.19). Marketing changelog stale; use GitHub CHANGELOG.

### Claude Code 2.1.266 — w3
- `--permission-prompts none` (2.1.259+). No documented OSC title glyph change (herdr's claude detection scrapes it; still a screen-scrape dependency). `-p` waits for Monitors. Plugin symlink containment. `/skill-doctor` (2.1.261).

### codex 0.153.4 — w4
- No new exec flags. 0.150 Interrupt hook. 0.152: planning tool off by default, MCP per-tool output caps, exec shows credential-refresh progress (parsers must tolerate). 0.153.4: unpinned default model → gpt-6-astra; pin `model` + `model_reasoning_effort` in `~/.codex/config.toml` and at dispatch. Skills USER path `~/.agents/skills` unchanged.

### Skills ecosystem — w5 (name collision `herdr`)
- `npx skills add herdrdev/herdr` installs to a directory named exactly `herdr` (frontmatter name `herdr`), and the installer `rm -rf`s an existing directory of that name; `-y` or agent-detected non-interactive skips the prompt (vercel-labs/skills #1802 open). A house skill named `herdr` cannot hold the name.
- Discovery paths unchanged: Claude Code `.claude/skills` / `~/.claude/skills` only (no `~/.agents/skills`); codex `~/.agents/skills`; grok `.grok/skills` + `.agents/skills` + compat dirs, dedupe by name with local > user.
- Spec (agentskills.io) unchanged; name ≤64 kebab-case, must match directory.

## Consequences for the plan
1. Phase 0 must target 0.9.0, not 0.8.2: one more owner bounce, then re-run the ten-item re-measure list on 0.9.0 (protocol 22 schema, spawn race, `prompt --wait` semantics, `done` semantics, events ordering).
2. Skill directory/frontmatter name must not be `herdr`. Candidate: `herdr-ops` (house operating skill; the bundled `herdr` skill stays as upstream's own and may be vendored under `vendor/`).
3. grok flag set for the skill's `flags.py` needs a 1.0.24 re-measure: `--json-schema` tool behaviour, `--no-subagents`, `--permission-mode dontAsk` (currently forbidden by house rule measured on 1.0.0).
4. codex dispatch: pin model/effort in config now (0.153.4 Astra default).

# Brief: re-measure the herdr orchestrator surface on herdr 0.9.0 / protocol 22

You are the orchestrator for the third investigation round. Round one (herdr 0.7.5) produced `~/harness/agent-harness/_dev/plan/herdr-api-skill/REPORT.md`; round two (0.8.2) produced `REPORT-0.8.2.md` in the same directory. Read both first, `REPORT-0.8.2.md` §10 and the Hard rules below before anything else. The binary and server are now 0.9.0 / protocol 22 (`herdr --version`; socket `ping` reports `endpoint_protocol_generation: 1`, `surface_interest`, `health_check`). Your job: re-measure every claim the 0.9.0 changelog says changed, confirm which 0.8.2 measurements still hold, and produce one report a planning session will use to design a house herdr operating skill against 0.9.0. Also run the three grok CLI 1.0.24 flag checks listed in §11 below; the skill's grok launch flags depend on them.

## Completion signal

- Report path: `~/harness/agent-harness/_dev/plan/herdr-api-skill/REPORT-0.9.0.md`
- Write it atomically as your LAST act: full bytes to `REPORT-0.9.0.md.tmp` in the same directory, then rename onto the final path. The file existing is the completion signal; nothing on your screen is.
- Workers write to `research/workers-0.9.0/<name>.md`, tmp-then-rename. Raw probe outputs go under `research/probes-0.9.0/`.
- Budget: about 60 minutes. Out of time → write the report with explicit gaps.

## Hard rules (round one took the server down; these are not optional)

- Contract lookup is `--help` only. Never invoke a leaf with no arguments. Never run, in any form: `herdr server stop`, `herdr server live-handoff`, `herdr server reload-config`, `herdr server update-agent-manifests`, `herdr server reload-agent-manifests`, `herdr update`, `herdr session stop`, `herdr machine` add/remove/connect leaves, `herdr integration install`/`uninstall`, `herdr workspace close`/`create`, `herdr pane zoom`/`pane close`/`tab close` on anything you did not create, `server.live_handoff` over the socket, `command.invoke` over the socket.
- Do not touch pane `w8T:p1` (the session that launched you) or any agent pane you did not create. Live probes run in tabs YOU create inside workspace `w8T` (`herdr tab create --workspace w8T --cwd ~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.9.0 --no-focus`), and you close exactly those at the end. Restore focus to `w8T:t1` immediately after any `tab focus` you issue.
- No git commit/push. No edits outside `~/harness/agent-harness/_dev/plan/herdr-api-skill/`. Never read or list credential files; `~/.grok/` holds `auth.json` — named files only, never a glob of a dot-directory.
- English throughout.

## Inputs

- `research/herdr-schema-0.9.0.json` (protocol 22; 102 request methods vs 91 on 20; added: `client_shell.surface.set`, `command.invoke`, `integration.list`, `pane.copy_motion`, `pane.copy_search`, `pane.edit_scrollback`, `pane.link.activate`, `pane.scroll`, `pane.selection.read`, `product_announcement.dismiss`, `release_notes.dismiss`; nothing removed). Plus `herdr-schema-0.8.2.json` (20) and `herdr-schema.json` (17).
- `research/probes-0.9.0/herdr-skill-0.9.0.txt` — the skill bundled with the 0.9.0 binary (`herdr --skill`). Vendor claim set to verify, not truth. `research/updates-2026-09-09/skill-v0.9.0.md` is the upstream master copy; `skill-v0.8.2.md` the previous one.
- `/opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md` — the 0.9.0 section (also `research/updates-2026-09-09/changelog-0.9.0-section.md`).
- `research/probes-0.8.2/live_probe.py`, `harvest.py`, `continue_probe.py`, `cleanup.py` — round two's probe scripts; reuse or adapt. Grok workers: `-m grok-4.7 --effort high`. Claude workers where a claim is claude-specific.
- `research/updates-2026-09-09/SUMMARY.md` and `w1-herdr-0.9.0.findings.json`, `w2-grok-cli.findings.json` — the web survey; cites the URLs to verify against.
- Public docs at https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/ (agent-skill.mdx, session-state.mdx, agent-automation.mdx, integrations.mdx, and the CLI/API pages; cite exact URLs).

## Measure (n ≥ 3 for anything timing- or race-shaped; record herdr/agent/manifest versions with every row)

1. Surface: server method list via bad-method probe vs schema 22 (extra live methods?); every CLI group/leaf from `--help` (new: `herdr machine`, `integration list`?, `pane scroll`/`copy`/`selection`?); CLI-vs-socket gap table recomputed; `agent wait` default `--until` set; `agent read` flags; `workspace close --group`; is `--no-session` gone from `herdr --help`.
2. Spawn: `tab create --no-focus` then IMMEDIATE `agent start` — `agent_pane_busy` rate on 0.9.0 (0.8.2: 1/3). Time to `interactive_ready`. `pane split` variant. n ≥ 3 each.
3. Turn end and `done`: short grok task (40 `MARK090_*` marker lines then an atomic report file). Sample `agent get` + `agent explain` every ~0.5 s to +60 s. Does `done` persist unfocused (0.8.2: yes, until `tab focus`)? Does a CLI read mark it seen? Changelog says Done badges are now per client — does that change what the socket/CLI `agent get` returns?
4. Alt-screen read: idle/done grok `agent read --source recent --lines 400` recovers 40/40? While `working` → `agent_not_idle`? Changelog #3444: recent reads include not-yet-scrolled viewport output — verify with a turn shorter than one screen. Socket `truncated` field.
5. `agent_blocked` and Claude detection: start a claude pane (default is auto mode on this machine; `shift+tab` once to manual), prompt a write outside cwd, wait `blocked`; `agent prompt` → `agent_blocked` with nothing sent; deny via `send-keys esc`; confirm idle. Then changelog #1630/#3090/#3414: a Claude prompt that runs a background shell (`sleep 20 &` style via its Bash tool run_in_background) — does the pane stay `working` or go idle? And a Claude MCP question / Bash approval — does it stay `blocked` (#3283 etc.)? Do not leave a blocked pane behind.
6. Delivery and `--wait`: n=3 `agent prompt` exit-0-then-`wait --until working` timings; ~500-char prompt lands? Changelog #3506/#3685: `agent prompt --wait` on a non-working agent now requires observed working or blocked — measure: prompt `--wait` a `done` grok pane with a 5-second task: does `--wait` return only after working was observed, and what does it return on (idle/done)? Is `--wait` still NOT a completion signal (returns on first settle, before a report file)?
7. Waits and events: `agent wait` then close the pane → `agent_not_running`, and how long `tab close` blocks. `events.subscribe` on 22: dotted vs underscored split; changelog #1270: subscribe does NOT replay history — demonstrate: (a) change state, then subscribe → no replay; (b) subscribe, then snapshot, then change → event arrives. Keep one socket open for ≥ 30 s and capture pushes to a file.
8. Integrations: `herdr integration status` (claude v7<v9, codex v6<v8, opencode v9<v11, grok not installed). Read-only: `integration list` CLI/socket if present; what `install grok` / `install claude` would write per v0.9.0 docs. Do NOT install.
9. Bundled skill 0.9.0 vs house findings: every rule in `herdr-skill-0.9.0.txt` that contradicts REPORT.md / REPORT-0.8.2.md, and every house finding the skill lacks. Diff vs the 0.8.2 skill text.
10. Multi-client (#3526) and `herdr machine` (#3670): from `--help` and docs only, what changes for an orchestrator addressing panes by id (machine-scoped ids? `HERDR_*` env additions? check `env | grep ^HERDR_` in a probe pane you create).
11. Grok CLI 1.0.24 flag checks (run as `grok -p` from a probe tab's shell, NOT inside an agent pane; each n=3; tiny tasks; `--deny Write --deny Edit`; `GROK_CLAUDE_*_ENABLED=false` twins as in `research/updates-2026-09-09/dispatch.sh`):
    a. `--json-schema`: does grok still call tools (e.g. `Bash(echo)` or a read) before emitting `structuredOutput`? House manual §4.6 says schema suppresses tools; 1.0.24 source says tools-first. Measure with a task that needs one tool call.
    b. `--no-subagents` and `GROK_SUBAGENTS=0`: does `grok inspect` (no model call) show `spawn_subagent`/`Agent` absent? Compare with `--disallowed-tools Agent`.
    c. `--permission-mode dontAsk` in `-p` mode: house rule (measured on 1.0.0) says it silently cancels work while exiting 0. On 1.0.24, does the task complete? Compare exit code, `--output-format json` fields (`is_error`, `num_turns`, `stop_reason`), and whether the artifact was produced.

## Report format (`REPORT-0.9.0.md`)

English markdown. Sections: 1 Surface delta 20→22; 2 Spawn; 3 Turn end and `done`; 4 Alt-screen reads; 5 `agent_blocked` and Claude detection; 6 Delivery and `--wait`; 7 Waits and events; 8 Integrations; 9 Bundled skill vs house findings; 10 Multi-client and machine; 11 Grok 1.0.24 flags; 12 What changes in the skill design (which REPORT-0.8.2.md §10 script contracts change, which traps disappeared, which are new; note the house skill cannot be named `herdr` — `npx skills add herdrdev/herdr` overwrites a same-named directory — so do not recommend occupying the name); Evidence index (claim → file → measured|read|inferred); Gaps. Lead each section with the conclusion.

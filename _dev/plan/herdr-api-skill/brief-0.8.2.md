# Brief: re-measure the herdr orchestrator surface on herdr 0.8.2 / protocol 20

You are the orchestrator for the second investigation round. The first round (herdr 0.7.5) produced `~/harness/agent-harness/_dev/plan/herdr-api-skill/REPORT.md`; read it first, especially §B, §D, §G and the incident file it cites. The binary and server were upgraded to 0.8.2 (see `research/upgrade-2026-09-02.md`). Your job: re-measure every claim that the 0.8.x changelog says changed, and produce one report a planning session will use to design a house `herdr` skill against 0.8.2.

## Completion signal

- Report path: `~/harness/agent-harness/_dev/plan/herdr-api-skill/REPORT-0.8.2.md`
- Write it atomically as your LAST act: full bytes to `REPORT-0.8.2.md.tmp` in the same directory, then rename onto the final path. The file existing is the completion signal; nothing on your screen is.
- Workers write to `research/workers-0.8.2/<name>.md`, tmp-then-rename. Raw probe outputs go under `research/probes-0.8.2/`.
- Budget: about 60 minutes. Out of time → write the report with explicit gaps.

## Hard rules (the first round took the server down; these are not optional)

- Contract lookup is `--help` only. Never invoke a leaf with no arguments. Never run, in any form: `herdr server stop`, `herdr server reload-config`, `herdr server update-agent-manifests`, `herdr server reload-agent-manifests`, `herdr update`, `herdr session stop`, `herdr integration install`/`uninstall`, `herdr workspace close`/`create`, `herdr pane zoom`/`pane close`/`tab close` on anything you did not create, `server.live_handoff` over the socket.
- Do not touch pane `w8T:p1` (the session that launched you) or any agent pane you did not create. Live probes run in tabs YOU create inside workspace `w8T` (`herdr tab create --workspace w8T --cwd ~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.8.2 --no-focus`), and you close exactly those at the end.
- No git commit/push. No edits outside `~/harness/agent-harness/_dev/plan/herdr-api-skill/`. Never read or list credential files; `~/.grok/` holds `auth.json` — named files only.
- English throughout.

## Inputs

- `research/herdr-schema-0.8.2.json` (protocol 20; 91 methods vs 89 on 17: `pane.input.set`, `workspace.move_block` added) and `research/herdr-schema.json` (17).
- `research/probes/docs/herdr-skill-0.8.2.txt` — the skill bundled with the binary (`herdr --skill`). Treat it as a vendor claim set to verify, not as truth.
- `/opt/homebrew/Cellar/herdr/0.8.2/CHANGELOG.md` — the 0.8.0–0.8.2 sections.
- `research/probes/live/live_probe.py` — the first round's live probe script; reuse or adapt it. Grok workers: `-m grok-4.6 --effort high`. Claude workers where a claim is claude-specific.
- The public docs at https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/ (agent-skill.mdx, session-state.mdx, and the CLI/API pages; cite exact URLs).

## Measure (n ≥ 3 for anything timing- or race-shaped; record herdr/agent/manifest versions with every row)

1. Surface: server method list via bad-method probe vs schema 20; every CLI group/leaf from `--help` (new leaves such as `herdr pane input`, `workspace move`, `plugin`?); the CLI-vs-socket gap table recomputed; `agent wait` default `--until` set; `agent read` flags (`truncated`?).
2. Spawn: `tab create --no-focus` then IMMEDIATE `agent start` — does `agent_pane_busy` still occur (changelog says start now waits for shells)? Time to `interactive_ready`. Then `pane split` variant.
3. Turn end: a short grok task (print 40 numbered marker lines, then finish). Sample `agent get` + `agent explain` every ~0.5 s from prompt to +60 s. Record when `working` → `done` → `idle` happen, and whether `done` persists until the pane is focused (0.8.2 docs say done = unseen idle). Measure once WITHOUT focusing, once focusing your own probe tab via `herdr tab focus` (restore focus to `w8T:t1` immediately afterwards).
4. Alt-screen read: after step 3, on the IDLE grok, `agent read --source recent --lines 400` — are the 40 marker lines recovered? `truncated` field? Same read while `working` → `agent_not_idle`? Compare with the report file the worker also writes.
5. `agent_blocked`: start a claude pane with default permissions, prompt it to run a shell command that needs approval, wait for `blocked`; then `agent prompt` it — is the error `agent_blocked` with nothing sent? Then answer the dialog via `agent send-keys` (deny it), and confirm the pane returns to idle. Do not leave a blocked pane behind.
6. Prompt delivery: n=3 `agent prompt` exit-0-then-`wait --until working` timings; and the changelog's "wait briefly before Enter" — does a ~500-char prompt land reliably?
7. `agent wait` on a pane you then close → `agent_not_running` promptly?
8. `events.wait` / `events.subscribe` on 20: same name-form split (dotted vs underscored)? `workspace.reordered` present?
9. Integrations: `herdr integration status` shows claude v7<v8, codex v6<v8, opencode v9<v10, grok not installed. Read-only: what would `integration install claude` / `grok` write (docs + any `--help`/dry-run text)? Do NOT install. Grok resume cannot be measured without the integration; say so.
10. Bundled skill vs first-round findings: list every rule in `herdr-skill-0.8.2.txt` that contradicts REPORT.md, and every REPORT.md finding the bundled skill lacks (report-file completion, zero-arg leaves execute, blast radius, deny flags).

## Report format (`REPORT-0.8.2.md`)

English markdown. Sections: 1 Surface delta 17→20; 2 Spawn; 3 Turn end and `done`; 4 Alt-screen reads; 5 `agent_blocked`; 6 Delivery; 7 Waits and events; 8 Integrations; 9 Bundled skill vs house findings; 10 What changes in the skill design (which REPORT.md §E scripts change contract, which traps disappeared, which are new); Evidence index (claim → file → measured|read|inferred); Gaps. Lead each section with the conclusion.

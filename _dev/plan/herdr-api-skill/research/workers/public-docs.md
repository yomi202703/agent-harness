# Public herdr docs, cellar 0.7.5, GitHub, 0.8.x orchestrator deltas

Captured 2026-09-02. This machine runs **herdr 0.7.5 / protocol 17** (Homebrew bottle, linked). Public docs, GitHub master, and brew stable all describe **0.8.2**. There is **no v0.8.1 tag**.

Sources: named probe files under `_dev/plan/herdr-api-skill/research/probes/` plus the URLs cited inline. Cellar CHANGELOG ends at 0.7.5; 0.8.x notes are from GitHub `CHANGELOG.md` / release pages, not from the installed bottle.

---

## 1. What herdr is (public product)

[herdr.dev](https://herdr.dev/) — "the runtime coding agents run on." A background server owns real terminal processes; clients attach. Detach, close the lid, or drop the network and agents keep running. Sidebar marks each pane `working` / `blocked` / `idle`. Agents drive herdr through CLI + socket API.

[GitHub herdrdev/herdr](https://github.com/herdrdev/herdr) — same product. Latest stable tag **v0.8.2** (`9eb5214`, 2026-08-19). Master is 65 commits ahead of that tag. License on current tree: **Apache-2.0**. Org migrated from `ogulcancelik/herdr` (cellar 0.7.5 README still points there). 0.8.0 changelog: "Repository and installation links now use `herdrdev/herdr` after the GitHub organization migration."

Install: `curl -fsSL https://herdr.dev/install.sh | sh`, `brew install herdr`, `mise use -g herdr`. Windows is GA in 0.8.2.

---

## 2. Public docs that change orchestrator wiring

### Concepts — https://herdr.dev/docs/concepts/

Hierarchy: session → workspace → tab → pane → (optional) agent. Agent states: `blocked`, `working`, `done`, `idle`, `unknown`. `done` = finished and not yet seen; `idle` = finished/waiting and has been seen. Client detaches with `ctrl+b q`; `herdr server stop` kills the session and panes.

### Agents — https://herdr.dev/docs/agents/

Detection: foreground process first, then one status authority per pane.

- Lifecycle-authority integrations (Pi, OMP, Kimi, OpenCode, Kilo, MastraCode): hooks author `idle`/`working`/`blocked` **and** session identity. Screen manifest is **not** also run.
- Session-only integrations (Claude Code, Codex, Copilot, Devin, Droid, Qoder, Qwen, Cursor, Hermes, Antigravity, **Grok CLI**): hooks report native session id for restore. State is **screen manifest**.
- No integration: Amp, Kiro, Maki — screen only.

Blocked is strict for screen-manifest agents: only known visible approval/question/permission UI. Unknown prompts fall back to `idle` (`default_known_agent_idle_fallback`). Does not cause herdr to send input.

Agent commands accept unique live name or pane ID, not kind labels. Names `[a-z][a-z0-9_-]{0,31}`.

### Session state — https://herdr.dev/docs/session-state/

| Case | Processes | Layout | Screen | Agent conversation |
|---|---|---|---|---|
| Detach/reattach | keep running | yes | live PTY | yes (process never stopped) |
| Server restart | **gone** | yes | only if `[experimental] pane_history = true` | only native agent session restore |
| Update without `--handoff` | may need stop | after restart | pane history only | native restore only |
| Update with `--handoff` | best-effort keep PTY | yes | live if handoff succeeds | yes if process kept |

Native restore is **on by default** (`[session] resume_agents_on_restore = false` to disable). Requires a current official integration that reported a session reference. Grok resume command in the public table: `grok --resume <id>`, min integration version `1`. Claude: `claude --resume <id>`, min v6. Codex: `codex resume <id>`, min v5. OpenCode: `opencode --session <id>`, min v5.

Unsupported / missing / stale session refs restore as **new shells** in the saved cwd. That is the 2026-09-02 grok-after-stop outcome on this 0.7.5 machine (no grok integration exists in 0.7.5).

### Agent automation — https://herdr.dev/docs/agent-automation/

Three primitives: layout (workspace/tab/pane topology), pane (raw terminal), agent (recognized occupant). `agent start` **never creates layout**; it requires an existing available shell pane.

- Successful CLI `agent start` returns only after interactive ready. Default timeout 30s. Blocked during startup → `agent_not_ready` immediately.
- `agent prompt` honors live bracketed paste. If already `blocked`, returns `agent_blocked` **without sending**. `--wait` waits for first settled idle/done/blocked. Prompt from non-working must observe a lifecycle change within 5s or `agent_prompt_stalled`.
- `idle` = ready **and** tab seen in focused UI. `done` = same idle after unseen background work. CLI reads do **not** mark seen. Focusing tab/pane/agent does.
- After `pane move`, continue with `.result.move_result.pane.pane_id`. In-progress `agent wait` ends `agent_not_running`.
- **Alt-screen history reads** (0.8.0+): for an idle recognized agent, `recent` / `recent-unwrapped` with `--lines` larger than the viewport uses the agent's mouse-scroll interface, collects overlapping pages, restores viewport. Working/blocked/unknown → `agent_not_idle`. File-output is fallback after that fails.

Supported `--kind` in public automation docs: `pi`, `claude`, `codex`, `gemini`, `cursor`, `devin`, `agy`, `cline`, `omp`, `mastracode`, `opencode`, `copilot`, `kimi`, `kiro`, `droid`, `amp`, `grok`, `hermes`, `kilo`, `qodercli`, `qwen`, `maki`. 0.7.5 CLI omits `qwen`.

### Socket API — https://herdr.dev/docs/socket-api/

Prefer CLI; raw socket for subscriptions and methods with no CLI. Schema: `herdr api schema --output PATH`. Transport: newline-delimited JSON. Unix socket `~/.config/herdr/herdr.sock` (or `HERDR_SOCKET_PATH`). `params` required.

Orchestrator-relevant methods called out on the public page that **this 0.7.5 schema does not have**:

- `workspace.move_block` + `workspace.reordered` event (0.8.0)
- `pane.input.set` / `herdr pane input` (0.8.2)
- `agent.prompt` returning `agent_blocked` without sending (documented as current; changelog dates the reject to 0.8.2)

Public socket page also lists `workspace.move` (present on 0.7.5) and the live-agent facade (`agent.start` / `agent.prompt` / `agent.wait`) that landed in 0.7.5.

### Agent skill — https://herdr.dev/docs/agent-skill/

Canonical file: https://github.com/herdrdev/herdr/blob/v0.8.2/skills/herdr/SKILL.md

`herdr --skill` prints the **release-matched** copy. That flag is **0.8.0+**. 0.7.5 `herdr --help` has no `--skill`.

Install: `npx skills add herdrdev/herdr --skill herdr -g`.

Guardrail: stop unless `HERDR_ENV=1`. Do not run bare `herdr` (attaches TUI). Do not probe mutating leaves by omitting args (`workspace create` executes). Never `herdr server stop` unless the user intends to kill pane processes. File-output is fallback after alt-screen read fails.

Local snapshot of the 0.8.2 skill rules: `probes/docs/upstream-skill-0.8.2.md`.

### Agent guide (human-facing, not the skill) — https://herdr.dev/agent-guide.md

Teaches a human setup. Distinct from SKILL.md. Points agents inside a pane at the GitHub skill. Diagnosis: `herdr agent explain`, `herdr integration status`. Claude example: `herdr integration install claude` adds **session restore**; Claude **state still comes from screen detection**.

### Integrations — https://herdr.dev/docs/integrations/

Public install list (0.8.2 docs) includes **`grok`**, **`qwen`**, **`antigravity-cli`** in addition to the 0.7.5 list.

Grok CLI integration (0.8.0+): session-only. Writes `~/.grok/hooks/herdr.json` + `hooks/herdr-agent-state.sh`. Resume: `grok --resume <id>`. State: screen manifest.

---

## 3. Cellar 0.7.5 (this machine's binary)

Probe: `probes/docs/cellar-README.md`, `probes/docs/cellar-CHANGELOG.md`, `probes/cli/version.txt`, `probes/cli/herdr-status.json`, `probes/brew-info.txt`.

- Binary: `herdr 0.7.5` (2026-07-21). Client and server both protocol **17**, compatible.
- Cellar README still AGPL-3.0 dual-license and still links `github.com/ogulcancelik/herdr`. Homebrew formula metadata already says Apache-2.0 because brew stable is 0.8.2.
- Brew: `herdr 0.7.5 → stable 0.8.2 (bottled), HEAD`. Installed on request. Formula: https://github.com/Homebrew/homebrew-core/blob/HEAD/Formula/h/herdr.rb
- 0.7.5 `herdr --help` has no `--skill`. Workspace CLI has list/create/get/focus/rename/report-metadata/close — **no move / move-block**.
- 0.7.5 `herdr integration install` targets: `pi, omp, claude, codex, copilot, devin, droid, kimi, opencode, kilo, hermes, qodercli, cursor, mastracode`. **No grok, no qwen, no antigravity-cli.**
- 0.7.5 `agent start --kind` includes `grok` (detection exists) but there is no grok **integration**.
- 0.7.5 `agent prompt --help` documents `agent_prompt_stalled` (5s) and settled idle/done/blocked. It does **not** mention `agent_blocked` reject-without-send.
- 0.7.5 schema methods include `workspace.move` (index 15) then `workspace.report_metadata`. **No `workspace.move_block`.** 89 methods, protocol 17 (`probes/socket/schema-methods.json`).
- 0.7.5 live-agent facade **is** in this binary (changelog 0.7.5 Added): named `start`, atomic `prompt`, logical `send-keys`, server-owned `wait`. Agent commands accept only unique live name or hosting pane ID.

0.7.5 changelog items that already constrain orchestrators (do not treat these as 0.8-only):

- `agent_prompt_stalled` after 5s with no observed state change.
- `agent wait` returns `agent_not_running` promptly when the pane closes.
- `protocol_mismatch` when client/server protocols differ.
- Grok **screen** detection preserves working/blocked (does not fall back to idle mid-turn). That is detection, not resume.
- Plugins are user-global, not session-isolated (breaking vs 0.7.3).

---

## 4. GitHub 0.8.0–0.8.2 deltas that change orchestrator wiring

Tags: [v0.8.0](https://github.com/herdrdev/herdr/releases/tag/v0.8.0) (2026-08-03, `346411f`) → [v0.8.2](https://github.com/herdrdev/herdr/releases/tag/v0.8.2) (2026-08-19, `9eb5214`). **No v0.8.1.** Changelog: https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/CHANGELOG.md

Known-delta check (task list vs changelog): all four claimed 0.8.0 items and all three claimed 0.8.2 items are in the changelog verbatim.

### 0.8.0 (orchestrator-relevant)

| Item | Changelog / docs | Wiring consequence |
|---|---|---|
| `herdr --skill` | Added | Skill text is **bundled with the binary**. Do not paste GitHub master SKILL.md onto an older binary. |
| Grok CLI session reporting + `grok --resume <id>` | Added (#1800, #1807) | Native restore for grok requires this binary **and** `herdr integration install grok`. Absent on 0.7.5. |
| Antigravity CLI session + `agy --conversation <id>` | Added | New session-only integration. |
| Automatic alt-screen history reads for idle agents | Added | `agent read --lines N` on idle Claude/OpenCode/Grok-style TUIs can page history. On 0.7.5, alt-screen rows never enter host scrollback; `--lines` cannot recover a finished turn. |
| `workspace.move_block` + `workspace.reordered` | Added (#1694) | Atomic block reorder. Not in 0.7.5 schema. |
| Headless servers resume restored agents without a TUI client | Fixed (#2064) | Restore no longer waits for first attach (session-state docs still say a client provides size/theme). |
| Agent prompts wait briefly after text before Enter | Fixed (#1878) | Reduces composer-stuck prompts. 0.7.5 still has this race. |
| `truncated: true` on pane/agent reads | Fixed (#1717) | Read responses can now flag omitted older rows. |
| Relicense AGPL → Apache-2.0; org `herdrdev/herdr` | Changed | Docs/skill URLs. |
| Closing last tab via CLI/API closes the workspace | Fixed (#1760, #1899) | `tab close` on last tab is workspace-destroying. |

### 0.8.2 (orchestrator-relevant)

| Item | Changelog | Wiring consequence |
|---|---|---|
| `agent start` waits for new pane shells / first-run prompts | Fixed (#2410, #2537, #2773, #2774) | Spawn race (`agent_pane_busy` immediately after split) is the 0.7.5 trap. 0.8.2 claims the wait is inside `agent start`. |
| `agent prompt` returns `agent_blocked` without sending | Fixed (#2788) | Safe to call prompt on a maybe-blocked pane. 0.7.5 help does not document this reject. |
| Copilot prompts focus the target pane first | Fixed (#1698, #2734) | Background Copilot panes no longer drop prompts. Copilot is **not** installed on this machine. |
| Qwen Code detection + optional native restore | Added (#2730, #2743) | New `--kind qwen` / `herdr integration install qwen`. |
| Agent hooks invoke the **running** herdr binary, not PATH first | Fixed (#2722) | Integrations survive a second herdr on PATH. |
| Bundled skill matches this release's CLI/lifecycle | Fixed (#2847) | Another reason to pin skill text to the binary (`herdr --skill`), not GitHub HEAD. |
| `pane current` / `pane get` / `pane layout --current` resolve **caller** pane | Fixed (#2297, #2298) | 0.7.5 `pane split --current` already resolved caller; 0.8.2 extends that to get/layout. |
| Headless default size 120×40 (was 80×24) | Changed (#2828) | New panes created with no client attached get a usable size. |
| `pane.input.set` / `herdr pane input` | Added | Per-pane right-click routing. |

CLI help in 0.8.2 also points agents at the plain-text guide, docs index, and built-in skill.

---

## 5. Table: 0.7.5 (this machine) vs 0.8.2 (public / brew stable)

| Surface | 0.7.5 this machine | 0.8.2 public / brew stable |
|---|---|---|
| Binary | Homebrew bottle 0.7.5, protocol 17 | brew stable 0.8.2; GitHub latest tag v0.8.2 |
| License in tree | Cellar README AGPL-3.0 dual | Apache-2.0 |
| GitHub repo | cellar README: ogulcancelik/herdr | herdrdev/herdr |
| `herdr --skill` | absent from `--help` | prints bundled SKILL.md |
| Public SKILL.md | N/A (0.7.4 refreshed a bundled skill; no `--skill` flag) | https://github.com/herdrdev/herdr/blob/v0.8.2/skills/herdr/SKILL.md |
| Grok detection | yes (`--kind grok`; screen working/blocked preserved) | yes |
| Grok integration / `--resume` | **not in install list** | `herdr integration install grok`; resume `grok --resume <id>` |
| Qwen / antigravity-cli integrations | not in install list; `--kind` has `agy` but not `qwen` | both in docs install list; `--kind qwen` |
| `agent start` after split | can return `agent_pane_busy` (shell not ready) | waits for new pane shells / first-run prompts |
| `agent prompt` on blocked | not documented as reject-without-send | `agent_blocked`, no input sent |
| Alt-screen `agent read --lines` | host scrollback only; grok alt-screen `max_offset_from_bottom` stays 0 | idle-agent mouse-scroll paging, then restore viewport |
| `workspace.move_block` | not in schema (has `workspace.move` only) | present + `workspace.reordered` |
| Copilot prompt delivery | Copilot integration not installed | focuses pane before send |
| Restore after `server stop` | layout yes; Claude/Codex/OpenCode if integration reported session; grok → bare zsh | same model, **plus** grok if grok integration installed |
| Headless resume | session-state docs: after a client provides size/theme | 0.8.0 fix: headless can resume without TUI attach |
| Skill pin | must pin **0.7.5 CLI/schema**, not GitHub v0.8.2 skill | pin **0.8.2 binary** and `herdr --skill` |

---

## 6. Integrations / hooks on this machine

Probe: `probes/live/integration-status.txt` (`herdr integration status`), hook file `probes/docs/herdr-agent-state.sh`, config `probes/docs/config.toml.redacted`.

| Agent | Status | Path | Role on 0.7.5 |
|---|---|---|---|
| claude | **current (v7)** | `~/.claude/hooks/herdr-agent-state.sh` | session only |
| codex | **current (v6)** | `~/.codex/herdr-agent-state.sh` | session only |
| opencode | **current (v9)** | `~/.config/opencode/plugins/herdr-agent-state.js` | lifecycle + session |
| grok | **not in 0.7.5 install list** | — | screen detection only; no resume |
| pi, omp, copilot, devin, droid, kimi, kilo, hermes, qodercli, cursor, mastracode | not installed | (status lists expected paths) | — |

Claude hook (v7, session only):

- Header: `HERDR_INTEGRATION_ID=claude`, `HERDR_INTEGRATION_VERSION=7`, "managed by herdr".
- Action filter: **`session` only**; any other hook action exits 0.
- Requires `HERDR_ENV=1`, `HERDR_SOCKET_PATH`, `HERDR_PANE_ID`.
- Ignores subagents (`agent_id` present) and `SubagentStop` (must not revive an idle pane).
- Sends `pane.report_agent_session` with `agent_session_id` (and optional `agent_session_path`, `session_start_source`). **Does not** call `pane.report_agent`. Claude state is 100% screen manifest.

Public min versions for native restore (session-state table): Claude ≥6, Codex ≥5, OpenCode ≥5. This machine's installed versions meet those floors. Grok min version 1 is **unsatisfiable** on 0.7.5 because the integration is not shippable from this binary.

Config (redacted): `onboarding = false`, `ui.agent_panel_sort = "priority"`, sound enabled, theme `gruvbox`. No `resume_agents_on_restore = false`, so restore is at the 0.7.5 default (on).

---

## 7. Incident 2026-09-02: grok did not resume; claude did

Probe: `probes/incident-2026-09-02-server-stop.md`.

A CLI inventory walk executed zero-arg leaves. `herdr server stop` ran. Server shut down; every pane child got SIGHUP/SIGKILL (including the orchestrator's grok, the launching Claude, and other Claude panes). Client relaunched; `session.json` restored 5 workspaces. **Claude panes resumed** via the v7 session-identity hook. **The grok pane came back as bare zsh.**

This is predicted by public session-state + 0.7.5 install list: native restore needs an official integration session reference; grok has none on 0.7.5. Upgrading to 0.8.2 **and** `herdr integration install grok` is the documented fix, not a skill workaround.

Also: never run a leaf bare to read its contract. `--help` only. Containment must deny `herdr server *` and `herdr update*` at the dispatch site. Blast radius of one worker shell is the whole herdr instance.

---

## 8. What the skill must pin (binary version)

The skill is a **versioned contract with the installed binary**, not a copy of GitHub HEAD.

1. **Pin the herdr binary version in the skill text.** On this machine that is `herdr 0.7.5` / protocol 17. Do not describe 0.8.2 behavior (`--skill`, `agent_blocked` reject, alt-screen paging, `workspace.move_block`, grok `--resume`, spawn-wait inside `agent start`) as if they exist here.
2. **If the skill is written for 0.8.2, require 0.8.2 (or re-derive after upgrade).** Public SKILL.md is tagged `v0.8.2`. `herdr --skill` is the release-matched copy. GitHub master is already 65 commits past v0.8.2.
3. **Do not install the GitHub v0.8.2 skill onto 0.7.5 agents.** It will tell them to use `--skill`, alt-screen history reads as primary completion, and `agent_blocked` semantics the binary does not document.
4. **Pin integration presence separately from binary version.** Claude v7 / Codex v6 / OpenCode v9 are current for 0.7.5. Grok resume is a **0.8.0 binary + grok integration** pair. Detection of grok ≠ restore of grok.
5. **Pin protocol via `herdr api schema --output` from the running binary**, not from herdr.dev. Public socket docs already list 0.8.0/0.8.2 methods. This machine's schema is protocol 17, 89 methods, no `workspace.move_block`.
6. **After any brew upgrade 0.7.5 → 0.8.2**, re-install integrations (`herdr integration install grok` if grok workers must survive `server stop`), re-dump schema, and replace the skill with `herdr --skill`. Client/server must stay on the same protocol; `protocol_mismatch` is machine-readable as of 0.7.5.

Orchestrator-critical 0.7.5 facts the skill should keep even after an upgrade (they remain true in 0.8.2 docs): wait on `idle`/`done`/`blocked`, not a fictional `done`-only completion; `agent start` does not create layout; names are live occupant aliases; CLI reads do not mark seen; never `server stop`; `--help` not bare leaves; file-output is the reliable completion channel when the pane is an alt-screen TUI.
)

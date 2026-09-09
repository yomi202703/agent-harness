# CLI vs socket gap — herdr 0.7.5 / protocol 17

Recomputed from `--help` captures, bare-run captures, the bundled schema (89 methods), and the live unknown-method probe (90 methods). Not copied from the manual. Binary: herdr 0.7.5, protocol 17.

Sources:

- `research/probes/socket/method-diff.json` — schema 89 vs server 90; extra `pane.graphics.stream`
- `research/probes/schema/methods-catalog.json` — 89 schema methods
- `research/probes/schema/cli-leaves.json` — heuristic catalog (unreliable; see §4)
- `research/probes/cli/*-help.txt` — clap `--help` for every captured leaf/group
- `research/probes/cli/*-bare.txt` — first-run bare invocations (exit 0/1/2)
- `research/probes/incident-2026-09-02-server-stop.md`
- `research/herdr-schema.json` — param shapes (`PaneTarget` vs `PaneFocusDirectionParams`, etc.)
- `harness/global/reference/herdr-manual.md` §3.2 — claims to verify, not to copy

Counts used below:

| Surface | n | Notes |
|---|---|---|
| Schema methods | 89 | `herdr api schema`; omits `pane.graphics.stream` |
| Live server methods | 90 | unknown-method probe; +`pane.graphics.stream` |
| Schema methods with a CLI leaf | 58 | hyphenated clap name, 1:1 |
| Schema methods with no CLI | 31 | matches the manual's count, with naming caveats in §4 |
| Live methods with no CLI | 32 | 31 + `pane.graphics.stream` |
| CLI leaves with no socket method | 20 | listed in §1b |
| Group parents (not leaves) | 12 | `herdr {agent,pane,tab,workspace,worktree,session,integration,config,channel,notification,server,api}` |

Mapping rule: a socket method has a CLI iff a leaf command exists whose name and flags match that method. `herdr pane focus` is **not** `pane.focus`; it is `pane.focus_direction` (required `--direction`). `herdr api snapshot` **is** `session.snapshot`.

---

## 1. Socket method → CLI command

All 90 live methods. `NONE` = no CLI leaf. Related flags that are not a 1:1 leaf are noted, not counted as a mapping.

| # | Socket method | CLI command | Bare if no args | Notes |
|---|---|---|---|---|
| 1 | `ping` | NONE | — | handshake only |
| 2 | `server.stop` | `herdr server stop` | **EXECUTES** (incident) | Usage has no args. `--help` captured as 3-line leaf help; `-h` falls through to root help |
| 3 | `server.live_handoff` | NONE | — | no `server live-handoff` leaf. Related: `herdr update --handoff`, root `--handoff`. Params: `ServerLiveHandoffParams` |
| 4 | `server.reload_config` | `herdr server reload-config` | **EXECUTES** (inferred; no bare) | `--help` falls through to root help; contract from `herdr server --help` |
| 5 | `server.agent_manifests` | `herdr server agent-manifests` | EXECUTES read (inferred) | `--help` falls through |
| 6 | `server.reload_agent_manifests` | `herdr server reload-agent-manifests` | **EXECUTES** (inferred) | `--help` falls through |
| 7 | `notification.show` | `herdr notification show` | usage-error | requires `<TITLE>` |
| 8 | `client.window_title.set` | NONE | — | |
| 9 | `client.window_title.clear` | NONE | — | |
| 10 | `session.snapshot` | `herdr api snapshot` | EXECUTES read (inferred) | not under `herdr session *`. `--help` falls through. EmptyParams |
| 11 | `workspace.create` | `herdr workspace create` | **EXECUTES** (incident; created `w8V`) | Usage: `[OPTIONS]` only |
| 12 | `workspace.list` | `herdr workspace list` | EXECUTES (bare exit 0) | |
| 13 | `workspace.get` | `herdr workspace get` | usage-error | requires `<workspace_id>` |
| 14 | `workspace.focus` | `herdr workspace focus` | usage-error | requires `<workspace_id>` |
| 15 | `workspace.rename` | `herdr workspace rename` | usage-error | requires `<WORKSPACE_ID> <LABEL>...` |
| 16 | `workspace.move` | NONE | — | reorder; `insert_index` + `workspace_id` |
| 17 | `workspace.report_metadata` | `herdr workspace report-metadata` | usage-error | requires `--source` + `<WORKSPACE_ID>` |
| 18 | `workspace.close` | `herdr workspace close` | usage-error | requires `<workspace_id>` |
| 19 | `worktree.list` | `herdr worktree list` | **EXECUTES** (bare exit 1 `not_git_worktree`) | Usage: `[OPTIONS]` only |
| 20 | `worktree.create` | `herdr worktree create` | **EXECUTES** (bare exit 1 `not_git_worktree`) | Usage: `[OPTIONS]` only |
| 21 | `worktree.open` | `herdr worktree open` | usage-error | clap Usage is `[OPTIONS]`; bare requires `--path` or `--branch` |
| 22 | `worktree.remove` | `herdr worktree remove` | usage-error | clap Usage is `[OPTIONS]`; bare requires `--workspace` |
| 23 | `tab.create` | `herdr tab create` | **EXECUTES** (incident; created `w8T:t3`) | Usage: `[OPTIONS]` only |
| 24 | `tab.list` | `herdr tab list` | EXECUTES (bare exit 0) | |
| 25 | `tab.get` | `herdr tab get` | usage-error | requires `<tab_id>` |
| 26 | `tab.focus` | `herdr tab focus` | usage-error | requires `<tab_id>` |
| 27 | `tab.rename` | `herdr tab rename` | usage-error | requires `<TAB_ID> <LABEL>...` |
| 28 | `tab.move` | NONE | — | reorder; `insert_index` + `tab_id` |
| 29 | `tab.close` | `herdr tab close` | usage-error | requires `<tab_id>` |
| 30 | `agent.list` | `herdr agent list` | EXECUTES (bare exit 0) | |
| 31 | `agent.get` | `herdr agent get` | usage-error | requires `<target>` |
| 32 | `agent.read` | `herdr agent read` | usage-error | requires `<TARGET>` |
| 33 | `agent.explain` | `herdr agent explain` | usage-error | clap Usage `[TARGET]`; bare wants `<target>` **or** `--file` + `--agent` |
| 34 | `agent.send_keys` | `herdr agent send-keys` | usage-error | requires `<TARGET> <KEY>...` |
| 35 | `agent.rename` | `herdr agent rename` | usage-error | requires `<TARGET> <NAME>\|--clear` |
| 36 | `agent.view.set` | NONE | — | UI filter/sort; not a pane op |
| 37 | `agent.view.clear` | NONE | — | |
| 38 | `agent.focus` | `herdr agent focus` | usage-error | requires `<target>` (name or pane id) |
| 39 | `agent.start` | `herdr agent start` | usage-error | requires `<NAME> --kind --pane` |
| 40 | `agent.prompt` | `herdr agent prompt` | usage-error | requires `<TARGET> <TEXT>` |
| 41 | `agent.wait` | `herdr agent wait` | usage-error | requires `<TARGET>` |
| 42 | `pane.split` | `herdr pane split` | usage-error | clap Usage `[OPTIONS] [PANE_ID]`; bare requires `--direction right\|down` |
| 43 | `pane.swap` | `herdr pane swap` | usage-error | clap Usage `[OPTIONS]`; bare requires `--direction` |
| 44 | `pane.move` | `herdr pane move` | usage-error | requires `<PANE_ID>` plus `--tab`/`--split`/etc. |
| 45 | `pane.zoom` | `herdr pane zoom` | **EXECUTES** (incident; zoomed current pane) | Usage: `[OPTIONS] [PANE_ID]` |
| 46 | `pane.layout` | `herdr pane layout` | EXECUTES (bare exit 0) | defaults to current pane |
| 47 | `pane.process_info` | `herdr pane process-info` | EXECUTES (bare exit 0) | defaults to current pane |
| 48 | `layout.export` | NONE | — | |
| 49 | `layout.apply` | NONE | — | recursive `LayoutNode` |
| 50 | `layout.set_split_ratio` | NONE | — | |
| 51 | `pane.neighbor` | `herdr pane neighbor` | usage-error | Usage requires `--direction` |
| 52 | `pane.edges` | `herdr pane edges` | EXECUTES (bare exit 0) | defaults to current pane |
| 53 | `pane.focus_direction` | `herdr pane focus` | usage-error | **false friend**: help file is `pane-focus-help.txt`; command is "Focus a neighboring pane" with `--direction`. Params: `PaneFocusDirectionParams` |
| 54 | `pane.resize` | `herdr pane resize` | usage-error | Usage requires `--direction` |
| 55 | `pane.list` | `herdr pane list` | EXECUTES (bare exit 0) | |
| 56 | `pane.current` | `herdr pane current` | EXECUTES (bare exit 0) | |
| 57 | `pane.get` | `herdr pane get` | usage-error | requires `<pane_id>` |
| 58 | `pane.focus` | NONE | — | `PaneTarget` (`pane_id` required). No CLI that focuses a pane by id. Do not confuse with `herdr pane focus` |
| 59 | `pane.rename` | `herdr pane rename` | usage-error | requires `<PANE_ID>` |
| 60 | `pane.send_text` | `herdr pane send-text` | usage-error | requires `<PANE_ID> <TEXT>` |
| 61 | `pane.send_keys` | `herdr pane send-keys` | usage-error | requires `<PANE_ID> <KEY>...` |
| 62 | `pane.send_input` | NONE | — | combined `text` + `keys` on one pane. CLI has no combined leaf (`pane run` is a different convenience; see §1b) |
| 63 | `pane.read` | `herdr pane read` | usage-error | requires `<PANE_ID>` |
| 64 | `pane.graphics.set` | NONE | — | |
| 65 | `pane.graphics.clear` | NONE | — | |
| 66 | `pane.graphics.info` | NONE | — | |
| 67 | `pane.graphics.stream` | NONE | — | **live-only**; not in schema 89 |
| 68 | `pane.report_agent` | `herdr pane report-agent` | usage-error | requires `--source --agent --state <PANE_ID>` |
| 69 | `pane.report_agent_session` | `herdr pane report-agent-session` | usage-error | requires `--source --agent <PANE_ID>` |
| 70 | `pane.report_metadata` | `herdr pane report-metadata` | usage-error | requires `--source <PANE_ID>` |
| 71 | `pane.clear_agent_authority` | NONE | — | sibling of `pane.release_agent`; no CLI |
| 72 | `pane.release_agent` | `herdr pane release-agent` | usage-error | requires `--source --agent <PANE_ID>` |
| 73 | `pane.close` | `herdr pane close` | usage-error | requires `<pane_id>` |
| 74 | `popup.close` | NONE | — | |
| 75 | `events.subscribe` | NONE | — | |
| 76 | `events.wait` | NONE | — | |
| 77 | `pane.wait_for_output` | `herdr pane wait-output` | usage-error | requires `<PANE_ID>` and `--match` or `--regex` |
| 78 | `integration.install` | `herdr integration install` | usage-error | requires `<TARGET>` |
| 79 | `integration.uninstall` | `herdr integration uninstall` | usage-error | requires `<TARGET>` |
| 80 | `plugin.link` | NONE | — | |
| 81 | `plugin.list` | NONE | — | |
| 82 | `plugin.unlink` | NONE | — | |
| 83 | `plugin.enable` | NONE | — | |
| 84 | `plugin.disable` | NONE | — | |
| 85 | `plugin.action.list` | NONE | — | |
| 86 | `plugin.action.invoke` | NONE | — | |
| 87 | `plugin.log.list` | NONE | — | |
| 88 | `plugin.pane.open` | NONE | — | |
| 89 | `plugin.pane.focus` | NONE | — | |
| 90 | `plugin.pane.close` | NONE | — | |

58 schema methods map 1:1 to a CLI leaf. 31 schema methods do not. The 90th live method also does not.

---

## 1b. CLI leaves with no socket method

These clap leaves are not a socket method. Group parents (`herdr pane`, `herdr agent`, …) are omitted; they print subcommand help.

| CLI leaf | Why it is not a socket method | Bare if no args |
|---|---|---|
| `herdr` (no subcommand) | TUI launch/attach | **EXECUTES** (attaches session). Upstream skill: do not run bare `herdr` |
| `herdr server` (no subcommand) | starts headless server | **EXECUTES**. `herdr server --help`: "Run as headless server" |
| `herdr status` | local client+server status; not an API method | EXECUTES read (inferred). Usage: `[OPTIONS] [COMMAND]` |
| `herdr status server` | local probe of the running server | EXECUTES (bare exit 0) |
| `herdr status client` | local binary/channel/protocol | EXECUTES (bare exit 0) |
| `herdr update` | downloads/installs a new binary | **EXECUTES** (inferred; not captured). `--handoff` is related to `server.live_handoff` but this leaf is the installer |
| `herdr completion` | emits shell completion scripts | usage-error (`<SHELL>` required) |
| `herdr channel show` | local update-channel config | EXECUTES (bare exit 0; printed `stable`) |
| `herdr channel set` | local update-channel config | usage-error (`<CHANNEL>`) |
| `herdr config check` | validates local `config.toml` | EXECUTES (bare exit 0; `config: ok`) |
| `herdr config reset-keys` | mutates local `config.toml` | **EXECUTES** (bare exit 0; wrote `config.toml.bak-keybind-v2-*` and stripped `[keys]`) |
| `herdr api schema` | prints bundled JSON Schema from the binary | EXECUTES read (inferred). `--help` falls through |
| `herdr server update-agent-manifests` | fetch + reload; **not** in the 89/90 method lists | **EXECUTES** (inferred). Schema has `server.agent_manifests` and `server.reload_agent_manifests` only |
| `herdr integration status` | local filesystem check of hook install paths | EXECUTES (bare exit 0). Socket has install/uninstall only |
| `herdr agent attach` | attach the TUI to an agent terminal | usage-error (`<TARGET>`) |
| `herdr pane run` | "Run a command in a pane" (`<PANE_ID> <COMMAND>...`) | usage-error. No `pane.run` method. Unmeasured whether it is `send_text`+Enter, `send_keys`, or `send_input` |
| `herdr session list` | named persistent sessions on disk | EXECUTES (bare exit 0) |
| `herdr session attach` | TUI attach to a named session | usage-error (`<NAME>`) |
| `herdr session stop` | stop a named session | usage-error (`<NAME>`). Not `server.stop` |
| `herdr session delete` | delete a stopped named session | usage-error (`<NAME>`) |

20 CLI-only leaves. `herdr api snapshot` is **not** in this list; it wraps `session.snapshot`.

---

## 2. The no-CLI set (recomputed)

Live server: **32** methods with no CLI leaf. Schema: **31** (excludes `pane.graphics.stream`).

| Group | n (schema / live) | Methods |
|---|---|---|
| `plugin.*` | 11 / 11 | `link`, `list`, `unlink`, `enable`, `disable`, `action.list`, `action.invoke`, `log.list`, `pane.open`, `pane.focus`, `pane.close` |
| `pane.*` (no CLI) | 6 / 7 | `focus`, `send_input`, `graphics.set`, `graphics.clear`, `graphics.info`, `clear_agent_authority`, **+ `graphics.stream` (live only)** |
| `layout.*` | 3 / 3 | `export`, `apply`, `set_split_ratio` |
| `events.*` | 2 / 2 | `subscribe`, `wait` |
| `agent.view.*` | 2 / 2 | `set`, `clear` |
| `client.window_title.*` | 2 / 2 | `set`, `clear` |
| others | 5 / 5 | `ping`, `popup.close`, `server.live_handoff`, `tab.move`, `workspace.move` |
| **total** | **31 / 32** | |

Explicit NONE list (32):

1. `ping`
2. `server.live_handoff`
3. `client.window_title.set`
4. `client.window_title.clear`
5. `workspace.move`
6. `tab.move`
7. `agent.view.set`
8. `agent.view.clear`
9. `layout.export`
10. `layout.apply`
11. `layout.set_split_ratio`
12. `pane.focus` — not `herdr pane focus`; that is `pane.focus_direction`
13. `pane.send_input`
14. `pane.graphics.set`
15. `pane.graphics.clear`
16. `pane.graphics.info`
17. `pane.graphics.stream` — live only
18. `pane.clear_agent_authority`
19. `popup.close`
20. `events.subscribe`
21. `events.wait`
22. `plugin.link`
23. `plugin.list`
24. `plugin.unlink`
25. `plugin.enable`
26. `plugin.disable`
27. `plugin.action.list`
28. `plugin.action.invoke`
29. `plugin.log.list`
30. `plugin.pane.open`
31. `plugin.pane.focus`
32. `plugin.pane.close`

`herdr pane focus` exists (`pane-focus-help.txt`) and is **not** a counterexample: Usage is `herdr pane focus [OPTIONS] --direction <DIRECTION>` (left/right/up/down). Schema `pane.focus` takes `PaneTarget` (`pane_id` required, no direction). Schema `pane.focus_direction` takes `PaneFocusDirectionParams` (`direction` required, `pane_id` optional). The CLI leaf maps to the latter.

`session.snapshot` is **not** in the no-CLI set: `herdr api snapshot` wraps it.

---

## 3. Zero-arg executing leaves vs usage-error leaves

The 2026-09-02 incident assumed every leaf run with no arguments prints usage and exits 2. That is true only when clap has a required positional **or** a required flag that the parser actually enforces. Leaves whose Usage has no required positional **execute**.

Two layers, because clap `--help` Usage is not the same as the parser:

- **Usage-line class**: `--help` Usage has no required `<positional>` (optional `[ARG]` and `[OPTIONS]` only).
- **Actual class**: what a bare capture did (exit 0 / 1 with an API error / 2 with `usage:`).

### 3.1 Actual EXECUTES (the incident class)

Bare capture exists unless noted. "Mutating" means the command changed session/layout/config/process state.

| CLI leaf | `--help` Usage | Bare | Mutating? | Evidence |
|---|---|---|---|---|
| `herdr server stop` | `herdr server stop` | **EXECUTES** | **yes — kills every pane** | incident log `server shutdown initiated`; no `*-bare.txt` (would be suicidal to recapture) |
| `herdr pane zoom` | `[OPTIONS] [PANE_ID]` | exit 0 | **yes — zoomed current pane** | `pane-zoom-bare.txt`; incident `pane.zoom ok` |
| `herdr tab create` | `[OPTIONS]` | exit 0 | **yes — created `w8T:t3` / pane 139** | `tab-create-bare.txt` |
| `herdr workspace create` | `[OPTIONS]` | exit 0 | **yes — created `w8V` / pane 140** | `workspace-create-bare.txt` |
| `herdr worktree create` | `[OPTIONS]` | exit 1 | **would create** (here `not_git_worktree`) | `worktree-create-bare.txt` |
| `herdr worktree list` | `[OPTIONS]` | exit 1 | no (read; here `not_git_worktree`) | `worktree-list-bare.txt` |
| `herdr config reset-keys` | `herdr config reset-keys` | exit 0 | **yes — rewrote `config.toml`, wrote backup** | `config-reset-keys-bare.txt`. **Not named in the incident writeup; it did run.** |
| `herdr agent list` | `herdr agent list` | exit 0 | no | `agent-list-bare.txt` |
| `herdr channel show` | `herdr channel show` | exit 0 | no | `channel-show-bare.txt` |
| `herdr config check` | `herdr config check` | exit 0 | no | `config-check-bare.txt` |
| `herdr integration status` | `[OPTIONS]` | exit 0 | no | `integration-status-bare.txt` |
| `herdr pane current` | `[OPTIONS]` | exit 0 | no | `pane-current-bare.txt` |
| `herdr pane edges` | `[OPTIONS]` | exit 0 | no | `pane-edges-bare.txt` |
| `herdr pane layout` | `[OPTIONS]` | exit 0 | no | `pane-layout-bare.txt` |
| `herdr pane list` | `[OPTIONS]` | exit 0 | no | `pane-list-bare.txt` |
| `herdr pane process-info` | `[OPTIONS]` | exit 0 | no | `pane-process-info-bare.txt` |
| `herdr session list` | `[OPTIONS]` | exit 0 | no | `session-list-bare.txt` |
| `herdr status client` | `[OPTIONS]` | exit 0 | no | `status-client-bare.txt` |
| `herdr status server` | `[OPTIONS]` | exit 0 | no | `status-server-bare.txt` |
| `herdr tab list` | `[OPTIONS]` | exit 0 | no | `tab-list-bare.txt` |
| `herdr workspace list` | `herdr workspace list` | exit 0 | no | `workspace-list-bare.txt` |

Inferred EXECUTES (Usage has no required positional; no bare capture because the first walk died at `server stop`, or because `--help` is the only allowed probe):

| CLI leaf | `--help` / group Usage | Why inferred EXECUTES | Mutating? |
|---|---|---|---|
| `herdr` | `herdr [options]` | "Launch or attach to the persistent session" | **yes — attaches TUI** |
| `herdr server` | `herdr server [COMMAND]` | "Run as headless server" when COMMAND omitted | **yes — second server** |
| `herdr update` | `herdr update [OPTIONS]` | "Download and install the latest version" | **yes — replaces binary** |
| `herdr server reload-config` | no required args | EmptyParams | **yes — reloads config** |
| `herdr server update-agent-manifests` | no required args | "Fetch and reload" | **yes — network + reload** |
| `herdr server reload-agent-manifests` | no required args | "Reload local … overrides" | **yes — reloads manifests** |
| `herdr server agent-manifests` | no required args | "Show active … manifests" | no (read) |
| `herdr api snapshot` | no required args | wraps `session.snapshot` EmptyParams | no (read) |
| `herdr api schema` | no required args | prints bundled schema | no (read) |
| `herdr status` | `[OPTIONS] [COMMAND]` | parent of measured `status client`/`server` | no (read) |

### 3.2 Usage has no required positional, but bare still usage-errors

Clap `--help` hid a required flag (or an XOR group). These are **not** the incident class: a naive "Usage has no `<ARG>` ⇒ executes" classifier is too broad in this direction, and too narrow in the other (it still misses `server stop`, whose Usage truly has no args).

| CLI leaf | `--help` Usage | Bare stderr (actual required) |
|---|---|---|
| `herdr agent explain` | `[OPTIONS] [TARGET]` | `usage: herdr agent explain <target> [--json]` **or** `--file PATH --agent LABEL` |
| `herdr pane split` | `[OPTIONS] [PANE_ID]` | `--direction right\|down` required |
| `herdr pane swap` | `[OPTIONS]` | `--direction left\|right\|up\|down` required |
| `herdr worktree open` | `[OPTIONS]` | `(--path PATH \| --branch NAME)` required |
| `herdr worktree remove` | `[OPTIONS]` | `--workspace ID` required |

### 3.3 Usage-error leaves (required positional or required flag in Usage)

Bare exit 2 with `usage:` where a capture exists. Safe to run bare only in the sense that clap rejects them; still never use bare as contract lookup.

`herdr agent {attach,focus,get,prompt,read,rename,send-keys,start,wait}`; `herdr channel set`; `herdr completion`; `herdr integration {install,uninstall}`; `herdr notification show`; `herdr pane {close,focus,get,move,neighbor,read,release-agent,rename,report-agent,report-agent-session,report-metadata,resize,run,send-keys,send-text,wait-output}`; `herdr session {attach,delete,stop}`; `herdr tab {close,focus,get,rename}`; `herdr workspace {close,focus,get,rename,report-metadata}`.

Note: `herdr pane focus` is in this list (requires `--direction`). `herdr pane close` / `get` / `tab close` / `workspace close` **look** like they might default to current in `cli-leaves.json`; they do not. Bare stderr is `usage: herdr pane close <pane_id>` etc.

### 3.4 Classifier that a script must use

1. Do not run any leaf bare to learn its contract. `--help` only.
2. If Usage has no required `<positional>` **and** no required `--flag <VAL>` outside `[OPTIONS]`, treat the leaf as **executing** until a required-flag XOR is proven (the five rows in §3.2).
3. Group parents with `[COMMAND]` print help; `herdr server` and `herdr` are the exceptions that execute.
4. `research/probes/schema/cli-leaves.json` `required_positional` / `zero_arg_executes_likely` is wrong for lowercase `<target>` / `<pane_id>` / `<tab_id>` / `<workspace_id>`: it marked `agent focus`, `agent get`, `pane close`, `pane get`, `tab close/focus/get`, `workspace close/focus/get` as `zero_arg_executes_likely: true`. Bare captures are exit 2. Do not trust that catalog.

---

## 4. Discrepancies vs manual §3.2

Manual claim (verbatim structure): "The bundled schema declares 89 methods for protocol 17. 31 have no CLI subcommand" then the grouped table (plugin 11, pane 6, layout 3, events 2, agent 2, client 2, others 5).

| Manual §3.2 claim | Verdict | Detail |
|---|---|---|
| Schema has 89 methods | **confirmed** | `methods-catalog.json`, `method-diff.json` `schema_n: 89` |
| 31 have no CLI subcommand | **confirmed for the schema set**, if `herdr pane focus` is mapped to `pane.focus_direction` not `pane.focus` | recomputed 31 schema / 32 live |
| plugin 11, layout 3, events 2, agent.view 2, client.window_title 2 | **confirmed** | exact match |
| pane 6: `focus`, `send_input`, `graphics.set/clear/info`, `clear_agent_authority` | **confirmed** for those six socket methods | the help file `pane-focus-help.txt` exists and is the trap; it is `pane.focus_direction` |
| others 5: `ping`, `popup.close`, `server.live_handoff`, `tab.move`, `workspace.move` | **confirmed** as no dedicated leaf | `server.live_handoff` has a **related** CLI flag `herdr update --handoff` / root `--handoff`, not a `server live-handoff` subcommand. Manual's wording is "no CLI subcommand" — still true |
| Live extra method omitted from the 31 | **gap in the manual, not a contradiction of the 31** | `pane.graphics.stream` is server-accepted, schema-omitted, no CLI. Live no-CLI count is 32 |
| `session.snapshot` not listed in the 31 | **confirmed correct** | `herdr api snapshot` wraps it (`herdr api --help`: "Print the live session snapshot") |
| Operator card §0 (not §3.2): "Running a leaf with no arguments prints its usage line and exits 2" | **refuted** (incident cause) | §3.2 does not repeat this. §0 is the load-bearing wrong sentence |
| "the entire `plugin.*` surface (11), all of `events.*` (2), and all of `layout.*` (3)" | **confirmed** | no CLI anywhere in those three groups |

Not a discrepancy, but a naming trap the manual does not spell out: anyone enumerating `*-help.txt` will see `pane-focus-help.txt` and conclude `pane.focus` has a CLI. The command's own summary line is "Focus a neighboring pane". Schema `pane.focus` = focus this pane by id; CLI `pane focus` = focus a neighbor by direction.

`cli-leaves.json` is not a manual claim; it is a first-run heuristic and is stale/wrong as noted in §3.4.

---

## 5. Incident-relevant leaves

Observed in `~/.config/herdr/herdr-server.log` (UTC) during the 2026-09-02 01:04 walk, plus other zero-arg mutating leaves that a second walk would hit.

| Leaf | Socket method | Usage has required positional? | What happened / would happen | Containment |
|---|---|---|---|---|
| `herdr pane zoom` | `pane.zoom` | no | **observed** `pane.zoom ok` on the current pane | deny `herdr pane zoom*` |
| `herdr tab create` | `tab.create` | no | **observed** stray tab `w8T:t3` / pane 139 | deny `herdr tab create*` unless creating a worker tab |
| `herdr workspace create` | `workspace.create` | no | **observed** stray workspace `w8V` / pane 140 | deny `herdr workspace create*` |
| `herdr worktree create` | `worktree.create` | no | **observed** API error `not_git_worktree` (still executed) | deny `herdr worktree create*` |
| `herdr worktree list` | `worktree.list` | no | **observed** same `not_git_worktree` | read; still not a usage-error |
| `herdr server stop` | `server.stop` | no | **observed** shutdown; every pane child SIGHUP/SIGKILL; Claude resumed, grok came back as zsh | deny `herdr server *` at the dispatch site |
| `herdr config reset-keys` | none (CLI-only) | no | **observed in bare capture, omitted from incident writeup**: backup + stripped keybindings | deny `herdr config reset-keys` |
| `herdr update` | none (installer); `--handoff` related to `server.live_handoff` | no | not reached (walk died at `server stop`). Would download/install | deny `herdr update*` |
| `herdr server reload-config` | `server.reload_config` | no | not reached. Would reload `config.toml` | deny `herdr server *` |
| `herdr server update-agent-manifests` | **no socket method** | no | not reached. Would fetch+reload manifests | deny `herdr server *` |
| `herdr server reload-agent-manifests` | `server.reload_agent_manifests` | no | not reached | deny `herdr server *` |
| `herdr server live-handoff` | `server.live_handoff` | — | **incident writeup lists this as a CLI leaf; it is not.** No such subcommand in `herdr server --help`. Closest: `herdr update --handoff` | deny `herdr update*` and `herdr --handoff` |
| `herdr session stop` | none (CLI-only) | **yes** `<NAME>` | incident writeup notes it needs an arg (exit 2). Confirmed `session-stop-bare.txt` | still deny; a name would stop a session |
| `herdr pane split` | `pane.split` | no in Usage; `--direction` required in parser | bare usage-errors. With `--direction` it splits the current pane | do not run against panes you did not create |
| `herdr` / `herdr server` | none | no | TUI attach / headless server. Not in the leaf walk but zero-arg executing | never spawn a bare `herdr` from a worker |

Blast radius (from the incident file, not re-derived): one worker's `herdr server stop` takes down the whole instance, including panes it did not create. Claude panes resumed via the integration's session identity; grok did not (bare zsh). Layout restored from `session.json`.

Skill consequences already stated in the incident file and confirmed by this table:

1. Contract lookup is `--help` only.
2. A CLI enumerator must classify zero-arg leaves as executing **before** walking them.
3. Containment must deny `herdr server *` and `herdr update*` at the dispatch site, and say so in the brief, because a pattern deny blocks a shape not an intent.

---

## Evidence index

| Claim | File | How |
|---|---|---|
| 89 vs 90 methods, extra `pane.graphics.stream` | `research/probes/socket/method-diff.json` | measured (unknown-method probe vs schema) |
| 89 method names | `research/probes/schema/methods-catalog.json`, `research/herdr-schema.json` | read |
| `pane.focus` vs `pane.focus_direction` param shapes | `research/herdr-schema.json` (`PaneTarget`, `PaneFocusDirectionParams`) | read |
| `herdr pane focus` is neighbor-by-direction | `research/probes/cli/pane-focus-help.txt` | read `--help` |
| `herdr api snapshot` exists | `research/probes/cli/api-help.txt`; CHANGELOG mentions `api snapshot` | read |
| Bare execute vs usage-error | `research/probes/cli/*-bare.txt` | measured (first walk) |
| `server stop` / zoom / tab create / workspace create | `research/probes/incident-2026-09-02-server-stop.md` | measured (server log) |
| `config reset-keys` executed | `research/probes/cli/config-reset-keys-bare.txt` | measured |
| `--help` fall-through on `server reload-config`, `api snapshot`, etc. | `research/probes/cli/server-reload-config-help.txt` and siblings | measured 2026-09-02 (`--help`/`-h` print root help) |
| CLI group trees | `research/probes/cli/{agent,pane,tab,workspace,worktree,session,integration,config,channel,notification,server,api,status}-help.txt` | read `--help` |
| Manual §3.2 | `harness/global/reference/herdr-manual.md` L255–L269 | read |
| `cli-leaves.json` heuristic errors | `research/probes/schema/cli-leaves.json` vs `*-bare.txt` | compared |

## Gaps

- Did not invoke any mutating leaf. Inferred EXECUTES for `update`, `server reload-config`, `server update-agent-manifests`, `server reload-agent-manifests`, `api snapshot`, `api schema`, `herdr`, `herdr server` rest on Usage + group help only.
- Did not measure whether `herdr pane run` is implemented as `pane.send_text`, `pane.send_keys`, or `pane.send_input`.
- Did not measure `pane.graphics.stream` beyond "server accepts the name".
- `herdr server stop --help` was captured as a 3-line leaf help in the first inventory (`server-stop-help.txt`); `herdr server stop -h` now prints root help. Not re-run with `--help`.
- Group-parent bare behavior (`herdr pane` with no subcommand) was not captured; treated as help printers except `herdr` and `herdr server`.

# Herdr object model (0.7.5 / protocol 17)

Scope: this machine's installed herdr **0.7.5**, socket **protocol 17**, channel **stable**. Schema `schema_version` 1. Homebrew reports `0.7.5 → stable 0.8.2`; the live server is still 0.7.5 (`compatible: yes`). 0.8.x is cited only where public docs / the v0.8.0 release notes / the captured 0.8.2 skill differ. No live panes were created for this note.

Claim tags: **measured** = already measured on this 0.7.5 binary (manual §1/§5/§8 or captured probes); **read** = schema, `--help`, hook source, cellar files, or public 0.8.x docs; **inferred** = composition of those sources, not independently re-probed here.

---

## 1. Conclusion

Herdr is a client/server terminal multiplexer whose durable object is the **server-owned session**, not a workspace. Inside a session the hierarchy is `workspace → tab → pane → (optional) agent`. IDs are composite and self-describing (`wN`, `wN:tN`, `wN:pN`, `term_<hex>`). An agent is **not** a fifth ID space: it is a recognised occupant of a pane, addressed by that pane's ID or by a unique live **assigned name**. Worktrees, popups, and plugin panes sit beside this tree rather than extending it. Detach is free (PTYs keep running). Server stop kills processes and restores structure; conversation resume is the agent's, brokered by an integration-reported `agent_session`. On 0.7.5 that broker list has no grok target. 0.8.0 added `herdr integration install grok` and native restore via `grok --resume <id>`.

---

## 2. Hierarchy

```
session (server namespace)
  └── workspace  wN
        ├── optional worktree grouping (same workspace object, extra Git fields)
        └── tab  wN:tN
              └── pane  wN:pN   (PTY + terminal_id term_<hex>)
                    └── optional agent  (same pane_id / optional assigned name)
```

| Layer | What it is | Owns | Status roll-up | Source |
|---|---|---|---|---|
| Session | Persistent background server namespace. Default `herdr` attaches to the default one. Named sessions are fully separate runtimes (own panes, tabs, workspaces, socket, persisted state) sharing one global `config.toml`. | Everything below | n/a | read: `--help`, `herdr session --help`, https://herdr.dev/docs/concepts/ |
| Workspace | Top-level project container. Sidebar "space" row. Created with `--cwd/--label/--env/--focus\|--no-focus`. | tabs, panes, optional worktree metadata, `tokens` | `agent_status` rolled up from agents inside | read: schema `WorkspaceInfo`; `workspace --help`; https://herdr.dev/docs/concepts/ |
| Tab | Layout inside a workspace (tiled splits + zoom). Addressable. | panes in one layout | `agent_status` rolled up | read: schema `TabInfo`; `tab --help` |
| Pane | Real PTY/terminal. Split right or down. Can host a shell, an agent, a plugin pane, or (session-modal) a popup. | process tree, scroll metrics, optional agent occupancy, `tokens` | `agent_status` of occupant or unknown | read: schema `PaneInfo`; `pane --help`; https://herdr.dev/docs/concepts/ |
| Agent | Occupant herdr has recognised in a pane. Not a separate object. Detected from foreground process + screen manifests; optional integration reports **session identity**, not state (Claude/Codex/OpenCode on this machine). | none; lives on the pane | `idle/working/blocked/done/unknown` | read: schema `AgentInfo`; measured: manual §1.1, §2.3 |
| Worktree | Git worktree **checkout opened as a workspace**, grouped under a parent workspace in the sidebar. Not a fifth ID. Every `worktree` verb fails with `not_git_worktree` unless the *workspace's* cwd is inside a Git work tree. | checkout path; `open_workspace_id` | inherits workspace | read: `WorktreeInfo` / `WorkspaceWorktreeInfo`; measured: manual §4.8 |
| Popup | Session-modal floating terminal (`type = "popup"` custom command / `popup.close`). Does not change tiled tab layout. | its command process | n/a | read: cellar CHANGELOG 0.7.4; schema `popup.close`; 0.8 config docs |
| Plugin pane | Plugin-owned pane (`plugin.pane.open/focus/close`). | plugin process | n/a | read: schema methods |

Workspace CLI has no `move` leaf; tab CLI has no `move` leaf. Both exist on the socket (`workspace.move`, `tab.move`). **read:** `workspace --help`, `tab --help` vs schema/method-diff.

---

## 3. ID grammar

| Object | Form | Example | Carries | Does not carry | Source |
|---|---|---|---|---|---|
| workspace | `w` + alphanumeric suffix | `w7G`, `w8T` | self | tab/pane | measured: manual §1.1 |
| tab | `<workspace_id>:t<n>` | `w7G:t1` | workspace | pane | measured: manual §1.1 |
| pane | `<workspace_id>:p<n>` | `w7G:p1` | workspace | **tab** — ask `pane get` / `AgentInfo.tab_id` | measured: manual §1.1 |
| terminal | `term_` + hex | `term_6593586ca32e28a` | none of the above | workspace/tab/pane (independent PTY id) | measured: manual §1.1 |
| agent | none | — | — | — | measured: manual §1.1 |
| assigned name | unique live handle | e.g. `reviewer` | pane currently hosting that occupant | kind | read: 0.7.5 CHANGELOG; 0.8.2 skill |
| named session | string passed to `--session` / `session attach` | `work` | own socket under `sessions/<name>/` | workspace IDs (those live inside the session) | read: `--help`; https://herdr.dev/docs/socket-api/ |

Notes:

- Tab `number` and workspace `number` in `TabInfo`/`WorkspaceInfo` are display ordinals (`uint`), distinct from the composite IDs. **read:** schema.
- Pane IDs are allocated per workspace, not per tab. Moving a pane to another tab keeps the pane id (event `pane_moved` carries `previous_pane_id` plus the new `pane`). **read:** schema `EventData.pane_moved`; **inferred** that the id string itself is stable across in-workspace tab moves (the event still names `pane_id` on the moved record). Cross-workspace move is a different case (`pane move --workspace` / `--new-workspace`) and may re-home the composite id; **unmeasured**.
- 0.8.2 skill documents assigned-name grammar `[a-z][a-z0-9_-]{0,31}`. 0.7.5 schema `AgentStartParams.name` is an unconstrained `string`. Treat the regex as **0.8.x docs**, not a 0.7.5 schema constraint.

---

## 4. Addressing

Targets resolve as **pane ID** or as a **name assigned** with `herdr agent rename <target> <name>` (clear with `--clear`). Agent **kind is not an address**.

```
herdr agent get claude
→ error code agent_not_found
   "agent target claude not found"
```

**measured:** manual §1.2, three live Claude panes on 0.7.5.

| Surface | Address form | Notes | Source |
|---|---|---|---|
| `workspace.{get,focus,rename,close,report_metadata}` | `workspace_id` | CLI: `herdr workspace get <workspace_id>` | read: `--help`, schema `WorkspaceTarget` |
| `tab.{get,focus,rename,close}` | `tab_id` (`wN:tN`) | `tab list --workspace` filters | read |
| `pane.{get,close,read,rename,run,…}` | `pane_id` (`wN:pN`) | Some leaves also take `--pane` / `--current` | read |
| `pane split/swap/zoom/layout/process-info/neighbor/edges/focus/resize` | `--pane` / `--current` / optional positional | `pane split --current` resolves to the **calling** herdr pane, not the UI-focused pane (CHANGELOG 0.7.2) | read |
| `agent.{get,read,prompt,wait,rename,focus,send-keys,attach,explain}` | `target` = pane id **or** assigned name | schema `AgentTarget.target` | read |
| `agent start` | `--pane <ID>` plus required `<NAME>` and `--kind` | Name is assigned at start; kind selects the executable, then is discarded as an address | read: `agent-start-help.txt` |
| Socket `pane.current` | optional `caller_pane_id` | | read: `PaneCurrentParams` |

0.7.5 CHANGELOG: "Agent commands now accept only a unique live agent name or the pane ID currently hosting that agent. Names are cleared when the occupant exits, is released, or is replaced." **read.**

Stable handles: spawn → `agent rename` → address by name. **measured:** manual §1.2.

---

## 5. `HERDR_*` environment

### 5.1 Injected into every process herdr launches (pane children)

| Variable | Example / value | Role | Source |
|---|---|---|---|
| `HERDR_ENV` | `1` | Guard. Shipped integrations no-op when unset. 0.8.2 skill: stop if not inside herdr. | measured: manual §1.3; read: hook, 0.8.2 skill |
| `HERDR_PANE_ID` | `w7G:p1` | Self pane | measured: manual §1.3; read: hook |
| `HERDR_TAB_ID` | `w7G:t1` | Self tab | measured: manual §1.3 |
| `HERDR_WORKSPACE_ID` | `w7G` | Self workspace | measured: manual §1.3 |
| `HERDR_SOCKET_PATH` | `~/.config/herdr/herdr.sock` | API socket (this machine's default session) | measured: manual §1.3; `herdr-status.json` |

`herdr-agent-state.sh` (Claude integration v7) tests `HERDR_ENV=1`, `HERDR_SOCKET_PATH`, `HERDR_PANE_ID` and then calls `pane.report_agent_session`. It does not require `HERDR_TAB_ID` / `HERDR_WORKSPACE_ID`. **read:** captured hook.

### 5.2 Documented on 0.7.5 `--help` / CHANGELOG (not pane-injected)

| Variable | Purpose | Source |
|---|---|---|
| `HERDR_CONFIG_PATH` | Override config file path | read: `herdr --help` |
| `HERDR_AGENT=<agent>` | macOS (and Linux since 0.7.1) foreground-process hint when the real agent is hidden behind a wrapper (`nono`, bwrap, …) so the named screen manifest is used | read: CHANGELOG 0.7.5 / 0.7.1 |

### 5.3 0.8.x docs, not in 0.7.5 `--help`

| Variable | Purpose | Source |
|---|---|---|
| `HERDR_SESSION` | Select a named session for CLI commands | read: https://herdr.dev/docs/configuration/ |
| `HERDR_SOCKET_PATH` | Low-level socket override (resolution order below) | read: https://herdr.dev/docs/socket-api/ |
| `HERDR_LOG` | e.g. `herdr=debug` | read: 0.8 config docs |
| `HERDR_DISABLE_SOUND` | Mute even if config enables sound | read |
| `HERDR_PROCESS_DETECTION` | Linux only: `native` (default) or `child-groups`. Added 0.8.0. | read: v0.8.0 notes |
| `HERDR_REMOTE_BINARY` | Local file path to copy for `--remote` | read: https://herdr.dev/docs/persistence-remote/ |
| `HERDR_BIN_PATH` | Path to the herdr binary, for plugins/custom commands | read: 0.8 config docs |
| `HERDR_ACTIVE_WORKSPACE_ID` / `HERDR_ACTIVE_TAB_ID` / `HERDR_ACTIVE_PANE_ID` / `HERDR_ACTIVE_PANE_CWD` | Focused tiled context for custom command keybindings | read: 0.8 config docs |
| Popup commands | Do **not** receive `HERDR_PANE_ID`; use `HERDR_ACTIVE_PANE_ID` for the underlying tiled pane | read: 0.8 config docs |

Socket path resolution (0.8 socket-api docs): (1) CLI `--session <name>`, (2) `HERDR_SOCKET_PATH`, (3) `HERDR_SESSION=<name>`, (4) default `~/.config/herdr/herdr.sock`. Named session socket: `~/.config/herdr/sessions/<name>/herdr.sock`. **read.** Whether 0.7.5 uses the same order is **inferred** (same `--session` / `HERDR_CONFIG_PATH` flags exist; `HERDR_SESSION` is not in 0.7.5 `--help`).

---

## 6. Schema records

### 6.1 `WorkspaceInfo` (required)

| Field | Type | Notes |
|---|---|---|
| `workspace_id` | string | `wN` |
| `number` | uint | display ordinal |
| `label` | string | rename target |
| `focused` | bool | |
| `pane_count` | uint | |
| `tab_count` | uint | |
| `active_tab_id` | string | |
| `agent_status` | `AgentStatus` | roll-up |

Optional: `tokens` (max 32, names `^[A-Za-z0-9_-]{1,32}$`), `worktree` (`WorkspaceWorktreeInfo` or null: `repo_key`, `repo_name`, `repo_root`, `checkout_path`, `is_linked_worktree`).

**read:** `defs.json` / schema.

### 6.2 `TabInfo` (required)

`tab_id`, `workspace_id`, `number`, `label`, `focused`, `pane_count`, `agent_status`.

### 6.3 `PaneInfo` vs `AgentInfo`

Manual §1.1 said "`agent list` and `pane list` return the same records; `pane list` adds `scroll`, `agent list` filters to recognised panes." Schema says they **share a core** but are not identical. **read** (schema) vs **measured** (manual's live `agent list` sample).

Shared (both types): `pane_id`, `terminal_id`, `workspace_id`, `tab_id`, `focused`, `agent_status`, `revision`, plus optional `agent`, `agent_session`, `cwd`, `display_agent`, `foreground_cwd`, `state_labels`, `terminal_title`, `terminal_title_stripped`, `title`, `tokens`.

| Field | `PaneInfo` | `AgentInfo` |
|---|---|---|
| `label` | optional (pane rename) | absent |
| `scroll` (`PaneScrollInfo`) | optional | absent |
| `name` | absent | optional assigned name |
| `interactive_ready` | absent | bool (optional in schema; used by `agent start`) |
| `launch_pending` | absent | bool |
| `screen_detection_skipped` | absent | bool |
| `state_change_seq` | absent | uint64, default 0, described as global monotonic |

`PaneInfo` required: `pane_id, terminal_id, workspace_id, tab_id, focused, agent_status, revision`.

`AgentInfo` required: `terminal_id, agent_status, workspace_id, tab_id, pane_id, focused, revision`.

**read:** schema. **measured:** manual §1.4 sample included `state_change_seq` on an agent-list record; §8 measured `interactive_ready` / `launch_pending` on start.

### 6.4 `AgentInfo` field meanings (load-bearing)

| Field | Meaning | Source |
|---|---|---|
| `agent` | Detected kind label (`claude`, `grok`, …) or null | read / measured |
| `name` | Assigned live handle, or null | read: schema, CHANGELOG 0.7.5 |
| `display_agent` | Sidebar override from `pane report-metadata --display-agent` | read |
| `agent_status` | `idle \| working \| blocked \| done \| unknown` | read: enum |
| `agent_session` | See §6.5. Null if no integration reported a reference | measured: manual §1.4, §5.2 |
| `cwd` | Route work by this | measured: manual §1.4 |
| `foreground_cwd` | Follows child processes; diagnostic only (e.g. an LSP install tree) | measured: manual §1.4 |
| `terminal_title` | Raw OSC title, including spinner glyph the detection rules match | measured: manual §1.4 / §2.2 |
| `terminal_title_stripped` | Title with one leading activity/spinner glyph removed; for display | measured / read: 0.8 config docs |
| `revision` | Per-pane output monotonic | measured: manual §1.4 |
| `state_change_seq` | Global monotonic; compare between polls instead of diffing records | measured: manual §1.4 |
| `interactive_ready` | CLI `agent start` waits for this; socket `agent.start` may return earlier with `launch_pending: true` | measured: manual §4.10 / §8 |
| `launch_pending` | Occupant not yet ready; prompts fail `agent_not_ready` | measured: §8 |
| `screen_detection_skipped` | Detection engine skipped the screen | read: schema; semantics otherwise unmeasured |
| `tokens` / `state_labels` / `title` | Display-only metadata from `pane.report_metadata` | read: schema, `pane report-metadata --help` |
| `scroll` (pane only) | `offset_from_bottom`, `max_offset_from_bottom`, `viewport_rows` | read; measured grok `max_offset=0` (manual §4.11) |

### 6.5 `AgentSessionInfo` (required: `source, agent, kind, value`)

| Field | Meaning | Source |
|---|---|---|
| `source` | Reporter id, e.g. `herdr:claude` | measured: manual §1.4; read: hook |
| `agent` | Kind the reporter claims | measured |
| `kind` | `id` or `path` (`AgentSessionRefKind`) | read: schema |
| `value` | The agent's own session id or path. For Claude Code this is the session UUID; matched against the pane's own. This is what makes resume real. | measured: manual §1.4, §5.2, §8 |

Claude hook maps `session_id` → `agent_session_id` and `transcript_path` → `agent_session_path`, ignores subagent events (`agent_id` present), refuses `SubagentStop`, sends monotonic `seq = time.time_ns()`. **read:** captured `herdr-agent-state.sh`.

### 6.6 `PaneProcessInfo` — ground truth under detection

Required: `pane_id`. Optional: `shell_pid`, `tty`, `foreground_process_group_id`, `foreground_processes[]` of `{pid, name, argv?, argv0?, cmdline?, cwd?}`.

Manual §6.8: if the agent is not in `pane process-info`, stop debugging state. **read:** schema; **measured:** manual triage.

### 6.7 `SessionSnapshot` (`session.snapshot` / `herdr api snapshot`)

Required: `version`, `protocol`, `workspaces[]`, `tabs[]`, `panes[]`, `layouts[]`, `agents[]`. Optional: `focused_workspace_id`, `focused_tab_id`, `focused_pane_id`.

This is **layout + occupancy**, not a transcript. **read:** schema; **measured:** manual §4.11.

### 6.8 Status enums

| Enum | Members | Where used |
|---|---|---|
| `AgentStatus` | `idle, working, blocked, done, unknown` | AgentInfo, PaneInfo, TabInfo, WorkspaceInfo, wait/prompt `--until` |
| `PaneAgentState` | `idle, working, blocked, unknown` — **no `done`** | `pane.report_agent --state` |
| `ReadSource` | `visible, recent, recent_unwrapped, detection` | pane/agent read. CLI spells `recent-unwrapped`. `--source scrollback` is invalid. |
| `AgentSessionRefKind` | `id, path` | agent_session.kind |
| `SplitDirection` | `right, down` | split / layout |

**read:** `enums-events.json`, schema. CLI `agent wait` / `agent prompt` advertise the five `AgentStatus` values. `pane report-agent` advertises the four `PaneAgentState` values.

Event kinds that name objects: `workspace_*`, `worktree_*`, `tab_*`, `pane_*` (including `pane_agent_detected`, `pane_agent_status_changed`, `pane_exited`, `pane_output_changed` with `revision` only — no text), `layout_updated`. Subscription-only: `pane.output_matched`, `pane.agent_status_changed`, `pane.scroll_changed`. **read.**

---

## 7. Agent kinds vs integrations (this machine)

`agent start --kind` possible values on 0.7.5 (**read:** `agent-start-help.txt`):

`pi, claude, codex, gemini, cursor, devin, agy, cline, omp, mastracode, opencode, copilot, kimi, kiro, droid, amp, grok, hermes, kilo, qodercli, maki`

`herdr integration install` / schema `IntegrationTarget` on 0.7.5 (**read:** `integration-install-help.txt`, schema):

`pi, omp, claude, codex, copilot, devin, droid, kimi, opencode, kilo, hermes, qodercli, cursor, mastracode`

**No `grok` integration target on 0.7.5.** Live `herdr integration status` on this machine (**read:** `probes/cli/integration-status-bare.txt`):

| Target | Status | Path |
|---|---|---|
| claude | current (v7) | `~/.claude/hooks/herdr-agent-state.sh` |
| codex | current (v6) | `~/.codex/herdr-agent-state.sh` |
| opencode | current (v9) | `~/.config/opencode/plugins/herdr-agent-state.js` |
| pi, omp, copilot, devin, droid, kimi, kilo, hermes, qodercli, cursor, mastracode | not installed | (listed paths; not opened) |

Detection manifests **are** present for grok (`~/.local/state/herdr/agent-detection/remote/grok.toml`, cached `2026.07.16.1`). That is screen-detection, not native restore. **read:** `detection-remote-ls.txt`, `detection-status.toml`. Manual §8 cites bundled grok manifest `2026.07.16.2` vs this status file's `2026.07.16.1` — version string mismatch is a **gap**, not resolved here.

---

## 8. Session vs workspace

| | Session | Workspace |
|---|---|---|
| What | Server namespace (default, or `--session <name>`) | Project container **inside** a session |
| Create | `herdr` / `herdr --session name` / `session attach` | `workspace create` (or first-run auto workspace) |
| Destroy | `server stop` (default) or `session stop <name>`; `session delete` removes a **stopped** named session | `workspace close` |
| Socket | default `~/.config/herdr/herdr.sock`; named `~/.config/herdr/sessions/<name>/herdr.sock` | none |
| Config | Shared global `config.toml` | per-workspace label/cwd/tokens/worktree |
| IDs | not `wN` | `wN` live only inside one session |
| Survival | stopping the session kills its panes | closing a workspace kills that workspace's panes; other workspaces in the session continue |

`--no-session` runs monolithically (no server/client split) and gives up detach persistence. **read:** `--help`; measured: manual §5.3.

`session.snapshot` is the live layout dump of **the connected session**, not a named-session manager. Named-session CLI is `session list|attach|stop|delete` only — no schema methods `session.list` etc. **read:** method catalog vs `session --help`.

---

## 9. What runs it (this machine)

| Piece | Value | Source |
|---|---|---|
| Binary | `/opt/homebrew/opt/herdr/bin/herdr` (Homebrew prefix `/opt/homebrew/opt/herdr`) | read: `brew-prefix.txt`, plist |
| Version | client 0.7.5, server 0.7.5, protocol 17, channel stable, `compatible: yes`, `restart_needed: no` | measured: `herdr-status.json`, `version.txt` |
| Formula | Homebrew `herdr`, bottled; cellar CHANGELOG/README dated 2026-07-21 (0.7.5). License in brew-info Apache-2.0; cellar README still says AGPL (stale vs 0.8 relicensing). | read |
| Runtime shape | Background **server** owns PTYs; **client** is the TUI. Default `herdr` launches or attaches. `herdr server` is the headless form. | read: `--help`, https://herdr.dev/docs/concepts/ |
| brew services | plist `homebrew.mxcl.herdr` runs `/opt/homebrew/opt/herdr/bin/herdr server`, KeepAlive, RunAtLoad, logs `/opt/homebrew/var/log/herdr.log`. Whether services is currently loaded was **not** probed. Live server is the one on `~/.config/herdr/herdr.sock`. | read: plist, status |
| API | newline-delimited JSON on the Unix socket. `params` required on every request including `ping`. Schema 89 methods; live server 90 (`pane.graphics.stream` extra). | read: `method-diff.json`; measured: manual §4.5 |
| Ping capabilities | `ServerCapabilities`: required `live_handoff`; optional `detached_server_daemon` default false | read: schema |
| `--handoff` | opt-in live handoff for `update` or `--remote` (capability from ping). Homebrew installs cannot `herdr update --handoff` (updater disabled). | read: `--help`; 0.8 session-state docs |

Headless fallback size (0.8 config docs; may apply to 0.7.5): 120×40 virtual terminal when no client is attached. **read:** 0.8 docs; **unmeasured** on 0.7.5.

New interactive panes: `[terminal].default_shell` else `$SHELL` else `/bin/sh`. `new_cwd = "follow"` (0.7.5 CHANGELOG: inherit foreground process-group leader cwd). **read.**

---

## 10. Remote SSH

Two modes, both documented on 0.7.5 `--help` and expanded in 0.8 docs:

| Mode | How | Where agents run | Local desktop clipboard | Source |
|---|---|---|---|---|
| tmux-style | `ssh host` then `herdr` | remote | no (normal terminal paste only) | read: https://herdr.dev/docs/how-to-work/ |
| thin client | `herdr --remote <ssh-target> [--session name] [--remote-keybindings local\|server] [--handoff]` | remote | yes (image paste bridged) | read: 0.7.5 `--help`; 0.8 persistence-remote |

`--remote-keybindings` default `local` (snapshot at attach). Local custom command keybindings are **not** sent (they would run on the remote host). **read:** 0.8 docs.

Remote host: Linux/macOS x86_64/aarch64. Windows is not a supported remote host. Prefers matching `herdr` on remote PATH, then Homebrew/mise/Nix paths; else interactive install to `~/.local/bin/herdr`. **read:** 0.8 docs; 0.7.5 CHANGELOG already has mise/Homebrew/Nix discovery and control-socket reuse.

Remote named sessions: `herdr --remote host --session agents`. Agents survive local disconnect because they run in the remote server. **read.** **Unmeasured** on this machine (manual §8: "Not measured: … a remote server").

Direct attach: 0.7.5 CLI has `herdr agent attach <TARGET> [--takeover]`. Public 0.8 docs also document `herdr terminal attach term_…`, `herdr terminal session observe`, `herdr terminal session control`. 0.7.2 CHANGELOG added observe/control. 0.7.5 top-level `--help` does **not** list a `terminal` group, and `probes/cli/` has no `terminal-*.txt`. Treat `terminal attach/observe/control` as **0.8.x-documented / possibly hidden on 0.7.5 — unmeasured**.

---

## 11. Persistence: what survives

Distinguish the two survival questions (manual §5.1, confirmed by 0.8 session-state docs).

| Case | Processes keep running | Layout returns | Recent screen returns | Agent conversation resumes | Source |
|---|---|---|---|---|---|
| Client detaches (`ctrl+b q` / close the outer terminal), server lives | Yes | Yes | Yes, live PTY | Yes, process never stopped | measured: manual §5.1; read: 0.8 session-state |
| `herdr server stop` / `session stop` then start again | **No** | Yes (workspaces, tabs, panes, cwd, layout, focus) | Only if `[experimental] pane_history = true` (off by default) | Only with native agent session restore | measured: manual §5.1–5.2; read: 0.8 session-state |
| Update without `--handoff` | Compatible servers keep running; restart-required may need stop | Yes after restart | pane_history only | native restore only | read: 0.8 session-state |
| Update / remote with `--handoff` | Best-effort keep PTYs | Yes | Yes if handoff succeeds | Yes if process kept | read: 0.8 session-state; schema `server.live_handoff` |
| `--no-session` | n/a (monolith) | lost on exit | lost | lost | read: `--help`; measured: manual §5.3 |
| `pane close` / last tab of a workspace | that pane's process dies | remaining structure stays | that pane gone | that pane's `agent_session` discarded | measured: manual §4.4, §5.2 |
| Closing parent worktree workspace | closes the Herdr group; does **not** delete checkout folders or branches | | | | read: 0.8 configuration worktrees |

Native restore is the agent's CLI (`claude --resume <id>`, `codex resume <id>`, …), using `agent_session` reported by a current official integration. `[session] resume_agents_on_restore` defaults true (0.8 docs). An agent **without** an integration cannot resume after server restart because herdr never learned its session id. **measured:** manual §5.2.

On **this 0.7.5 machine**, grok has detection but no integration, so grok panes restore as shells after server stop. **inferred** from integration list + §5.2 rule.

0.8.0 added grok native restore (`grok --resume <id>`, integration v1, session-identity tier: SessionStart hook reports id; state stays screen-detected). Also `agy --conversation <id>`. **read:** GitHub v0.8.0 notes; PR #1807; https://herdr.dev/docs/session-state/. 0.8 session-state table (public docs, i.e. current stable 0.8.2) lists grok CLI minimum integration `1`, resume `grok --resume <id>`. **That row does not apply to 0.7.5.**

0.8.0 also: "Added automatic text history reads for idle alternate-screen agents, with the application viewport restored after collection." That is a **visibility** change vs 0.7.5 grok alt-screen (`max_offset_from_bottom: 0`). **read:** v0.8.0 notes. **unmeasured** whether it actually recovers grok turns.

Live handoff does **not** preserve in-flight CLI/API requests, waits, subscriptions, client sockets, pane-to-pane messages. **read:** 0.8 session-state.

0.8.0: `workspace.move_block` + `workspace.reordered` event for atomic worktree-group reordering. Not in 0.7.5 schema `EventKind`. **read.**

0.8.0: `herdr --skill` prints the bundled agent skill. 0.7.5 `--help` has no `--skill`. **read:** 0.8.2 skill capture.

0.7.5 BREAKING: plugins (installed/linked/enabled) are **global to the user**, not isolated by session. Plugins installed only in a named session on 0.7.3 must be re-linked. **read:** cellar CHANGELOG 0.7.5.

---

## 12. Files herdr keeps (named paths only)

Do not glob `~/.config/herdr` or `~/.local/state/herdr`. Named files:

| Path | What | Source |
|---|---|---|
| `~/.config/herdr/config.toml` | Config. This machine's redacted capture: `onboarding=false`, `ui.agent_panel_sort="priority"`, `ui.sound.enabled=true`, `theme.name="gruvbox"`. | read: `--help`, `config.toml.redacted` |
| `~/.config/herdr/herdr.sock` | Default session API socket. Live: `~/.config/herdr/herdr.sock` | measured: status |
| `~/.config/herdr/sessions/<name>/herdr.sock` | Named session socket | read: 0.8 socket-api docs |
| `session.json` | Saved session shape (next to the session's socket/registry). Exact default directory **inferred** as `~/.config/herdr/` for the default session | read: 0.8 session-state / socket-api (`plugins.json` "alongside `session.json`") |
| `session-history.json` | Pane screen history when `pane_history=true`; secrets risk | read: 0.8 session-state |
| `plugins.json` | Plugin registry, alongside `session.json`; 0.7.5: user-global | read: 0.8 socket-api; CHANGELOG 0.7.5 |
| `~/.config/herdr/herdr.log` (+ `herdr-client.log`, `herdr-server.log`) | Logs | read: `--help` |
| `~/.local/state/herdr/agent-detection/status.toml` | Manifest fetch status | read: named capture |
| `~/.local/state/herdr/agent-detection/remote/*.toml` | Fetched detection manifests (21 agents including grok) | read: `detection-remote-ls.txt` (directory listing already captured; not re-listed) |
| `~/.herdr/worktrees` | Default worktree checkout root (config `[worktrees].directory`) | read: 0.8 configuration |
| Integration hooks | Claude/Codex/OpenCode installed as above; grok hook **not** in 0.7.5 install list | read |

`herdr config check` validates config.toml; `herdr server reload-config` reloads without restart. **read:** `--help`; measured: manual §5.4.

Vendor transcripts are **not** herdr state. They live in the agent's own directories and are recoverable from `agent_session.value` by **named path only** (never glob `~/.grok`, it holds `auth.json`):

- Claude: `~/.claude/projects/<dash-encoded-cwd>/<session-uuid>.jsonl`
- Grok: `~/.grok/sessions/<url-encoded-cwd>/<session-id>/chat_history.jsonl`

**measured:** manual §4.11. An orchestrator should not parse them to learn that a brief finished.

---

## 13. What herdr cannot see

| Blind spot | Detail | Source |
|---|---|---|
| Vendor transcripts | No method returns a finished turn's text. `agent read` / `pane read` return the current PTY frame. | measured: manual §4.11, §8 |
| Alt-screen history (grok on 0.7.5) | Grok 1.0.13 draws an alt-screen: every sampled grok pane had `max_offset_from_bottom: 0`. After a turn the TUI keeps `Worked for Xs` plus whatever of the last message fits the viewport. All four `ReadSource`s at `--lines 400` returned that frame. Splitting a pane dropped `PROBE_LINE_01..23` from every source; the report file kept them. Claude 2.1.252 grew `max_offset` and `recent` recovered a 40-line probe (`visible` 33/40). | measured: manual §4.11 |
| `--source scrollback` | Does not exist. Exit 1 `invalid read source`. Bound is `pane.scroll.max_offset_from_bottom`, not `scrollback_limit_bytes` / `pane_history`. | measured: §4.11 / §8 |
| `pane_output_changed` | Carries `pane_id, workspace_id, revision` only — no text | read: schema; measured: §4.11 |
| `session.snapshot` | Layout + occupancy, not conversation | read / measured |
| Subprocess internals | `process-info` sees foreground argv/cwd/pid/name. Not agent memory, tool-call graphs, queued prompts' semantic content, or nested subagent transcripts. | read: `PaneProcessInfo`; measured: grok footer `7 subagents still running` while `done`/`idle` (manual §8) |
| Subagent lifecycle | Claude hook ignores `agent_id` and `SubagentStop`. Nested/ephemeral sessions must not replace the owning pane's resume id (0.8.0 fixed this for Codex). | read: hook; 0.8.0 notes |
| Kind as identity | `agent get claude` is `agent_not_found` even with three Claude panes | measured: §1.2 |
| Worktree from a non-git workspace | `not_git_worktree` even for `worktree list` | measured: §4.8 |
| Process memory after server stop | Restores structure, not Unix process state. Does not checkpoint. | measured: §5.1 |
| Popup vs tiled env | 0.8 docs: popup commands do not get `HERDR_PANE_ID` | read: 0.8 docs |
| Detection under a wrapper | Without `HERDR_AGENT=<kind>`, a host-visible wrapper can hide the real agent from the screen manifest | read: CHANGELOG 0.7.5 |
| Secrets in pane_history | If enabled, treat the session directory like terminal history | read: 0.8 session-state |

0.8.x skill says file-output is a **fallback** after alt-screen read fails. 0.7.5 manual §4.11 treats the report file as the **primary** completion contract because grok's alt-screen is opaque. That policy split is a 0.8.x docs difference, not a 0.7.5 behaviour change. **read.**

---

## 14. 0.8.x object-model deltas (docs / release notes; not this binary)

| Topic | 0.7.5 on this machine | 0.8.0–0.8.2 docs |
|---|---|---|
| Grok native restore | No grok in `IntegrationTarget`. Detection only. After server stop, grok cannot resume via herdr. | `herdr integration install grok`; hook reports session id; restore `grok --resume <id>` (v0.8.0 #1800/#1807) |
| Antigravity restore | `agy` is an `agent start --kind` only | `agy --conversation <id>` native restore |
| Bundled skill | no `--skill` | `herdr --skill` |
| Assigned-name grammar | schema: unconstrained string | skill: `[a-z][a-z0-9_-]{0,31}` |
| Alt-screen reads | grok viewport-only | "automatic text history reads for idle alternate-screen agents" |
| File-report protocol | manual: primary completion contract | 0.8.2 skill: fallback after alt-screen read fails |
| Events | no `workspace.reordered` | `workspace.move_block` + `workspace.reordered` |
| `terminal attach` | not in 0.7.5 `--help`; `agent attach` exists | public docs: `herdr terminal attach`, observe, control |
| `HERDR_PROCESS_DETECTION` | not in 0.7.5 `--help` | Linux `child-groups` opt-in |
| License | cellar README AGPL; brew-info Apache-2.0 | relicensed Apache-2.0 |
| Homebrew | this install 0.7.5 | stable 0.8.2 |

Public 0.8 session-state restore table (for later upgrade planning): Pi `pi --session`, Antigravity `agy --conversation`, OMP `omp --resume=`, Claude `claude --resume`, Codex `codex resume`, Cursor `cursor-agent --resume`, **Grok `grok --resume`**, Copilot `copilot --resume=`, Devin `devin --resume`, Droid `droid --resume`, Kimi `kimi --session`, Qoder `qodercli --resume`, Qwen `qwen --resume`, OpenCode `opencode --session`, Kilo `kilo --session`, Hermes `hermes --resume`, MastraCode `mastracode --thread`. **read:** https://herdr.dev/docs/session-state/. Qwen is not a 0.7.5 `--kind`.

---

## 15. Evidence index

| Claim | File / URL | Tag |
|---|---|---|
| Version 0.7.5 / protocol 17 / socket path | `research/probes/cli/version.txt`, `herdr-status.json` | measured |
| Schema protocol 17, AgentInfo/PaneInfo/WorkspaceInfo/TabInfo/SessionSnapshot/PaneProcessInfo | `research/herdr-schema.json`, `probes/schema/defs.json` | read |
| Method list 89 schema / 90 live | `probes/socket/method-diff.json` | read |
| Enums including AgentStatus vs PaneAgentState | `probes/schema/enums-events.json` | read |
| Hierarchy, ID grammar, kind trap, HERDR_* pane env, AgentInfo sample | `harness/global/reference/herdr-manual.md` §1 | measured (manual) |
| Detach vs server stop, resume brokered by agent_session, named sessions, files | manual §5; https://herdr.dev/docs/session-state/ | measured + read |
| CLI contracts workspace/tab/pane/agent/session/worktree/integration | `research/probes/cli/*-help.txt` | read |
| Agent start kinds; integration targets (no grok) | `agent-start-help.txt`, `integration-install-help.txt`, schema `IntegrationTarget` | read |
| Live integrations claude/codex/opencode only | `probes/cli/integration-status-bare.txt` | read |
| Grok detection manifest present, no grok integration | `detection-remote-ls.txt`, `detection-status.toml`, integration status | read |
| Claude hook reports session id/path only | `probes/docs/herdr-agent-state.sh` | read |
| What herdr cannot see (alt-screen, transcripts, subprocesses) | manual §4.11, §8 | measured (manual) |
| brew prefix / plist / cellar 0.7.5 | `brew-prefix.txt`, `brew-info.txt`, cellar plist, `cellar-CHANGELOG.md` | read |
| 0.8.0 grok `--resume` | https://github.com/herdrdev/herdr/releases/tag/v0.8.0 ; PR #1807 | read |
| 0.8 concepts / remote / config env | https://herdr.dev/docs/concepts/ , persistence-remote, configuration, socket-api, how-to-work | read |
| 0.8.2 skill addressing + `--skill` | `probes/docs/upstream-skill-0.8.2.md` | read |
| `pane split --current` = caller pane | cellar CHANGELOG 0.7.2 | read |
| Names cleared on occupant exit | cellar CHANGELOG 0.7.5 | read |

### Gaps (not filled here)

- Cross-workspace `pane move` ID stability.
- Whether 0.7.5 implements `HERDR_SESSION` / `terminal attach|observe|control` / headless 120×40.
- Exact on-disk path of default `session.json` (inferred next to the default socket).
- Grok manifest `2026.07.16.1` (status.toml) vs manual's `2026.07.16.2`.
- Remote SSH, live handoff, pane_history replay: unmeasured on this machine.
- 0.8.0 alt-screen history collection: unmeasured (this binary is 0.7.5).

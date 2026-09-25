# herdr 0.9.0 / protocol 22 contract

Measured with grok CLI 1.0.24 and Claude Code 2.1.266 in the panes.

Pinned: herdr 0.9.0 / protocol 22. Client and server compatible (`restart_needed: false`, `endpoint_compatible: true`). Socket `ping`: `endpoint_protocol_generation: 1`, `surface_interest`, `health_check`, plus `live_handoff` and `detached_server_daemon`.

## Contents

1 surface delta, 2 spawn, 3 turn end and `done`, 4 alt-screen reads, 5 `agent_blocked` and Claude detection, 6 delivery and `--wait`, 7 waits and events, 8 integrations, 9 codex worker, 10 multi-client and machine, 11 grok 1.0.24 flags, 12 traps, upstream skill pin.

## 1. Surface delta 20 → 22

| | protocol 20 (0.8.2) | protocol 22 (0.9.0) |
|---|---|---|
| schema methods | 91 | 102 |
| live server methods (bad-method probe) | 92 | 103 |
| extra live method | `pane.graphics.stream` | same |
| added | - | 11 (below) |
| removed | - | none |
| ping | 0.8.2 / 20, `live_handoff`+`detached_server_daemon` | 0.9.0 / 22, those plus `endpoint_protocol_generation: 1`, `surface_interest`, `health_check` |

Added 20→22: `client_shell.surface.set`, `command.invoke`, `integration.list`, `pane.copy_motion`, `pane.copy_search`, `pane.edit_scrollback`, `pane.link.activate`, `pane.scroll`, `pane.selection.read`, `product_announcement.dismiss`, `release_notes.dismiss`.

Live methods with no 1:1 CLI leaf rose from 20 to 31 because the 11 new schema methods are socket-only. `machine.*` is the inverse: CLI-only (`herdr machine` list/add/rename/remove/enable/disable; no `connect` leaf; not in schema 22). Published tag v0.9.1 keeps protocol 22 and endpoint generation 1 and adds a global `herdr --machine <label-or-id>` that forwards the following leaf to a saved SSH machine. This machine's client and server are still 0.9.0 (`herdr status --json`, `restart_needed` false), so the pin stays. `Bash(herdr --machine*)` is in `HOUSE_DENIES` because the `herdr machine …` rules do not match a flag before the leaf. That flag was not executed here.

Zero-arg executing leaves still exist (`server stop`, `workspace create`, `tab create`, `pane zoom`, `update`, `server reload-config`, `server update-agent-manifests`). `--no-session` is removed. `agent start --kind` now includes `muse`. `herdr integration list` exits 2; socket `integration.list` works.

## 2. Spawn

`tab create --no-focus` then `agent start <name> --kind grok --pane <pid> --timeout <ms> -- <argv>`: 3/3 immediate on 0.9.0, ~4 s each (`start_dt_s` 4.40, 3.96), returning `result.agent` with `interactive_ready: true` and `result.argv`. Earlier versions lost the first try, so the `agent_pane_busy` retry stays. `pane process-info --pane <id>` (positional form exits 2) returns `result.process_info.foreground_processes[].{argv, argv0, cmdline, cwd, name, pid}`; a running grok shows `name: grok-1.0.24-mac`, `argv0: grok`. Match on `name`/`argv0`, never on a substring of `cmdline`.

## 3. Turn end and `done`

CLI/API `done` is server unseen idle and persists until a focus command. Unfocused grok (p090-g1, `w8T:pM`), 0.5 s samples over 60 s:

| t_s | `agent get` | file | notes |
|---|---|---|---|
| 0–33.07 | working | false until 33.58 | 76 working samples |
| 33.58 | working | true | file while working (same as 0.7.5 / 0.8.2) |
| 39.91–59.83 | done | true | 39 samples; never idle; `focused=false` |
| CLI `agent read --source recent --lines 400` | done | true | 40/40 markers; still `done` after |
| `tab focus w8T:tJ` | idle, focused=true | - | same sample |
| restore `w8T:t1` | idle, focused=false | - | seen bit sticks |

`wait`/`get` see `done`; `explain` reports the idle rule `osc_title_idle` (prio 1100), `state=idle`, `visible_idle=true`. `--until idle` alone hangs on an unfocused finished pane. Focusing during `working` did not mark that completion seen (p090-g2 ended `done`).

## 4. Alt-screen reads

| Read | State | Result |
|---|---|---|
| CLI `agent read --source recent --lines 400` | done (unfocused g1) | exit 0, 40/40 markers, 0.31 s, no JSON `truncated` |
| socket `agent.read` lines=400 | done | `truncated: false`, 40/40 markers |
| CLI `agent read --lines 400` | working | exit 1, `agent_not_idle` |
| CLI recent 400 after 5-line turn | done | 5/5 `SHORT090_*` (#3444 viewport-included) |
| report file | written at t=33.58 s while working | 40/40 markers, 560 bytes |

Reads are for inspection. The file is completion.

## 5. `agent_blocked` and Claude detection

Default Claude 2.1.266 starts in auto mode: the first Bash `echo` ran with no dialog (`wait --until blocked` timed out at 45 s, status `done`). One `shift+tab` then a write under `/tmp` produced `blocked` in 3.31 s (`explain` matched `bash_permission_prompt`, prio 850). `agent prompt` on that blocked pane: exit 1 in 7.7 ms, stderr `{"error":{"code":"agent_blocked","message":"agent p090-claude1 is blocked and requires interactive input"}}`, nothing sent. A background `sleep 20` via Bash run_in_background went `done` while the sleep was still running: a background shell no longer keeps a pane `working`.

## 6. Delivery and `--wait`

Prompt exit 0 is not delivery. n=3 on grok p090-g3:

| n | prompt exit | prompt dt | status in prompt result | wait --until working | wait dt | get after wait |
|---|---|---|---|---|---|---|
| 1 | 0 | 0.3125 | idle | 0 | 0.2229 | working |
| 2 | 0 | 0.3110 | done | 0 | 0.2268 | working |
| 3 | 0 | 0.3110 | done | 0 | 0.2167 | working |
| ~489-char | 0 | 0.3110 | - | 0 | 0.2136 | head and tail in read |

`agent prompt --wait` on a `done` unfocused grok pane with a 5-second task:

| field | value |
|---|---|
| observed_working | true |
| observed_blocked | false |
| `--wait` dt | 25.413 s, exit 0, result status `done` |
| file while working | true (first at 22.831 s) |
| file_at_return | true |

herdr's own `agent prompt --wait` carries a 5000 ms working/blocked gate (else `agent_prompt_stalled`), which makes `--wait` honest about delivery; it is still not completion. That 5000 is herdr's number and not the skill's: `deliver.py` does not use `--wait` at all, it follows `agent prompt` with `agent wait --until working` under its own `--timeout-ms` (`DEFAULT_TIMEOUT_MS = 15000`). Two readers have taken the two numbers for one; they bound different calls.

## 7. Waits and events

`agent wait` on a pane whose tab then closes returns exit 1 `agent_not_running`. `tab close` of a grok tab with an in-flight wait returned in 0.46 s (0.8.2: ~20 s); the waiter still ran to its own `--timeout` (20.08 s) before surfacing `agent_not_running`. `agent get` on an agent whose tab was closed returns exit 1 `agent_not_found` (3 runs), the same code as an unregistered name.

| Call | Working form | Failing form |
|---|---|---|
| `events.subscribe` `subscriptions[].type` | dotted (`pane.agent_status_changed`, `workspace.reordered`) → `subscription_started` | underscored → `invalid_request` |
| `events.wait` `match_event.event` | underscored (`pane_agent_status_changed`) → `wait_matched` on current state | dotted → `invalid_request` |

Subscribe does not replay history (#1270): subscribing 4 s after a turn ended yields only `subscription_started`. `workspace.reordered` is subscribe-only.

## 8. Integrations (`herdr integration status`)

| Agent | Status | Path |
|---|---|---|
| claude | outdated (v7 < v9) | `~/.claude/hooks/herdr-agent-state.sh` |
| codex | outdated (v6 < v8) | `~/.codex/herdr-agent-state.sh` |
| opencode | outdated (v9 < v11) | `~/.config/opencode/plugins/herdr-agent-state.js` |
| grok | not installed | `~/.grok/hooks/herdr-agent-state.sh` |

Grok resume is unmeasured until the owner names `herdr integration install grok`. Claude session identity works as screen + hook identity (state from screen).

## 9. Codex worker

`spawn.py --kind codex` (codex-cli 0.153.4, argv from `flags.codex_args()`: `-m gpt-5.6-sol -c model_reasoning_effort=high`, default sandbox and approval policy, cwd the orchestrator's cwd), same brief as the grok smoke, n=3:

| run | spawn attempts | start_s | deliver wait_s | report wait_s | tab closed |
|---|---|---|---|---|---|
| 1 | 1 | 4.80 | 0.539 | 20.6 | `w8T:tZ` |
| 2 | 1 | 3.97 | 0.533 | 12.3 | `w8T:t0` |
| 3 | 1 | 3.88 | 0.629 | 15.5 | `w8T:t11` |

No `blocked`, no trust prompt in the repo cwd, `leftover_tabs` `[]`. Each session's rollout records `model gpt-5.6-sol` and `reasoning_effort high`, so the pin reached the process. Codex has no deny flags: the sandbox is the containment, and `flags.codex_args()` carries no deny list.

## 10. Multi-client and machine

Pane ids are server-scoped (`w<id>:p<n>`), not machine-scoped; two machines can both have `w1:p1`. Selecting a machine in the TUI does not retarget the CLI in an existing pane. `herdr machine list` is saved SSH profiles, not a pane inventory. A pane addresses itself from the `HERDR_*` set in SKILL.md's hot path. The v0.9.1 vendor card says an omitted `pane split` target is the calling pane when `HERDR_PANE_ID` is set. `Bash(herdr pane split*)` is in `HOUSE_DENIES`. That form was not executed on this binary.

## 11. Grok 1.0.24 flags (from probe-tab shells, `grok -p`)

### 11a `--json-schema`

| n | exit | num_turns | stopReason | token matches file |
|---|---|---|---|---|
| 1 | 0 | 2 | end_turn | MARKJSON090_1 |
| 2 | 0 | 2 | end_turn | MARKJSON090_2 |
| 3 | 0 | 2 | end_turn | MARKJSON090_3 |

`--json-schema` does not suppress tools on 1.0.24.

### 11b subagents

| instrument | result |
|---|---|
| `grok inspect` ± flags | no `spawn_subagent` string in any dump; flags after `inspect` exit 2 |
| `grok --no-subagents -p …` | tool present |
| `GROK_SUBAGENTS=0 grok -p …` | `SUBAGENT_ABSENT_090`, num_turns 1 |
| `grok --disallowed-tools Agent -p …` | `SUBAGENT_ABSENT_090`, num_turns 1 |

Depth 0 is `--disallowed-tools Agent`, and `flags.grok_args` still passes that. The table above is the 1.0.24 probe: `--no-subagents` left the tool present. grok-ops, checked against grok CLI 1.0.41 (`4220f3b224a6`), records that `--help` and the shipped user guide say `--no-subagents` disables spawning. That claim has not been re-run. Pass `Agent` anyway. `--json-schema` on a tooled dispatch was not re-run on 1.0.41 either. This section's n=3 on 1.0.24 did not show suppression. grok-ops records a different 1.0.24 sample, 3 of 6 tooled runs returning without a tool call, and still omits the flag on a dispatch that needs tools.

### 11c `--permission-mode dontAsk`

| task | n=3 |
|---|---|
| write artifact via Bash + `--deny Write --deny Edit` | exit 0, `cancelled`, no file (edit deny) |
| `echo DONTASKCLEAN090_N` only | exit 0, `end_turn`, token in text, num_turns 2 |

The house does not pass `--permission-mode` to a herdr worker: the cancel path depends on the deny set and has not been measured per set.

## 12. Traps

### Traps that disappeared (for 0.9.0)

- `--no-session` (removed).
- `tab close` blocking ~20 s under an in-flight wait (close CLI now returns in <1 s; the waiter still waits).
- "Alt-screen means `--lines` can never recover a grok turn": still false; #3444 also recovers not-yet-scrolled viewport rows.
- `--json-schema` suppresses tools (1.0.5; false on 1.0.24).
- `--permission-mode dontAsk` silently cancels an allowed Bash echo (1.0.0; false on 1.0.24 for echo).

### Traps that remain / are new

- `agent_pane_busy` immediately after `tab create` (0/3 on 0.9.0; keep the retry).
- `agent_name_not_found` from `agent start` on a fresh tab: `named agent c2 no longer owns the target terminal`, exit 1, 12 s after a sibling start succeeded in the same workspace (nested run of d-ah-20260915-011, 1 of 3 child starts; `live/orchestra/orch/spawn_c2.stdout.json`). `spawn.py` surfaces it as `error` and leaves the tab in the ledger. A second `spawn.py` under the same name 97 s later started on attempt 1 in 3.9 s, and `cleanup.py` closed both tabs. Cause unmeasured; not retried inside `spawn.py` until it is seen again.
- Prompt exit 0 ≠ delivery; leftover `done`.
- `wait` matches `get` not `explain`.
- `--until idle` hangs on unfocused `done`.
- `--wait` as completion (vendor recipe). The new working/blocked gate does not make it a completion signal.
- Zero-arg leaves execute; blast radius = server. `command.invoke` is a new blast-radius surface; do not call it.
- Events dotted vs underscored; subscribe does not replay; `workspace.reordered` subscribe-only.
- `workspace.move_block` socket-only. `workspace close <id> --group` is accepted by the CLI parser (a parse error prints `usage: herdr workspace close <workspace_id> [--group]`; `--help` omits it) and maps to socket `workspace.close` `close_group: bool`; not executed.
- The `<workspace_id>` positional of `workspace close` accepts a hyphen-leading token: `herdr workspace close --zzz` reached the server and returned `workspace_not_found`. A mutating leaf is never probed with an unknown flag; use `--help`, the schema, or a flag pair that cannot parse.
- CLI `agent read` is text; `truncated` is socket-only.
- Claude default auto mode, so `blocked` is not the default-permissions path. Bg shell no longer pins `working`.
- Grok resume unmeasured until `integration install grok`.
- IDs are server-scoped; selecting a machine does not retarget CLI. `HERDR_BIN_PATH` is now part of self-addressing.
- `integration.list` / `pane.scroll` / copy / selection are socket-only.
- On 1.0.24, `--no-subagents` left `spawn_subagent` present. grok CLI 1.0.41 documents the flag as disabling spawn. That has not been re-run. The argv still passes `--disallowed-tools Agent`.
- House skill named `herdr` cannot hold the name against `npx skills add herdrdev/herdr`.
- Tagged `socket-api.mdx` raw-methods table omits the 11 new protocol-22 methods. Schema + bad-method probe are the authority.

## Upstream skill pin

`herdr --skill | shasum -a 256` on the installed 0.9.0 = `25a68bc36d9309048db89e7d168f2e04d1689d734c5d72cc3688bf4ff9db1e9f` (12600 bytes, byte-identical to the tagged `skill-v0.9.0.md`). Reconfirmed against `/opt/homebrew/bin/herdr` on the pass that recorded the v0.9.1 tag hash. A different hash from this binary means the vendor card moved: re-run the comparison before trusting either side.

Tagged v0.9.1 `skills/herdr/SKILL.md`, fetched from that git tag and not from `herdr --skill` on this machine, is `03855a7a1f9d0aa1ba6444fed2e4971adf796e91e73001d8f2472f5f9e5f659f` (13867 bytes). Protocol in `src/protocol/wire.rs` is still 22. `ENDPOINT_PROTOCOL_GENERATION` in `src/protocol/endpoint.rs` is still 1. The card diff against v0.9.0 is: global `--machine` forwarding that does not fall back to Local; an omitted `pane split` target uses the calling pane when `HERDR_PANE_ID` is set; Codex-on-Windows paste no longer grows a delay with prompt size; alternate-screen recovery is softened to "not every application or response can be recovered". The house rows below were not re-measured. The pin stays the 0.9.0 hash until recipes (c). The upstream card is not vendored here because it contradicts the house contract on the rows below.

| Skill 0.9.0 | House | 0.9.0 live |
|---|---|---|
| `done` = server unseen idle; focus marks seen; reads do not; TUI badges per client | 0.8.2: persist + focus flip | Skill wins for CLI/API seen-bit. Per-client TUI badges unread (single client). |
| `--wait` is enough; do not pass `--until` | never `--wait` as completion | House wins. `--wait` observed working then returned on first `done`; file existed while still `working`. |
| file-output only as fallback after failed `--lines` | file is completion | House wins. File landed while `working`. |
| "larger `--lines` cannot recover alt-screen" | 0.8.2: 40/40 paging | Skill loses. 40/40 and 5/5 short-viewport. |
| wait until idle before prompting | leftover done hang | House wins for post-turn `--until idle`. |
| run groups with no subcommand for discovery | `--help` only | House wins. Leaves still execute. |
| `server stop` if the user "intends" | never, plus deny flags | House wins. |

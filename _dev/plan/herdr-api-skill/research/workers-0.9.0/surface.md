# Surface delta 20 → 22 (harvest)

Pinned: herdr 0.9.0 / protocol 22. Client and server compatible (`restart_needed: false`, `endpoint_compatible: true`). Grok CLI **1.0.24** (`grok 1.0.24 (68e414c661e3)`). Claude Code **2.1.266**. Measured 2026-09-09 via `research/probes-0.9.0/harvest.py` (`--help` only for contract lookup). Baseline: herdr 0.8.2 / protocol 20 (`research/probes-0.8.2/`, `REPORT-0.8.2.md` §1).

## Conclusion

Protocol 22 adds **11** schema methods and still accepts live `pane.graphics.stream` (schema **102**, server **103**). Nothing is removed from protocol 20. The CLI gained one new group, **`herdr machine`** (6 leaves). It did **not** gain `integration list`, `pane scroll`, `pane copy`, or `pane selection`. `workspace close --help` does not document `--group` even though socket `workspace.close` has `close_group` and the bundled skill names `workspace close --group`. `--no-session` is gone from `herdr --help`. `agent wait` default `--until` is still idle/done/blocked. `agent read --help` still has no `truncated` flag. `agent prompt --wait` wording now requires an observed **working or blocked** state within 5s (was “state change”). Live methods with no 1:1 CLI leaf: **20 → 31** (the 11 new schema methods are all socket-only). Mapping traps unchanged: `pane focus` ≠ `pane.focus`; `api snapshot` = `session.snapshot`.

## Methods

| | protocol 20 (0.8.2) | protocol 22 (0.9.0) |
|---|---|---|
| schema methods | 91 | 102 |
| live server methods (bad-method probe) | 92 | 103 |
| extra live method vs schema | `pane.graphics.stream` | same |
| added | — | 11 (below) |
| removed | — | none |

Added 20 → 22 (harvest `added_20_to_22`, `methods-catalog.json`, `socket/method-diff.json`):

- `client_shell.surface.set`
- `command.invoke`
- `integration.list`
- `pane.copy_motion`
- `pane.copy_search`
- `pane.edit_scrollback`
- `pane.link.activate`
- `pane.scroll`
- `pane.selection.read`
- `product_announcement.dismiss`
- `release_notes.dismiss`

`removed_20_to_22`: `[]`. `schema_not_in_server`: `[]`. Extra live method: `pane.graphics.stream` only.

Sources: `research/probes-0.9.0/harvest-summary.json`, `schema/methods-catalog.json`, `socket/method-diff.json`.

## New CLI groups / leaves vs 0.8.2

0.8.2 harvest: **16** groups, **98** leaves, no `machine`. 0.9.0 harvest: **17** groups, **104** leaves (`+6` = the machine leaves). Every other group's command list is byte-identical to 0.8.2 (`schema/cli-groups.json`).

### `herdr machine` (new group)

Present on root `--help` (absent on 0.8.2):

```
       herdr machine <subcommand> ...
```

Common-commands line:

```
  herdr machine <subcommand>       Manage saved SSH machines
```

`herdr machine --help`:

```
Manage saved SSH machines

Usage: herdr machine [COMMAND]

Commands:
  list     List saved SSH machines
  add      Prepare the remote Herdr server and save an SSH machine
  rename   Rename a saved SSH machine
  remove   Remove a saved SSH machine
  enable   Enable a saved SSH machine
  disable  Disable a saved SSH machine
```

Nested `--help` only (no mutating leaf executed):

| Leaf | Usage (from `--help`) |
|---|---|
| `list` | `herdr machine list [OPTIONS]` — `--json` |
| `add` | `herdr machine add [OPTIONS] --label <LABEL> <SSH_TARGET>` — `--remote-session <NAME>` |
| `rename` | `herdr machine rename --label <LABEL> <PROFILE_ID>` |
| `remove` | `herdr machine remove <PROFILE_ID>` |
| `enable` | `herdr machine enable <PROFILE_ID>` |
| `disable` | `herdr machine disable <PROFILE_ID>` |

None of `machine.*` exist in schema 22 or on the live server. CLI-only.

No `connect` leaf on `--help`.

### `integration list`? **No CLI leaf**

`herdr integration --help` still only:

```
Commands:
  install    Install an integration
  uninstall  Uninstall an integration
  status     Show integration status
```

`herdr integration list --help` exits **2** and prints the same command list (install / uninstall / status). Harvested bare `herdr integration list` also exits 2 (`cli/integration-list.json`). Socket method `integration.list` exists and returns `type: integration_list` (`socket/integration-list.json`). Closest CLI is `herdr integration status [--outdated-only]`, which is **not** a 1:1 mapping (naive guess `integration.status` is not in the schema).

### `pane scroll` / `copy` / `selection`? **No CLI leaves**

`herdr pane --help` command list is identical to 0.8.2. No `scroll`, `copy`, `selection`, `copy-motion`, `copy-search`, `edit-scrollback`, or `link`. `herdr pane scroll --help`, `herdr pane copy --help`, and `herdr pane selection --help` each exit **2** and dump the existing pane command list.

Those socket methods are therefore socket-only: `pane.scroll` (`offset_from_bottom` + `pane_id`), `pane.selection.read` (`pane_id` + `anchor` + `cursor`), `pane.copy_motion`, `pane.copy_search`, `pane.edit_scrollback`, `pane.link.activate`.

### `workspace close --group`

CLI `--help` (0.9.0, same text as 0.8.2):

```
Close a workspace

Usage: herdr workspace close <workspace_id>

Arguments:
  <workspace_id>
```

No Options section. Harvest `mentions_group` is **false**. Socket `WorkspaceCloseParams` adds optional `close_group: boolean` (required remains `workspace_id` only). Bundled skill 0.9.0 names `workspace close --group` and `workspace_group_close_required`; whether clap accepts `--group` is **unmeasured** (mutating leaf, not executed).

### `--no-session` is gone from `herdr --help`

0.8.2 Options included:

```
  --no-session        Run monolithically (no server/client, escape hatch)
```

0.9.0 Options start at `--session <name>`. Harvest `root_has_no_session: false`. No `--no-session` string in `cli/herdr-help.txt`.

### Other CLI deltas (not new groups)

- `herdr agent start --kind` possible values now include **`muse`** (0.8.2 binary `--help` stopped at `maki`; REPORT-0.8.2 §1 noted live docs listed `muse` but the 0.8.2 binary did not).
- `herdr workspace` still has no `move` / `move-block` leaves.

## `agent wait` / `agent read` / `agent prompt`

### `agent wait` default `--until` — unchanged

```
Without --until, matches idle, done, or blocked. Use --until unknown explicitly when needed. Without --timeout, waits indefinitely.
```

Possible values still: `idle, working, blocked, done, unknown`. File: `cli/agent-wait-help.txt`. Same sentence as 0.8.2.

### `agent read` flags — unchanged

```
      --source <SOURCE>
          Terminal snapshot source (default: recent)

          [possible values: visible, recent, recent-unwrapped, detection]

      --lines <N>

      --format <FORMAT>
          [possible values: text, ansi]

      --ansi
```

**No `truncated` flag or mention.** File: `cli/agent-read-help.txt`. `pane read --help` still adds `--raw`, still no truncated.

### `agent prompt --wait` wording — changed

0.8.2:

> When an accepted submission starts from another non-working state, `--wait` first requires an observed **state change** within 5000ms; otherwise it returns `agent_prompt_stalled`. A shorter `--timeout` returns timeout instead. … Without `--timeout`, the settled-state wait is indefinite.

0.9.0 (`cli/agent-prompt-help.txt`):

```
If the agent is already blocked, submission is rejected with agent_blocked before any input is sent. When an accepted submission starts from another non-working state, --wait requires an observed working or blocked state within 5000ms; otherwise it returns agent_prompt_stalled. A caller timeout that expires first returns timeout. It then matches idle, done, or blocked by default, or any exact --until state. It does not track turns: if the agent is already working, that active turn's completion may match.
```

`--wait` help line is unchanged: “Wait for the first matching state observed after submission”. The 5s stall gate is now **working or blocked**, not any state change. The “indefinite settled-state wait” sentence is gone from this paragraph.

## CLI vs socket gap (recomputed)

Mapping rule (same as 0.8.2 / `workers/cli-socket-gap.md`): a socket method has a CLI leaf iff a leaf exists whose **name and flags** match that method. Hyphen-to-dot guessing is not 1:1.

Harvest `schema/cli-socket-gap.json` `schema_not_guessed_from_cli` is a **naive** hyphen→dot list (35 names). It wrongly treats `herdr pane focus` as `pane.focus`, and it misses aliases (`pane input` → `pane.input.set`, `pane wait-output` → `pane.wait_for_output`, `api snapshot` → `session.snapshot`, `terminal title set/clear` → `client.window_title.*`, `pane focus` → `pane.focus_direction`). Recomputed below.

### Live methods with **no 1:1 CLI leaf** (31)

Carry-over from protocol 20 (20):

`ping`, `server.live_handoff`, `workspace.move`, `workspace.move_block`, `tab.move`, `agent.view.set`, `agent.view.clear`, `pane.focus` (CLI `pane focus` is `pane.focus_direction`), `pane.send_input`, `pane.graphics.set` / `clear` / `info` / `stream`, `pane.clear_agent_authority`, `events.subscribe`, `events.wait`, `layout.export`, `layout.apply`, `layout.set_split_ratio`, `popup.close`.

New in protocol 22 (11, all socket-only):

`client_shell.surface.set`, `command.invoke`, `integration.list`, `pane.copy_motion`, `pane.copy_search`, `pane.edit_scrollback`, `pane.link.activate`, `pane.scroll`, `pane.selection.read`, `product_announcement.dismiss`, `release_notes.dismiss`.

0.8.2 live no-CLI was **20**. Net **+11**. Schema-only no-CLI is **30** (31 minus live-only `pane.graphics.stream`).

### Mapping traps (unchanged names; still true on 0.9.0)

| CLI leaf | Looks like | Actually is |
|---|---|---|
| `herdr pane focus --direction …` | `pane.focus` | `pane.focus_direction`. Help: “Focus a neighboring pane”. Required `--direction left\|right\|up\|down`. There is **no** CLI for socket `pane.focus` (focus a pane by id). |
| `herdr api snapshot` | `api.snapshot` | `session.snapshot`. Help: “Print the live session snapshot”. |
| `herdr pane input --right-click herdr\|pane` | `pane.input` | `pane.input.set` |
| `herdr pane wait-output` | `pane.wait_output` | `pane.wait_for_output` |
| `herdr terminal title set` / `clear` | `terminal.title.*` | `client.window_title.set` / `clear` |

### CLI leaves with no socket method (selected)

Unchanged families: `agent attach`; `session {list,attach,stop,delete}`; `config {check,reset-keys}`; `channel {show,set}`; `status {server,client}`; `api schema`; `plugin {install,uninstall,config-dir}`; `pane run`; `integration status`; `server update-agent-manifests`; `terminal {attach,session control/observe}`.

New: **`machine {list,add,rename,remove,enable,disable}`** — all CLI-only.

## ping fields

`socket/ping.json` (`method: ping`, `params: {}`):

```
"type": "pong",
"version": "0.9.0",
"protocol": 22,
"capabilities": {
  "live_handoff": true,
  "detached_server_daemon": true,
  "endpoint_protocol_generation": 1,
  "surface_interest": true,
  "health_check": true
}
```

| Field | 0.8.2 / protocol 20 | 0.9.0 / protocol 22 |
|---|---|---|
| `version` | `"0.8.2"` | `"0.9.0"` |
| `protocol` | `20` | `22` |
| `capabilities.live_handoff` | `true` | `true` |
| `capabilities.detached_server_daemon` | `true` | `true` |
| `capabilities.endpoint_protocol_generation` | absent | `1` |
| `capabilities.surface_interest` | absent | `true` |
| `capabilities.health_check` | absent | `true` |

`herdr status --json` client side also reports `endpoint_protocol_generation: 1` and `endpoint_capabilities: ["surface_interest", "presentation_effects_fence", "health_check"]`. `presentation_effects_fence` is on **status client**, not on the ping `capabilities` object. Server ping/status capabilities match each other (`live_handoff`, `detached_server_daemon`, `endpoint_protocol_generation: 1`, `surface_interest: true`, `health_check: true`).

Zero-arg executing leaves still exist (`server stop`, `workspace create`, `tab create`, `pane zoom`, `update`, `server reload-config`, `server update-agent-manifests`). Not re-executed. `--help` only. Forbidden mutating leaves were not run.

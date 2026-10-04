# herdr model

How herdr is built underneath the scripts: objects and IDs, where agent state comes from, the CLI and socket surfaces, persistence, and triage. This file carries forward the still-true parts of the retired global herdr manual, which was measured on herdr 0.7.5 / protocol 17. `contract-0.9.0.md` is the authority for anything version-specific and wins wherever the two differ. The hot path, the scripts and their error codes are in `ops/hot-path.md` and `ops/refusals.md` (summarised in `SKILL.md`). The briefs, the orchestrator branches and the upgrade procedure are in `recipes.md`. Neither is repeated here.

A row marked "0.7.5, not re-measured" was measured on herdr 0.7.5 / protocol 17 and has not been run again on 0.9.0. Treat it as the best available description, not a 0.9.0 fact.

## Contents

1 object model, 2 state detection, 3 control surface (CLI, socket, wire), 4 persistence and sessions, 5 triage, 6 corrections to the conceptual model, 7 open items, 8 what this rests on.

## 1. Object model

### 1.1 Hierarchy and ID grammar

```
workspace  →  tab  →  pane  →  (optionally) agent
```

| Object | Form | Example |
|---|---|---|
| workspace | `w<id>` | `w7G` |
| tab | `<workspace>:t<n>` | `w7G:t1` |
| pane | `<workspace>:p<n>` | `w7G:p1` |
| terminal | `term_<hex>` | `term_6593586ca32e28a` |

IDs are composite and self-describing, so a malformed one is obvious. A pane ID carries its workspace but not its tab. Ask `pane get` for the tab. IDs are server-scoped, not machine-scoped (contract §10).

An agent is not a separate object and has no ID of its own. It is a pane that herdr has recognised, addressed by the pane's ID. `agent list` and `pane list` return the same records: `pane list` adds `scroll`, and `agent list` keeps only recognised panes.

### 1.2 Addressing, and the trap in it

A target resolves as a pane ID or as a name assigned with `herdr agent rename <target> <name>` (or given at `agent start <name>`). Agent kind is not an address. With three live Claude panes, `herdr agent get claude` returned exit 1 `agent_not_found` (0.7.5, not re-measured). On 0.9.0 the same code also means "the agent's tab was closed" (contract §7), so `agent_not_found` alone does not tell a typo from a dead worker.

For a stable handle, spawn under a name and address by that name. `spawn.py --name` does this.

### 1.3 Self-addressing

ops/hot-path.md lists the whole `HERDR_*` set. Values have this shape:

```
HERDR_ENV=1
HERDR_PANE_ID=w7G:p1
HERDR_TAB_ID=w7G:t1
HERDR_WORKSPACE_ID=w7G
HERDR_SOCKET_PATH=~/.config/herdr/herdr.sock
```

`HERDR_ENV=1` is the guard the shipped integration hooks test first. A hook running outside herdr sees none of these variables and must exit quietly without doing anything, as the shipped hooks do.

### 1.4 The record

One `agent list` record (0.7.5, not re-measured; 0.9.0 adds fields such as `interactive_ready` and `launch_pending`, contract §2):

```json
{
  "agent": "claude",
  "agent_status": "working",
  "agent_session": {"agent":"claude","kind":"id","source":"herdr:claude",
                    "value":"c6c4fa65-7ee4-4012-b813-45e33e690e30"},
  "pane_id": "w7G:p1", "tab_id": "w7G:t1", "workspace_id": "w7G",
  "terminal_id": "term_6593586ca32e28a",
  "cwd": "~/repo/skills/task-list",
  "foreground_cwd": "~/Projects/recall",
  "terminal_title": "◐ ...", "terminal_title_stripped": "...",
  "focused": false, "revision": 21, "state_change_seq": 6561
}
```

- `agent_session.value` is the agent's own session ID. For Claude Code it matched the session UUID. Resume depends on it (§5.2). `kind` is `id` or `path`, and `source` names the reporter.
- Route work by `cwd`. `foreground_cwd` follows child processes, such as a language server's install tree, so use it only for diagnosis.
- `terminal_title` carries the spinner glyph that the top-priority rules match (§2.2). `_stripped` is for display.
- `revision` is monotonic per pane and `state_change_seq` is monotonic across the server. Compare `state_change_seq` between polls instead of diffing records.
- `focused` matters on 0.9.0: focus is what clears `done` (contract §3).

## 2. State detection

### 2.1 Two status enums

| Type | Values | Used by |
|---|---|---|
| `AgentStatus` | `idle`, `working`, `blocked`, `done`, `unknown` | `agent wait`, `agent prompt --until`, every status field |
| `PaneAgentState` | `idle`, `working`, `blocked`, `unknown` | `pane.report_agent`, which is what an integration may report |

No integration can report `done`, and no manifest rule produces it: 0 rules with `state = "done"` across 19 manifests (0.7.5, not re-measured). `done` is the server's own overlay. On 0.9.0 it means an idle that the server has not yet seen, and it persists until a focus command. `agent explain` still names the idle rule underneath. For the measurement and the waiting rules, see contract §3.

### 2.2 Rule manifests

Detection is screen-scraping. Each agent has a TOML manifest of rules, and the rules are ranked by priority and matched against regions of the terminal buffer. Manifests are fetched remotely and update independently of the binary, so detection can change under a pinned herdr. Record the manifest version with every measurement (`agent explain` prints it). A cached remote manifest older than the bundled one is ignored, and the log says so.

On 0.7.5 (not re-measured): 19 manifests. Rule counts were `claude` 12, `grok` 14, `hermes` 9, `codex` 8, `devin` 7, and down to `pi` 1. A low count means less coverage, not a simpler agent. Every manifest had `min_engine_version = 2`, which is a manifest-level compatibility floor.

A rule:

```toml
[[rules]]
id = "osc_title_working"
state = "working"
priority = 1100
region = "osc_title"
visible_working = true
regex = ['^[\x{2800}-\x{28FF}\x{25D0}-\x{25D3}] ']
```

- Regions, by frequency on 0.7.5: `whole_recent`, `bottom_non_empty_lines(N)`, `osc_title`, `osc_progress`, `after_last_prompt_marker`, `after_last_horizontal_rule`, `prompt_box_body`, `top_non_empty_lines(N)`.
- Matchers: `contains`, `any`, `line_regex`, `regex`, `not`, `all`.
- A rule with `skip_state_update` claims a screen (a transcript viewer, a model picker) without changing state.

The claude manifest's ladder on 0.7.5 (manifest 2026.08.13.1; not re-measured):

| Priority | Rule | State |
|---|---|---|
| 1100 | `osc_title_working` | working |
| 1000 | `transcript_viewer` | unknown (skip) |
| 980 | `live_blocked_form`, `dynamic_workflow_prompt` | blocked |
| 975 | `btw_overlay_working` | working |
| 950 | `live_prompt_box` | idle |
| 900 | `model_picker_menu` | unknown (skip) |
| 850 | `bash_permission_prompt` | blocked |
| 840 | `generic_permission_prompt` | blocked |
| 300 | `legacy_no_prompt_blocker` | blocked |
| 250 | `osc_title_idle`, `osc_progress_idle` | idle |

`blocked` at 980 outranks `idle` at 950, so a confirmation dialog beats a prompt box that looks ready. There is no catch-all rule. Even the 250 floor is a positive match on Claude's ✳ idle glyph. The 0.9.0 contract saw `bash_permission_prompt` at 850 and grok's `osc_title_idle` at 1100 (§3, §5), which agrees with this ladder.

What detection cannot see: state is a rendering artifact. `◐` (U+25D0) is Claude's busy spinner from 2.1.228 on, and 2.1.227 and earlier used Braille. An upstream UI change moves a worker's observable state with no change to herdr. On 0.7.5 with grok 1.0.13 (not re-measured on grok 1.0.24), grok's `background_work_chip_working` rule (1170) did not match that version's chrome (`◆ 1 │ …`). A pane with a command still running therefore read `idle`/`done`. Contract §5 records the 0.9.0 form of this problem: a background shell no longer keeps a pane `working`.

### 2.3 Where state comes from: integrations report identity, not state

| Integration | Calls `pane.report_agent` (state) | Calls `pane.report_agent_session` (identity) |
|---|---|---|
| claude | no | yes |
| codex | no | yes |
| opencode | yes | yes |

This comes from reading the hook source on 0.7.5: claude hook v7, codex v6, opencode plugin v9. Those are the versions still installed. Contract §8 lists them as outdated against 0.9.0's v9/v8/v11, and the newer hooks have not been read. For Claude and Codex, therefore, every state comes from screen-scraping. The integration exists for resume (§5.2). Grok has no integration installed (contract §8).

The debugging loop for a state you do not believe:

1. `herdr agent explain <target>` (or `--json`) names the manifest and its version, the winning rule, its region and priority, and quotes the evidence.
2. `herdr pane read <target> --source detection` shows the buffer the rules saw. This is not the same view as `visible`.

Unrelated evidence means the manifest and the agent version do not match.

## 3. Control surface

### 3.1 CLI

Command groups on 0.7.5: `agent`, `pane`, `tab`, `workspace`, `worktree`, `session`, `integration`, `config`, `channel`, `notification`, `server`, `api`. 0.9.0 adds the CLI-only `machine` (contract §1).

Output is one JSON object on stdout: `{"id":"cli:<group>:<verb>","result":{…}}` or `{"id":…,"error":{"code":…,"message":…}}`. Exit codes:

- `0`: success.
- `1`: API-level error, including a wait timeout (`code: "timeout"`). The error JSON is usually on stdout, but `agent start` and `agent prompt` errors were seen on stderr with an empty stdout (0.7.5, and `agent_blocked` on 0.9.0, contract §5).
- `2`: usage error, in plain text on stderr.

Some CLI-side validation errors are not JSON at all. On 0.7.5, for example, `pane read --source bogus` printed `Error: Custom { kind: Other, error: "invalid read source: bogus" }`. Handle both forms. Piping herdr into another command reports that command's exit status, not herdr's.

Leaf contracts that are not in ops/ or the contract (0.7.5 usage strings, not re-measured; confirm with `--help`):

```
herdr agent read    <target> [--source visible|recent|recent-unwrapped] [--lines N] [--format text|ansi]
herdr agent explain <target> [--json]
herdr agent send-keys <target> <key> [key ...]
herdr agent attach  <target> [--takeover]
herdr pane read     <pane_id> [--source …] [--lines N] [--format text|ansi]
herdr pane wait-output <pane_id> (--match TEXT | --regex PATTERN) [--source …] [--lines N] [--timeout MS] [--raw]
herdr pane run       <pane_id> <command>
herdr pane send-text <pane_id> <text>
herdr pane report-agent <pane_id> --source ID --agent LABEL --state idle|working|blocked|unknown
                     [--message TEXT] [--seq N] [--agent-session-id ID] [--agent-session-path PATH]
```

- `ReadSource` in the schema is `visible`, `recent`, `recent_unwrapped` and `detection`, but the CLI usage strings advertise only the first three. `detection` works (§2.3). The CLI spells `recent-unwrapped` and the schema spells `recent_unwrapped` (0.7.5, not re-measured). `scrollback` is not a source.
- Text versus prompt: `pane send-text` writes literal text to the PTY, while `agent prompt` submits through the agent's input model. Use `agent prompt` on agents and `send-text` / `pane run` on shells. The socket-only `pane.send_input` is a third path and is unmeasured.
- Prompting a `working` agent does not interrupt it. On 0.7.5 (not re-measured), grok 1.0.13 stacked prompts under `Queued · Enter to send now`, and `send-keys Enter` flushed them mid-run. Claude 2.1.252 showed no queue chrome and left the text in the `❯` box until Enter.
- `agent start --kind` takes manifest IDs, not integration names. On 0.7.5, `claude`, `codex`, `opencode`, `pi`, `gemini`, `cursor`, `grok`, `hermes`, `amp` and `droid` were accepted and `aider` was rejected. 0.9.0 adds `muse` (contract §1). Kind is validated before the pane. On 0.7.5 `--timeout` was bounded to 3000 < ms ≤ 300000 (not re-measured).
- The installable integrations and the detection manifests are different sets. On 0.7.5, `grok`, `gemini`, `amp` and others were detected with no integration, and `omp` / `mastracode` had an integration and no manifest (not re-measured).
- Every `worktree` verb, `list` included, fails with `not_git_worktree` when the workspace's cwd (not your shell's) is outside a Git work tree (0.7.5, not re-measured).
- herdr does not stop agents. The agent methods are `list`, `get`, `read`, `explain`, `send_keys`, `rename`, `view.set`, `view.clear`, `focus`, `start`, `prompt` and `wait`. There is no `agent.stop`, and none of the 11 methods added in protocol 22 is one (contract §1). To end a worker, close its tab (`cleanup.py`), which discards its session identity and resume. To keep the pane, send the agent's quit keys instead.

### 3.2 Socket surface

For method counts and the protocol 22 additions, see contract §1: 102 in the schema, 103 on a live bad-method probe, and 31 with no 1:1 CLI leaf. The extra live method is `pane.graphics.stream`. Generate clients from `herdr api schema --output <path>`, and take the true method list from an unknown-method error, which enumerates every accepted method. The schema is authoritative but not complete.

What lives only on the socket and matters to an orchestrator:

- `events.subscribe` / `events.wait`, the push model. For their name forms and replay behaviour, see contract §7. On 0.7.5 (not re-measured) there were 25 event kinds, and `pane_output_changed` carried only `pane_id`, `revision` and `workspace_id`, with no text. No method returns a finished turn, and `session.snapshot` is layout.
- `layout.export` / `layout.apply` use a recursive `LayoutNode`, so one call replaces a sequence of splits. They have never been round-tripped.
- `plugin.*` (11 methods on 0.7.5), `agent.view.*`, `pane.graphics.*`, `popup.close` and `client.window_title.*` are known by name only.
- `integration.list`, `pane.scroll`, copy and selection are socket-only on 0.9.0 (contract §12). Never call `command.invoke` (SKILL.md, ops/hot-path.md).

Socket calls that differ from their CLI leaf:

- `agent.start` does not wait. The CLI blocks until `interactive_ready`, and contract §2 measured ~4 s on 0.9.0. A socket `agent.start` returned at once with `launch_pending: true`, `agent_status: "unknown"` and no `interactive_ready`, and an immediate `agent.prompt` got `agent_not_ready` (0.7.5, 1/1, not re-measured). A socket client must poll `agent.get` for `interactive_ready` itself.
- `pane.split` names the pane to split `target_pane_id`, not `pane_id` (`PaneSplitParams`: `direction` is required; `target_pane_id`, `workspace_id`, `cwd`, `env`, `focus` and `ratio` are optional). `pane.close` does use `pane_id`. On protocol 17 an unknown field was dropped silently. The split landed on the focused pane in another workspace and repo, and the result was an ordinary exit-0 `pane_info`. Whether protocol 22 rejects unknown params is unmeasured. So validate params against the schema's `$defs` before the first call, and treat any returned `pane_info` as unverified until its `workspace_id` is the one you meant. `pane split` is a house deny on the CLI (SKILL.md, ops/hot-path.md).

### 3.3 Wire protocol

The socket is newline-delimited JSON over `AF_UNIX` / `SOCK_STREAM` at `$HERDR_SOCKET_PATH`. A request is `{"id": <string>, "method": <string>, "params": <object>}`, and `id` and `params` are both required, even for `ping`. Without `params` the reply is `invalid_request` (`missing field 'params'`), not a default (0.7.5, not re-measured). A malformed request comes back with `"id":""`, so a response router needs a fallback. A well-formed `ping` returns the handshake to gate a client on. For its 0.9.0 fields, see the contract header and §1. `pin_check.py` gates on them.

`herdr api schema --output` writes the schema without a server call, so the contract stays reachable when the CLI and server protocols disagree.

## 4. Persistence, sessions, remote

### 4.1 Two survival questions

- The client detaches and the server lives. Nothing happens to the work. The PTY and its child keep running.
- The server stops. Running processes are gone. herdr restores structure (workspaces, tabs, panes, layout, working directories), not process memory. It does not checkpoint processes.

`herdr status` (`--json`) reports client and server versions, protocols and compatibility. For the 0.9.0 fields `pin_check.py` reads, see recipes (c) step 1. A client/server protocol split after an upgrade makes everything look hung. Restarting the server to cure it kills every pane, including the ones doing the work. That is why the owner, not a script, runs upgrades and restarts.

### 4.2 Resume belongs to the agent, brokered by herdr

Resume is structural restore plus the agent's own resume, joined by `agent_session`. An integration pushes the session ID and path at session boundaries, and herdr hands them back on restore. Closing a pane discards that identity. An agent without an integration cannot resume after a server restart, because herdr never learned its session ID. Grok resume is unmeasured until `herdr integration install grok` is run, which is an owner action (contract §8).

A custom reporter should copy the Claude hook's care (0.7.5 hook v7):

- Ignore subagent events: when `agent_id` is present, exit 0.
- Refuse `SubagentStop`. Claude's recap emits it after the main turn has stopped, which revives an idle pane.
- Fail silently on any error.
- Send a monotonic `seq` (`time.time_ns()`), or concurrent reports race.

### 4.3 Named sessions and remote (0.7.5, not re-measured)

```bash
herdr --session <name>              # use or create a named persistent session
herdr session attach <name>
herdr session list | stop | delete
herdr --remote <ssh-target> [--session <name>] [--remote-keybindings local|server]
```

With `--remote`, agents run remotely and survive a local disconnect. `--handoff` corresponds to the `live_handoff` capability in `ping`. `--no-session` is gone on 0.9.0 (contract §1). The 0.9.1 `--machine` forwarding and `herdr machine` profiles are in contract §1 and §10. `--machine` is a house deny.

### 4.4 Files (0.7.5 paths, not re-measured)

```
~/.config/herdr/config.toml                          config (HERDR_CONFIG_PATH overrides)
~/.config/herdr/herdr.sock                           API socket
~/.config/herdr/herdr.log                            plus herdr-client.log, herdr-server.log
~/.local/state/herdr/agent-detection/remote/*.toml   fetched detection manifests
~/.local/state/herdr/agent-detection/status.toml     manifest fetch status
```

`herdr config check` validates the config. `server reload-config` and `server update-agent-manifests` are house denies (SKILL.md, ops/hot-path.md).

## 5. Triage for a run that looks stuck

Cheapest check first. For a script's error code, the branch is in recipes (b). This list is for when you are looking at a pane.

1. A wait on `idle` alone after the worker finished. An unfocused finished pane is `done` (contract §3). Pass all three `--until` values, or wait on the file.
2. The wait returned but the pane still shows work. Background work is invisible to detection (§2.2, contract §5). Wait on the report file.
3. `blocked`. This is a human-facing dialog, not an error (SKILL.md, ops/hot-path.md).
4. Detection looks wrong. Run `agent explain`, then `pane read --source detection` (§2.3). Evidence unrelated to the screen means the manifest and the agent version do not match. Updating manifests is an owner action.
5. `agent_not_found`. The target was addressed by kind, the name is unknown, or the tab is gone (§1.2).
6. `herdr status`: `compatible` / `endpoint_compatible` (§4.1). `pin_check.py` covers this.
7. An exit code that looks wrong. Something was piped (§3.1). For `agent start` / `agent prompt`, also read stderr.
8. `herdr pane process-info --pane <id>` is the ground truth beneath detection. Match on `name` / `argv0` (contract §2). If the agent is not there, stop debugging state.
9. `agent prompt` exit 0 and nothing happened. Exit 0 is not delivery (contract §6). `deliver.py` checks delivery.
10. You need a finished turn's text and there is no file. Try `agent read --source recent --lines 400` on the idle pane (contract §4). As a last resort, read the vendor transcript by its named path: `~/.grok/sessions/<url-encoded-cwd>/<session-id>/chat_history.jsonl`, or `~/.claude/projects/<dash-encoded-cwd>/<session-uuid>.jsonl` via `agent_session.value` (0.7.5 layout). Never glob `~/.grok`, because it holds `auth.json`. Never use a transcript as a completion signal.

## 6. Corrections to the conceptual model

The manual was commissioned from an outside architectural brief. These are the errors a model makes when it reasons from herdr's name and shape instead of its schema:

- "Wait until done." `done` is the server's unseen-idle overlay, not "task finished". Background work can end a turn early, and `--until idle` alone hangs on an unfocused pane (contract §3, §5).
- "start / prompt / wait / read / stop." There is no stop (§3.1).
- "Lifecycle integration gives better state." For Claude and Codex the integration reports session identity only, and state is entirely screen-scraped. The statement is true only for OpenCode (§2.3).
- Addressing by agent kind. Agents are addressed by pane ID or assigned name, never by kind (§1.2).
- About 14 methods. The surface is about a hundred, a third of them socket-only (§3.2).
- `blocked` as a general heuristic. It is a per-agent rule ranked by priority (§2.2).

The brief got these right: the layering (orchestrator → herdr → PTY → CLI agent → repo), the two-scenario persistence model, and treating the existing CLI as the canonical agent implementation.

## 7. Open items

- Whether protocol 22 rejects unknown socket params (§3.2, `pane.split`).
- `layout.export` / `apply` round trip. This is the highest-value unmeasured item for multi-agent work.
- `plugin.*`, `agent.view.*`, `pane.graphics.*`, `popup.close`, `client.window_title.*`: known by name only. `pane.send_input` semantics are unmeasured.
- The no-match case: what a pane reports when no rule fires. This decides whether an unrecognised screen is safe to dispatch into.
- Detection under load and in small panes.
- Whether the current claude/codex hook versions (v9/v8) still report identity only (§2.3).
- The lost prompt after `start`: unreproduced on 0.7.5 (18/18 grok, 5/5 claude delivered) and not seen on 0.9.0 (contract §6, n=3). Re-check on a cold first launch.

## 8. What this rests on

- 2026-08-17, herdr 0.7.5 / protocol 17 (Homebrew arm64), live server, three Claude panes, read-only: the object model, record shape, addressing, detection and manifests (19 manifests read, `agent explain`), hook source reads, the CLI surface (`-h` for all 12 groups against the parsed schema), the wire protocol and `ping`, and exit codes (taken with output redirected, never piped).
- 2026-09-01, same binary, grok 1.0.13 (manifest bundled 2026.07.16.2) and claude 2.1.252 (manifest remote 2026.08.29.1), isolated workspace since closed: queue-vs-interrupt, grok background-work detection, and socket `agent.start` returning before `interactive_ready`.
- 2026-09-03, protocol 17 socket: `pane.split` with `pane_id` split the focused pane in another workspace. Retried with `target_pane_id`, it split the intended pane.
- 2026-09-09, herdr 0.9.0 / protocol 22 (`_dev/plan/herdr-api-skill/REPORT-0.9.0.md`): everything in `contract-0.9.0.md`, which supersedes the 0.7.5 rows on `done`, alt-screen reads, `--no-session`, tab close timing, delivery and method counts.

Codex was never measured as a spawned kind on 0.7.5. For codex in a pane on 0.9.0, see contract §9.

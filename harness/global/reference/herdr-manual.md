# Herdr operating manual

Read this before wiring an orchestrator on top of herdr, before waiting on an agent state, and before reading a stuck wait as a herdr failure. The common failure here is not herdr losing an agent: it is an orchestrator waiting on the wrong state, or treating a successful wait as task completion, or trusting a conceptual description of the API over the API.

Everything measured here was taken against `herdr 0.7.5` (Homebrew, Apache-2.0, arm64) speaking protocol 17, against a live server on mac-main. The object-model, detection, and CLI-surface rows are 2026-08-17. Spawn-race, turn-end, prompt-delivery, and report-channel rows in §4.1 and §4.9–§4.11 were taken 2026-09-01 on the same binary and protocol, by actually starting grok 1.0.13 (manifest bundled 2026.07.16.2) and claude 2.1.252 (manifest remote 2026.08.29.1). They supersede the 2026-08-17 claim that `done` is never emitted. Homebrew's formula was already on 0.8.0 at the 2026-08-17 measurement and this machine had not been upgraded, so treat every constant below as a 0.7.5 figure and re-measure after the upgrade. The socket `pane.split` row (§4.12) is 2026-09-03, same server. §8 records what each claim rests on.

Written against a conceptual brief that described herdr from the outside; §7 lists where that brief was wrong, because those are the errors a model reproduces when reasoning from herdr's name and shape instead of its schema.

2026-09-09: re-measured on `herdr 0.9.0` / protocol 22 by `_dev/plan/herdr-api-skill/REPORT-0.9.0.md`; the current constants live in `skills/herdr-ops/reference/contract-0.9.0.md` and win over this document where they differ. What moved: `done` persists until focus (§4.1 here matches it at turn end and the 0.7.5 `REPORT.md` read it as a turn-end flash); `agent read --source recent --lines 400` recovers a finished grok turn when idle (§4.11 says it cannot); `tab close` under an in-flight wait returns in ~0.5 s; `--no-session` is gone; `agent prompt --wait` now requires an observed working/blocked and is still not completion.

2026-09-25: stable 0.9.1 is published (protocol 22, endpoint generation 1). This machine is still 0.9.0. The contract records the tagged vendor-skill hash and two house denies (`herdr --machine`, `pane split`). The pin stays on 0.9.0 until `skills/herdr-ops/reference/recipes.md` (c).

| § | Holds |
|---|---|
| 0 | Operator card. The whole hot path, if you are wiring now |
| 1 | The object model: IDs, addressing, how a pane becomes an agent |
| 2 | State detection - the actual mechanism, and what it cannot see |
| 3 | The control surface: CLI, socket API, and the 31-method gap between them |
| 4 | Wiring traps |
| 5 | Persistence, sessions, remote |
| 6 | Triage for a run that looks stuck |
| 7 | Corrections to the conceptual model |
| 8 | What the measurements rest on |
| 9 | Open items |

---

## 0. Operator card

If you are wiring an orchestrator now, this is the whole hot path.

```bash
# discover
herdr agent list                       # JSON: every agent pane, its state, its session id
herdr pane current                     # the pane you are running inside

# drive one agent
herdr agent prompt <pane_id> 'text'
herdr agent wait   <pane_id> --until working --timeout 15000          # delivery, not completion
herdr agent wait   <pane_id> --until idle --until blocked --until done --timeout 900000
# completion is the report file named in the brief, not this wait and not agent read. §4.11
herdr agent read   <pane_id> --source recent --lines 200              # current PTY frame, not a transcript
herdr agent explain <pane_id>          # why herdr thinks it is in that state
```

- Wait with `--until idle --until blocked --until done`. `done` is not inert: at turn end, `agent get` reports `done` while `agent explain` still names an idle rule. `wait` matches `get`, not `explain`, so `--until idle` alone times out after successful work. `blocked` is a human-facing prompt, not an error. Measured in §4.1.
- `idle`/`done` is not "the worker finished the task". Grok can sit in either while a background command or Task panel is still running. After the wait returns, hold ~3 s and re-read the pane; if status went back to `working`, wait again. §4.1.
- The pane is not a report channel. Name an absolute path in the brief; the worker writes it atomically (same-directory temp, then `os.replace`); the orchestrator waits on that file and reads the disk. `agent read` / `pane read` return the current PTY frame. On grok that frame is an alt-screen: `scroll.max_offset_from_bottom` stays 0, `--lines` cannot reach a finished turn, and `--source scrollback` is not a valid value. §4.11.
- Pin the agent at `agent start`, after `--`: `herdr agent start NAME --kind KIND --pane ID --timeout 120000 -- -m "$MODEL" --effort high`. The model id is the caller's. A bare start passes no `-m`/`--effort`; a grok CLI then takes host `~/.grok/config.toml` (`default_reasoning_effort` is a host setting, not a herdr default — on this machine it was `high` when read 2026-09-09). CLI contract: `herdr agent start <name> --kind KIND --pane ID [--timeout MS] [-- <agent-args...>]` (§3.1). `herdr-ops` `scripts/spawn.py` takes that id as `--model` and builds the argv in `scripts/flags.py`. §4.9.
- `pane split` / `tab create` return a `pane_id` before the pane is an available shell. Immediate `agent start` is exit 1 `agent_pane_busy` ("not an available shell") - the same code as a pane that already has an agent. Retry that code a handful of times (250 ms was 4/4; 0 ms was 0/6) and stop if `process-info` already shows the agent. §4.9.
- Over the socket, `pane.split` addresses the pane to split as `target_pane_id`, not `pane_id`. An unknown field is dropped silently and the split lands on the *focused* pane, which may be in another workspace and another repo; the result is exit-0 `pane_info` for the wrong place. Check `workspace_id` in the result before starting anything in it. §4.12.
- `agent prompt` exit 0 is not delivery. The result is the current `agent_info`, often still `idle`. Confirm with `wait --until working` or a pane read. §4.10.
- Over the socket, `agent.start` returns at once with `launch_pending: true` - it does not do the CLI's ~3 s wait for `interactive_ready`. Prompting straight after is `agent_not_ready`. Poll `agent.get` for `interactive_ready`, or re-prompt after a short `wait --until working` timeout. §4.10.
- A fan-out worker goes `done`/`idle` while its subagents run (`7 subagents still running` in the frame, no file). That is trap B again, not a failure: wait on the tmp-then-renamed report file. The worker resumed `working` when they returned (one run; a prompt had been sent meanwhile, so unprompted resume is not isolated). §4.1.
- Addressing is by `pane_id` (`w7G:p1`) or by a name you assigned with `herdr agent rename`. Not by agent kind - `herdr agent get claude` returns `agent_not_found` when three Claude panes are running. §1.2.
- An agent inside a pane addresses itself from its environment: `HERDR_PANE_ID`, `HERDR_WORKSPACE_ID`, `HERDR_TAB_ID`, `HERDR_SOCKET_PATH`, `HERDR_ENV=1`. This is how a herdr-hosted agent finds itself without guessing. §1.3.
- Exit codes are meaningful and worth branching on: `0` success, `1` API-level error (JSON `{"error":{"code":…}}` on stdout; `agent start` `agent_pane_busy` was also observed on stderr with empty stdout), `2` usage error. A timed-out wait is exit 1 with `code: "timeout"`. `agent prompt` exit 0 is not delivery (§4.10).
- `--help` on a leaf command works; discovering flags without it does not. Running a leaf with no arguments prints its usage line and exits 2 - that is the fastest contract lookup: `herdr pane split` alone prints every flag it takes.
- The socket API is the real surface and it is larger than the CLI: 89 methods in the bundled schema, 31 of them with no CLI subcommand at all - including the entire `plugin.*` surface (11), all of `events.*` (2), and all of `layout.*` (3). If you need event subscription or layout export, you are writing a socket client, not shelling out. §3.2.
- The wire protocol is newline-delimited JSON over a Unix socket at `$HERDR_SOCKET_PATH`. `params` is required on every request, including `ping`. Omitting it is `invalid_request`, not a default. §3.3.
- Get the contract from the binary, not from memory: `herdr api schema --output schema.json` writes the full 248 KB JSON Schema for protocol 17. It is authoritative but not complete - the server accepts one method the schema omits. §4.5.
- Detection is screen-scraping, priority-ordered, per-agent, and shipped as remotely-updated TOML manifests - 19 agents, 98 rules on this machine. `herdr agent explain <pane>` names the winning rule and quotes the evidence. Read it before disbelieving a state. §2.
- An installed integration does not mean event-driven state. The Claude and Codex integrations report *session identity only* - they never call `pane.report_agent`. For those agents 100% of state comes from screen-scraping. OpenCode's plugin does report state. §2.3. This is the brief's biggest error and the most load-bearing correction in this document.
- Herdr does not stop agents. There is no `agent.stop` among the 89 methods. You close the pane or send keys. §4.4.


---

## 1. The object model

### 1.1 Hierarchy and ID grammar

```
workspace  →  tab  →  pane  →  (optionally) agent
```

IDs are composite and self-describing, which makes them parseable and makes a malformed one obvious:

| Object | Form | Example |
|---|---|---|
| workspace | `w<id>` | `w7G` |
| tab | `<workspace>:t<n>` | `w7G:t1` |
| pane | `<workspace>:p<n>` | `w7G:p1` |
| terminal | `term_<hex>` | `term_6593586ca32e28a` |

A pane ID carries its workspace but not its tab; ask `pane get` for the tab.

An agent is not a separate object with its own ID. It is a pane that herdr has recognised, and it is addressed by the pane's ID. `agent list` and `pane list` return the same records; `pane list` adds `scroll`, `agent list` filters to recognised panes.

### 1.2 Addressing, and the trap in it

Targets resolve as pane IDs or as names assigned via `herdr agent rename <target> <name>`. Agent *kind* is not an address:

```
$ herdr agent get claude
{"error":{"code":"agent_not_found","message":"agent target claude not found"}}
```

Measured with three live Claude panes. For stable handles: spawn, `agent rename`, then address by name.

### 1.3 Self-addressing from inside a pane

Every process herdr launches gets five environment variables:

```
HERDR_ENV=1
HERDR_PANE_ID=w7G:p1
HERDR_TAB_ID=w7G:t1
HERDR_WORKSPACE_ID=w7G
HERDR_SOCKET_PATH=~/.config/herdr/herdr.sock
```

`HERDR_ENV=1` is the guard the shipped integrations test first. A hook that runs outside herdr sees none of these and must no-op, as the shipped hooks do.

### 1.4 The record you get back

`agent list` per record, measured:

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
  "terminal_title": "◐ Herdrマニュアル作成",
  "terminal_title_stripped": "Herdrマニュアル作成",
  "focused": false, "revision": 21, "state_change_seq": 6561
}
```

Four fields carry more than they look like:

- `agent_session.value` is the agent's own session id (for Claude Code, the session UUID - verified against this pane's own). It is what makes resume real (§5.2). `kind` is `id` or `path`; `source` names the reporter.
- `cwd` vs `foreground_cwd`: route work by `cwd`. `foreground_cwd` follows child processes (above, a language server's install tree) and is diagnostic only.
- `terminal_title` carries the spinner glyph the top-priority rules match on (§2.2); `_stripped` is for display.
- `revision` and `state_change_seq` are monotonic, the latter global. Compare `state_change_seq` between polls instead of diffing records.

---

## 2. State detection - the actual mechanism

### 2.1 Two enums, and only one of them is complete

Two status types:

| Type | Values | Used by |
|---|---|---|
| `AgentStatus` | `idle`, `working`, `blocked`, `done`, `unknown` | `agent.wait`, `agent.prompt --until`, every status field |
| `PaneAgentState` | `idle`, `working`, `blocked`, `unknown` | `pane.report_agent` - what an integration is *allowed to report* |

No integration can report `done` and no manifest rule produces it (19 manifests, 0 rules; grok bundled 2026.07.16.2 has 14 rules), yet the engine writes it onto `agent_status` at turn end: `get` says `done`, `explain` still names an idle rule. `wait` matches `get`. §4.1.

### 2.2 Rule manifests

Detection is a priority-ordered rule engine over regions of the terminal buffer, configured per agent in TOML. On this machine, 19 manifests are active; 18 were fetched remotely into `~/.local/state/herdr/agent-detection/remote/`, and `grok`'s is served from the bundled copy because the cached remote one was older:

```
ignored remote manifest .../remote/grok.toml because cached version
2026.07.16.1 is older than bundled 2026.07.16.2
```

Manifests update independently of the binary (`herdr server update-agent-manifests`), so detection can change under a pinned herdr; record the manifest version with every measurement. Rule counts: `claude` 12, `grok` 14 (13 on the ignored remote), `hermes` 9, `codex` 8, `devin` 7, down to `pi` 1 - a low count is less coverage, not simplicity. Grok's extra rule, `background_work_chip_working` at 1170, does not match Grok 1.0.13's chip (§4.1).

A rule reads:

```toml
[[rules]]
id = "osc_title_working"
state = "working"
priority = 1100
region = "osc_title"
visible_working = true
regex = ['^[\x{2800}-\x{28FF}\x{25D0}-\x{25D3}] ']
```

Regions in use, by frequency: `whole_recent` 43, `bottom_non_empty_lines(N)` 32, `osc_title` 14, `osc_progress` 3, `after_last_prompt_marker` 2, `after_last_horizontal_rule` 2, `prompt_box_body` 1, `top_non_empty_lines(20)` 1. Matchers: `contains`, `any`, `line_regex`, `regex`, `not`, `all`; `skip_state_update` lets a rule claim a screen (transcript viewer, model picker) without changing state. A top-level `min_engine_version` (2 on all 19) is a manifest-level compatibility floor.

The claude manifest's full ladder, by priority:

| Priority | Rule | State |
|---|---|---|
| 1100 | `osc_title_working` | working |
| 1000 | `transcript_viewer` | unknown *(skip)* |
| 980 | `live_blocked_form`, `dynamic_workflow_prompt` | blocked |
| 975 | `btw_overlay_working` | working |
| 950 | `live_prompt_box` | idle |
| 900 | `model_picker_menu` | unknown *(skip)* |
| 850 | `bash_permission_prompt` | blocked |
| 840 | `generic_permission_prompt` | blocked |
| 300 | `legacy_no_prompt_blocker` | blocked |
| 250 | `osc_title_idle`, `osc_progress_idle` | idle |

`blocked` at 980 outranks `idle` at 950: a confirmation dialog beats a ready-looking prompt box. There is no catch-all - even the 250 floor is a positive match (`osc_title_idle` on `^\x{2733} `, Claude's ✳ idle glyph; corroborated on a live pane). What a pane reports when nothing matches is unmeasured (§9).

### 2.3 Where state actually comes from - the correction that matters

Read from the shipped integrations:

| Integration | Installed here | Calls `pane.report_agent` (state)? | Calls `pane.report_agent_session` (identity)? |
|---|---|---|---|
| claude | yes, v7 | no | yes |
| codex | yes, v6 | no | yes |
| opencode | yes, v9 | yes | yes |

The Claude hook (`~/.claude/hooks/herdr-agent-state.sh`, 101 lines) sends only `pane.report_agent_session`. For Claude Code all state is screen-scraped; the integration exists for resume. `agent explain` on this pane:

```
agent: claude
state: working
manifest: remote:.../claude.toml 2026.08.13.1
rule: osc_title_working (region=osc_title priority=1100)
evidence: "◐ Herdrマニュアル作成"
```

`◐` (U+25D0) is the Claude ≥2.1.228 busy spinner; ≤2.1.227 used Braille. State is a rendering artifact: an upstream UI change moves your workers' observable state with no change to herdr, and the manifest pins behaviour to agent point releases. `herdr pane read --source detection` shows the buffer the rules saw; with `agent explain` that is the whole debugging loop (§4.6).

---

## 3. The control surface

### 3.1 CLI

Command groups: `agent`, `pane`, `tab`, `workspace`, `worktree`, `session`, `integration`, `config`, `channel`, `notification`, `server`, `api`.

Output is one JSON object on stdout: `{"id":"cli:<group>:<verb>","result":{…}}` or `{"id":…,"error":{"code":…,"message":…}}`.

Contracts that matter, from the binary:

```
herdr agent wait   <target> [--until STATUS]... [--timeout MS]
herdr agent prompt <target> <text> [--wait] [--until STATUS]... [--timeout MS]
herdr agent read   <target> [--source visible|recent|recent-unwrapped] [--lines N]
                            [--format text|ansi]   # current PTY frame, not a transcript; §4.11 [--ansi]
herdr agent start  <name> --kind KIND --pane ID [--timeout MS] [-- <agent-args...>]
herdr agent explain <target> [--json]
herdr agent send-keys <target> <key> [key ...]
herdr agent attach <target> [--takeover]

herdr pane split <pane_id>|--pane ID|--current --direction right|down
                 [--ratio FLOAT] [--cwd PATH] [--env KEY=VALUE] [--focus|--no-focus]
herdr pane read  <pane_id> [--source …] [--lines N] [--format text|ansi]
herdr pane wait-output <pane_id> (--match TEXT | --regex PATTERN)
                 [--source …] [--lines N] [--timeout MS] [--raw]
herdr pane run   <pane_id> <command>
herdr pane send-text <pane_id> <text>
herdr pane report-agent <pane_id> --source ID --agent LABEL
                 --state idle|working|blocked|unknown [--message TEXT] [--seq N]
                 [--agent-session-id ID] [--agent-session-path PATH]
```

`--until` is repeatable and returns on whichever comes first. Omit `done` and a grok/claude turn-end hangs the waiter (§4.1).

`agent start --kind` accepts manifest ids: `claude`, `codex`, `opencode`, `pi`, `gemini`, `cursor`, `grok`, `hermes`, `amp`, `droid` confirmed; `aider` rejected. Kind is validated before the pane, so probe with an invalid pane. `--timeout` is bounded 3000 < ms ≤ 300000.

Installable integrations (14: `pi`, `omp`, `claude`, `codex`, `copilot`, `devin`, `droid`, `kimi`, `opencode`, `kilo`, `hermes`, `qodercli`, `cursor`, `mastracode`) and the 19 detection manifests are different sets - `grok`, `gemini`, `amp`, `agy`, `kiro`, `maki`, `cline` detect without an integration; `omp`/`mastracode` the reverse.

### 3.2 Socket API, and the gap

The bundled schema declares 89 methods for protocol 17. 31 have no CLI subcommand:

| Group | Missing from CLI |
|---|---|
| `plugin` (11) | `link`, `list`, `unlink`, `enable`, `disable`, `action.list`, `action.invoke`, `log.list`, `pane.open`, `pane.focus`, `pane.close` |
| `pane` (6) | `focus`, `send_input`, `graphics.set`, `graphics.clear`, `graphics.info`, `clear_agent_authority` |
| `layout` (3) | `export`, `apply`, `set_split_ratio` |
| `events` (2) | `subscribe`, `wait` |
| `agent` (2) | `view.set`, `view.clear` |
| `client` (2) | `window_title.set`, `window_title.clear` |
| others (5) | `ping`, `popup.close`, `server.live_handoff`, `tab.move`, `workspace.move` |

Three matter to an orchestrator: `events.subscribe` / `events.wait` (the push model is socket-only; 25 event kinds; `pane_output_changed` carries no text, and nothing in the 89 methods returns a turn), `layout.export` / `layout.apply` (a recursive `LayoutNode` - one call instead of a sequence of splits), and `plugin.*` (11 methods, no CLI, unexplored; §9).

### 3.3 The wire protocol

Newline-delimited JSON over a `AF_UNIX`/`SOCK_STREAM` socket at `$HERDR_SOCKET_PATH`. Request: `{"id": <string>, "method": <string>, "params": <object>}`. Both `id` and `params` are required - measured:

```json
{"id":"","error":{"code":"invalid_request",
 "message":"invalid request: missing field `params` at line 1 column 30"}}
```

That was `ping` with no params. A well-formed `ping` returns the handshake to gate a client on:

```json
{"id":"p","result":{"type":"pong","version":"0.7.5","protocol":17,
 "capabilities":{"live_handoff":true,"detached_server_daemon":true}}}
```

A malformed request comes back with `"id":""`, so a response router needs a fallback. An unknown-method error enumerates every accepted method - the cheapest surface probe, and how §4.5 was found.

---

## 4. Wiring traps

### 4.1 The wait vocabulary - `done` is emitted, `idle` is not completion

The status enum validates all five values:

```
$ herdr agent wait w7G:p1 --until bogus
invalid agent status: bogus (expected idle, working, blocked, done, or unknown)
exit=2
```

Two traps sit on `done`, pointing opposite ways.

**Trap A - `wait` matches `get`, not `explain`.** At turn end grok and claude report `done` on `get` while `explain` still names an idle rule. 2026-09-01, three-`sleep` tasks that did finish (grok 2, claude 1):

```
grok  t=56.7s  get=done   explain=idle  rule=osc_title_idle
                       evidence="Sequential Echo Sleep Probe Commands - grok"
claude t=21.5s  get=done   explain=idle  rule=live_prompt_box  evidence="❯\n"
```

`wait --until done` returned exit 0 at that instant; `wait --until idle` (with or without `blocked`) never returned and was killed with the pane. Same on a live worker: `wait --until done` 10 ms, `wait --until idle --timeout 2000` timeout. The 2026-08-17 row "`done` is inert" was a 3 s wait against a pane that was not finishing; withdrawn. `--until idle` alone hangs after successful work, plausibly. Include `done`:

```
herdr agent wait "$T" --until idle --until blocked --until done --timeout 900000
```

**Trap B - neither `idle` nor `done` means the task is finished.** Grok clears its OSC busy signals while background work runs. The rule meant to catch that, `background_work_chip_working` (1170, regex `[⋅:⸬⁙.·]\s+[1-9][0-9]*\s+│` on `top_non_empty_lines(1)`), does not match Grok 1.0.13's chrome `◆ 1 │ 129K / 500K`, so `osc_title_idle` (1100) wins on a spinner-less title even with `◎ 1 command still running` and a `⁙ Task` panel in the buffer. Measured live: `get` flipped `done` → `idle` with the command still running; `wait --until idle` exit 0 in 10 ms. It succeeds wrongly - worse than trap A. A clean task with no background work does not flicker (`working` ~55 s, then `done` once).

Subagent form, 2026-09-01: a grok fan-out worker (`w8S:p3`) dispatched 7 subagents and its turn ended - `done` +94 s, `idle` +115 s, `explain` `osc_title_idle` - with the frame still showing `▾ Subagents 7` all Running/Waiting and the footer `7 subagents still running · send a message to interrupt`. No file yet. When the subagents returned (~6 min) the worker went `working` again and wrote the file by the §4.11 path. A prompt sent meanwhile did not interrupt the subagents (n=1); whether the resume needs one was not isolated. Do not add turn-holding language to briefs on this row - the tmp-then-renamed file is the completion signal, and the panel text is the only evidence `wait` cannot see.

No event means "the task is done"; `pane.agent_status_changed` reports the same field `wait` sees. Completion is a file the worker was asked to write (§4.11). Copy-paste: wait for a terminal-looking state, hold it, then read the pane.

```bash
# $T is pane id or assigned name
herdr agent prompt "$T" "$PROMPT"
while true; do
  herdr agent wait "$T" --until idle --until blocked --until done --timeout 900000
  st=$(herdr agent get "$T" | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["agent"]["agent_status"])')
  [ "$st" = blocked ] && break          # human; do not eat this
  held=1
  for _ in 1 2 3 4 5 6; do              # ~3 s hold
    sleep 0.5
    st=$(herdr agent get "$T" | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["agent"]["agent_status"])')
    [ "$st" = working ] && { held=0; break; }
    [ "$st" = blocked ] && { held=1; break; }
  done
  [ "$held" = 1 ] && break
done
herdr agent read "$T" --source recent --lines 40   # diagnostic only: grok "command still running" / Task
# the answer is not in this read. Wait on the report file named in the brief. §4.11
```

The 3 s hold is the interval that, on the three controlled runs, already had the completion token on screen. Detection was correct in every flicker caught; the failure is using the state as a completion signal.

### 4.2 Subscriptions and events use different name forms

The same concept is spelled two ways in the same API:

| Context | Form | Example |
|---|---|---|
| `events.subscribe` → `subscriptions[].type` | dotted | `pane.agent_status_changed` |
| delivered event → `event`, and `events.wait` → `match_event.event` | underscored | `pane_agent_status_changed` |

Subscribe with the underscored form and the error is `missing field 'type'` - it reads as structural, not a spelling. Pane-scoped subscriptions also require `pane_id`.

### 4.3 Exit codes, and the pipe that eats them

```
0   success
1   API-level error   - JSON {"error":{"code":…}} on stdout; includes wait timeouts
2   usage error       - plain text on stderr; unknown command, bad flag, missing args
```

CLI-side validation errors are not always JSON - `pane read --source bogus`:

```
Error: Custom { kind: Other, error: "invalid read source: bogus" }
```

Handle both. And `herdr … | head -1; echo $?` reports `head`'s status - every exit code here was taken with output redirected, not piped.

### 4.4 There is no `agent.stop`

Agent-scoped methods: `list, get, read, explain, send_keys, rename, view.set, view.clear, focus, start, prompt, wait`. To end a worker: `pane.close` (discards the session identity and resume, §5.2), or `agent send-keys <target> C-c` / the agent's quit sequence to keep the pane.


The schema's request union has 89 variants. The server's own method enumeration lists 90. The extra one is `pane.graphics.stream`, and it is live - sending it reaches parameter validation:

```json
{"id":"","error":{"code":"invalid_request",
 "message":"invalid request: missing field `pane_id` …"}}
```

Generate clients from the schema; probe with a bad method for the true list.


`ReadSource` in the schema is `visible`, `recent`, `recent_unwrapped`, `detection` - but every CLI usage string advertises only the first three. `detection` works:

```
$ herdr pane read w7G:p1 --source detection --lines 3
exit=0
```

It is the buffer the engine saw; `visible` is not the same view. CLI spells `recent-unwrapped`, schema `recent_unwrapped` (the §4.2 slippage in a third form).

### 4.7 Sending text is not sending a prompt

`pane send-text` writes literal text to the PTY; `agent prompt` submits through the agent's input model. Use `agent prompt` on agents, `send-text`/`pane run` on shells. `pane.send_input` is a CLI-less third path, unmeasured (§9).

Prompting a `working` agent does not interrupt it. grok 1.0.13 (2/2): `#1`/`#2` stack under `Queued · Enter to send now`; `agent send-keys <target> Enter` flushes mid-run. claude 2.1.252 (1/1): no queue chrome, text sits in the `❯` box until Enter. Enter against a grok already `done` (1/1) started a fresh turn; still a race at the instant a turn ends, so `get` first and send Enter only when the `Queued` marker is visible.

### 4.8 Worktree commands are context-sensitive

```
$ herdr worktree list
{"error":{"code":"not_git_worktree",
 "message":"Herdr worktree actions require a workspace inside a Git work tree"}}
```

Every `worktree` verb, including `list`, fails when the *workspace's* cwd is outside a Git work tree - not your shell's.

### 4.9 `pane split` / `tab create` return before the pane is an available shell

`pane.split` exit 0 hands back a full `pane_info` with a new `pane_id`. That is not "a shell is running in it". Immediate `agent start` against that id:

```
{"error":{"code":"agent_pane_busy",
 "message":"agent target pane w8K:pN is not an available shell"}}
exit=1   in 7-10 ms, JSON on stderr (stdout may be empty)
```

The pane is empty; zsh is still inside `path_helper` / `brew shellenv`. `shell_pid` is present at ~11 ms and is not the gate; `zsh`-only foreground at 135 ms was still busy. grok `agent start` after `pane split --no-focus`:

| delay after split | success | foreground at the attempt |
|---|---|---|
| 0 ms | 0/6 (plus a separate 0/8) | `path_helper`+`zsh` |
| 50 ms | 1/6 | mostly `bash`+`zsh`; one success |
| 100 ms | 3/6 | mix of `bash`+`zsh` and `zsh` |
| 250 ms | 4/4 | `zsh` |
| 500 ms | 4/4 | `zsh` |
| 1000 ms | 4/4 | `zsh` |

Retrying 40 ms apart: 6/6 on attempt 3-4 (~75-135 ms), then `start` blocks ~3.0 s. `tab create --no-focus` is the same race (0/4 immediate). An occupied pane returns the identical error; only `process-info` tells them apart (`path_helper`/`bash`/`zsh` = not ready, `grok-1.0.13-mac`/`claude` = occupied). No event signals "shell available". Retry on `agent_pane_busy`:

```bash
# after pane split / tab create returned $PID
for i in 1 2 3 4 5 6 7 8; do
  herdr agent start "$NAME" --kind "$KIND" --pane "$PID" --timeout 120000 -- -m "$MODEL" --effort high
  ex=$?
  [ $ex -eq 0 ] && break
  # agent_pane_busy is on stderr; occupied vs not-ready look the same
  fg=$(herdr pane process-info --pane "$PID")
  echo "$fg" | grep -q 'grok\|claude\|codex' && { echo occupied; break; }
  sleep 0.1
done
```

**Pin passthrough.** The `-- -m "$MODEL" --effort high` after `agent start` is not decoration. Args after `--` are the agent's argv, and `$MODEL` is the id the dispatch chose. A bare start (`herdr agent start NAME --kind grok --pane ID`) launches whatever that CLI's host config says, and a host-config move changes the model or effort of every unpinned pane without the dispatch saying so (same defect CR-DSP-01 / `t-def-dispatch-pin` closes for `grok -p`). Do not write "inherits xhigh": that was a host setting, not a herdr default. Read the named file `~/.grok/config.toml` key `default_reasoning_effort` if you need the current host value; do not glob the directory.


### 4.10 `agent start` waits for `interactive_ready`; `agent prompt` exit 0 is not delivery

During CLI `agent start` (~250-320 ms in, 6/6 grok): `agent_status=idle`, `launch_pending=true`, no `interactive_ready`. `agent prompt` then is exit 1 `agent_not_ready` ("is not an active named agent"). `start` returns ~3030 ms later with `interactive_ready=true`. `idle` appears earlier and is not enough; no event tracks `interactive_ready`.

After CLI `start` returns, immediate `agent prompt` delivered 18/18 on grok (0-5000 ms delays, incl. 4/4 at ~534 chars) and 5/5 on claude. The earlier lost-prompt-after-`start` did not reproduce on grok 1.0.13 / herdr 0.7.5.

**`agent prompt` exit 0 is not an ack.** All 18 delivered prompts returned a full `agent_info` with `agent_status=idle` - the same shape as an undelivered one. Delivery is confirmed only by `wait --until working` (short timeout) or a pane read; on timeout, re-prompt. Do not branch on prompt's exit code.

**Over the socket, `agent.start` does not wait.** The ~3 s block is CLI behaviour: a socket `agent.start` returned at once with `agent_status: "unknown"`, `launch_pending: true`, no `interactive_ready` (2026-09-01, `tab.create` → `agent.start`, 1/1), and an immediate `agent.prompt` was `agent_not_ready`. A socket client must do the CLI's waiting: poll `agent.get` for `interactive_ready`, or re-prompt after the `wait --until working` timeout (prompt +0 s → `agent_not_ready`; wait 15 s → timeout; re-prompt → `working` 2 s later).

### 4.11 The pane is not a report channel

`agent read` / `pane read` return the current PTY frame, not a transcript, and no method returns a finished turn's text. `ReadSource` is `visible`, `recent`, `recent_unwrapped`, `detection`; `--source scrollback` is exit 1 `invalid read source`. `--lines N` cannot reach past `pane.scroll.max_offset_from_bottom`; `scrollback_limit_bytes` (10 MB) and `pane_history` are not the bound.

**Cause.** Grok 1.0.13 draws an alt-screen: every grok pane sampled had `max_offset_from_bottom: 0`, and after a turn the TUI keeps a `Worked for Xs` footer plus whatever of the last message fits the viewport. All four sources at `--lines 400` return that frame. Live worker `axi-fix` (w8J:p7, 4 rows): ~4 lines ending `Worked for 9m24s`, while `~/.grok/sessions/…/chat_history.jsonl` still held the 4305-char message. Probe `probe-grok-rpt`: after a split narrowed the pane, `PROBE_LINE_01..23` vanished from every source; the file it had written kept all 40. Claude 2.1.252 is different - `max_offset` grew to 47 and `recent --lines 400` recovered all 40 (`visible` 33/40) - so the loss is grok-specific, but a small Claude pane still loses the head of a turn.

`pane.output_changed` carries no text, `session.snapshot` is layout, and the vendor transcripts on disk (`~/.grok/sessions/<url-encoded-cwd>/<session-id>/chat_history.jsonl`; `~/.claude/projects/<dash-encoded-cwd>/<session-uuid>.jsonl`, joined from `agent_session.value`) are recoverable by named path - never glob `~/.grok`, it holds `auth.json` - but an orchestrator should not parse them to learn that a brief finished.

**Protocol.** The brief names an absolute report path. The worker's last act is an atomic write: full bytes to `REPORT.tmp` in the *same directory*, then `os.replace(tmp, REPORT)`. Never append to or incrementally write `REPORT`; the orchestrator never opens the `.tmp`. `REPORT` existing *is* the completion signal.

Copy-paste, given `$T` (pane id or assigned name) and `$REPORT` (absolute path named in the brief):

```bash
herdr agent prompt "$T" "$PROMPT"
herdr agent wait "$T" --until working --timeout 15000 || exit 1   # delivery, §4.10

# wait on the file. idle/done is not "the report is ready".
python3 - "$T" "$REPORT" <<'PY'
import json, os, subprocess, sys, time
target, report = sys.argv[1], sys.argv[2]
deadline = time.time() + 900
while time.time() < deadline:
    if os.path.isfile(report):
        sys.exit(0)
    info = json.loads(subprocess.check_output(["herdr","agent","get",target]))
    st = info["result"]["agent"]["agent_status"]
    if st == "blocked":
        sys.exit(2)   # human; do not eat this
    pane = info["result"]["agent"]["pane_id"]
    pi = subprocess.check_output(["herdr","pane","process-info","--pane",pane], text=True)
    if "grok" not in pi and "claude" not in pi and "codex" not in pi:
        sys.exit(3)   # process gone, file never appeared
    time.sleep(0.5)
sys.exit(1)   # timeout, no file
PY
# exit 0: read $REPORT. exit 2: blocked. exit 3: died. exit 1: timeout.
```

How to tell the three "no file" states apart:

| File | Agent process | `agent_status` after a 3 s hold | Meaning |
|---|---|---|---|
| present | anything | anything | complete; read the file |
| absent | alive | `working` | still working |
| absent | alive | `idle` / `done` held | finished and wrote nothing (protocol violation) |
| absent | gone | n/a | died before writing |

The file protocol fixes the unreadable grok turn and the idle-as-completion trap. It does not fix undelivered prompts (§4.10: keep the `wait --until working` check and time out the file wait), the spawn race (§4.9), or a `blocked` agent (the loop exits 2). Demonstration 2026-09-01 (`w8P`, grok 1.0.13): prompt exit 0 at +0, `wait working` +2.0 s, file appeared +29.0 s while still `working`, `done` +31 s, `.tmp` gone, all 40 probe lines on disk; the pane later lost lines 01-23 after a split, the file did not. Claude sibling: file +9.7 s.


---

### 4.12 Socket `pane.split` drops an unknown target field and splits the focused pane

The socket param for the pane to split is `target_pane_id` (schema `PaneSplitParams`: `direction` required; `target_pane_id`, `workspace_id`, `cwd`, `env`, `focus`, `ratio` optional). The CLI's positional `<pane_id>` / `--pane` does not carry over as a field name. Measured 2026-09-03, protocol 17 over `$HERDR_SOCKET_PATH`:

```
{"method":"pane.split","params":{"pane_id":"w8S:p1","direction":"right"}}
→ {"result":{"type":"pane_info","pane":{"pane_id":"w8H:p5","workspace_id":"w8H",
   "cwd":"/Users/<me>/Projects/MSprimary", ...}}}
```

The caller was in `w8S:p1` (repo TDF). `pane_id` is not a field of `PaneSplitParams`, the server did not reject it, and the split was applied to the focused pane `w8H:p4` in a different workspace on a different repo. The result is a normal exit-0 `pane_info`; only its `workspace_id` / `cwd` say it is the wrong pane. Had `agent.start` followed without that check, the worker would have been launched into the owner's other project. The stray pane was removed with `pane.close {"pane_id":"w8H:p5"}` (that method's `PaneTarget` *does* use `pane_id`, which is the trap: the two pane methods name the pane differently). The same request with `target_pane_id` plus `workspace_id` and `cwd` split `w8S:p1` as intended (`w8S:p7`).

Two rules follow. Validate socket params against the schema's `$defs` for that method before the first call - `herdr api schema --output` works even when the CLI's protocol no longer matches the server, so the contract is always reachable. And treat a `pane_info` result as unverified until its `workspace_id` matches the workspace you meant; unknown-field tolerance means a typo degrades to "act on whatever is focused", which is the most harmful default for a multi-workspace machine. Same class as `--tools` on grok (an unrecognised token fails open, §grok-manual (skills/grok-ops/reference/grok-manual.md)): the surface accepts the request and silently changes its target.

## 5. Persistence, sessions, remote

### 5.1 Two different survival questions

Distinguish them, because they have different answers:

- Client detaches, server lives. Nothing happens to the work. The PTY and its child keep running; the agent keeps going. This is the ordinary case and it is free.
- Server stops. Running processes are gone. Herdr restores *structure* - workspaces, tabs, panes, layout, working directories - not process memory. It does not checkpoint Unix processes and does not claim to.

`herdr status` reports both halves and their compatibility:

```
client: version 0.7.5, channel stable, protocol 17
server: status running, version 0.7.5, protocol 17, compatible: yes
        socket ~/.config/herdr/herdr.sock
update: restart_needed: no
```

`compatible` is a protocol check; a client/server protocol split after an upgrade presents as everything hanging.

### 5.2 Session resume is the agent's, brokered by herdr

Structural restore plus agent-native resume, joined by `agent_session`: the Claude integration pushes `agent_session_id` and `agent_session_path` at session boundaries and herdr hands them back on restore. Closing a pane discards that identity (§4.4); an agent without an integration cannot resume after a server restart because herdr never learned its session id.

If you write a reporter, copy the hook's care: ignore subagent events (`agent_id` present → exit 0), refuse `SubagentStop` (Claude's recap emits it after the main turn stopped, reviving an idle pane), fail silently on any error, and send a monotonic `seq` (`time.time_ns()`) or concurrent reports race.

### 5.3 Named sessions and remote

```bash
herdr --session <name>              # use or create a named persistent session
herdr session attach <name>
herdr session list | stop | delete
herdr --remote <ssh-target> [--session <name>] [--remote-keybindings local|server]
```

`--remote` attaches over SSH; agents run remotely and survive local disconnect. `--handoff` is the `live_handoff` capability from the `ping` handshake. `--no-session` runs monolithically and gives up everything in §5.1.

### 5.4 Files

```
~/.config/herdr/config.toml                        config (HERDR_CONFIG_PATH overrides)
~/.config/herdr/herdr.sock                         API socket
~/.config/herdr/herdr.log                          plus herdr-client.log, herdr-server.log
~/.local/state/herdr/agent-detection/remote/*.toml  fetched detection manifests
~/.local/state/herdr/agent-detection/status.toml    manifest fetch status
```

`herdr config check` validates config.toml; `herdr server reload-config` reloads it in the running server without a restart.

---

## 6. Triage

Cheapest check first:

1. Waiting on `idle` alone after the worker finished? §4.1 trap A. `get` is `done`. Add `--until done`.
2. `wait` returned while the pane still shows work? §4.1 trap B. Read the pane for `command still running` / `subagents still running`; wait on the report file.
3. `blocked`? A permission prompt is `blocked`, not an error. Add `--until blocked`.
4. Detection wrong? `agent explain`, then `pane read --source detection`. Unrelated evidence = manifest/agent-version mismatch (§2.3); `herdr server update-agent-manifests`. Grok 1.0.13 vs bundled 2026.07.16.2 is a live one (§4.1).
5. `agent_not_found` = addressed by kind, or pane not recognised (§1.2). `agent_pane_busy` = new pane or occupied one; `process-info` tells them apart (§4.9).
6. `herdr status` → `compatible` (§5.1).
7. Piping herdr eats its exit code (§4.3); `agent start` / `agent prompt` errors may be on stderr with empty stdout.
8. `pane process-info <pane>` is the ground truth beneath detection. If the agent is not in it, stop debugging state.
9. `agent prompt` exit 0 and nothing happened? §4.10. `wait --until working` is the delivery check.
10. `agent read` shows only `Worked for Xs`? §4.11, grok's alt-screen. Read the report file; failing that, the grok session file by named path, never by glob.

---

## 7. Corrections to the conceptual model

The brief this manual was commissioned from was a good architectural summary and a bad wiring reference. Its errors, because a model reasoning from first principles reproduces them:

- *"wait until done"* - returns at turn end (2026-09-01), but `done` is not "task finished" under background work, and `--until idle` alone is the hang (§4.1).
- *"start / prompt / wait / read / stop"* - there is no stop (§4.4).
- *"Lifecycle integration gives higher-quality state"* - for Claude and Codex the integration reports session identity only; state is 100% screen-scraped (§2.3). Holds for OpenCode.
- Agents are addressed by pane ID or assigned name, never by kind (§1.2).
- The brief guessed ~14 methods; the surface is 89, including `layout.*`, `plugin.*`, `worktree.*` (§3.2).
- `blocked` is a per-agent priority-ranked rule, not a general heuristic (§2.2).

Confirmed: the layering (orchestrator → herdr → PTY → CLI agent → repo), the two-scenario persistence model, and "treat the existing CLI as the canonical agent implementation".

---

## 8. What the measurements rest on

2026-08-17 rows: `herdr 0.7.5` / protocol 17, live server, three Claude panes, read-only. 2026-09-01 rows: same binary, grok `1.0.13 (5e9a58528b76)` with manifest bundled `2026.07.16.2`, claude `2.1.252` with manifest remote `2026.08.29.1`; probes in isolated workspace `w8P`, closed afterwards.

| Claim | Evidence |
|---|---|
| Version, protocol, capabilities | `herdr --version`, `herdr status`, `ping` handshake over the socket |
| 89 schema methods, 31 without CLI | `herdr api schema --output`, parsed; compared against `-h` output for all 12 command groups |
| 90th method (`pane.graphics.stream`) | unknown-method error enumeration; confirmed live by reaching param validation |
| `done` in the enum, no manifest rule | enum diff (`AgentStatus` vs `PaneAgentState`); grok bundled 2026.07.16.2 read out of the binary; 0 rules with `state = "done"` |
| `done` written at turn end | 2026-09-01 spawn: grok 2/2 and claude 1/1, `get=done` / `explain=idle`; `wait --until done` exit 0; `wait --until idle` did not return |
| `wait` matches `get` not `explain` | live grok worker: `get=done`, `explain=osc_title_idle`, `wait --until done` 10 ms exit 0, `wait --until idle --timeout 2000` timeout |
| `idle`/`done` with background work | live grok 1.0.13: `◎ 1 command still running` + `⁙ Task` in detection buffer; `background_work_chip_working` not matching `◆ 1 │`; `wait --until idle` exit 0 |
| 3 s hold after terminal state | same three controlled completion runs: hold reached with completion token already on screen |
| Detection mechanism | 19 manifests read; `agent explain` / `explain --json`; rule/region/matcher counts by grep |
| Integrations report identity not state | source read of the claude hook (101 lines) and codex hook; grep of the opencode plugin |
| `agent_session.value` = Claude session UUID | matched `agent list` output against this session's own UUID |
| Exit codes | measured with output redirected, never piped; `agent start` `agent_pane_busy` observed on stderr |
| Undocumented `detection` source | schema `ReadSource` enum vs CLI usage strings; executed |
| Kind validation | probed against a deliberately invalid pane so nothing spawned |
| Split / tab-create race | 8+6+6+4+4+4+4 starts at 0/50/100/250/500/1000 ms; 10× process-info window; 6× retry; 4× `tab create`; occupied vs not-ready compared on the same pane |
| `interactive_ready` / `launch_pending` | 6/6 overlap prompts during `launch_pending`; 18/18 grok and 5/5 claude prompts after `start` returned; schema `AgentInfo` fields |
| `prompt` exit 0 ≠ delivery | 18 delivered grok prompts still returned `agent_info` with `agent_status=idle`, same shape as `start` |
| Socket `agent.start` returns before `interactive_ready` | 2026-09-01, TDF orchestrator (`scratchpad/orchestrate_done_criteria.py`): `tab.create` + `agent.start` over `$HERDR_SOCKET_PATH`, result `launch_pending: true` / `agent_status: unknown`; immediate `agent.prompt` `agent_not_ready`; re-prompt after 15 s delivered (1/1) |
| Fan-out worker `done`/`idle` with subagents running | same run, `w8S:p3`: `done` +94 s, `idle` +115 s, frame `▾ Subagents 7` all Running/Waiting, footer `7 subagents still running`; no file; a prompt sent meanwhile did not interrupt them (1/1); worker resumed `working` when they returned (~+8 min) and the file arrived by the §4.11 tmp-then-rename path |
| Queue-vs-interrupt | grok 2/2 `Queued · Enter to send now` `#1`/`#2` stacked; claude 1/1 no Queued chrome; Enter on `done` grok 1/1 started a new turn |
| Grok pane is not a transcript | 2026-09-01: live `axi-fix` (w8J:p7) all four read sources ~4 lines / `Worked for 9m24s` / `max_offset=0` while `chat_history.jsonl` still held 4305 chars; probe `probe-grok-rpt` marker visible while `working`, `PROBE_LINE_01..23` gone after a split, `visible==recent` at 400 lines, file intact |
| `--source scrollback` invalid | unpiped: exit 1, empty stdout, stderr `invalid read source: scrollback` |
| `--lines` reaches Claude scrollback, not grok | claude probe at `done`: `max_offset=47`, `recent --lines 400` all 40 probe lines, `visible` 33/40; grok `max_offset=0` |
| No herdr turn/transcript resource | schema 89 methods; `pane_output_changed` fields `pane_id,revision,workspace_id`; `session.snapshot` is layout |
| File report protocol | grok probe: prompt exit 0 / idle; `wait working` 1.984 s; file appeared +29.0 s while still `working`; atomic `.tmp` gone; all 40 lines on disk. Claude sibling: file +9.7 s |
| Socket `pane.split` ignores `pane_id`, splits the focused pane | 2026-09-03, protocol 17 socket from `w8S:p1`: `{"pane_id":"w8S:p1","direction":"right"}` returned `w8H:p5` in workspace `w8H` (cwd MSprimary, focused pane `w8H:p4`); `pane.list` confirmed the placement; closed via `pane.close`; retry with `target_pane_id`+`workspace_id`+`cwd` returned `w8S:p7`. Schema `PaneSplitParams` has no `pane_id` field |

Not measured: 0.8.0, a remote server, Codex as the spawned kind. The post-`start` lost prompt is unreproduced, not refuted.

---

## 9. Open items

- 0.8.0: Homebrew is ahead of the installed 0.7.5; re-derive the method count and the `done` finding first after upgrading.
- CLI/server skew (2026-09-02): the `herdr` CLI on this machine is 0.8.2 / protocol 20 and refuses the still-running 0.7.5 / protocol 17 server; restarting the server kills every pane, including the sessions doing the work. A raw NDJSON socket client (`{"id","method","params"}` per line over `$HERDR_SOCKET_PATH`) is the workaround, and `herdr api schema --output` still writes the protocol-17 schema without a server call. Whether 0.8.x rejects unknown params (which would have caught §4.12) is unmeasured.
- `plugin.*` (11 methods), `agent.view.*`, `pane.graphics.*` + unlisted `graphics.stream`, `popup.close`, `client.window_title.*`: named only.
- `pane.send_input`: third input path, semantics unmeasured (§4.7).
- `layout.export` / `apply`: never round-tripped; highest-value unmeasured item for multi-agent work.
- `done` origin: written at turn end with no rule and no `PaneAgentState` member; whether 0.8.0 splits "turn ended" from "task finished" is the row to re-derive.
- Post-`start` lost prompt: unreproduced (18/18 delivered); re-check on a cold first launch.
- Codex spawn: split-race and turn-end rows were grok and claude only.
- No-match behaviour: what a pane reports when no rule fires is unmeasured and decides whether an unrecognised screen is safe to dispatch into.
- Detection under load / small panes: unmeasured (small grok panes are a measured *report* failure, §4.11, not a detection one).
- Does a fan-out grok resume unprompted when its subagents return? One run, with a prompt already sent (§4.1). Isolate it.

# Herdr operating manual

Read this before wiring an orchestrator on top of herdr, before waiting on an agent state, and before reading a stuck wait as a herdr failure. The common failure here is not herdr losing an agent: it is an orchestrator waiting on a state nothing emits, or trusting a conceptual description of the API over the API.

Everything measured here was taken against `herdr 0.7.5` (Homebrew, Apache-2.0, arm64) speaking protocol 17, against a live server on mac-main, on 2026-08-17. Homebrew's formula was already on 0.8.0 at the time of measurement and this machine had not been upgraded, so treat every constant below as a 0.7.5 figure and re-measure after the upgrade. §8 records what each claim rests on.

This was written against a conceptual brief that described herdr from the outside. The brief was directionally right about the architecture and wrong in specifics that matter to a caller, most damagingly about the state vocabulary. §7 lists every correction, because the brief's errors are the errors any model will make when reasoning about herdr from its name and shape rather than from its schema.

2026-09-09: re-measured on `herdr 0.9.0` / protocol 22 by `_dev/plan/herdr-api-skill/REPORT-0.9.0.md`; the current constants live in `skills/herdr-ops/reference/contract-0.9.0.md` and win over this document where they differ. What moved: `done` persists until focus (§4.1 here matches it at turn end and the 0.7.5 `REPORT.md` read it as a turn-end flash); `agent read --source recent --lines 400` recovers a finished grok turn when idle (§4.11 says it cannot); `tab close` under an in-flight wait returns in ~0.5 s; `--no-session` is gone; `agent prompt --wait` now requires an observed working/blocked and is still not completion.

| § | Holds |
|---|---|
| 0 | Operator card. The whole hot path, if you are wiring now |
| 1 | The object model: IDs, addressing, how a pane becomes an agent |
| 2 | State detection - the actual mechanism, and what it cannot see |
| 3 | The control surface: CLI, socket API, and the 31-method gap between them |
| 4 | Wiring traps. The chapter that prevents the most damage per line read |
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
herdr agent prompt <pane_id> 'text' --wait --until idle --timeout 900000
herdr agent read   <pane_id> --source recent --lines 200
herdr agent explain <pane_id>          # why herdr thinks it is in that state
```

- Never wait on `done`. It is in the status enum, it validates, and nothing in herdr ever emits it. `--until done` blocks until timeout, every time. The terminal state you actually want is `idle`. Measured in §4.1; this is the single most expensive mistake available here.
- The real status vocabulary is `idle`, `working`, `blocked`, `unknown` - plus the inert `done`. `blocked` means a human-facing prompt is on screen; it is not an error state.
- Addressing is by `pane_id` (`w7G:p1`) or by a name you assigned with `herdr agent rename`. Not by agent kind - `herdr agent get claude` returns `agent_not_found` when three Claude panes are running. §1.2.
- An agent inside a pane addresses itself from its environment: `HERDR_PANE_ID`, `HERDR_WORKSPACE_ID`, `HERDR_TAB_ID`, `HERDR_SOCKET_PATH`, `HERDR_ENV=1`. This is how a herdr-hosted agent finds itself without guessing. §1.3.
- Exit codes are meaningful and worth branching on: `0` success, `1` API-level error (JSON `{"error":{"code":…}}` on stdout), `2` usage error. A timed-out wait is exit 1 with `code: "timeout"`.
- `--help` on a leaf command works; discovering flags without it does not. Running a leaf with no arguments prints its usage line and exits 2 - that is the fastest contract lookup: `herdr pane split` alone prints every flag it takes.
- The socket API is the real surface and it is larger than the CLI: 89 methods in the bundled schema, 31 of them with no CLI subcommand at all - including the entire `plugin.*` surface (11), all of `events.*` (2), and all of `layout.*` (3). If you need event subscription or layout export, you are writing a socket client, not shelling out. §3.2.
- The wire protocol is newline-delimited JSON over a Unix socket at `$HERDR_SOCKET_PATH`. `params` is required on every request, including `ping`. Omitting it is `invalid_request`, not a default. §3.3.
- Get the contract from the binary, not from memory: `herdr api schema --output schema.json` writes the full 248 KB JSON Schema for protocol 17. It is authoritative but not complete - the server accepts one method the schema omits. §4.5.
- Detection is screen-scraping, priority-ordered, per-agent, and shipped as remotely-updated TOML manifests - 19 agents, 98 rules on this machine. `herdr agent explain <pane>` names the winning rule and quotes the evidence. Read it before disbelieving a state. §2.
- An installed integration does not mean event-driven state. The Claude and Codex integrations report *session identity only* - they never call `pane.report_agent`. For those agents 100% of state comes from screen-scraping. OpenCode's plugin does report state. §2.3. This is the brief's biggest error and the most load-bearing correction in this document.
- Herdr does not stop agents. There is no `agent.stop` among the 89 methods. You close the pane or send keys. §4.4.

Everything else - why each line is true, and what breaks when it is ignored - is below. §4 is the wiring chapter.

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

A pane ID carries its workspace but not its tab, so you cannot derive the tab from the pane string; ask `pane get`. Note the asymmetry before you write a parser against it.

An agent is not a separate object with its own ID. It is a pane that herdr has recognised, and it is addressed by the pane's ID. `agent list` and `pane list` return the same records; `pane list` adds `scroll`, `agent list` filters to recognised panes.

### 1.2 Addressing, and the trap in it

Targets resolve as pane IDs or as names assigned via `herdr agent rename <target> <name>`. Agent *kind* is not an address:

```
$ herdr agent get claude
{"error":{"code":"agent_not_found","message":"agent target claude not found"}}
```

That was measured with three live Claude panes on the machine. If your orchestrator wants stable handles, assign them: spawn, then `agent rename`, then address by name for the rest of the run. Do not assume the kind is unique - the normal herdr workload is several panes of the same agent.

### 1.3 Self-addressing from inside a pane

Every process herdr launches gets five environment variables:

```
HERDR_ENV=1
HERDR_PANE_ID=w7G:p1
HERDR_TAB_ID=w7G:t1
HERDR_WORKSPACE_ID=w7G
HERDR_SOCKET_PATH=~/.config/herdr/herdr.sock
```

`HERDR_ENV=1` is the guard the shipped integrations test first - it is how a hook decides whether it is running under herdr at all. An agent that wants to report its own state, rename itself, or open a sibling pane uses these rather than searching. A skill or hook that runs outside herdr sees none of them and must no-op, which is exactly what the shipped hooks do.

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

- `agent_session.value` is the agent's own session identifier, not herdr's. For Claude Code it is the Claude session UUID - verified by matching it against the session UUID of the pane this manual was written in. That is what makes resume real rather than aspirational (§5.2). `kind` is `id` or `path`; `source` names the reporter (`herdr:claude`).
- `cwd` vs `foreground_cwd` differ whenever a child process has wandered - above, the agent sits in one repo while its foreground process is inside a language server's install tree. Route work by `cwd`. `foreground_cwd` is diagnostic, and using it as the agent's location will send work to the wrong repo.
- `terminal_title` vs `terminal_title_stripped`: the raw title carries the spinner glyph, and that glyph is load-bearing - it is what the top-priority Claude detection rule matches on (§2.2). The stripped form is for display only.
- `revision` and `state_change_seq` are monotonic counters, the latter global across panes. Compare `state_change_seq` between polls to know whether anything moved, rather than diffing whole records.

---

## 2. State detection - the actual mechanism

Everything an orchestrator believes about its workers passes through state detection.

### 2.1 Two enums, and only one of them is complete

The schema defines two status types, and the difference between them is the trap in §4.1:

| Type | Values | Used by |
|---|---|---|
| `AgentStatus` | `idle`, `working`, `blocked`, `done`, `unknown` | `agent.wait`, `agent.prompt --until`, every status field |
| `PaneAgentState` | `idle`, `working`, `blocked`, `unknown` | `pane.report_agent` - what an integration is *allowed to report* |

`done` exists only in the reading vocabulary. Nothing can write it: no integration may report it, and across all 19 shipped manifests there are zero rules producing it (98 rules total: 41 `blocked`, 40 `working`, 14 `idle`, 3 `unknown`).

### 2.2 Rule manifests

Detection is a priority-ordered rule engine over regions of the terminal buffer, configured per agent in TOML. On this machine, 19 manifests are active; 18 were fetched remotely into `~/.local/state/herdr/agent-detection/remote/`, and `grok`'s is served from the bundled copy because the cached remote one was older:

```
ignored remote manifest .../remote/grok.toml because cached version
2026.07.16.1 is older than bundled 2026.07.16.2
```

So manifests version and update independently of the binary - `herdr server update-agent-manifests` refreshes them, and detection behaviour can change under a pinned herdr without a release. Record the manifest version alongside the herdr version when you record a measurement.

Rule counts vary sharply with how legible an agent's TUI is: `claude` 12, `grok` 13, `hermes` 9, `codex` 8, `devin` 7 - down to `pi` 1. A low count is not simplicity; it is less coverage of that agent's screen states.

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

The region vocabulary, by frequency across all manifests:

| Region | Uses | What it is |
|---|---|---|
| `whole_recent` | 43 | recent scrollback |
| `osc_title` | 14 | the terminal title escape sequence |
| `bottom_non_empty_lines(N)` | 32 | last N non-blank lines, N ∈ {1,2,3,5,6,8,14} |
| `osc_progress` | 3 | the progress escape sequence |
| `after_last_prompt_marker` | 2 | since the last shell prompt marker |
| `after_last_horizontal_rule` | 2 | since the last rule - TUI-frame aware |
| `prompt_box_body` | 1 | inside the agent's input box |
| `top_non_empty_lines(20)` | 1 | first 20 non-blank lines |

Matchers compose: `contains` (46), `any` (33), `line_regex` (22), `regex` (15), `not` (15), `all` (11). `skip_state_update` (3) lets a rule claim a screen without changing state - used for transcript viewers and model pickers, so that opening a menu does not read as the agent going idle.

Each manifest also carries a top-level `min_engine_version` (2 on all 19 here), gating the whole file against the binary's detection engine. That is how a newer manifest degrades rather than breaks on an older herdr - it is a manifest-level compatibility floor, not a per-rule matcher.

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

Two things to read off it. `blocked` at 980 outranks `idle` at 950 - a visible confirmation dialog beats an apparently-ready prompt box, which is the correct precedence and the reason `blocked` is worth branching on.

And there is no catch-all. Every rule including the 250-priority pair is a positive match: `osc_title_idle` fires on `^\x{2733} ` - ✳, U+2733, Claude's idle glyph - and `osc_progress_idle` on an `^4;0` progress sequence. Both were corroborated live: a second Claude pane on this machine titled `✳ プロジェクト概要の確認` reported `idle`. So the whole ladder is glyph-driven at the top and the bottom, working on `◐`/Braille and idle on `✳`, with the middle band reading dialog text. What a pane reports when *nothing* matches is unmeasured (§9) - do not assume it is `idle`, and do not assume it is `unknown`.

### 2.3 Where state actually comes from - the correction that matters

The brief's model was: agents with lifecycle hooks get high-quality event-driven state; agents without them get screen-scraped. That is not what is installed.

Measured, by reading the shipped integrations:

| Integration | Installed here | Calls `pane.report_agent` (state)? | Calls `pane.report_agent_session` (identity)? |
|---|---|---|---|
| claude | yes, v7 | no | yes |
| codex | yes, v6 | no | yes |
| opencode | yes, v9 | yes | yes |

The Claude hook (`~/.claude/hooks/herdr-agent-state.sh`, 101 lines, registered on the `session` action only) builds exactly one request shape - `pane.report_agent_session`, carrying `agent_session_id` and `agent_session_path`. It never reports state. So for Claude Code, all state is screen-scraped, and the integration exists to make resume work, not to make state better.

This is directly observable. `agent explain` on the pane this document was written in:

```
agent: claude
state: working
manifest: remote:.../claude.toml 2026.08.13.1
rule: osc_title_working (region=osc_title priority=1100)
evidence: "◐ Herdrマニュアル作成"
```

`◐` is U+25D0, inside the rule's `\x{25D0}-\x{25D3}` class - the Claude 2.1.228 busy spinner, which the manifest comments distinguish from the Braille spinners of ≤ 2.1.227. The claim and the evidence close: a Claude pane reports `working` because a specific spinner glyph is in its title, with an installed integration sitting right there not reporting state.

Two consequences an orchestrator must design around:

1. State is a rendering artifact. An agent that stops animating its spinner while still thinking reads as not-working. A UI redesign upstream can change your workers' observable state with no change to herdr or your code - which is why manifests ship on their own update channel (§2.2).
2. Version coupling is real and undeclared. The Claude manifest carries inline comments pinning behaviour to Claude Code point releases. Upgrading the agent can silently degrade detection until the manifest catches up.

`herdr pane read <pane> --source detection` returns the exact buffer view the rules see. When a state is wrong, that plus `agent explain` localises it in one step (§4.6).

---

## 3. The control surface

### 3.1 CLI

Command groups: `agent`, `pane`, `tab`, `workspace`, `worktree`, `session`, `integration`, `config`, `channel`, `notification`, `server`, `api`.

Output is JSON on stdout - one object, `{"id":"cli:<group>:<verb>","result":{…}}` on success, `{"id":…,"error":{"code":…,"message":…}}` on failure. The `id` is synthesised per invocation, so you can correlate CLI calls with server logs.

The contracts that matter, verbatim from the binary:

```
herdr agent wait   <target> [--until STATUS]... [--timeout MS]
herdr agent prompt <target> <text> [--wait] [--until STATUS]... [--timeout MS]
herdr agent read   <target> [--source visible|recent|recent-unwrapped] [--lines N]
                            [--format text|ansi] [--ansi]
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

`--until` is repeatable: `--until idle --until blocked` returns on whichever comes first, which is the correct shape for "finished or needs me". Multi-state waits are the difference between an orchestrator that notices a permission prompt and one that times out in front of it.

`agent start --kind` accepts the manifest ids. Confirmed accepted: `claude`, `codex`, `opencode`, `pi`, `gemini`, `cursor`, `grok`, `hermes`, `amp`, `droid`. Rejected: `aider` → `unsupported interactive agent kind: aider`. The CLI does not enumerate valid kinds on error, so probe with an invalid pane if you need to test one without spawning anything - kind is validated before the pane is resolved.

`agent start --timeout` is documented in the schema as bounded: greater than 3000 ms and at most 300000 ms.

Installable integrations (14, from the usage string): `pi`, `omp`, `claude`, `codex`, `copilot`, `devin`, `droid`, `kimi`, `opencode`, `kilo`, `hermes`, `qodercli`, `cursor`, `mastracode`. Note this list and the 19 detection manifests are different sets - `agy`, `amp`, `gemini`, `grok`, `kiro`, `maki`, `cline` have detection but no installable integration, and `omp`/`mastracode` the reverse. Detection coverage and integration coverage are independent; do not infer one from the other.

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

Three of these change how you would build an orchestrator:

- `events.subscribe` / `events.wait` - the entire push model is socket-only. Shelling out to the CLI forces you to poll. There are 25 event kinds, including `pane_agent_status_changed`, `pane_agent_detected`, `pane_output_changed`, `pane_exited`, and `layout_updated`. A serious orchestrator subscribes; a script polls `agent list`.
- `layout.export` / `layout.apply` - declarative whole-tab layout. `apply` takes a recursive `LayoutNode` root plus optional `workspace_id` / `tab_id` / `tab_label` / `focus`. This is how you reproduce a multi-agent arrangement in one call instead of a sequence of splits with ratios.
- `plugin.*` (11 methods, ~12% of the API) - an extension surface with no CLI and no mention in `--help`. `plugin.action.invoke` and `plugin.pane.open` imply plugins contribute both actions and panes. Undocumented from the CLI side; see §9.

### 3.3 The wire protocol

Newline-delimited JSON over a `AF_UNIX`/`SOCK_STREAM` socket at `$HERDR_SOCKET_PATH`. Request: `{"id": <string>, "method": <string>, "params": <object>}`. Both `id` and `params` are required - measured:

```json
{"id":"","error":{"code":"invalid_request",
 "message":"invalid request: missing field `params` at line 1 column 30"}}
```

That was `ping` with no params. There is no method for which `params` may be omitted.

A well-formed `ping` returns the capability handshake, which is the correct thing to gate a client on:

```json
{"id":"p","result":{"type":"pong","version":"0.7.5","protocol":17,
 "capabilities":{"live_handoff":true,"detached_server_daemon":true}}}
```

Errors on a malformed request come back with `"id":""` - the server could not parse your id, so it cannot echo it. Do not key your response router solely on id without a fallback.

The error message for an unknown method enumerates every accepted method, which makes a single deliberate bad request the cheapest possible surface probe - and the way §4.5's discrepancy was found.

---

## 4. Wiring traps

### 4.1 `done` is inert - the expensive one

The status enum validates all five values:

```
$ herdr agent wait w7G:p1 --until bogus
invalid agent status: bogus (expected idle, working, blocked, done, or unknown)
exit=2
```

So `done` is accepted. And then:

```
$ time herdr agent wait w7G:p1 --until done --timeout 3000
{"error":{"code":"timeout","message":"timed out waiting for agent status"}}
3.021 total, exit=1

$ time herdr agent wait w7G:p1 --until working --timeout 3000
{"result":{"agent":{…,"agent_status":"working"},"type":"agent_info"}}
0.009 total, exit=0
```

Nothing emits `done` (§2.1). An orchestrator written from the obvious mental model, send prompt and wait for done, hangs on every task, and hangs *plausibly*, because the state name validated and the timeout looks like a slow agent.

Wait on `idle`. For work that may stop for a human, `--until idle --until blocked`.

### 4.2 Subscriptions and events use different name forms

The same concept is spelled two ways in the same API:

| Context | Form | Example |
|---|---|---|
| `events.subscribe` → `subscriptions[].type` | dotted | `pane.agent_status_changed` |
| delivered event → `event`, and `events.wait` → `match_event.event` | underscored | `pane_agent_status_changed` |

Subscribe with the underscored form and you get `missing field 'type'` - the discriminated union simply fails to match, and the error names the missing key rather than the wrong value, so it reads like a structural mistake instead of a spelling one. Pane-scoped subscriptions additionally require `pane_id`.

### 4.3 Exit codes, and the pipe that eats them

```
0   success
1   API-level error   - JSON {"error":{"code":…}} on stdout; includes wait timeouts
2   usage error       - plain text on stderr; unknown command, bad flag, missing args
```

Two shapes of error, not one. And CLI-side validation errors do not always come back as JSON - `herdr pane read <pane> --source bogus` returns a raw Rust debug string:

```
Error: Custom { kind: Other, error: "invalid read source: bogus" }
```

so a client that assumes every failure parses as JSON will throw on the parse rather than report the error. Handle both.

Beware the shell trap around measuring this at all: `herdr … | head -1; echo $?` reports `head`'s status, not herdr's. Every exit code in this document was taken with output redirected, not piped. Getting this wrong makes every command look successful.

### 4.4 There is no `agent.stop`

The normalised verb set is `start`, `prompt`, `wait`, `read` - and no stop. Of the 89 methods, agent-scoped ones are `list, get, read, explain, send_keys, rename, view.set, view.clear, focus, start, prompt, wait`. To end a worker: `pane.close` (kills the pane), or `agent send-keys <target> C-c` / the agent's own quit sequence to end it cleanly and keep the pane. Choose deliberately - closing the pane discards the agent's session identity along with the terminal, and with it your ability to resume (§5.2).

### 4.5 The bundled schema is authoritative but not complete

The schema's request union has 89 variants. The server's own method enumeration lists 90. The extra one is `pane.graphics.stream`, and it is live - sending it reaches parameter validation:

```json
{"id":"","error":{"code":"invalid_request",
 "message":"invalid request: missing field `pane_id` …"}}
```

A method rejected at the dispatcher would have failed as an unknown variant instead. So `herdr api schema` under-reports by at least one method. Generate clients from the schema, but probe with a bad method when you need the true list.

### 4.6 Undocumented read source: `detection`

`ReadSource` in the schema is `visible`, `recent`, `recent_unwrapped`, `detection` - but every CLI usage string advertises only the first three. `detection` works:

```
$ herdr pane read w7G:p1 --source detection --lines 3
exit=0
```

It returns the buffer view the detection engine sees. Paired with `agent explain`, it is the whole debugging loop for a wrong state: `explain` says which rule won and on what evidence, `--source detection` says what the engine was looking at. Do not reach for `visible` when diagnosing detection - it is not the same view, and a rule that fires on `whole_recent` or `osc_title` is invisible in it.

Note also that on the CLI the enum member is spelled `recent-unwrapped` (hyphen) and in the schema `recent_unwrapped` (underscore) - the same dot/underscore/hyphen slippage as §4.2, in a third form.

### 4.7 Sending text is not sending a prompt

`pane send-text` writes literal text to the PTY. `agent prompt` submits a prompt to a recognised agent - which means knowing that agent's submit key and input model. Use `agent prompt` on agent panes; reserve `pane send-text` and `pane run` for shells. Driving an agent with `send-text` puts you back in the business of knowing where its input box is, which is the entire thing herdr exists to absorb.

`pane.send_input` exists in the API as a third, CLI-less variant (§3.2); its semantics are unmeasured (§9).

### 4.8 Worktree commands are context-sensitive

```
$ herdr worktree list
{"error":{"code":"not_git_worktree",
 "message":"Herdr worktree actions require a workspace inside a Git work tree"}}
```

Run from a workspace whose cwd is outside a Git work tree, every `worktree` verb fails - including the read-only `list`. The error is about the *workspace's* location, not your shell's. Check before treating it as a missing feature.

---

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

`compatible` is a protocol check, not a version check - worth reading directly after an upgrade, because a client and server on different protocol numbers is the failure that presents as everything hanging.

### 5.2 Session resume is the agent's, brokered by herdr

Structural restore plus agent-native resume is the whole persistence story, and `agent_session` is the join between them. The Claude integration's only job is to push `agent_session_id` (the Claude session UUID) and `agent_session_path` (the transcript path) into herdr at session boundaries. Herdr stores them; on restore it can hand them back to the agent's own resume mechanism.

Which is why §4.4's warning has teeth: closing a pane discards that identity. And why an agent without an installed integration is materially worse off after a server restart than one with - not because its state detection is worse, but because herdr never learned its session id.

The hook is careful in ways worth copying if you write your own reporter: it ignores subagent events entirely (`agent_id` present → exit 0), and it explicitly refuses to act on `SubagentStop`, with a comment recording why - older versions mapped it to durable `working`, and Claude's recap can emit it after the main turn already stopped, reviving an idle pane. It also fails silently at every step (missing env, no `python3`, socket error) rather than disrupting the agent. A state reporter that breaks its host is worse than no reporter.

`seq` on `pane.report_agent` is a monotonic ordering token - the hook uses `time.time_ns()`. Send it, or concurrent reports race.

### 5.3 Named sessions and remote

```bash
herdr --session <name>              # use or create a named persistent session
herdr session attach <name>
herdr session list | stop | delete
herdr --remote <ssh-target> [--session <name>] [--remote-keybindings local|server]
```

`--remote` attaches through SSH to a remote herdr server, so agents run on the remote machine and survive local disconnection. `--handoff` opts into live handoff for update or remote attach - the `live_handoff` capability the `ping` handshake advertises. `--no-session` runs monolithically with no server/client split; it is documented as an escape hatch and gives up everything in §5.1.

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

A run that looks stuck, in the order that costs least to check:

1. Is it waiting on `done`? §4.1. Grep the orchestrator for `done` before anything else. This is the most likely cause and the cheapest to rule out.
2. Is the agent `blocked`? `herdr agent list`. A permission prompt reads as `blocked`, not as an error, and a wait for `idle` alone will sit in front of it until timeout. Add `--until blocked`.
3. Is detection wrong? `herdr agent explain <target>`, then `herdr pane read <target> --source detection`. The rule and its evidence are printed; if the evidence looks unrelated to the agent's real state, you have a manifest/agent-version mismatch (§2.3). Check `herdr server agent-manifests` for staleness and `herdr server update-agent-manifests` to refresh.
4. Is the target resolving? `agent_not_found` means you addressed by kind, or the pane is not recognised as an agent (§1.2).
5. Protocol mismatch? `herdr status` → `compatible`. A client/server protocol split after an upgrade hangs broadly (§5.1).
6. Did you eat the exit code? If the orchestrator pipes herdr through anything, it is reading the pipe's status (§4.3). Timeouts are exit 1 and look like success.
7. Is the agent alive at all? `herdr pane process-info <pane>` lists the foreground process group with argv, pid and cwd - this is the ground truth beneath detection. If the agent is not in that list, no amount of state debugging helps.

---

## 7. Corrections to the conceptual model

The brief this manual was commissioned from is a good architectural summary and a bad wiring reference. Recorded because these are the errors a model will reproduce when reasoning about herdr from first principles.

Wrong, and expensive:

- *"wait(agent, until='done')"* - the brief's central worked example. `done` is inert; this hangs (§4.1).
- *"start / prompt / wait / read / stop"* as the normalised interface - there is no stop (§4.4).
- *"Lifecycle integration provides higher-quality state detection"* - for Claude and Codex, the installed integration reports no state at all. It reports session identity, and detection remains 100% screen-scraped (§2.3). The claim holds for OpenCode.

Wrong, and merely misleading:

- *"agent is a semantic layer associated with a pane"* - right, but the brief implies a separate addressable object. Agents are addressed by pane ID or an assigned name, never by kind (§1.2).
- The brief's guessed API list (~14 methods) is about a sixth of the real surface (89), and omits every group an orchestrator would actually reach for beyond the basics: `layout.*`, `plugin.*`, `worktree.*`, `agent.view.*`, `pane.graphics.*` (§3.2).
- *"Herdr may classify the agent as blocked"* given a yes/no prompt - correct in outcome, but the mechanism is a specific priority-ranked rule per agent, not a general heuristic. On Claude, `bash_permission_prompt` at 850 requires `do you want to proceed?` plus one of five corroborating strings plus a yes/no line pattern (§2.2). Precision matters when you are predicting whether a novel screen will be caught.

Right, and worth keeping:

- The layering (orchestrator → herdr → PTY → CLI agent → repo), the "not an LLM / not a framework / not a planner" boundary, the tmux comparison, the two-scenario persistence model, and the central design insight - treat the existing CLI as the canonical agent implementation rather than wrapping each agent in an SDK. All confirmed.
- `pane.wait_for_output`, `events.subscribe`, `agent.start/prompt/read/wait`, `workspace.create/list`, `tab.create`, `pane.split/read/send_text/send_keys` were all guessed correctly by name.

---

## 8. What the measurements rest on

All taken on mac-main, 2026-08-17, against `herdr 0.7.5` / protocol 17 with a live server and three Claude panes running.

| Claim | Evidence |
|---|---|
| Version, protocol, capabilities | `herdr --version`, `herdr status`, `ping` handshake over the socket |
| 89 schema methods, 31 without CLI | `herdr api schema --output`, parsed; compared against `-h` output for all 12 command groups |
| 90th method (`pane.graphics.stream`) | unknown-method error enumeration; confirmed live by reaching param validation |
| `done` inert | enum diff (`AgentStatus` vs `PaneAgentState`); `grep 'state = "done"'` across 19 manifests = 0; timed `agent wait --until done` vs `--until working` |
| Detection mechanism | 19 manifests read; `agent explain` on this pane; rule/region/matcher counts by grep |
| Integrations report identity not state | source read of the claude hook (101 lines) and codex hook; grep of the opencode plugin |
| `agent_session.value` = Claude session UUID | matched `agent list` output against this session's own UUID |
| Exit codes | measured with output redirected, never piped |
| Undocumented `detection` source | schema `ReadSource` enum vs CLI usage strings; executed |
| Kind validation | probed against a deliberately invalid pane so nothing spawned |

Not measured, and not claimed: nothing in this document was taken against 0.8.0, against a remote server, against a non-Claude agent pane, or by actually spawning an agent - the machine had live work on it and every probe was chosen to be read-only.

---

## 9. Open items

- 0.8.0. Homebrew's formula is ahead of the installed 0.7.5. Protocol may have moved past 17. Re-run §8's checks after upgrading; the method count and the `done` finding are the two worth re-deriving first.
- `plugin.*` is unexplored. 11 methods, no CLI, no `--help` mention, no local plugin installed. `plugin.link` / `action.invoke` / `pane.open` suggest a real extension model. Nothing here is measured beyond the method names.
- `agent.view.set` / `view.clear`, `pane.graphics.*`, `popup.close`, `client.window_title.*` - named only. `pane.graphics.*` plus the unlisted `graphics.stream` suggest inline image support; untested.
- `pane.send_input` vs `send_text` vs `send_keys` - three input paths, only two exposed on the CLI, semantics of the third unmeasured (§4.7).
- `layout.export` / `apply` - the `LayoutNode` recursion was read in the schema but never round-tripped. This is the highest-value unmeasured item for multi-agent work: it is the difference between declaring a worker arrangement and building it split by split.
- `done` upstream. Is it reserved for a future lifecycle protocol, or vestigial? Either way it should not appear in an orchestrator today. Worth watching whether 0.8.0's `PaneAgentState` gains it.
- No-match behaviour. Every rule in the claude manifest is a positive match, including the 250-priority floor (§2.2). What state a pane reports when no rule fires at all - `unknown`, the last known state, or something else - was not measured, and it decides whether an unrecognised screen reads as safe to dispatch into. This is the highest-value cheap experiment left.
- Detection under load. Whether spinner-based rules stay accurate when an agent is rendering fast, or when the pane is small enough to push evidence out of `bottom_non_empty_lines(N)`, is unknown. Small panes are the suspected failure mode.
- Manifest drift. Manifests update independently of the binary (§2.2), so a herdr version alone does not pin detection behaviour. Any future measurement should record both, as §8 does.

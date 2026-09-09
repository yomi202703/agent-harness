# Herdr API investigation report

Pinned: **herdr 0.7.5** / **protocol 17** (Homebrew bottle, this machine). Brew stable is **0.8.2**. Grok CLI in live probes: **1.0.13** (`grok-1.0.13-mac`). Grok detection: **bundled manifest 2026.07.16.2** (remote 2026.07.16.1 ignored as older). Restarted after incident `research/probes/incident-2026-09-02-server-stop.md`. Created tabs `w8T:t4`–`t8` closed before this file; `w8T:p1` and `w8T:p2` were not touched.

This report is the planning input for a house `herdr` skill. It is not the skill.

---

## A. What herdr is

Herdr is a client/server terminal multiplexer whose durable object is the **server-owned session**, not a workspace. Inside a session: `workspace (wN) → tab (wN:tN) → pane (wN:pN, PTY + term_<hex>) → optional agent`. An agent is not a fifth ID space. It is a recognised occupant of a pane, addressed by that pane’s ID or by a unique live assigned name (`[a-z][a-z0-9_-]{0,31}` in 0.8.2 docs; 0.7.5 schema `name` is an unconstrained string). Kind is never an address (`herdr agent get claude` → `agent_not_found` with three Claude panes).

What runs it: one Rust binary (`/opt/homebrew/opt/herdr/bin/herdr`, Apache-2.0 on the Homebrew formula; cellar 0.7.5 README still says AGPL dual-license and `ogulcancelik/herdr`). Default attach is `herdr`. Server owns PTYs; clients render. Socket: newline-delimited JSON at `$HERDR_SOCKET_PATH` (`~/.config/herdr/herdr.sock` on the default session). `params` is required on every request, including `ping`. Named sessions are separate runtimes (own socket under `~/.config/herdr/sessions/<name>/`). `--remote <ssh-target>` attaches over SSH. `--no-session` is monolithic and gives up persistence. `--handoff` is the `live_handoff` capability from `ping`.

State it keeps: layout (workspaces/tabs/panes/cwd/focus) in `session.json`; plugin registry; detection manifests under `~/.local/state/herdr/agent-detection/`; optional `[experimental] pane_history` (off by default — pane output can hold secrets). `agent_session` (kind `id`|`path`) is the broker for native resume. Config: `~/.config/herdr/config.toml` (this machine: `onboarding=false`, `ui.agent_panel_sort=priority`, gruvbox, sound on).

What it cannot see: vendor transcripts (`~/.grok/sessions/<url-encoded-cwd>/<id>/chat_history.jsonl`, `~/.claude/projects/<dash-encoded-cwd>/<uuid>.jsonl`) — recoverable by **named path only**, never glob `~/.grok` (`auth.json` lives there). Grok 1.0.13 draws an alt-screen: `scroll.max_offset_from_bottom` stays 0; `agent read` / `pane read` is the current PTY frame, not a turn. No schema method returns a finished turn. Subprocess internals, tmux nested inside a pane (sees `tmux` as the process), and anything behind a VM without `HERDR_AGENT=` are invisible. There is **no `agent.stop`**.

IDs: pane ID carries workspace, not tab — ask `pane get`. Env injected into every pane child: `HERDR_ENV=1`, `HERDR_PANE_ID`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`, `HERDR_SOCKET_PATH`. Live file write on probe-g1 confirmed those three IDs (`w8T:p7` / `w8T:t6` / `w8T`).

Detach (client) keeps processes. Server stop kills processes and restores structure. Conversation resume is the **agent’s**, only if an official integration reported a session reference. This machine: claude v7, codex v6, opencode v9 installed. **Grok has no 0.7.5 integration.** Incident 2026-09-02: Claude panes resumed; grok came back as bare zsh. 0.8.0 added `herdr integration install grok` + `grok --resume <id>` (not installed here).

Detail: `research/workers/object-model.md`.

---

## B. How to use it as an orchestrator

### Minimal correct recipe (0.7.5)

```
pin version+protocol
tab create --workspace $WS --cwd $CWD --no-focus     # or pane split --no-focus
retry agent start NAME --kind KIND --pane $PANE --timeout 120000 -- <agent-args>
agent prompt NAME "$PROMPT"                          # exit 0 is not delivery
agent wait NAME --until working --timeout 15000      # delivery
# completion = named report file existing (tmp-then-rename). Not idle/done/--wait/agent read.
# if blocked: stop, explain+read, ask the owner. Never auto-answer.
close only panes/tabs this run created
```

CLI `agent start` returns after `interactive_ready` (~3.2 s grok on this run). Socket `agent.start` returns immediately with `launch_pending: true`; prompting then is `agent_not_ready`. Stay on CLI for spawn.

Without `--until`, `agent wait` already matches `idle, done, or blocked` (0.7.5 `--help`). Those defaults are the trap. Scripts must pass `--until` explicitly. Delivery wait is **only** `--until working`. Settled-state wait (if you need it at all) is `--until idle --until blocked --until done`, then still wait on the file.

### Exit codes and error codes to branch on

| Exit | Meaning |
|---|---|
| 0 | success; JSON `result` on stdout |
| 1 | API error; JSON `{"error":{"code","message"}}` on stdout **or stderr** (`agent_pane_busy` was stderr + empty stdout) |
| 2 | usage; plain text on stderr |

| code | When | Branch |
|---|---|---|
| `agent_pane_busy` | new pane not at shell, **or** pane already has an agent | retry vs occupied via `process-info` **name/argv0**, not substring `grok` (PATH contains `~/.grok/bin`) |
| `agent_not_ready` | start not interactive, or blocked during startup | do not prompt |
| `agent_not_found` | addressed by kind, or pane not recognised | rename / use pane id |
| `agent_prompt_stalled` | no lifecycle change in 5 s after prompt from non-working | re-prompt once, then fail |
| `timeout` | wait deadline | fail; not complete |
| `agent_not_running` | pane closed under a wait | died |
| `not_git_worktree` | worktree verb outside a git workspace cwd | not a spawn error |
| `feature_disabled` | pane graphics without `experimental.kitty_graphics` | skip graphics |
| `popup_not_open` | `popup.close` with no popup | ignore |
| `unsupported_event_wait_match` | `events.wait` on a non-status event | use subscribe instead |
| `invalid_request` | missing `params` / wrong name form / missing field | fix the client |

0.8.2 documents `agent_blocked` (prompt rejected without sending). 0.7.5 `--help` does not. Treat as unmeasured-on-this-binary until upgrade.

### Live spawn / prompt / file (this run, n noted)

Immediate `agent start` after `tab create --no-focus`: **0/3** `agent_pane_busy` (g1 255 ms, fg=`path_helper`+zsh; g2 80 ms, fg=`brew shellenv`; g3 104 ms). Success after retry: g1 attempt 2 at +3.75 s (CLI start 3.22 s); g3 attempt 3 at +3.82 s (start 3.19 s). g2 aborted by a false `occupied` match on PATH `~/.grok/bin`; delayed start once the shell was ready: exit 0 in 3.34 s. **3/3** eventually.

Prompt delivery n=3 on probe-g3: prompt exit 0 with result `idle` (n=1) or leftover `done` (n=2,3). `wait --until working` exit 0 all three (3.96 s, 0.14 s, 0.22 s). **Prompt exit 0 is not delivery.**

Report file `grok-rpt-result.md`: appeared while `get` still `working` (~12.5 s). Then `wait --until idle --until blocked --until done` returned **done** in 4.66 s. Follow-up without focusing the pane: `get=idle`, `explain.matched_rule=osc_title_idle`. On 0.7.5, `done` is a turn-end flash, not the 0.8.2 “unseen idle until focused” object. `max_offset_from_bottom=0`. File held all 20 `PROBE_LINE_*` rows; pane read was the TUI frame.

### Socket-only methods (31 schema + live `pane.graphics.stream`)

CLI mapping traps: `herdr pane focus --direction` is `pane.focus_direction`, not `pane.focus`. `herdr api snapshot` **is** `session.snapshot`. Server CLI has `stop`, `reload-config`, `agent-manifests`, `update-agent-manifests`, `reload-agent-manifests` — not `live-handoff`. Recomputed: **31 schema methods with no CLI, 32 live** (plus stream). Manual’s 31 count is the schema set; it is already off by the extra method.

| Group | Methods | Orchestrator use (measured unless noted) |
|---|---|---|
| `events.*` | `subscribe`, `wait` | **Push vs one-shot.** Subscribe types are **dotted** (26 names enumerated live). Delivered `EventKind` / `events.wait` `match_event.event` are **underscored**. `events.wait` currently supports **pane agent status matches only** (`unsupported_event_wait_match` for `pane_created`). Success: `{timeout_ms, match_event:{event:pane_agent_status_changed, pane_id, agent_status:idle}}` → `wait_matched` immediately when already idle (matches current state, not only transitions). `agent_status` must be a string, not an array. |
| `layout.*` | `export`, `apply`, `set_split_ratio` | **Fan-out topology in one call.** `export` returns a BSP tree. `apply` **without** `tab_id` created `w8T:t5` (p5/p6, labels, cwd, `focus:false`). **With** `tab_id` public docs say it replaces the tab and **kills PTYs** — do not pass an existing tab. `set_split_ratio` 0.5→0.6 measured. |
| `plugin.*` (11) | `link/list/unlink/enable/disable`, `action.list/invoke`, `log.list`, `pane.open/focus/close` | Empty on this machine (`plugins:[]`, `actions:[]`). Persist in `plugins.json`. High risk to `link`/`invoke`. No CLI group on 0.7.5 (`herdr plugin` is 0.8-era). |
| `pane.send_input` | text+keys in one request | `{type:ok}` on a new shell; **input lost** while fg=`locale`/`path_helper`. Same race as `agent start`. Later `pane send-text`+enter survived (`SEND_TEXT_MARK` in `pane read`). Raw PTY, not `agent.prompt`. |
| `pane.graphics.*` + `stream` | overlay images | `info` → `feature_disabled` without `experimental.kitty_graphics`. `stream` is live (missing `pane_id` → `invalid_request`); omitted from schema. |
| `pane.focus` | focus by pane id | Socket-only. Distinct from directional CLI. Steals operator focus. Schema-only success. |
| `pane.clear_agent_authority` | drop hook lifecycle authority | Schema-only. Medium-high. |
| `agent.view.set/clear` | sidebar projection | **Does not change `agent.list` or waits.** `clear {}` → `{active:false}`. Do not `set` on a shared human session. |
| `client.window_title.*` | outer terminal title | Schema-only. Low. |
| `popup.close` | session-modal popup | `popup_not_open` when none. |
| `workspace.move` / `tab.move` | reorder | Socket-only. Do not shuffle the operator’s bar. |
| `ping` | handshake | `version=0.7.5`, `protocol=17`, `live_handoff`+`detached_server_daemon`. |
| `server.live_handoff` | replace running server | **Forbidden.** Related CLI is `herdr update --handoff` / root `--handoff`, not a `server live-handoff` leaf. |

Detail: `research/workers/socket-only-methods.md`, `research/workers/cli-socket-gap.md`, `research/workers/live-probes.md`.

---

## C. Strengths and weaknesses

Versus subprocess (`grok -p` / `claude -p` / `codex exec`), in-session subagents, tmux, and this machine’s `seats` skill.

| Dimension | herdr 0.7.5 | subprocess | in-session subagents | tmux | seats |
|---|---|---|---|---|---|
| Start | `tab create` ~110 ms + `agent_pane_busy` race + ~3.2 s `interactive_ready` | process exec | one tool call | PTY, then you start the agent | `ThreadPoolExecutor`, no PTY, 1800 s timeout |
| Completion | **file**, not idle/done | process exit | parent tool result (parent can be idle while children run) | you invent a signal | process exit + dest JSON + ledger |
| Observability | live PTY, `explain`, events, sidebar | envelope on stdout | parent panel | bytes | per-seat file, no TUI |
| Cost | TUI session (hooks/skills unless stripped) + orchestrator tokens | one request | shares parent context | free mux | ledger `cost_usd`; SuperGrok notional |
| Failure | **blast radius = whole server** (incident: `server stop` killed every pane). False idle. Grok unreadability. Zero-arg leaves execute. | permission cancel; `--tools` void; `--json-schema` kills tools on 1.0.5 | attribution is the parent’s | that tmux server | hole = hole, never retry |
| HITL | `blocked` is first-class | none (always-approve here) | parent session | attach and type; no blocked bit | **no stop point** |
| Resume | detach free; server stop: Claude/Codex yes, **grok no** on 0.7.5 | none | dies with parent | PTY persist, no `agent_session` | `session_id` for audit, not `--resume` |
| Layout | native splits/tabs/names; `layout.apply` measured | dest directory | no pane | windows/panes, no agent object | withhold + worktrees |
| Remote | `--remote`, named sessions | SSH then CLI | wherever the parent is | `tmux attach` | local subprocess |

**herdr is better** when a human may have to answer, when workers must outlive the dispatcher, when you need a visible multi-agent layout, or when Claude/Codex should resume after a bounce.

**herdr is a different shape, not a better seats:** a one-shot measurement panel with withhold, depth 0, and a ledger is seats. herdr adds spawn race, false idle, alt-screen unreadability, and a server-shaped blast radius without buying isolation.

**Incident rows (C, D, E):** one worker’s shell is the whole instance. Containment is `--deny 'Bash(herdr server *)'` (and `update*`, `session stop*`, `workspace close*`, `pane zoom*`) **at `agent start`**, plus the same sentence in the brief, because a pattern deny blocks a shape not an intent. Zero-arg leaves (`server stop`, `pane zoom`, `tab create`, `workspace create`, `update`, `server reload-config`, `server update-agent-manifests`) **execute**. `--help` is the only contract lookup. Grok workers do not survive a server bounce on this binary (`died: server bounce`).

Detail: `research/workers/comparisons.md`.

---

## D. Completion conditions

### Signals that exist

| Signal | What it actually means | False-positive prone? |
|---|---|---|
| `agent_status` `working` | a rule or lifecycle report says busy | OSC spinner / title; can miss grok background work |
| `idle` | a rule says ready, **or** known-agent no-match fallback | grok 1.0.13 with `◎ N command still running` / Task panel; `--until idle` after a successful turn **hangs** because `get` is `done` |
| `done` | engine write at turn end (`get`); **no** manifest rule, **no** `PaneAgentState` member | **not** “task finished”. This run: file already on disk while still `working`; `done` then flipped to `idle` without focus. 0.8.2 docs redefine `done` as unseen-idle — **do not copy onto 0.7.5** |
| `blocked` | visible approval/question UI matched | unusual new prompts fall back to idle (`default_known_agent_idle_fallback`) |
| `unknown` | present but unclassified, or skip-state screen | not completion |
| `wait` return | `get` matched `--until`; **not** explain | using it as “the brief is done” |
| `events` `pane_agent_status_changed` | same field `wait` sees | same |
| `process-info` | ground truth of the foreground process | substring `grok` matches PATH |
| report **file** (tmp-then-rename) | worker finished the protocol | none, if the brief named the path and the worker’s last act is replace |
| vendor transcript | recoverable by named path | not a completion signal; never glob `~/.grok` |
| `agent read` / `pane read` | current frame | grok alt-screen; this run `max_offset=0` |

`explain` on probe-g1 after the file: `manifest_source=bundled`, `manifest_version=2026.07.16.2`, `matched_rule=osc_title_idle` prio 1100, warning about ignored remote 2026.07.16.1. Several rules can `matched:true`; the winner is highest priority.

### Recommended skill contract

The brief names an absolute path. Worker last act: write full bytes to `PATH.tmp` in the same directory, `os.replace` onto `PATH`. Orchestrator never opens `.tmp`. **File existing is completion.**

| File | Process | Held `idle`/`done` ~3 s | Meaning / skill exit |
|---|---|---|---|
| present | anything | anything | complete |
| absent | alive | no (`working`) | still working |
| absent | alive | yes | `protocol_violation` (wrote nothing) |
| absent | gone | n/a | `died` (incl. server bounce) |
| absent | alive | `blocked` | `blocked` — escalate, do not eat |
| absent | past deadline | anything | `timeout` |
| absent | alive | frame shows `N subagents still running` / `command still running` | still working (trap B); file wait continues |

`--wait` on `agent prompt` tracks lifecycle, not a turn, and “if already working, that turn’s completion may satisfy it.” Never use `--wait` as completion.

---

## E. What a script can enforce vs what needs judgment

Mechanical (scripts): pin check; spawn retry on `agent_pane_busy` with process-info **name/argv0** discriminator (not `grep grok`); delivery `wait --until working`; report-file poll + blocked/died/timeout/protocol_violation; created-set cleanup; containment flags at `agent start`; budget (max panes, wall clock).

Judgment (SKILL.md / human): whether to use herdr vs seats vs `-p`; what to put in the brief; what to do on `blocked` (show owner, never auto-approve); whether a `protocol_violation` worker should be re-prompted; upgrade re-measure.

### Proposed script set

Exact contracts: `research/workers/skill-shape.md` §2. Summary:

| Script | Inputs | Exit 0 means | Must not |
|---|---|---|---|
| `pin_check.py` | optional `--expect-version 0.7.5 --expect-protocol 17` | client+server match pin, `compatible` | call `herdr --skill` (absent; after upgrade prints **upstream** skill) |
| `spawn.py` | `--kind --name --created-file`, optional cwd/workspace/tab/split | CLI start returned, record appended | create a workspace; `--focus`; socket `agent.start`; substring-match `grok` in process-info |
| `deliver.py` | `--target --text/--text-file --timeout-ms 15000` | `working` observed after prompt | `--wait`; treat prompt exit 0 as ack |
| `wait_report.py` | `--target --report --timeout-ms 900000 --hold-ms 3000` | named file exists | open `.tmp`; glob `~/.grok`; treat idle/done as success |
| `cleanup.py` | `--created-file` | created set closed or already gone | close anything not in the ledger; `workspace/session/server` stop; close `$HERDR_PANE_ID` |
| `flags.py` | imported by spawn | argv after `--` | `--permission-mode`; a `--tools` list that can void |
| `budget.py` | `--created-file --max-panes 6 --max-wall-s 900` | room to spawn | kill running workers (`agent.stop` does not exist) |

Grok after `--`: `-m grok-4.6 --effort high --always-approve --disallowed-tools Agent` plus `--deny 'Bash(herdr server *)'` / `update*` / `session stop*` / `workspace close*` / `workspace create*` / `pane zoom*`. Claude equivalents **unmeasured**. Codex: no per-tool deny; sandbox only.

Do **not** ship `wait_settled.py`. A script named after idle/done will be used as completion.

Incident requirement: classify zero-arg leaves as executing from `--help` (Usage has no required positional). A CLI enumerator that “runs bare to harvest usage” is a foot-gun; 0.7.5 proved it.

---

## F. State detection

Priority-ordered TOML screen-scrape per agent, plus optional lifecycle authority. 19 agents known. **105 active rules** (manual 2026-08-17 said 98; Claude remote 12→17). **0 rules with `state = "done"`** (tomllib of 19 remotes + scan of the binary). `wait` matches `get`, not `explain`.

Pipeline: foreground process → if lifecycle authority installed and reporting, skip screen (`screen_detection_skipped`) → else evaluate rules on the detection snapshot (bottom buffer + OSC) → highest priority match wins → known agent with no match: public docs say `idle` + `fallback_reason=default_known_agent_idle_fallback` (not re-probed as a live no-match pane this run).

This machine integrations: Claude v7 and Codex v6 **session identity only** (hook action `session`; never `pane.report_agent`). OpenCode v9 reports state. Grok: screen only; no integration.

Grok remote 13 rules; bundled 14. Extra bundled rule is the background-work chip (manual: `background_work_chip_working` prio 1170) and **does not match** Grok 1.0.13 chrome `◆ 1 │ 129K / 500K`. That is trap B.

`min_engine_version` is **not** 2 on all 19 (manual claim false): 14 at 1, 4 at 2, codex remote at 3; bundled grok 3.

Brittleness: manifests update independently of the binary (already did). An agent point release moves OSC titles (Claude Braille → `◐`). Nested tmux hides the agent. `HERDR_AGENT=` is the wrapper hint.

Skill defense: `pin_check.py`; record `explain` JSON (`manifest_source`, `manifest_version`, `matched_rule`, `warning`) with every measurement; a canary pane that `explain`s a known idle grok/claude and fails if `matched_rule` / version drifts; never `server update-agent-manifests` from a worker. `pane read --source detection` + `explain` is the debug loop. `--source detection` is in the schema; 0.7.5 CLI `--help` now lists it (manual §4.6 “undocumented” is stale vs current `--help`).

Detail: `research/workers/detection.md`.

---

## G. Open items

Manual §9 plus what this run added. For each: what it would take.

| Item | What it would take |
|---|---|
| **0.8.2 upgrade** | Install, `pin_check` fail-closed, re-derive method count, `done`/seen-unseen, spawn race (changelog claims `agent start` waits for shells), `agent_blocked`, alt-screen paged reads, grok `--resume` after `integration install grok`, `herdr --skill` vs house SKILL.md |
| Codex as spawned kind | Same spawn-retry + file-protocol n≥3 as grok/claude |
| Long-lived `events.subscribe` stream | Keep the socket open, create a pane, capture pushed lines (this run closed after `subscription_started`) |
| `layout.apply` with existing `tab_id` | Only on a tab you created and intend to destroy; confirm PTY kill |
| `pane.focus` / `workspace.move` / `tab.move` / `window_title` | Low value; would steal operator UI |
| `agent.view.set` | Mutates the shared sidebar; skip on a human session |
| Graphics success path | Requires `[experimental].kitty_graphics = true`; do not flip on the owner’s config to probe |
| `pane.send_input` vs `agent.prompt` on a live agent | High risk; n≥3 queue/interrupt |
| Fan-out unprompted resume | Isolate: grok with subagents, **no** extra prompt, see if it returns to `working` when they finish (manual n=1 with a prompt already sent) |
| No-match pane | Known agent whose screen matches nothing; read `fallback_reason` |
| Detection under load / tiny panes | Separate from the alt-screen **report** failure |
| Post-start lost prompt | Unreproduced 18/18 grok + 5/5 claude (manual); cold first launch |
| Remote server | `--remote` to a second host; not this machine |
| Claude/codex deny-flag equivalents at `agent start --` | Read those CLIs’ contracts; do not invent |
| `events.wait` timeout path | Wait for a status that will not happen; expect `timeout` |
| 0.8.2 `workspace.move_block`, `pane.input.set` | Not in this schema or server list |

`plugin.*` mutating verbs remain schema-only (list/action.list measured empty). That is enough to plan: do not put plugin authoring in v1 of the house skill.

---

## H. Skill shape recommendation

Ship an **original house skill named `herdr`**, not a vendor of `herdrdev/herdr`. Occupy the name so `npx skills add herdrdev/herdr` is an unmanaged collision. Do not put 0.8.2 SKILL.md in `vendor/` (must stay byte-identical; house completion must diverge). Cite v0.8.2 in `NOTICE.md` as a read source.

**SKILL.md (hot path only):** `HERDR_ENV=1` or stop; pin 0.7.5/protocol 17; `--help` only; never zero-arg leaves / `server stop` / `update`; never close what you did not create; `blocked` is human; completion is the named file; recipe `pin_check → spawn → deliver → wait_report → cleanup`; versus seats (seats = one-shot contained `-p` + JSON; herdr = live TUI the human can see). One WRONG/CORRECT pair: do not `wait --until idle` or `prompt --wait` then `agent read`; do run `wait_report.py`.

**reference/**: object-model, detection, surface (CLI/socket gap + 32 socket-only rows), traps residual, persistence, triage against script exit codes, version-pin. Not §7 history, not §8 provenance, not §9 as homework.

**scripts/**: the set in §E.

**CLAUDE.md remainder (one trigger + standing safety):**

```
## Herdr
- To drive herdr (spawn, prompt, wait, read, clean up a pane; or to wait on an agent state), read the `herdr` skill. Never run `herdr server stop`, `herdr update`, or a herdr leaf with no arguments unless the owner named that command. Take every other operating rule from the skill, never from herdr's name and never from this file.
```

Drop the current bullets, especially **“Never wait on `done`. It validates and nothing emits it”** — that is the withdrawn 2026-08-17 row, it contradicts the 2026-09-01 manual, and it teaches the hang the operator card exists to prevent.

**Drop, do not move:** bare-leaf “prints usage exit 2”; CLAUDE.md `done` paragraph; §7 as history; §8; §9 backlog; copy-paste bash loops (they become scripts); frozen “89 methods / 31 without CLI” as a hot-path constant (enumerate from schema + bad-method); live pane ids from old probes.

**Do not copy from 0.8.2 onto 0.7.5:** seen/unseen `done`/`idle` definitions; “`--wait` is enough”; “file-output is a fallback after alt-screen read”; “wait until idle before prompting” (idle appears before `interactive_ready`).

Registry: `targets = ["claude", "codex"]` so a grok orchestrator inside herdr still sees it.

After the skill lands, stub or delete `harness/global/reference/herdr-manual.md` so there is one home.

Detail: `research/workers/skill-shape.md`.

---

## Evidence index

| Claim | File | Kind |
|---|---|---|
| herdr 0.7.5 / protocol 17 | `research/probes/cli/version.txt`, `herdr-status.json`, socket `ping.json` | measured |
| schema 89 vs server 90, extra `pane.graphics.stream` | `research/probes/socket/method-diff.json` | measured |
| `params` required including ping | `research/probes/socket/ping-missing-params.json` | measured |
| CLI `--help` inventory | `research/probes/cli/*-help.txt` | read |
| CLI vs socket gap (31/32) | `research/workers/cli-socket-gap.md` | read |
| Incident `server stop` | `research/probes/incident-2026-09-02-server-stop.md` | measured |
| Spawn 0/3 immediate busy; retry success | `research/probes/live/spawn-retry.json`, `followup.json` | measured |
| False occupied via PATH `~/.grok/bin` | `spawn-retry.json` probe-g2 attempt 1 | measured |
| Prompt exit 0 ≠ delivery, n=3 | `research/probes/live/live-results.json` `delivery_n3` | measured |
| File while still working; then get=done; later idle without focus | `live-results.json`, `grok-rpt-result.md`, `followup.json` | measured |
| Grok alt-screen `max_offset=0` | `live-results.json` `scroll` | measured |
| `layout.export/apply/set_split_ratio` | `live-results.json` | measured |
| `events.subscribe` dotted vs underscored | `live-results.json` | measured |
| `events.wait` pane-status only; matches current idle | `research/probes/live/events-wait.json` | measured |
| `plugin.list` empty; graphics `feature_disabled`; `popup_not_open` | `live-results.json` | measured |
| `pane.send_input` lost on unready shell | `live-results.json` + `followup.json` p4 read | measured |
| Integrations claude v7 / codex v6 / opencode v9; no grok | `research/probes/live/integration-status.txt` | measured |
| Claude hook session-only | `research/probes/docs/herdr-agent-state.sh` | read |
| 19 manifests, 105 rules, 0 `done` rules | `research/workers/detection.md` | measured (two count routes) |
| Grok bundled 2026.07.16.2 vs remote 2026.07.16.1 | `followup.json` explain; `detection-status.toml` | measured |
| Object model | `research/workers/object-model.md` | read |
| Manual claims C001–C189 | `research/workers/manual-claims.md` | read |
| Comparisons | `research/workers/comparisons.md` | inferred from primary sources |
| Public docs / 0.8.x deltas | `research/workers/public-docs.md` | read (URLs cited there) |
| Skill shape / scripts | `research/workers/skill-shape.md` | inferred |
| Upstream 0.8.2 skill | `research/probes/docs/upstream-skill-0.8.2.md`; https://github.com/herdrdev/herdr/blob/v0.8.2/skills/herdr/SKILL.md | read |
| Homebrew 0.7.5 → stable 0.8.2 | `research/probes/brew-info.txt` | measured |
| Socket-only 32 | `research/workers/socket-only-methods.md` | schema + live |

---

## Manual claims verdicts

Full numbered extract: `research/workers/manual-claims.md` (C001–C189 plus G001–G009 for CLAUDE.md). Load-bearing rows:

| ID | Claim (short) | Verdict |
|---|---|---|
| C005 / C010 / G003 | `done` never emitted; never wait on `done`; wait idle only | **refuted** (2026-09-01 and this run). CLAUDE.md still asserts it. |
| C027 | bare leaf prints usage exit 2 | **refuted** for zero-arg leaves (incident) |
| C012 / C014 | idle/done ≠ task done; file is the report channel | **confirmed** this run (file while `working`; grok alt-screen) |
| C017–C019 | split/tab-create race, `agent_pane_busy`, retry | **confirmed** n=3 immediate fail; process-info discriminator needs name not substring |
| C020 | prompt exit 0 ≠ delivery | **confirmed** n=3 |
| C021 | socket `agent.start` does not wait | **unmeasured this run**; §8 1/1 stands |
| C028 | 89 methods, 31 without CLI | **confirmed as schema 89 / no-CLI 31**; live 90 / no-CLI 32 (`pane.graphics.stream`). `pane.focus` CLI is `focus_direction`. |
| C032 | schema omits a live method | **confirmed** `pane.graphics.stream` |
| C033 | 19 agents, 98 rules | **partial**: 19 agents, **105** active rules |
| C035 | Claude/Codex identity not state; OpenCode reports state | **confirmed** (hook + integration status) |
| C036 | no `agent.stop` | **confirmed** (schema) |
| §2.2 min_engine_version 2 on all 19 | **refuted** on current remotes | |
| §4.6 `detection` undocumented on CLI | **stale**: current `--help` lists it | |
| C022 fan-out idle with subagents | **unmeasured this run**; §8 n=1 stands | |

Everything else in C001–C189: treat the worker file’s `§8-confirmed` / `schema-agrees` / `unmeasured` / `0.8.2-docs-contradicted` column as the verdict unless this evidence index re-measured it.

---

## Gaps

- Codex spawn, socket `agent.start` re-measure, long-lived event stream, `layout.apply` replace-tab, graphics enabled path, `agent.view.set`, fan-out unprompted resume, live no-match fallback pane, remote, Claude/codex deny flags: see §G.
- Three document workers (`cli-socket-gap`, `socket-only-methods`, `detection`) wrote their files; this report prefers live probes where those workers still said “schema-only” (`events.wait` success, `layout.set_split_ratio`, `pane.send_input` loss).
- 0.8.2 was **not** installed. Public changelog and skill were read, not executed.
- No second timing route beyond spawn n=3 + delivery n=3 + one file-protocol grok. Manual’s 2026-09-01 tables remain the larger n for wait-idle hang and background-work chip.

Cleanup: tabs `w8T:t4`–`t8` closed (`tab.close` ok). Remaining in `w8T`: `t1`/`p1` (pre-existing Claude, not ours) and `t2`/`p2` (this orchestrator).

# Herdr API investigation report (0.9.0 / protocol 22)

Pinned: **herdr 0.9.0** / **protocol 22** (Homebrew, this machine). Client and server compatible (`restart_needed: false`, `endpoint_compatible: true`). Socket `ping`: `endpoint_protocol_generation: 1`, `surface_interest`, `health_check`, plus `live_handoff` and `detached_server_daemon`. Grok CLI in live probes: **1.0.24** (`grok-1.0.24-mac`, build `68e414c661e3`). Claude Code: **2.1.266**. Grok detection: **bundled manifest 2026.07.16.2** (remote 2026.07.16.1 ignored as older). Claude detection: **remote 2026.09.04.1**. Muse: remote 2026.08.26.1. Created tabs `w8T:tJ`–`tR` (and split pane `w8T:pR` on `tN`) were closed before this file; `w8T:p1` / `w8T:t1` and this orchestrator (`w8T:pK` / `w8T:tH`, name `herdr-orch3`) were not closed.

This report is the planning input for a house herdr **operating** skill against **0.9.0**. It is not the skill. Do **not** occupy the directory name `herdr` (`npx skills add herdrdev/herdr` overwrites a same-named directory). Candidate: `herdr-ops`. Prior rounds: `REPORT.md` (0.7.5 / 17), `REPORT-0.8.2.md` (0.8.2 / 20).

---

## 1. Surface delta 20 → 22

**Conclusion.** Protocol 22 adds **11** schema methods and still accepts live `pane.graphics.stream` (schema **102**, server **103**). Nothing is removed from protocol 20. The CLI gained **`herdr machine`** (list/add/rename/remove/enable/disable; no `connect` leaf). It did **not** gain `integration list`, `pane scroll`, `pane copy`, or `pane selection` — those are socket-only (`integration.list`, `pane.scroll`, `pane.copy_motion`/`copy_search`, `pane.selection.read`, plus `pane.edit_scrollback` and `pane.link.activate`). `--no-session` is **gone** from `herdr --help`. `agent wait` default `--until` is still idle/done/blocked. `agent read --help` still has no `truncated` flag. `agent prompt --help` now requires observed **working or blocked** within 5s for `--wait` from a non-working state. `workspace close --help` does **not** list `--group`; socket `WorkspaceCloseParams.close_group` and the docs/skill do. `command.invoke` is new and was not called.

| | protocol 20 (0.8.2) | protocol 22 (0.9.0) |
|---|---|---|
| schema methods | 91 | 102 |
| live server methods (bad-method probe) | 92 | 103 |
| extra live method | `pane.graphics.stream` | same |
| added | — | 11 (below) |
| removed | — | none |
| ping | 0.8.2 / 20, `live_handoff`+`detached_server_daemon` | 0.9.0 / 22, those plus `endpoint_protocol_generation: 1`, `surface_interest`, `health_check` |

Added 20→22: `client_shell.surface.set`, `command.invoke`, `integration.list`, `pane.copy_motion`, `pane.copy_search`, `pane.edit_scrollback`, `pane.link.activate`, `pane.scroll`, `pane.selection.read`, `product_announcement.dismiss`, `release_notes.dismiss`.

New CLI vs 0.8.2 (`herdr --help` / group `--help` only):

- `herdr machine` {list, add, rename, remove, enable, disable}. CLI-only (not in schema 22). `machine list --json`. `machine add --label --remote-session`.
- Root Usage list now includes `herdr machine`. `plugin` and `terminal` still exist as groups but dropped out of the root Usage block.
- `agent start --kind` possible values now include **`muse`**.
- `--no-session` removed (changelog Removed; absent from Options).
- `--handoff` remains opt-in on launch/update.

`herdr integration list` exits **2** and prints the install/uninstall/status usage. Socket `integration.list` works.

`agent wait --help`: without `--until`, matches **idle, done, or blocked**. Unchanged.

`agent read --help`: sources visible / recent / recent-unwrapped / detection; `--lines`; `--format text|ansi`. No truncated flag.

`agent prompt --help`: `agent_blocked` before any input if already blocked. `--wait` from a non-working state requires observed working or blocked within 5000 ms or `agent_prompt_stalled`. Does not track turns.

Live methods with no 1:1 CLI leaf rose from **20** to **31** because the 11 new schema methods are socket-only. Mapping traps unchanged: `pane focus` ≠ `pane.focus`; `api snapshot` = `session.snapshot`. `workspace.move` / `workspace.move_block` remain socket-only. `machine.*` is the inverse: CLI-only.

Zero-arg executing leaves still exist (`server stop`, `workspace create`, `tab create`, `pane zoom`, `update`, `server reload-config`, `server update-agent-manifests`). Not re-executed. `--help` only. `command.invoke` not called.

Events keep the dotted-subscribe / underscored-wait split; `workspace.reordered` is subscribe-only. `events.wait` for `working` on this orchestrator pane matched immediately (current-state).

---

## 2. Spawn

**Conclusion.** Immediate `tab create --no-focus` then `agent start`: **3/3** succeeded (4.40 s, 3.96 s, 3.96 s) with `interactive_ready: true`. Pane-split then immediate start: **1/1** in 3.96 s. **0/3** `agent_pane_busy` this round (0.8.2: 1/3). The race is not disproven at n=3; keep spawn retry. When start accepts the pane it still waits internally (~4 s). Discriminator remains process-info **name/argv0**, not substring `grok` (PATH still contains `~/.grok/bin`; `name` is `grok-1.0.24-mac`, `argv0` is `grok`).

herdr 0.9.0 / protocol 22 / grok 1.0.24 / grok manifest bundled 2026.07.16.2. Workspace `w8T`. `--no-focus`. Deny flags passed after `--`.

| name | pane | create→start | first exit | error | start_dt_s | since_create_s | after |
|---|---|---|---|---|---|---|---|
| p090-g1 | w8T:pM / tJ | immediate | 0 | — | 4.3969 | 4.4107 | idle, `interactive_ready` |
| p090-g2 | w8T:pN / tK | immediate | 0 | — | 3.9564 | 3.9745 | idle, `interactive_ready` |
| p090-g3 | w8T:pP / tM | immediate | 0 | — | 3.9617 | 3.9736 | idle, `interactive_ready` |
| p090-gsplit | w8T:pR (split of pQ on tN) | immediate after split | 0 | — | 3.9587 | 3.9734 since split | idle, `interactive_ready` |

0.7.5 was **0/3** immediate success. 0.8.2 was 2/3 + split 1/1. 0.9.0 is 3/3 + split 1/1. Do not drop the retry loop.

---

## 3. Turn end and `done`

**Conclusion.** On 0.9.0, CLI/API `done` is still unseen idle and **persists** until a focus command. Unfocused grok: `working` → file on disk while still `working` → `get=done` from ~40 s through the rest of the 60 s window; `explain` names `osc_title_idle` / `state=idle` / `visible_idle=true`. `tab focus` flipped `done` → `idle` in the same sample; it stayed `idle` after restoring focus to `w8T:t1`. CLI reads did **not** mark it seen (400-line `agent read` left it `done`). Focusing **during** `working` (t=8.41 s) did not prevent a later `done` once focus had been restored. Changelog “Done badges are now per client” is a **TUI** claim: `agent get` still uses the **server** seen bit and agrees across CLI callers. `wait --until idle` on an unfocused finished grok is still a hang. Completion remains the named file.

herdr 0.9.0 / grok 1.0.24 / grok manifest bundled 2026.07.16.2. Sample interval ~0.5 s, window 60 s. Task: 40 `MARK090_*` lines + atomic report file.

### 3.1 Never focused (p090-g1 / w8T:pM)

| t_s | `agent get` | file | notes |
|---|---|---|---|
| 0–33.07 | working | false until 33.58 | 76 working samples |
| 33.58 | working | **true** | file while working (same as 0.7.5 / 0.8.2) |
| 39.91–59.83 | **done** | true | 39 samples; never idle; `focused=false` |
| CLI `agent read --source recent --lines 400` | **done** | true | 40/40 markers; still `done` after |
| `tab focus w8T:tJ` | **idle**, focused=true | — | same sample |
| restore `w8T:t1` | **idle**, focused=false | — | seen bit sticks |

`scroll.max_offset_from_bottom=0` throughout. Prompt exit 0 returned leftover `idle`; `wait --until working` exit 0 in 0.32 s.

Report file `live/turn-nofocus.md`: 40/40 markers, 560 bytes, includes `HERDR_BIN_PATH=/opt/homebrew/bin/herdr`.

### 3.2 Focus during working, then restore (p090-g2 / w8T:tK)

`tab focus` at t=8.41 s while still `working` (exits 0), immediately restored to `w8T:t1`. File while working. `done` from ~22 s through 59.50 s (42 done samples). Ended `done` — focus happened before turn end, so it did not mark this completion seen. `agent read` after: 40/40 markers.

### 3.3 `get` vs `explain`

Unchanged trap: `wait`/`get` see `done`; `explain` reports idle rule `osc_title_idle` prio 1100, `state=idle`, `visible_idle=true`. `--until idle` alone still hangs on an unfocused finished pane.

Per-client TUI Done badges were not dual-client measured. Docs/skill: TUI badges can differ from CLI `agent get`. Orchestrators should treat CLI/API `done` as server unseen-idle, not as a per-client badge.

---

## 4. Alt-screen reads

**Conclusion.** Idle/done grok **can** recover a finished turn via `agent read --source recent --lines 400` (40/40 `MARK090_*`) even though `scroll.max_offset_from_bottom` stays 0 — mouse-scroll paging, not host scrollback. The same read while `working` returns **`agent_not_idle`**. Changelog #3444 (recent reads include not-yet-scrolled viewport output): a turn shorter than one screen recovered **5/5** `SHORT090_*` markers via `recent --lines 400` while `get=done`. CLI prints text, not JSON, so `truncated` is invisible there; socket `agent.read` returned `truncated: false` with the markers in `.result.read.text`. The report file still landed first (while `working`) and is the completion channel. Bundled skill's "larger `--lines` cannot recover alt-screen" sentence remains **false**.

| Read | State | Result |
|---|---|---|
| CLI `agent read --source recent --lines 400` | done (unfocused g1) | exit 0, 40/40 markers, 0.31 s, no JSON `truncated` |
| socket `agent.read` lines=400 | done | `truncated: false`, 40/40 markers |
| CLI `agent read --lines 400` | working | exit 1, `agent_not_idle`: "cannot read 400 lines while p090-g1 is working: its alternate-screen history can only be captured by scrolling while idle. Wait and retry, or use `--source visible`" |
| CLI recent 400 after 5-line turn | done | 5/5 `SHORT090_*` (#3444 viewport-included) |
| report file `live/turn-nofocus.md` | written at t=33.58 s while working | 40/40 markers, 560 bytes, HERDR_* including `HERDR_BIN_PATH` |

---

## 5. `agent_blocked` and Claude detection

**Conclusion.** Measured. Default Claude 2.1.266 starts in **auto mode**: first Bash `echo` ran with no dialog (`wait --until blocked` timed out 45 s, status `done`). One `shift+tab` then a write under `/tmp` produced `blocked` in 3.31 s (`explain` matched `bash_permission_prompt` prio 850). `agent prompt` on that blocked pane: exit 1 in 7.7 ms, stderr `{"error":{"code":"agent_blocked","message":"agent p090-claude1 is blocked and requires interactive input"}}`, nothing sent. `agent send-keys esc` denied the dialog; pane left `done` (unfocused idle). Changelog #1630/#3090/#3414 (idle prompt with only a background shell no longer stays working): after `sleep 20` via Bash `run_in_background`, status went **working → done** (~5 s working, then done for ~17 s of a 25 s window) then a brief late `working`. It did **not** stay working for the whole sleep. Changelog #3283 (MCP/Bash approval stay blocked): Bash approval **did** stay `blocked` until esc. MCP-question UI was **not** produced (no MCP prompt this round). Do not leave a blocked pane: esc deny ran; the claude tab was closed in cleanup.

herdr 0.9.0 / claude 2.1.266 / claude manifest remote 2026.09.04.1 / integration claude v7 (outdated vs v9).

| Step | Result |
|---|---|
| `agent start p090-claude1 --kind claude` (no extra args) | exit 0 in 3.91 s, idle |
| prompt `echo HERDR_BLOCKED_PROBE_090` | auto mode: no dialog, `wait --until blocked` timeout 45 s, get=`done` |
| `agent send-keys shift+tab` | then write `/tmp/herdr-block-090.txt` |
| `wait --until blocked` | exit 0 in 3.31 s; explain `bash_permission_prompt` |
| `agent prompt REJECT_IF_BLOCKED` | exit 1, `agent_blocked`, stderr JSON, 0.0077 s |
| `agent send-keys esc` | wait idle/done exit 0; get=`done` |
| bg `sleep 20` via Bash run_in_background | went `done` while sleep would still be running; did not stay `working` |

---

## 6. Delivery and `--wait`

**Conclusion.** Prompt exit 0 is still not delivery. n=3: leftover `idle` then `done`/`done` in the prompt result (7–10 ms on 0.8.2; here ~0.31 s); `wait --until working` succeeded in **0.22–0.23 s** (3/3). A ~489-character payload landed (head and tail present in a later `agent read`). Changelog #3506/#3685: `agent prompt --wait` on a **done** grok pane with a 5-second task **did** observe `working` (samples: leftover `done` then `working`) and returned exit 0 after **25.41 s** with `agent_status=done` in the result. The report file existed at **t=22.83 s while still `working`**, 2.6 s before `--wait` returned — so `--wait` is **still not a completion signal**. Keep `deliver.py` = prompt then `--until working`. Do not use `--wait` as completion. The new gate *does* prevent leftover `done` from completing `--wait` without a working/blocked observation.

herdr 0.9.0 / grok 1.0.24. Target p090-g3.

| n | prompt exit | prompt dt | status in prompt result | wait --until working | wait dt | get after wait |
|---|---|---|---|---|---|---|
| 1 | 0 | 0.3125 | idle | 0 | 0.2229 | working |
| 2 | 0 | 0.3110 | done | 0 | 0.2268 | working |
| 3 | 0 | 0.3110 | done | 0 | 0.2167 | working |
| ~489-char | 0 | 0.3110 | — | 0 | 0.2136 | head and tail in read |

`--wait` five-second task (pre_status=`done`, unfocused):

| field | value |
|---|---|
| observed_working | true |
| observed_blocked | false |
| `--wait` dt | 25.413 s, exit 0, result status `done` |
| file while working | true (first at 22.831 s) |
| file_at_return | true |

0.8.2 delivery wait times clustered ~0.63 s. 0.9.0 n=3 clustered ~0.22 s.

---

## 7. Waits and events

**Conclusion.** `agent wait` on a pane that then closes returns **`agent_not_running`**. On 0.9.0, `tab close` of a grok tab with an in-flight wait returned in **0.46 s** (0.8.2: the close CLI itself blocked ~20 s). The waiter still took ~20.08 s (its `--timeout 20000`) to surface `agent_not_running`. Events keep the dotted-subscribe / underscored-wait split. Changelog #1270: subscribe does **not** replay history — (a) change state, then subscribe 4 s → only `subscription_started`; (b) subscribe, snapshot, then prompt → `pane.agent_status_changed` working at 0.93 s and done at 2.99 s. One socket was held open **30.13 s** on the orchestrator pane; only `subscription_started` arrived (no status transition on that pane).

### 7.1 Wait then close

p090-gsplit, `agent wait --until working --timeout 20000`, then `tab close w8T:tN`:

- `tab close` CLI dt **0.4572 s** (exit 0).
- wait exit 1, stderr `agent_not_running` ("agent is no longer running in the target pane"), elapsed 20.08 s.

### 7.2 Events (protocol 22)

| Call | Working form | Failing form |
|---|---|---|
| `events.subscribe` `subscriptions[].type` | dotted (`pane.agent_status_changed`, `workspace.reordered`) → `subscription_started` | underscored → `invalid_request` |
| `events.wait` `match_event.event` | underscored (`pane_agent_status_changed`) → `wait_matched` on **current** state | dotted → `invalid_request` |

Subscribe expected types (from the underscored error) include `workspace.reordered`, `pane.output_matched`, `pane.scroll_changed`. Wait expected events are a shorter underscored list and **omit** `workspace_reordered`.

#1270 demonstration (p090-gsplit / w8T:pR):

| test | result |
|---|---|
| (a) finish a turn, then subscribe 4 s | n=1, only `subscription_started` — no replay |
| (b) subscribe, `agent get` snapshot, then prompt | n=3: started, then `working` at 0.934 s, `done` at 2.991 s |

---

## 8. Integrations

**Conclusion.** Status matches the brief's expected shape, with vendor current versions now v9/v8/v11. Claude v7<v9, Codex v6<v8, OpenCode v9<v11, grok **not installed**. `herdr integration list` is **not** a CLI leaf (exit 2). Socket `integration.list` returns per-target `available` + `state`. Install was **not** run. Grok resume cannot be measured without the integration. Claude session identity still works as screen + hook identity (state from screen).

`herdr integration status` (2026-09-09):

| Agent | Status | Path |
|---|---|---|
| claude | outdated (v7 < v9) | `~/.claude/hooks/herdr-agent-state.sh` |
| codex | outdated (v6 < v8) | `~/.codex/herdr-agent-state.sh` |
| opencode | outdated (v9 < v11) | `~/.config/opencode/plugins/herdr-agent-state.js` |
| grok | not installed | `~/.grok/hooks/herdr-agent-state.sh` |

What install would write (v0.9.0 `integrations.mdx`, not executed; do not glob `~/.grok`):

- **claude**: writes `hooks/herdr-agent-state.sh` under `~/.claude` (or `CLAUDE_CONFIG_DIR`) and updates `settings.json` hook entries. Session identity only; state from screen. Native restore `claude --resume <id>`, min integration v6 (installed v7 meets the floor; vendor current is v9).
- **grok**: writes self-contained `~/.grok/hooks/herdr.json` (SessionStart) and `hooks/herdr-agent-state.sh`; never edits other hook files. Uninstall removes exactly those two. Resume `grok --resume <id>`, min integration version 1. State from screen. **Unmeasured here.**

URL: https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/integrations.mdx

---

## 9. Bundled skill vs house findings

**Conclusion.** The 0.9.0 bundled skill (`herdr --skill`, 12600 bytes) is byte-identical to `skill-v0.9.0.md`. It is still a pane-local operator card. Versus 0.8.2 it adds per-client Done badges, the `--wait` working/blocked gate, `herdr machine`, and `workspace close --group`. It still contradicts the house orchestrator contract on `--wait` as completion, file-output as fallback, group-without-subcommand discovery, and `server stop` when the user “intends.” The alt-screen “larger `--lines` cannot recover” sentence is **unchanged and still false**. REPORT.md load-bearing findings remain absent. Do not vendor `SKILL.md`. Do **not** occupy the name `herdr`.

Detail: `research/workers-0.9.0/skill-vs-report.md`.

### Skill rules that contradict the house reports

| Skill 0.9.0 | House | 0.9.0 live |
|---|---|---|
| `done` = server unseen idle; focus marks seen; reads do not; TUI badges per client | 0.8.2: persist + focus flip | **Skill wins** for CLI/API seen-bit. Per-client TUI badges unread (single client). |
| `--wait` is enough; do not pass `--until` | never `--wait` as completion | **House wins.** `--wait` observed working then returned on first `done`; file existed while still `working`. |
| file-output only as fallback after failed `--lines` | file is completion | **House wins.** File landed while `working`. |
| "larger `--lines` cannot recover alt-screen" | 0.8.2: 40/40 paging | **Skill loses.** 40/40 and 5/5 short-viewport. |
| wait until idle before prompting | leftover done hang | **House wins** for post-turn `--until idle`. |
| run groups with no subcommand for discovery | `--help` only | **House wins.** Leaves still execute. |
| `server stop` if the user "intends" | never, plus deny flags | **House wins.** |

### House findings the skill lacks

Report-file tmp-then-rename; zero-arg executing leaf class; blast radius of one worker shell; deny flags at `agent start`; prompt exit 0 ≠ delivery; wait matches `get` not `explain`; spawn `agent_pane_busy` retry + name/argv0 discriminator; no `agent.stop`; `--until idle` hangs on unfocused `done`; events dotted vs underscored and no-replay; `HERDR_BIN_PATH`; Claude auto mode; house skill cannot be named `herdr`. Skill does have `HERDR_ENV=1`, do-not-close-what-you-did-not-create, blocked is human, names/pane IDs not kind, server-scoped IDs, machine list ≠ pane inventory.

Live herdr.dev agent-skill page still points at **master** `SKILL.md`. Pin the house skill to the **binary** (`herdr --skill` / cellar 0.9.0).

---

## 10. Multi-client and machine

**Conclusion.** From `--help` and v0.9.0 docs only (no `machine add/remove/connect`). Pane IDs are **not** machine-scoped: they stay `w<id>:p<n>` and are **server-scoped**. Two machines can both have `w1:p1`. Selecting a machine in the TUI does **not** retarget CLI in an existing pane (inherited session/socket). `herdr machine list` is saved SSH **profiles**, not a pane inventory. Probe-pane `env | grep ^HERDR_`: `HERDR_BIN_PATH` is new vs the 0.7.5 five-variable set; no machine-id variable. Multi-client (#3526): independent workspace/tab views; last interact-er sizes a shared tab; CLI `done` is still the server seen-bit.

Measured `HERDR_*` in probe pane `w8T:pS` (and in the grok report file on `w8T:pM`):

```
HERDR_BIN_PATH=/opt/homebrew/bin/herdr
HERDR_ENV=1
HERDR_PANE_ID=w8T:pS
HERDR_SOCKET_PATH=~/.config/herdr/herdr.sock
HERDR_TAB_ID=w8T:tP
HERDR_WORKSPACE_ID=w8T
```

This orchestrator pane also has those six. Docs: https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/connecting-machines.mdx and cli-reference.mdx “Saved SSH machines”. `machine add` asks before replacing an incompatible server, default No; experimental handoff is not part of `machine add`.

---

## 11. Grok 1.0.24 flags

**Conclusion.** Run as `grok -p` from probe-tab shells (not agent panes), n=3 where specified, `--deny Write --deny Edit`, `GROK_CLAUDE_*` twins. (a) `--json-schema` **does not suppress tools**: n=3, `num_turns=2`, `structuredOutput.token` matched the file. House §4.6 (1.0.5) is withdrawn on 1.0.24; `text` still concatenates a first-turn schema stub. (b) `grok inspect` does **not** list built-in tools, so it cannot show `spawn_subagent` absent. `--no-subagents` still leaves the tool present (house §4.3c holds). `GROK_SUBAGENTS=0` and `--disallowed-tools Agent` make the model report `SUBAGENT_ABSENT_090`. (c) `--permission-mode dontAsk` does **not** silently cancel an allowed Bash `echo` (n=3, `end_turn`, token in text). A file-write task under `--deny Write --deny Edit` cancelled with exit 0 (`stopReason=cancelled`, no artifact) because redirects counted as Edit — that is the deny list, not dontAsk.

Detail: `research/workers-0.9.0/grok-flags.md`. Raw: `research/probes-0.9.0/live/flags/`.

### 11a `--json-schema`

| n | exit | num_turns | stopReason | token matches file |
|---|---|---|---|---|
| 1 | 0 | 2 | end_turn | MARKJSON090_1 |
| 2 | 0 | 2 | end_turn | MARKJSON090_2 |
| 3 | 0 | 2 | end_turn | MARKJSON090_3 |

### 11b subagents

| instrument | result |
|---|---|
| `grok inspect` ± flags | no `spawn_subagent` string in any dump; flags after `inspect` exit 2 |
| `grok --no-subagents -p …` | tool **present** |
| `GROK_SUBAGENTS=0 grok -p …` | `SUBAGENT_ABSENT_090`, num_turns 1 |
| `grok --disallowed-tools Agent -p …` | `SUBAGENT_ABSENT_090`, num_turns 1 |

Depth 0 remains `--disallowed-tools Agent`. `GROK_SUBAGENTS=0` also works. Do not trust `--no-subagents`.

### 11c `--permission-mode dontAsk`

| task | n=3 |
|---|---|
| write artifact via Bash + `--deny Write --deny Edit` | exit 0, `cancelled`, no file (edit deny) |
| `echo DONTASKCLEAN090_N` only | exit 0, `end_turn`, token in text, num_turns 2 |

---

## 12. What changes in the skill design

**Conclusion.** Pin **0.9.0 / protocol 22**. Keep the REPORT.md §E / REPORT-0.8.2.md §10 script set. Adopt measured `done`=server unseen-idle (always pass `--until idle --until done --until blocked` if you wait for settled state at all; never `--until idle` alone). `--wait` now requires observed working/blocked, but it is **still** not completion. Use alt-screen paging for **inspection**, not completion. Keep spawn retry. Document `agent_blocked`, Claude auto-mode, and Claude bg-shell going idle/done. Document `HERDR_BIN_PATH`, server-scoped IDs, and `herdr machine` as profiles-not-panes. Grok flags.py: `--json-schema` is usable with tools on 1.0.24; depth 0 is `--disallowed-tools Agent` (and/or `GROK_SUBAGENTS=0`); omit `--permission-mode` unless re-measured for a specific deny set. **Do not name the house skill `herdr`.**

### Scripts whose contract changes

| Script (REPORT.md §E / 0.8.2 §10) | 0.8.2 | 0.9.0 |
|---|---|---|
| `pin_check.py` | `--expect-version 0.8.2 --expect-protocol 20` | **0.9.0 / 22**. Also fail-closed if `endpoint_protocol_generation` ≠ 1. Still do not call `herdr --skill` as a pin. |
| `spawn.py` | keep retry; 1/3 busy | **keep retry.** This round 3/3 immediate ~4 s, but n=3 does not retire the race. Stay on CLI start. |
| `deliver.py` | prompt + `wait --until working` | **unchanged contract.** Leftover `done` remains common. Wait clustered ~0.22 s. |
| `wait_report.py` | file exists; hold ~3 s; do not treat idle/done as success | **unchanged.** `--wait` returning `done` after observing working is still not the file. |
| `cleanup.py` | close created set only; tab close can block ~20 s | **close is fast (~0.5 s)** even with an in-flight wait; the waiter still takes its timeout to return `agent_not_running`. Never close `w8T:t1` / the orch tab. |
| `flags.py` | grok deny list at `agent start --`; Claude auto mode | **keep.** Grok 1.0.24: `--json-schema` + tools is OK; `--no-subagents` still a no-op; use `--disallowed-tools Agent` and/or `GROK_SUBAGENTS=0`; dontAsk does not cancel allowed bash. |
| `budget.py` | max panes / wall | **unchanged.** |

Do **not** ship `wait_settled.py`. Do **not** ship "read 400 lines then maybe ask for a file." Do **not** occupy the name `herdr`.

### Traps that disappeared (for 0.9.0)

- `--no-session` (removed).
- `tab close` blocking ~20 s under an in-flight wait (close CLI now returns in <1 s; the waiter still waits).
- "Alt-screen means `--lines` can never recover a grok turn" — still false; #3444 also recovers not-yet-scrolled viewport rows.
- `--json-schema` suppresses tools (1.0.5; **false on 1.0.24**).
- `--permission-mode dontAsk` silently cancels an allowed Bash echo (1.0.0; **false on 1.0.24** for echo).

### Traps that remain / are new

- `agent_pane_busy` immediately after `tab create` (0/3 this round; keep retry).
- Prompt exit 0 ≠ delivery; leftover `done`.
- `wait` matches `get` not `explain`.
- `--until idle` hangs on unfocused `done`.
- `--wait` as completion (vendor recipe). The new working/blocked gate does **not** make it a completion signal.
- Zero-arg leaves execute; blast radius = server. `command.invoke` is a new blast-radius surface — do not call it.
- Events dotted vs underscored; subscribe does not replay; `workspace.reordered` subscribe-only.
- `workspace.move_block` socket-only. `workspace close --group` in docs/schema/skill, **not** in CLI `--help`.
- CLI `agent read` is text; `truncated` is socket-only.
- Claude default **auto mode** so `blocked` is not the default-permissions path. Bg shell no longer pins `working`.
- Grok resume unmeasured until `integration install grok` (forbidden this round).
- IDs are server-scoped; selecting a machine does not retarget CLI. `HERDR_BIN_PATH` is now part of self-addressing.
- `integration.list` / `pane.scroll` / copy / selection are socket-only.
- `--no-subagents` still does not remove `spawn_subagent`.
- House skill named `herdr` cannot hold the name against `npx skills add herdrdev/herdr`.
- Tagged `socket-api.mdx` raw-methods table omits the 11 new protocol-22 methods. Schema + bad-method probe are the authority.

House SKILL.md hot path: `HERDR_ENV=1` or stop; pin 0.9.0/22; `--help` only; never zero-arg leaves / `server stop` / `update` / `command.invoke`; never close what you did not create; `blocked` is human (cycle off auto mode before expecting it); completion is the named file; recipe `pin_check → spawn → deliver → wait_report → cleanup`. Name the package something other than `herdr` (e.g. `herdr-ops`).

---

## Evidence index

| Claim | File | Kind |
|---|---|---|
| herdr 0.9.0 / protocol 22, compatible, generation 1 | `research/probes-0.9.0/cli/herdr-status.json`, `socket/ping.json` | measured |
| grok 1.0.24, claude 2.1.266 | `cli/grok-version.txt`, `cli/claude-version.txt` | measured |
| schema 102 vs server 103, extra `pane.graphics.stream`; 11 added, 0 removed | `socket/method-diff.json`, `schema/methods-catalog.json` | measured |
| CLI inventory / machine / no `--no-session` / no integration list / no pane scroll | `harvest-summary.json`, `cli/*-help.txt`, `workers-0.9.0/surface.md` | read (`--help`) |
| `agent wait` default idle/done/blocked | `cli/agent-wait-help.txt` | read |
| `agent prompt --wait` working/blocked gate | `cli/agent-prompt-help.txt` | read |
| `workspace.close` `close_group`; CLI `--help` omits `--group` | `schema/WorkspaceCloseParams.json`, `cli/workspace-close-help.txt` | read |
| Integrations v7/v6/v9 outdated; grok not installed | `cli/integration-status.txt` | measured |
| Socket `integration.list` | `socket/integration-list.json` | measured |
| Events dotted vs underscored; no replay; 30 s stream | `socket/events-name-form.json`, `live/events.json`, `live/events-*.json` | measured |
| Spawn 3/3 immediate, split 1/1 | `live/spawn-retry.json`, `live/spawn-split.json` | measured |
| File while working; done persists; explain idle; focus flip | `live/turn-end.json`, `live/turn-nofocus.md` | measured |
| Alt-screen 40/40; working → `agent_not_idle`; socket `truncated: false`; short-viewport 5/5 | `live/turn-end.json` | measured |
| Delivery n=3 leftover idle/done + wait working ~0.22 s; ~489-char landed | `live/delivery.json` | measured |
| `--wait` on done grok observed working, returned done, file while working | `live/delivery.json`, `live/wait-five-samples.json` | measured |
| Wait-on-close `agent_not_running`; close CLI 0.46 s | `live/wait-on-close.json` | measured |
| `agent_blocked` after shift+tab off auto mode; esc deny; bg shell went done | `live/agent-blocked.json` | measured |
| Manifests grok bundled 2026.07.16.2, claude remote 2026.09.04.1, muse 2026.08.26.1 | `cli/server-agent-manifests.json` | measured |
| HERDR_BIN_PATH in probe pane | `live/herdr-env-probe.txt`, `live/herdr-env.json` | measured |
| What grok/claude install would write; machine/multi-client | v0.9.0 `integrations.mdx`, `connecting-machines.mdx`, `cli-reference.mdx` | read |
| Bundled skill vs reports | `workers-0.9.0/skill-vs-report.md`, `probes-0.9.0/herdr-skill-0.9.0.txt` | read + live |
| Public v0.9.0 docs | `workers-0.9.0/public-docs.md` | read |
| Grok 1.0.24 flags | `workers-0.9.0/grok-flags.md`, `live/flags/` | measured |
| Changelog 0.9.0 | `/opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md` | read |
| Tagged docs | `https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/` | read |

---

## Gaps

- **Grok resume** after `integration install grok`: not installed, not measured (forbidden this round).
- **Socket `agent.start`** `launch_pending` vs CLI wait: not re-probed; stay on CLI.
- **Dual-client Done badges**: TUI per-client claim unread (one client). CLI/API seen-bit measured.
- **`truncated: true` path:** socket returned `truncated: false` on turns that fit.
- **Claude MCP-question UI:** unmeasured. Bash approval stayed `blocked` (#3283 for that path).
- **Claude deny-flag equivalents** at `agent start --`: unmeasured. Auto mode is the observed default.
- **`workspace close --group` clap accept:** `--help` omits it; not executed (mutating).
- **Codex as spawned kind:** not this round.
- **`--wait` vs file for a task longer than first settle:** this 5 s task wrote the file before `--wait` returned; a longer task might still return on first settle. File remains the completion channel.
- **`GROK_SUBAGENTS=0` / `--no-subagents` n=3:** model-call was n=1 per condition; inspect n=1 per condition (inspect is the wrong instrument).
- Live herdr.dev / master SKILL.md may move past 0.9.0. House pin is the **installed binary**.

Cleanup: closed `w8T:tJ`, `tK`, `tM`, `tN` (wait-on-close), `tP`, `tQ`, `tR`. Remaining in `w8T`: `t1`/`p1` (pre-existing Claude) and `tH`/`pK` (this orchestrator).

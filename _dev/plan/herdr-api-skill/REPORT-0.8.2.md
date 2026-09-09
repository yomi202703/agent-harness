# Herdr API investigation report (0.8.2 / protocol 20)

Pinned: **herdr 0.8.2** / **protocol 20** (Homebrew, this machine). Client and server compatible (`restart_needed: false`). Grok CLI in live probes: **1.0.24** (`grok-1.0.24-mac`, build `68e414c661e3`). Claude Code: **2.1.266**. Grok detection: **bundled manifest 2026.07.16.2** (remote 2026.07.16.1 ignored as older). Claude detection: **remote 2026.09.04.1**. Created tabs `w8T:tB`–`tF` (and split panes on `tE`) were closed before this file; `w8T:p1` / `w8T:t1` and this orchestrator (`w8T:pB` / `w8T:tA`, name `herdr-orch2`) were not closed.

This report is the planning input for a house `herdr` skill against **0.8.2**. It is not the skill. First-round 0.7.5 report: `REPORT.md`.

---

## 1. Surface delta 17 → 20

**Conclusion.** Protocol 20 adds two schema methods (`pane.input.set`, `workspace.move_block`) and still accepts live `pane.graphics.stream` (schema **91**, server **92**). The CLI gained `plugin`, `terminal` (including `terminal title set/clear`), and `pane input`. `workspace.move` / `workspace.move_block` remain socket-only. `agent wait` default `--until` is still idle/done/blocked. `agent read --help` still does not mention `truncated` (the field exists on the socket result). `agent prompt --help` now documents `agent_blocked`. Events keep the dotted-subscribe / underscored-wait split; `workspace.reordered` is a subscribe type. Socket-only count dropped from 32 to **20** because `plugin.*` and `client.window_title.*` gained CLI.

| | protocol 17 (0.7.5) | protocol 20 (0.8.2) |
|---|---|---|
| schema methods | 89 | 91 |
| live server methods (bad-method probe) | 90 | 92 |
| extra live method | `pane.graphics.stream` | same |
| added | — | `pane.input.set`, `workspace.move_block` |
| ping | version 0.7.5, protocol 17 | version 0.8.2, protocol 20, `live_handoff`+`detached_server_daemon` |

New CLI vs 0.7.5 (`herdr --help` / group `--help` only):

- Root `--skill`. AI footer: agent-guide.md, llms.txt, `herdr --skill`.
- `herdr plugin` {install,uninstall,link,unlink,enable,disable,list,config-dir,action list/invoke,log list,pane open/focus/close}.
- `herdr terminal` {attach, session control/observe, title set/clear} — CLI for `client.window_title.*`.
- `herdr pane input --right-click herdr|pane` — CLI for `pane.input.set`.
- `herdr workspace` still has **no** `move` / `move-block` leaves.
- `herdr integration install` targets now include `qwen`, `antigravity-cli`, `grok`.
- `herdr agent start --kind` includes `qwen` (and `maki`). Live herdr.dev lists `muse`; this binary `--help` does not.

`agent wait --help`: without `--until`, matches **idle, done, or blocked**. Unchanged.

`agent read --help`: sources visible / recent / recent-unwrapped / detection; `--lines`; `--format text|ansi`. No truncated flag.

`agent prompt --help`: "If the agent is already blocked, submission is rejected with **agent_blocked** before any input is sent." Also restates 5s `agent_prompt_stalled` and that `--wait` does not track turns.

`agent start --help`: success = expected agent detected and ready for input. Default timeout 30000 ms (max 300000).

Live methods with no 1:1 CLI leaf (**20**): `ping`, `server.live_handoff`, `workspace.move`, `workspace.move_block`, `tab.move`, `agent.view.set`, `agent.view.clear`, `pane.focus` (CLI `pane focus` is `pane.focus_direction`), `pane.send_input`, `pane.graphics.set/clear/info/stream`, `pane.clear_agent_authority`, `events.subscribe`, `events.wait`, `layout.export`, `layout.apply`, `layout.set_split_ratio`, `popup.close`. Mapping traps unchanged: `pane focus` ≠ `pane.focus`; `api snapshot` = `session.snapshot`.

Zero-arg executing leaves still exist (`server stop`, `workspace create`, `tab create`, `pane zoom`, `update`, `server reload-config`, `server update-agent-manifests`). Not re-executed. `--help` only.

---

## 2. Spawn

**Conclusion.** Changelog "`agent start` waits for new pane shells" is **partial**. Immediate `tab create --no-focus` then `agent start`: **2/3** succeeded (4.39 s, 3.88 s) with `interactive_ready: true`; **1/3** returned `agent_pane_busy` in 0.12 s (fg=`zsh`) and succeeded on a 250 ms retry (3.57 s). Pane-split then immediate start: **1/1** success in 3.97 s. When start accepts the pane it now waits internally (~4 s) instead of returning `launch_pending`. The busy race is not gone. Keep spawn retry. Discriminator remains process-info **name/argv0**, not substring `grok` (PATH still contains `~/.grok/bin`).

herdr 0.8.2 / protocol 20 / grok 1.0.24 / grok manifest bundled 2026.07.16.2. Workspace `w8T`. `--no-focus`. Deny flags passed after `--`.

| name | pane | create→start | first exit | error | start_dt_s | since_create_s | after |
|---|---|---|---|---|---|---|---|
| p082-g1 | w8T:pC / tB | immediate | 0 | — | 4.3908 | 4.4033 | idle, `interactive_ready` |
| p082-g2 | w8T:pD / tC | immediate | 1 | `agent_pane_busy` ("not an available shell"), fg=zsh | 0.1156 | 0.1349 | retry +0.25 s → exit 0 in 3.5676 s |
| p082-g3 | w8T:pE / tD | immediate | 0 | — | 3.8764 | 3.8904 | idle, `interactive_ready` |
| p082-gsplit | w8T:pG (split of pF on tE) | immediate after split | 0 | — | 3.9696 | 3.9809 since split | idle, `interactive_ready` |

0.7.5 was **0/3** immediate success. 0.8.2 is 2/3 + split 1/1. Do not drop the retry loop.

---

## 3. Turn end and `done`

**Conclusion.** On 0.8.2, `done` **is** unseen idle and **persists** until a focus command. Unfocused grok: `working` → file on disk while still `working` → `get=done` from ~19 s through minutes later; `explain` names `osc_title_idle` / `state=idle` the whole time. `tab focus` on that pane flipped `done` → `idle` in 11 ms; it stayed `idle` after restoring focus to `w8T:t1`. CLI reads did not mark it seen (60 s of `agent get`/`explain`/`read` left it `done`). Focusing **during** `working` (t=8.4 s) did not prevent a later `done` once focus had been restored. `wait --until idle` on an unfocused finished grok is still a hang. Completion remains the named file.

herdr 0.8.2 / grok 1.0.24 / grok manifest bundled 2026.07.16.2. Sample interval ~0.5 s, window 60 s. Task: 40 `MARK082_*` lines + atomic report file.

### 3.1 Never focused (p082-g1 / w8T:pC)

| t_s | `agent get` | file | notes |
|---|---|---|---|
| 0.02–18.94 | working | false until 15.267 | 37 samples |
| 15.267 | working | **true** | file while working (same as 0.7.5) |
| 19.47–59.87 | **done** | true | 78 samples; never idle |
| +minutes (continue probe) | done, focused=false | true | explain `matched_rule=osc_title_idle` |
| `tab focus w8T:tB` | **idle**, focused=true | — | 11 ms |
| restore `w8T:t1` | **idle**, focused=false | — | seen bit sticks |

`scroll.max_offset_from_bottom=0` throughout. Prompt exit 0 returned leftover `idle`; `wait --until working` exit 0 in 0.53 s.

### 3.2 Focus during working, then restore (p082-g2 / w8T:tC)

`tab focus` at t=8.38 s while still `working` (exits 0), immediately restored to `w8T:t1`. File at 22.47 s while `working`. `done` from 30.30–59.53 s. Ended `done` — focus happened before turn end, so it did not mark this completion seen.

### 3.3 `get` vs `explain`

Unchanged trap: `wait`/`get` see `done`; `explain` reports idle rule `osc_title_idle` prio 1100, `state=idle`, `visible_idle=true`. `--until idle` alone still hangs on an unfocused finished pane.

0.7.5: `done` was a flash then idle without focus. **That row is withdrawn for 0.8.2.** The 0.8.2 docs/skill definition is measured true. It is still not task completion.

---

## 4. Alt-screen reads

**Conclusion.** Idle/done grok **can** recover a finished turn via `agent read --source recent --lines 400` (40/40 `MARK082_*` markers) even though `scroll.max_offset_from_bottom` stays 0 — this is mouse-scroll paging, not host scrollback. The same read while `working` returns **`agent_not_idle`** (explicit message about alt-screen history). CLI prints text, not JSON, so `truncated` is invisible there; socket `agent.read` returned `truncated: false` with the markers in `.result.read.text`. The report file still landed first (while `working`) and is the completion channel. Bundled skill's "larger `--lines` cannot recover alt-screen" sentence is **false on 0.8.2**. Website automation docs are closer to the measurement.

| Read | State | Result |
|---|---|---|
| CLI `agent read --source recent --lines 400` | done (unfocused g1) | exit 0, 40/40 markers, ~0.30 s, no JSON `truncated` |
| socket `agent.read` lines=400 | done | `truncated: false`, 40/40 markers, 0.52 s |
| CLI `agent read --lines 400` | working | exit 1, `agent_not_idle`: "cannot read 400 lines while p082-g1 is working: its alternate-screen history can only be captured by scrolling while idle. Wait and retry, or use `--source visible`" |
| report file `live/turn-nofocus.md` | written at t=15.3 s while working | 40/40 markers, 521 bytes, HERDR_* IDs |

Docs (v0.8.2 agent-automation.mdx) say the paging read requires idle; this run also succeeded while `get=done` (explain idle). Working/blocked/unknown → `agent_not_idle` as documented.

---

## 5. `agent_blocked`

**Conclusion.** Measured. `agent prompt` on a blocked Claude pane returns exit 1, JSON on stderr `{"error":{"code":"agent_blocked","message":"agent p082-claude1 is blocked and requires interactive input"}}`, dt 7 ms, nothing sent. `agent send-keys esc` denied the dialog; pane left `done` (unfocused idle), not blocked. **Default Claude 2.1.266 on this machine starts in auto mode** (`auto mode on (shift+tab to cycle)`): a first `echo` ran with no dialog (`wait --until blocked` timed out 45 s, status `done`). One `shift+tab` switched to `manual mode on`; a write under `/tmp` then produced the permission UI ("Do you want to proceed?") and `blocked` in 6.23 s. House skill must cycle off auto mode (or pass Claude args that disable it) if it needs to observe `blocked`. Do not leave a blocked pane.

herdr 0.8.2 / claude 2.1.266 / claude manifest remote 2026.09.04.1 / integration claude v7 (outdated vs v8).

| Step | Result |
|---|---|
| `agent start p082-claude1 --kind claude` (no extra args) | exit 0 in 3.97 s, idle, session id reported (`herdr:claude`) |
| prompt `echo HERDR_BLOCKED_PROBE_082` | auto mode: command ran, no dialog, get=`done` |
| `agent send-keys shift+tab` | footer `manual mode on` |
| prompt write `/tmp/herdr-block2-082.txt` | `wait --until blocked` exit 0 in 6.23 s |
| `agent prompt REJECT_IF_BLOCKED` | exit 1, `agent_blocked`, stderr JSON, 0.007 s |
| `agent send-keys esc` | wait idle/done exit 0; get=`done` |

---

## 6. Delivery

**Conclusion.** Prompt exit 0 is still not delivery. n=3: each prompt returned leftover `done` in 7–10 ms; `wait --until working` then succeeded in **0.62–0.63 s** (3/3). A 500-character payload (changelog "wait briefly before Enter") landed: `wait --until working` 0.83 s, both first-20 and last-20 chars present in a later `agent read`. Keep `deliver.py` = prompt then `--until working`. Do not use `--wait`.

herdr 0.8.2 / grok 1.0.24. Target p082-g3.

| n | prompt exit | prompt dt | status in prompt result | wait --until working | wait dt | get after wait |
|---|---|---|---|---|---|---|
| 1 | 0 | 0.0081 | done | 0 | 0.6347 | working |
| 2 | 0 | 0.0103 | done | 0 | 0.6263 | working |
| 3 | 0 | 0.0075 | done | 0 | 0.6222 | working |
| 500-char | 0 | 0.0082 | — | 0 | 0.8341 | —; head and tail in read |

0.7.5 delivery wait times were 3.96 / 0.14 / 0.22 s. 0.8.2 n=3 clustered ~0.63 s.

---

## 7. Waits and events

**Conclusion.** `agent wait` on a pane that then closes returns **`agent_not_running`**. Close of a grok tab with an in-flight wait was **slow** (~20 s, equal to that wait's timeout), so "promptly" is "when the pane actually dies," not "milliseconds after `tab close` is issued." Events keep the 0.7.5 name-form split. `workspace.reordered` is present as a **dotted subscribe** type; `events.wait` does not list it among matchable events.

### 7.1 Wait then close

p082-gsplit, `agent wait --until working --timeout 20000`, then `tab close w8T:tE`:

- `tab close` itself took 19.71 s (exit 0).
- wait exit 1, stderr `agent_not_running` ("agent is no longer running in the target pane"), elapsed 20.11 s.

A second attempt (p082-g3, 60 s timeout) saw `tab close` block ~30.5 s; the waiter thread was not joined to completion. Use the first row: the error code is right; do not claim sub-second close under an in-flight wait.

### 7.2 Events (protocol 20)

| Call | Working form | Failing form |
|---|---|---|
| `events.subscribe` `subscriptions[].type` | dotted (`pane.agent_status_changed`, `workspace.reordered`) → `subscription_started` | underscored → `invalid_request` |
| `events.wait` `match_event.event` | underscored (`pane_agent_status_changed`) → `wait_matched` on **current** state | dotted → `invalid_request` |

Subscribe expected types (from the underscored error) include `workspace.reordered`, `pane.output_matched`, `pane.scroll_changed` (27 dotted names). Wait expected events are a shorter underscored list and **omit** `workspace_reordered`. `events.wait` for `working` on this orchestrator pane matched immediately (current-state, not only transitions).

---

## 8. Integrations

**Conclusion.** Status matches the brief. Claude v7<v8, Codex v6<v8, OpenCode v9<v10, grok **not installed**. `herdr integration install --help` now lists `grok`, `qwen`, `antigravity-cli`. Install was **not** run. Grok resume cannot be measured without the integration. Claude session identity still works (probe pane reported `herdr:claude` session id).

`herdr integration status` (2026-09-09):

| Agent | Status | Path |
|---|---|---|
| claude | outdated (v7 < v8) | `~/.claude/hooks/herdr-agent-state.sh` |
| codex | outdated (v6 < v8) | `~/.codex/herdr-agent-state.sh` |
| opencode | outdated (v9 < v10) | `~/.config/opencode/plugins/herdr-agent-state.js` |
| grok | not installed | `~/.grok/hooks/herdr-agent-state.sh` |

What install would write (v0.8.2 `integrations.mdx`, not executed; do not glob `~/.grok`):

- **claude**: writes `hooks/herdr-agent-state.sh` under `~/.claude` (or `CLAUDE_CONFIG_DIR`) and updates `settings.json` hook entries. Session identity only; state from screen. Native restore `claude --resume <id>`, min integration v6 (installed v7 meets the floor; vendor current is v8).
- **grok**: writes self-contained `~/.grok/hooks/herdr.json` (SessionStart) and `hooks/herdr-agent-state.sh`; never edits other hook files. Uninstall removes exactly those two. Resume `grok --resume <id>`, min integration version 1. State from screen. **Unmeasured here.**

URL: https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/integrations.mdx

---

## 9. Bundled skill vs house findings

**Conclusion.** The 0.8.2 bundled skill (`herdr --skill`, 10553 bytes) is a pane-local operator card. Several of its rules contradict the house orchestrator contract. Two of those contradictions are 0.8.2-true (`done` = unseen idle; alt-screen `--lines` *can* page). The rest remain skill bugs (`--wait` as completion, file as fallback, group-without-subcommand discovery). REPORT.md's load-bearing findings — named report file, zero-arg executing leaves, server blast radius, deny flags at `agent start`, prompt exit 0 ≠ delivery — are absent. Do not vendor `SKILL.md`. Occupy the name `herdr`.

Detail: `research/workers-0.8.2/skill-vs-report.md`.

### Skill rules that contradict REPORT.md (and 0.8.2 verdict)

| Skill | REPORT.md | 0.8.2 |
|---|---|---|
| `done` = unseen idle; focus marks seen; CLI reads do not | 0.7.5: done is a flash | **Skill wins.** Measured persist + focus flip |
| `--wait` is enough; do not pass `--until` | never `--wait` as completion | **REPORT.md wins.** `--wait` defaults idle/done/blocked; leftover `done` satisfies it |
| file-output only as fallback after failed `--lines` | file is completion, named in the brief | **REPORT.md wins.** File landed while `working`; read is inspection |
| "larger `--lines` cannot recover alt-screen" | 0.7.5 true | **Skill loses on 0.8.2.** 40/40 markers via paging |
| wait until idle before prompting | idle-before-ready / leftover done hang | **REPORT.md wins** for post-turn `--until idle` |
| run groups with no subcommand for discovery | `--help` only; zero-arg leaves execute | **REPORT.md wins.** Leaves still execute |
| `server stop` if the user "intends" | never, plus deny flags | **REPORT.md wins.** Blast radius unchanged in session-state.mdx |

### REPORT.md findings the skill lacks

Report-file tmp-then-rename; zero-arg executing leaf class; blast radius of one worker shell; deny flags at `agent start`; prompt exit 0 ≠ delivery; wait matches `get` not `explain`; spawn `agent_pane_busy` retry + name/argv0 discriminator; no `agent.stop`; `--tools` void / `--permission-mode` trap. Skill does have `HERDR_ENV=1`, do-not-close-what-you-did-not-create, blocked is human, names/pane IDs not kind.

Live herdr.dev agent-skill page already points at **v0.9.0** SKILL.md. Pin the house skill to the **binary** (`herdr --skill` / cellar 0.8.2), not herdr.dev.

---

## 10. What changes in the skill design

**Conclusion.** Pin 0.8.2 / protocol 20. Keep the REPORT.md §E script set. Adopt measured `done`=unseen-idle (always pass `--until idle --until done --until blocked` if you wait for settled state at all; never `--until idle` alone). Use alt-screen paging for **inspection**, not completion. Keep spawn retry. Document `agent_blocked` and Claude auto-mode. Do not copy the bundled `--wait` recipe.

### Scripts whose contract changes

| Script (REPORT.md §E) | 0.7.5 | 0.8.2 |
|---|---|---|
| `pin_check.py` | `--expect-version 0.7.5 --expect-protocol 17` | **0.8.2 / 20**. Fail-closed on mismatch. Still do not call `herdr --skill` as a pin (it prints vendor skill). |
| `spawn.py` | retry `agent_pane_busy` | **keep retry.** Immediate success is common (~4 s to ready) but 1/3 still busy. Split path also ~4 s. Stay on CLI start. |
| `deliver.py` | prompt + `wait --until working` | **unchanged contract.** Leftover `done` in prompt result is now the common case, not leftover idle. |
| `wait_report.py` | file exists; hold ~3 s; do not treat idle/done as success | **unchanged.** `done` persisting makes "wait until idle" even more wrong. |
| `cleanup.py` | close created set only | **unchanged.** `tab close` of a grok pane with an in-flight wait can block ~20 s. |
| `flags.py` | grok deny list at `agent start --` | **keep.** Add Claude note: default auto mode hides `blocked`; `shift+tab` cycles (0.8.2 changelog: send-keys preserves Shift on `shift+tab`). |
| `budget.py` | max panes / wall | **unchanged.** |

Do **not** ship `wait_settled.py`. Do **not** ship "read 400 lines then maybe ask for a file."

### Traps that disappeared (for 0.8.2)

- `done` as a one-sample flash that becomes idle without focus.
- "Alt-screen means `--lines` can never recover a grok turn" — false for idle/done paging (host scrollback still empty).
- `plugin.*` socket-only (now a CLI group).
- `client.window_title.*` socket-only (`herdr terminal title`).
- `agent_blocked` undocumented (help + live reject-without-send).
- Grok integration absent from the install list (present; **not installed here**).

### Traps that remain / are new

- `agent_pane_busy` immediately after `tab create` (1/3).
- Prompt exit 0 ≠ delivery; leftover `done`.
- `wait` matches `get` not `explain`.
- `--until idle` hangs on unfocused `done`.
- `--wait` as completion (vendor recipe).
- Zero-arg leaves execute; blast radius = server.
- Events dotted vs underscored; `workspace.reordered` subscribe-only.
- `workspace.move_block` socket-only.
- CLI `agent read` is text; `truncated` is socket-only.
- Claude default **auto mode** so `blocked` is not the default-permissions path.
- Grok resume unmeasured until `integration install grok` (forbidden this round).
- Live herdr.dev has already moved past 0.8.2 (skill URL v0.9.0; per-client Done badge language).

House SKILL.md hot path: `HERDR_ENV=1` or stop; pin 0.8.2/20; `--help` only; never zero-arg leaves / `server stop` / `update`; never close what you did not create; `blocked` is human (cycle off auto mode before expecting it); completion is the named file; recipe `pin_check → spawn → deliver → wait_report → cleanup`.

---

## Evidence index

| Claim | File | Kind |
|---|---|---|
| herdr 0.8.2 / protocol 20, compatible | `research/probes-0.8.2/cli/herdr-status.json`, `socket/ping.json` | measured |
| grok 1.0.24, claude 2.1.266 | `cli/grok-version.txt`, `cli/claude-version.txt` | measured |
| schema 91 vs server 92, extra `pane.graphics.stream`; added `pane.input.set`, `workspace.move_block` | `socket/method-diff.json`, `schema/methods-catalog.json` | measured |
| CLI inventory / new plugin+terminal+pane input | `harvest-summary.json`, `cli/*-help.txt` | read (`--help`) |
| `agent wait` default idle/done/blocked | `cli/agent-wait-help.txt` | read |
| `agent_blocked` in prompt help | `cli/agent-prompt-help.txt` | read |
| Integrations v7/v6/v9 outdated; grok not installed | `cli/integration-status.txt` | measured |
| Events dotted vs underscored; `workspace.reordered` subscribe | `socket/events-name-form.json` | measured |
| Spawn 2/3 immediate, 1/3 busy, split 1/1 | `live/spawn-retry.json`, `live/spawn-split.json` | measured |
| File while working; done persists; explain idle | `live/turn-end.json` | measured |
| Focus flips done→idle | `live/focus-done-pane.json`, `live/continue-results.json` | measured |
| Alt-screen 40/40; working → `agent_not_idle`; socket `truncated: false` | `live/turn-end.json`, `live/socket-read-g1.json`, `live/turn-nofocus.md` | measured |
| Delivery n=3 leftover done + wait working ~0.63 s; 500-char landed | `live/delivery.json` | measured |
| Wait-on-close `agent_not_running` | `live/wait-on-close.json` | measured |
| `agent_blocked` after shift+tab off auto mode; esc deny | `live/retry-blocked.json`, `live/agent-blocked.json` | measured |
| Manifests grok bundled 2026.07.16.2, claude remote 2026.09.04.1 | `cli/server-agent-manifests.json` | measured |
| What grok/claude install would write | `docs/integrations.mdx` (v0.8.2 tag) | read |
| Bundled skill vs REPORT.md | `workers-0.8.2/skill-vs-report.md`, `probes/docs/herdr-skill-0.8.2.txt` | read + live |
| Public v0.8.2 docs vs live herdr.dev | `workers-0.8.2/public-docs.md` | read |
| Surface gap table | `workers-0.8.2/surface.md` | measured |
| Changelog 0.8.0–0.8.2 | `/opt/homebrew/Cellar/herdr/0.8.2/CHANGELOG.md` | read |
| Tagged docs | `https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/` | read |

---

## Gaps

- **Grok resume** after `integration install grok`: not installed, not measured (forbidden this round).
- **Socket `agent.start`** `launch_pending` vs CLI wait: not re-probed; stay on CLI.
- **Long-lived `events.subscribe` stream** (keep socket open, capture pushes): subscribe/wait name-form only.
- **`layout.apply` replace-tab / graphics enabled / `agent.view.set` / fan-out unprompted resume / remote**: still open from REPORT.md §G; out of this brief.
- **Wait-on-close latency:** error code confirmed; `tab close` of a grok pane with an in-flight wait blocked ~20 s, so sub-second-after-issue was not isolated.
- **`truncated: true` path:** socket returned `truncated: false` on a turn that fit. No measurement of a turn large enough to omit rows.
- **Claude deny-flag equivalents** at `agent start --`: unmeasured. Auto mode is the observed default.
- **Codex as spawned kind:** not this round.
- Live herdr.dev is already past 0.8.2 (skill URL v0.9.0). House pin is the **installed binary**.

Cleanup: closed `w8T:tB`, `tC`, `tD`, `tE`, `tF`. Remaining in `w8T`: `t1`/`p1` (pre-existing Claude) and `tA`/`pB` (this orchestrator).

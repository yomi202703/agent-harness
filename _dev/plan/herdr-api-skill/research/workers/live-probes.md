# Live probes (orchestrator), herdr 0.7.5 / protocol 17, 2026-09-02

Created only inside workspace `w8T`. Grok CLI `grok-1.0.13-mac`. Manifest for grok: **bundled 2026.07.16.2** (remote 2026.07.16.1 ignored as older). Recorded in `research/probes/live/`.

## Spawn retry (`tab create --no-focus` → `agent start --kind grok`)

Source: `spawn-retry.json`, `followup.json`.

| name | pane | attempt 1 | later |
|---|---|---|---|
| probe-g1 | w8T:p7 | 255 ms, exit 1 `agent_pane_busy`, fg=`path_helper`+`zsh` | attempt 2 at +3.75 s, exit 0, CLI `start` itself 3.22 s, `interactive_ready: true` |
| probe-g2 | w8T:p8 | 80 ms, `agent_pane_busy`, fg=`env`/`brew shellenv`+`zsh` | **false occupied abort**: process-info JSON contains `~/.grok/bin` in Homebrew PATH, so a `grep grok` treats an empty shell as occupied. Delayed start later (shell ready): exit 0 in 3.34 s |
| probe-g3 | w8T:p9 | ~104 ms, `agent_pane_busy` | started true (retry) |

Immediate start after `tab create`: **0/3** (n=3). Retry ~150 ms later or after delay: **3/3** eventually (g2 only after the PATH-grep bug was bypassed). CLI `start` success duration ~3.2–3.3 s (interactive_ready wait). `agent_pane_busy` JSON is on **stderr**, stdout empty. Skill script must not substring-match `grok` in process-info; match `foreground_processes[].name` (`grok-1.0.13-mac`) or argv0.

## Prompt delivery (n=3 on probe-g3)

Source: `live-results.json` `delivery_n3`.

| n | prompt exit | prompt `agent_status` in result | wait `--until working` | wait dt |
|---|---|---|---|---|
| 1 | 0 | idle | exit 0 working | 3.96 s |
| 2 | 0 | done | exit 0 working | 0.14 s |
| 3 | 0 | done | exit 0 working | 0.22 s |

Prompt exit 0 is not delivery: result still idle or even **done** (n=2,3 — leftover turn-end status). `wait --until working` confirmed 3/3.

probe-g1 file prompt: prompt→working 3.18 s.

## Report-file completion (probe-g1)

Source: `grok-rpt-result.md`, `file_wait_samples`.

- File appeared while `agent_status` still **working** (first sample working/file=false; last working/file=true; 25 samples × 0.5 s ≈ 12.5 s).
- `wait --until idle --until blocked --until done` then returned **done** in 4.66 s (`get_after_terminal_wait` = done).
- Later followup: `get` = **idle**, `explain.state` = idle, `matched_rule` = `osc_title_idle` prio 1100. `done` did not persist until "seen" (pane never focused). 0.8.2 public docs (`done` = unseen idle) do **not** match this 0.7.5 observation: done is a turn-end flash, then idle, without a focus/seen bit.
- `pane.scroll.max_offset_from_bottom` = 0 on the grok pane. `agent read --source recent --lines 40` returned the current TUI frame (thoughts + "Worked for 17s"), not a transcript. File on disk had all 20 PROBE_LINE_* rows. Env IDs in file: `HERDR_PANE_ID=w8T:p7`, `HERDR_TAB_ID=w8T:t6`, `HERDR_WORKSPACE_ID=w8T`.

## Socket-only methods measured

| method | result |
|---|---|
| `plugin.list` / `plugin.action.list` | ok, empty arrays (no plugins installed) |
| `layout.export` | ok, BSP tree (`type: pane` or `split`) |
| `layout.apply` | created tab `w8T:t5` with panes p5/p6, labels, cwd preserved, `focus: false` honored |
| `layout.set_split_ratio` | 0.5 → 0.6 on applied tab |
| `events.subscribe` dotted `pane.agent_status_changed` + `pane_id` | `subscription_started` |
| `events.subscribe` underscored `pane_agent_status_changed` | `invalid_request` unknown variant; error enumerates **dotted** types (workspace.*, tab.*, pane.*, layout.updated, …) — larger than schema `SubscriptionEventKind` (3 values) |
| `events.subscribe` `pane.created` | `subscription_started` |
| `events.wait` missing `match_event` | invalid_request |
| `events.wait` dotted event name | unknown variant; expected **underscored** EventKind |
| `events.wait` underscored + pane_id, no agent_status | missing field `agent_status` |
| `events.wait` `pane_created` | `unsupported_event_wait_match`: "currently supports pane agent status matches" |
| `pane.graphics.info` | `feature_disabled` ("require experimental.kitty_graphics") |
| `pane.graphics.stream` no pane_id | invalid_request missing `pane_id` (method is live; 90th method) |
| `popup.close` | `popup_not_open` |
| `agent.view.clear` | `{type: agent_view, active: false}` |
| `pane.send_input` text+enter on new shell | `ok`, but input **lost** while fg=`locale`/`path_helper`. Later `pane send-text`+enter survived: `pane read` showed `SEND_TEXT_MARK` not `SEND_INPUT_MARK`. Same race as agent start. |
| `herdr api snapshot` | CLI exists (session.snapshot is **not** socket-only on 0.7.5) |
| `herdr server agent-manifests` | read-only CLI; grok bundled 2026.07.16.2 |

## Detection live

`agent explain --json` keys: agent, state, matched_rule, evaluated_rules, manifest_source=`bundled`, manifest_version=`2026.07.16.2`, cached_remote_version=`2026.07.16.1`, warning about ignored older remote, visible_idle/working/blocker, fallback_reason, screen_detection_skipped.

At turn end: `get`=`done` while `explain` names idle rule (`osc_title_idle`). Wait matches `get`.

## Incident-adjacent

Zero-arg leaves execute. `server stop` is the blast radius. This run used `--help` only for contracts and `--deny Bash(herdr server *)` on grok workers.

## Gaps in this wave

- Codex spawn unmeasured.
- Socket `agent.start` (non-CLI wait) not re-measured (manual 1/1).
- Long-lived `events.subscribe` stream (kept connection, pushed events) not captured — one-shot calls closed the socket after ack.
- `agent.view.set` not applied (would mutate the human sidebar).
- Fan-out subagents-still-running not re-measured (manual n=1).

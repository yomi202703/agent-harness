# Surface delta 17 → 20 (harvest)

Pinned: herdr 0.8.2 / protocol 20. Client and server compatible. Grok CLI **1.0.24** (`grok-1.0.24-mac`). Claude Code **2.1.266**. Grok detection still **bundled 2026.07.16.2** (remote 2026.07.16.1 ignored). Claude remote manifest **2026.09.04.1**. Qwen remote **2026.08.14.1**. Measured 2026-09-09 via `research/probes-0.8.2/harvest.py` ( `--help` only for contract lookup).

## Conclusion

Protocol 20 adds two schema methods (`pane.input.set`, `workspace.move_block`) and still accepts live `pane.graphics.stream` (schema 91, server 92). The CLI gained a `plugin` group, a `terminal` group (`title set/clear` covers the old socket-only window-title methods), and `herdr pane input`. `workspace.move` / `workspace.move_block` remain socket-only. `agent wait` default `--until` is still idle/done/blocked. `agent read` `--help` still does not mention `truncated`. `agent prompt --help` now documents `agent_blocked`. Integrations: claude v7<v8, codex v6<v8, opencode v9<v10, grok not installed. Events keep the dotted-subscribe vs underscored-wait split; `workspace.reordered` is a subscribe type.

## Methods

| | protocol 17 | protocol 20 |
|---|---|---|
| schema methods | 89 | 91 |
| live server methods (bad-method probe) | 90 | 92 |
| extra live method | `pane.graphics.stream` | same |
| added | — | `pane.input.set`, `workspace.move_block` |
| removed | — | none |

Sources: `research/herdr-schema.json`, `research/herdr-schema-0.8.2.json`, `research/probes-0.8.2/socket/method-diff.json`, `research/probes-0.8.2/socket/bad-method.json`.

## New CLI groups / leaves vs 0.7.5

From `herdr --help` and group `--help` (`harvest-summary.json`):

- Root `--skill` flag (prints bundled skill). AI footer points at agent-guide.md, llms.txt, and `herdr --skill`.
- **`herdr plugin`**: install, uninstall, link, unlink, enable, disable, list, config-dir, action list/invoke, log list, pane open/focus/close. 0.7.5 had these only on the socket.
- **`herdr terminal`**: attach, session control/observe, title set/clear. `terminal title set/clear` is the CLI for `client.window_title.*`.
- **`herdr pane input`**: `--right-click herdr|pane` [PANE_ID]. Maps to `pane.input.set`.
- **`herdr workspace`**: still no `move` / `move-block` leaves. `workspace.move` and `workspace.move_block` are socket-only.
- **`herdr integration install`** possible values now include `qwen`, `antigravity-cli`, `grok` (absent on 0.7.5).
- **`herdr agent start --kind`** includes `qwen` (and `maki`). Live herdr.dev automation page also lists `muse`; this 0.8.2 binary `--help` does not.
- `agent attach` is present (was on 0.7.5 too).

## `agent wait` / `agent read` / `agent prompt` / `agent start`

- `agent wait --help`: without `--until`, matches **idle, done, or blocked**. Unchanged vs 0.7.5. File: `cli/agent-wait-help.txt`.
- `agent read --help`: sources visible/recent/recent-unwrapped/detection; `--lines`; `--format text|ansi`. **No `truncated` flag or mention.** File: `cli/agent-read-help.txt`. `pane read --help` adds `--raw`, still no truncated.
- `agent prompt --help` now states: "If the agent is already blocked, submission is rejected with **agent_blocked** before any input is sent." Also restates 5s `agent_prompt_stalled` and that `--wait` does not track turns. File: `cli/agent-prompt-help.txt`.
- `agent start --help`: "Success means the expected agent was detected in the same terminal and is ready for input." Default timeout 30000, max 300000. File: `cli/agent-start-help.txt`.

## CLI vs socket gap (recomputed)

Live methods with **no 1:1 CLI leaf** (20):

`ping`, `server.live_handoff`, `workspace.move`, `workspace.move_block`, `tab.move`, `agent.view.set`, `agent.view.clear`, `pane.focus` (CLI `pane focus` is `pane.focus_direction`), `pane.send_input`, `pane.graphics.set/clear/info/stream`, `pane.clear_agent_authority`, `events.subscribe`, `events.wait`, `layout.export`, `layout.apply`, `layout.set_split_ratio`, `popup.close`.

0.7.5 live no-CLI was 32. The drop is the **plugin.\*** surface (11) plus **client.window_title.\*** (2) gaining CLI. Net +1 for `workspace.move_block`. Mapping traps unchanged: `pane focus` ≠ `pane.focus`; `api snapshot` = `session.snapshot`.

## Events name-form split

Same split as 0.7.5, plus `workspace.reordered`:

| Call | Form that works | Form that fails |
|---|---|---|
| `events.subscribe` `type` | dotted (`pane.agent_status_changed`, `workspace.reordered`) | underscored (`invalid_request`) |
| `events.wait` `match_event.event` | underscored (`pane_agent_status_changed`) | dotted (`invalid_request`) |

Subscribe expected types (from underscored error) include `workspace.reordered` and also `pane.output_matched`, `pane.scroll_changed` (not all were listed in the 0.7.5 worker). Wait expected events (from dotted error) are a **shorter** underscored list and **do not include** `workspace_reordered`.

`events.wait` still matches **current** state: wait for `working` on this orchestrator pane (`w8T:pB`) returned `wait_matched` immediately. File: `socket/events-name-form.json`.

## Integrations (read-only)

`herdr integration status` (matches the brief):

- claude: outdated (v7 < v8) `~/.claude/hooks/herdr-agent-state.sh`
- codex: outdated (v6 < v8) `~/.codex/herdr-agent-state.sh`
- opencode: outdated (v9 < v10) `~/.config/opencode/plugins/herdr-agent-state.js`
- grok: not installed (`~/.grok/hooks/herdr-agent-state.sh`)

`herdr integration install --help` targets: pi, omp, claude, codex, copilot, devin, droid, kimi, opencode, kilo, hermes, qodercli, qwen, cursor, mastracode, antigravity-cli, grok.

What install would write (v0.8.2 integrations.mdx, not executed):

- **claude**: writes `~/.claude/hooks/herdr-agent-state.sh` and updates `settings.json` hook entries. Session identity only; state from screen.
- **grok**: writes `~/.grok/hooks/herdr.json` (SessionStart) and `~/.grok/hooks/herdr-agent-state.sh`; never edits other hook files. Resume `grok --resume <id>`, min integration version 1. **Not measured: grok is not installed and this run did not install it.**

File: `cli/integration-status.txt`, `cli/integration-install-help.txt`, `docs/integrations.mdx`.

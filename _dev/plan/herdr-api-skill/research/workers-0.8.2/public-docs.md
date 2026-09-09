# Public v0.8.2 docs for orchestrator claims (read-only)

Captured 2026-09-09. Authority for this round is **herdr 0.8.2 / protocol 20** (Homebrew cellar `/opt/homebrew/Cellar/herdr/0.8.2`, linked binary). This file cites the **v0.8.2 tag**, not live herdr.dev.

Live probes must re-measure every numbered claim below. This worker did not run mutating herdr leaves, did not install/uninstall integrations, and did not open `~/.grok` (no `auth.json`, no hooks).

## Sources

Prefer these tagged raw files. Local copies under `research/probes-0.8.2/docs/` match the tagged bytes for the pages re-fetched this session (`agent-automation.mdx`, `agent-skill.mdx`, `integrations.mdx`, `SKILL-v0.8.2.md`).

| Role | URL / path |
| --- | --- |
| Agent automation | https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agent-automation.mdx |
| Session state | https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/session-state.mdx |
| Agent skill page | https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agent-skill.mdx |
| CLI reference | https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/cli-reference.mdx |
| Socket API | https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/socket-api.mdx |
| Integrations | https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/integrations.mdx |
| Agents | https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agents.mdx |
| Bundled skill | https://github.com/herdrdev/herdr/blob/v0.8.2/skills/herdr/SKILL.md (raw: https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/skills/herdr/SKILL.md) |
| Changelog | `/opt/homebrew/Cellar/herdr/0.8.2/CHANGELOG.md` (identical to https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/CHANGELOG.md for 0.8.0 / 0.8.2) |
| Local copies | `research/probes-0.8.2/docs/` |
| Live site (may be 0.9.0) | https://herdr.dev/docs/agent-automation/ · https://herdr.dev/docs/session-state/ · https://herdr.dev/docs/integrations/ · https://herdr.dev/docs/agent-skill/ |

Tag commit: `v0.8.2` = `9eb5214` (2026-08-19). Changelog 0.8.0: "Public documentation now separates stable, preview, and immutable versioned release snapshots." Live herdr.dev is **not** that snapshot; it already points the skill file at **v0.9.0**.

CLI `--help` cited below is from `research/probes-0.8.2/cli/` (harvested from this 0.8.2 binary). `--help` is contract lookup only.

---

## 1. `done` = unseen idle; focusing marks seen; CLI reads do not

**Re-measure:** turn-end sampling with and without `tab focus` / `agent focus`. Expect `done` until the tab/pane is focused; CLI `agent get` / `agent read` must not flip `done` → `idle`.

**v0.8.2 agent-automation.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agent-automation.mdx

> `idle` means the agent is ready for input and its tab has been seen in the focused Herdr UI. `done` is the same underlying idle state after background work finishes, until that tab is focused or `pane focus` / `agent focus` targets it. Reading through the CLI does not mark it seen.

**v0.8.2 cli-reference.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/cli-reference.mdx

> `idle` means ready for input after its tab has been seen in the focused Herdr UI; `done` is the same underlying idle state after unseen background work completes. Focusing that tab or targeting it with `pane focus` / `agent focus` marks it seen; reading it through the CLI does not.

**v0.8.2 SKILL.md** — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/skills/herdr/SKILL.md

> `idle` means the agent is ready for input and its tab has been seen in the focused Herdr UI. `done` is the same underlying idle state after unseen background work finishes. Focusing the tab or targeting the pane or agent with a focus command marks it seen. CLI reads do not mark it seen.

**v0.8.2 socket-api.mdx** (agent view filter) — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/socket-api.mdx

> Effective status values are `idle`, `working`, `blocked`, `done`, and `unknown`; `done` means idle and not yet seen.

**v0.8.2 agents.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agents.mdx

> A done agent stays visible until you view it.

**Live herdr.dev disagrees.** https://herdr.dev/docs/agent-automation/ now says:

> `idle` and `done` both mean the agent is ready for input. The CLI/API uses the server's seen state: `done` is idle but not yet marked seen, explicit `pane focus` / `agent focus` commands mark the target seen, and reads do not. Each TUI client tracks viewed completions independently, so a client's Done badge can differ from the CLI or another client's badge.

That per-client TUI badge split is **not** in the v0.8.2 tag. Probes on 0.8.2 should treat CLI/API `done` as the server seen-bit, not a TUI badge.

---

## 2. Alt-screen history reads for idle agents; `agent_not_idle` while working; file-output as fallback

**Re-measure:** idle grok `agent read --source recent --lines 400` should page alt-screen history and restore the viewport; the same read while `working` should return `agent_not_idle`. File-output is the documented fallback after that fails.

**v0.8.2 agent-automation.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agent-automation.mdx

> Full-screen agents such as Claude Code and OpenCode render transcript history in the terminal's alternate screen instead of Herdr's host scrollback. For an idle, recognized agent at the bottom of its transcript, text reads from `recent` or `recent-unwrapped` automatically use the agent's mouse-scroll interface when `--lines` requests more than the visible screen. Herdr collects overlapping pages and returns the viewport to the bottom before completing the read.

> An explicit `agent read --lines N` that needs alternate-screen history returns `agent_not_idle` while the agent is working, blocked, or unknown; wait for idle and retry, or use `--source visible`.

> If a full response is still unavailable, ask the agent to write it as Markdown in a temporary directory and reply only with the file path, then read the file directly.

**v0.8.2 CHANGELOG 0.8.0 Added** — `/opt/homebrew/Cellar/herdr/0.8.2/CHANGELOG.md`

> Added automatic text history reads for idle alternate-screen agents, with the application viewport restored after collection.

**v0.8.2 SKILL.md** is stricter than the website: alt-screen paging is **not** described as automatic. It tells the agent that a larger `--lines` cannot recover alt-screen rows, then to use file-output **only as a fallback**:

> `--lines` asks Herdr for more rows from the pane's available screen and host scrollback. If increasing it does not reveal more of a completed response, the pane is probably running the agent on the terminal's alternate screen. Rows that leave the alternate screen do not enter Herdr's host scrollback, so a larger line count cannot recover them.

> After that failed read, ask the agent to write its complete response as Markdown in a temporary directory and reply only with the file path, then read the file directly. Use this only as a fallback; do not request file output in the initial prompt.

**Live herdr.dev agrees** with the tagged automation page on alt-screen + `agent_not_idle` + file fallback (same three paragraphs still present on https://herdr.dev/docs/agent-automation/). The skill-vs-website gap is already in the v0.8.2 tag: website claims automatic mouse-scroll paging; bundled skill still describes file-output after a failed larger `--lines`.

---

## 3. `agent prompt` returns `agent_blocked` without sending

**Re-measure:** blocked Claude pane + `agent prompt` → error `agent_blocked`, no composer text sent.

**v0.8.2 agent-automation.mdx**

> If the agent is already `blocked`, it returns `agent_blocked` without sending terminal input; inspect the dialog and use `agent send-keys` for a deliberate response.

> `agent prompt --wait` submits immediately unless the agent is already `blocked`, in which case it returns `agent_blocked` without starting the wait.

**v0.8.2 cli-reference.mdx**

> If the agent is already `blocked`, it returns `agent_blocked` without sending input.

**v0.8.2 socket-api.mdx**

> If the resolved agent is already `blocked`, `agent.prompt` returns `agent_blocked` without sending input or starting the wait.

**v0.8.2 SKILL.md**

> It rejects an agent already waiting at an approval or question dialog with `agent_blocked` before sending any input.

**v0.8.2 CHANGELOG 0.8.2 Fixed** — `/opt/homebrew/Cellar/herdr/0.8.2/CHANGELOG.md`

> `agent prompt` now rejects agents already waiting at approval or question dialogs with `agent_blocked`, without sending text or Enter. (#2788)

**0.8.2 CLI help** (`research/probes-0.8.2/cli/agent-prompt-help.txt`):

> If the agent is already blocked, submission is rejected with agent_blocked before any input is sent.

**Live herdr.dev still has the reject**, but rewrites `--wait` (see §5). https://herdr.dev/docs/agent-automation/ now says: "`agent prompt --wait` rejects an agent already `blocked` with `agent_blocked`, without sending input or starting a wait." The no-send claim is intact; the surrounding wait contract is not.

---

## 4. `agent start` waits for shells / interactive ready

**Re-measure:** `tab create --no-focus` then immediate `agent start` (and a `pane split` variant). Changelog says 0.8.2 waits inside `agent start` instead of racing a new shell (`agent_pane_busy` was the 0.7.5 trap).

**v0.8.2 CHANGELOG 0.8.2 Fixed** — this is the **shell-wait** sentence. The MDX pages only document the **interactive-ready** success condition.

> `agent start` now waits for new pane shells and first-run agent prompts to become ready instead of racing them or reporting premature readiness. (#2410, #2537, #2773, #2774, thanks @Pimpmuckl)

**v0.8.2 agent-automation.mdx**

> An available shell pane is at its interactive shell prompt: the shell itself owns the foreground, with no foreground command, editor, or agent running. Return the pane to its prompt before calling `agent start`.

> Successful `agent start` returns only after Herdr detects the expected agent in the same terminal and marks it ready for interactive input. If detection reports `blocked` during startup, the command returns `agent_not_ready` immediately. … Startup waits for 30 seconds by default; `--timeout` must be greater than 3000 and no more than 300000 milliseconds.

**v0.8.2 cli-reference.mdx**

> A successful start returns only after the expected agent owns the same terminal and is ready for interactive input. If detection reports `blocked` during startup, the command returns `agent_not_ready` immediately. … The default startup timeout is 30000 milliseconds; explicit values must be greater than 3000 and no more than 300000.

**0.8.2 CLI help** (`agent-start-help.txt`):

> Wait for interactive readiness (default: 30000; max: 300000)

> The pane must be at its interactive shell prompt. Success means the expected agent was detected in the same terminal and is ready for input.

`agent start` still **never creates layout** (automation + skill). Layout must exist first.

**Live herdr.dev** still has the interactive-ready paragraph. It does **not** add the changelog's "waits for new pane shells" wording. It **does** add `--kind` `muse`, which is absent from the v0.8.2 kind list (`pi`, `claude`, `codex`, `gemini`, `cursor`, `devin`, `agy`, `cline`, `omp`, `mastracode`, `opencode`, `copilot`, `kimi`, `kiro`, `droid`, `amp`, `grok`, `hermes`, `kilo`, `qodercli`, `qwen`, and `maki`).

---

## 5. `agent prompt` waits briefly before Enter

**Re-measure:** large (~500 char) `agent prompt` should land as one turn, not sit in the composer. n≥3 timings of exit-0 then `wait --until working`.

**v0.8.2 CHANGELOG 0.8.0 Fixed**

> Agent prompts now wait briefly after sending text before pressing Enter, preventing prompts from remaining in agent composers without starting a turn. (#1878)

**v0.8.2 cli-reference.mdx**

> `agent prompt` honors live bracketed-paste mode and sends text followed by encoded Enter after a short delay, including while the agent is working.

**v0.8.2 SKILL.md**

> `agent prompt` honors the pane's live bracketed-paste mode and sends text followed by encoded Enter after a short delay.

**v0.8.2 agent-automation.mdx** states paste + Enter but **does not** say "short delay":

> `agent prompt` submits text plus encoded Enter and honors the terminal's live bracketed-paste mode.

**Live herdr.dev disagrees on the wait-after-submit contract.** https://herdr.dev/docs/agent-automation/ now says:

> Otherwise, it writes the prompt and delayed Enter as one ordered submission before waiting. For Codex on Windows, the delay grows with prompt size. The caller timeout includes submission time. If the prompt started from another non-working state, Herdr waits up to five seconds after submission to observe `working` or `blocked`.

v0.8.2 instead requires **any** observed lifecycle change within five seconds (`agent_prompt_stalled`), not specifically `working` or `blocked`. CLI help on this 0.8.2 binary matches the tag, not the live site:

> When an accepted submission starts from another non-working state, --wait first requires an observed state change within 5000ms; otherwise it returns agent_prompt_stalled.

Live also adds: "A timeout or `agent_prompt_stalled` does not prove that no input was sent." That sentence is **not** in v0.8.2.

---

## 6. `truncated: true` on reads

**Re-measure:** `agent read` / `pane read` JSON (socket `.result.read`, not the CLI text printer) should include required boolean `truncated`. Changelog: `true` when older rows were omitted.

**v0.8.2 CHANGELOG 0.8.0 Fixed**

> Pane and agent read responses now report `truncated: true` when older terminal rows were omitted. (#1717)

**Schema (this 0.8.2 binary)** — `research/herdr-schema-0.8.2.json`, `PaneReadResult`: `truncated` is a required boolean (same on the Agent read result at the second `truncated` property). CLI `agent read --help` does **not** mention it; the CLI prints terminal text, not the envelope.

**Docs gap (tag and live):** none of the v0.8.2 MDX pages (`agent-automation`, `cli-reference`, `socket-api`) mention `truncated`. None of the four live herdr.dev pages do either. Probes should treat changelog + schema as the contract, not the website.

---

## 7. `workspace.move_block` / `workspace.reordered` / `pane.input.set`

**Re-measure:** schema/method list and `events.subscribe` name-form. Do not call mutating methods unless a live-probe worker owns the layout.

**v0.8.2 CHANGELOG 0.8.0 Added**

> Added `workspace.move_block`, the `workspace.reordered` event, and atomic worktree-group reordering. (#1694)

**v0.8.2 CHANGELOG 0.8.2 Added**

> Panes can now route normal right-click gestures to mouse-reporting applications through the pane menu, `herdr pane input`, `pane.input.set`, or the `pane split --right-click pane` launch option.

**v0.8.2 socket-api.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/socket-api.mdx

Workspace methods include `workspace.move_block`. Event list includes `workspace.reordered`.

> `workspace.move_block` atomically moves the ordered `workspace_ids` before `before_workspace_id`; omit the anchor to move the block to the end. The ids must be unique and the anchor cannot be part of the block. The response contains the authoritative ordered workspace list.

> `workspace.reordered` includes the atomically moved `workspace_ids`, optional `before_workspace_id`, and authoritative ordered `workspaces` list.

> `pane.input.set` sets `right_click` to `herdr` or `pane` for one pane. `herdr` is the default. `pane` forwards unmodified right-click hold and drag gestures when the application requests terminal mouse reporting; otherwise Herdr falls back to its pane menu.

Example request in the same page:

```json
{"id":"req_input","method":"pane.input.set","params":{"pane_id":"w1:p1","right_click":"pane"}}
```

**v0.8.2 cli-reference.mdx** documents the CLI wrapper `herdr pane input … --right-click herdr|pane`. **There is no `herdr workspace move-block` CLI.** `herdr workspace --help` on this 0.8.2 binary lists list/create/get/focus/rename/report-metadata/close only (`research/probes-0.8.2/cli/workspace-help.txt`). `workspace.move_block` is socket-only.

Harvest schema catalog (`research/probes-0.8.2/schema/methods-catalog.json`) includes `workspace.move_block`. Bad-method probe lists it among known methods (`research/probes-0.8.2/socket/bad-method.json`).

---

## 8. What `herdr integration install claude` would write (not installed this round)

**Do not install.** Docs + `--help` + `integration status` only.

**v0.8.2 integrations.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/integrations.mdx — section "Claude Code":

> The hook reports Claude Code session identity to the local Herdr socket on session start. Claude Code state comes from Herdr's screen manifest detection.

> Herdr uses `~/.claude` by default, or `CLAUDE_CONFIG_DIR` when set. The Claude config directory must already exist. Install writes `hooks/herdr-agent-state.sh` and updates `settings.json` with Herdr hook entries. Uninstall removes the matching hook entries and deletes the hook script.

Resolved Unix paths (default home):

| Write | Path |
| --- | --- |
| Hook script | `~/.claude/hooks/herdr-agent-state.sh` |
| Hook registration | `~/.claude/settings.json` (Herdr hook entries; changelog 0.8.0: "Claude integration updates preserve existing settings key order and formatting." (#2066)) |

Role: **session identity only**. Resume command (session-state table): `claude --resume <id>`, minimum integration version `6`.

**0.8.2 CLI:** `herdr integration install` accepts `claude` (`integration-install-help.txt`). `herdr integration status` on this machine: `claude: outdated (v7 < v8) (~/.claude/hooks/herdr-agent-state.sh)` — so a reinstall would replace the v7 script and refresh `settings.json` to the 0.8.2 bundled v8. Not done.

**Live https://herdr.dev/docs/integrations/** Claude section matches the v0.8.2 tag (same `~/.claude` / `hooks/herdr-agent-state.sh` / `settings.json` sentences).

---

## 9. What `herdr integration install grok` would write (not installed; `~/.grok` not opened)

**Do not install. Do not list or open `~/.grok`.** Docs only.

**v0.8.2 integrations.mdx** — section "Grok CLI":

> The hook reports session identity through Grok's `SessionStart` hook while Grok CLI runs inside a Herdr pane. Grok state comes from Herdr's screen manifest detection.

> Herdr uses `~/.grok` by default, or `GROK_HOME` when set. The Grok config directory must already exist. Grok merges every `hooks/*.json` file in that directory, so install writes a self-contained `hooks/herdr.json` with the Herdr `SessionStart` entry next to `hooks/herdr-agent-state.sh` (`hooks/herdr-agent-state.ps1` on Windows), and never edits other hook files. Uninstall removes exactly those two Herdr-owned files.

Resolved Unix paths (default home; not verified on disk):

| Write | Path | Notes |
| --- | --- | --- |
| Hook config | `~/.grok/hooks/herdr.json` | self-contained `SessionStart` entry; does not edit other `hooks/*.json` |
| Hook script | `~/.grok/hooks/herdr-agent-state.sh` | Windows: `herdr-agent-state.ps1` |

Role: **session identity only**; state remains screen manifest (`agents.mdx`: "Grok CLI | screen manifest | session").

**0.8.2 CLI:** `grok` is in `herdr integration install` possible values. `herdr integration status`: `grok: not installed (~/.grok/hooks/herdr-agent-state.sh)` — status reports the **expected** script path; this worker did not open that path.

**Live https://herdr.dev/docs/integrations/** Grok section matches the v0.8.2 tag (same `hooks/herdr.json` + `herdr-agent-state.sh`, never edits other hook files).

Prerequisite: "The Grok config directory must already exist." Install will not create `~/.grok`.

---

## 10. Grok resume command and min integration version — cannot be measured without installing

**v0.8.2 session-state.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/session-state.mdx

Native restore table row:

> | Grok CLI | `1` | `grok --resume <id>` |

Surrounding contract:

> Herdr only resumes panes that reported a native session reference through a current official Herdr integration.

> Unsupported, missing, invalid, duplicated, or stale session references restore as normal shells in the saved pane directory.

**v0.8.2 integrations.mdx**

> After Grok emits a session start event, Herdr can use the reported session id to resume the pane with `grok --resume <id>`.

> Native session restore requires current Herdr integrations: … Grok CLI version `1` …

**v0.8.2 CHANGELOG 0.8.0 Added**

> Added Grok CLI session reporting and native restore with `grok --resume <id>`. (#1800, #1807, thanks @carlesso)

**Cannot be measured on this machine without `herdr integration install grok`.** Status shows grok **not installed**. This worker did not install it. A grok pane after `server stop` would restore as a normal shell until a current grok integration (min version `1`) has reported a session id. Live https://herdr.dev/docs/session-state/ still lists the same Grok row (`1` / `grok --resume <id>`).

Internal v0.8.2 inconsistency (not grok, but restore-table related): session-state table says Hermes Agent min version `2`; integrations.mdx prose says "Hermes Agent version `5`". Probes should not assume those two pages agree.

---

## 11. `agent wait` default `--until` set; closed pane → `agent_not_running`

**Re-measure:** omit `--until` and confirm the default set; start `agent wait` then close **that** pane and expect `agent_not_running` promptly (not full timeout).

### Default `--until`

**v0.8.2 agent-automation.mdx**

> Standalone `agent wait` observes the current agent and returns immediately if its status already matches. Both commands default to `idle`, `done`, or `blocked`. Repeat `--until` to accept several exact states, for example `--until idle --until done`; use `--until unknown` explicitly when needed.

**v0.8.2 cli-reference.mdx**

> Standalone `agent wait` returns immediately when the current status matches. Both default to `idle`, `done`, or `blocked`; use `--until unknown` explicitly when needed.

**v0.8.2 SKILL.md**

> Without `--until`, standalone `agent wait` uses the same settled-state defaults as `agent prompt --wait`.

> For normal agent work, `--wait` is enough: it waits for the first settled `idle`, `done`, or `blocked` state. Do not repeat those defaults with `--until`.

**0.8.2 CLI help** (`agent-wait-help.txt`):

> Without --until, matches idle, done, or blocked. Use --until unknown explicitly when needed. Without --timeout, waits indefinitely.

### Closed pane → `agent_not_running`

The **closed-pane** sentence is **not restated in the 0.8.2 MDX pages**. It lives in the 0.7.5 changelog, which this 0.8.2 cellar still ships:

**CHANGELOG 0.7.5 Fixed** — `/opt/homebrew/Cellar/herdr/0.8.2/CHANGELOG.md`

> `herdr agent wait` now returns `agent_not_running` promptly when its target pane closes instead of waiting for the full timeout. (#1439)

**v0.8.2 agent-automation.mdx** uses the same error for an in-progress wait after **pane move** (not close):

> New commands can still resolve the agent by name after the move, but a wait already in progress ends with `agent_not_running`.

**v0.8.2 socket-api.mdx**

> `agent.wait` is server-owned and event-driven. It pins the resolved pane occupant so a replacement cannot satisfy the wait.

Live https://herdr.dev/docs/agent-automation/ still has the default `idle`/`done`/`blocked` set and the pane-move `agent_not_running` sentence. It still does not restate the closed-pane changelog line.

---

## Live herdr.dev vs v0.8.2 tag (disagreements)

Live pages were fetched 2026-09-09. They have moved past 0.8.2. Use the tag for this investigation.

| Surface | v0.8.2 tag | Live herdr.dev (2026-09-09) |
| --- | --- | --- |
| Skill URL | agent-skill.mdx links [`skills/herdr/SKILL.md`](https://github.com/herdrdev/herdr/blob/master/skills/herdr/SKILL.md) — **master**, not even the v0.8.2 blob | https://herdr.dev/docs/agent-skill/ links **https://github.com/herdrdev/herdr/blob/v0.9.0/skills/herdr/SKILL.md** three times (intro, "source of truth" text block, footer). This is the requested example of live pointing at v0.9.0. |
| `--kind` list | no `muse` | https://herdr.dev/docs/agent-automation/ adds `muse` |
| `idle` / `done` | one server seen-bit; focusing tab/pane/agent marks seen | live adds independent per-TUI-client Done badges |
| `agent prompt --wait` | any lifecycle change in 5s or `agent_prompt_stalled` | live: observe `working` or `blocked` after ordered delayed-Enter; Codex-on-Windows delay grows with size; timeout includes submission; stalled does not prove no input sent |
| Live handoff | "Plain `herdr update` and plain `herdr --remote workbox` use the normal restart/stop flow by default." | https://herdr.dev/docs/session-state/ : "Plain `herdr update` installs the new client and keeps endpoint-generation-1 servers running…" |
| Devin install | "Devin integration installation is not currently supported on Windows." | live: Windows `%APPDATA%\devin` now documented as supported |
| Grok / Claude install paths | as quoted in §8–§9 | **agree** with the tag |
| Grok resume table | `1` / `grok --resume <id>` | **agree** |
| `truncated: true` | changelog + schema only | still **absent** from the four live pages |

v0.8.2 agent-skill.mdx already fails to pin the skill to the tag (it points at `master`). Changelog 0.8.2 Fixed: "The bundled and installable Herdr agent skill now matches this stable release's CLI and lifecycle behavior. (#2847)" — so `herdr --skill` on this binary, or the v0.8.2 blob, is the release-matched copy. Do not install from live herdr.dev / v0.9.0 / master.

---

## Probe map (claim → tagged source → what to re-measure)

| # | Claim | Tagged source | Probe |
| --- | --- | --- | --- |
| 1 | `done` = unseen idle; focus marks seen; CLI reads do not | automation + cli-reference + SKILL | sample `agent get` through a grok turn; focus once, leave unfocused once |
| 2 | alt-screen idle read; `agent_not_idle` while working; file fallback | automation + changelog 0.8.0 | idle `agent read --lines 400`; same read while working |
| 3 | `agent prompt` → `agent_blocked`, no send | automation + cli-reference + socket-api + changelog 0.8.2 | blocked Claude + prompt |
| 4 | `agent start` waits for shells / interactive ready | changelog 0.8.2 (shells); automation (ready) | immediate start after `tab create` / `pane split` |
| 5 | prompt waits briefly before Enter | changelog 0.8.0 + cli-reference + SKILL | ~500-char prompt n=3 |
| 6 | `truncated: true` | changelog 0.8.0 + schema only | socket/JSON read envelope |
| 7 | `workspace.move_block` / `workspace.reordered` / `pane.input.set` | socket-api + changelog | schema + events; CLI has pane input, not move-block |
| 8 | claude install writes | integrations.mdx | read-only; do not install |
| 9 | grok install writes `hooks/herdr.json` + `herdr-agent-state.sh` | integrations.mdx | read-only; do not install; do not open `~/.grok` |
| 10 | grok `--resume` / min v1 | session-state + integrations + changelog 0.8.0 | **cannot measure without installing the grok integration** |
| 11 | wait default `{idle,done,blocked}`; closed pane → `agent_not_running` | automation + wait --help; changelog 0.7.5 for close | omit `--until`; wait then close owned pane |

## Gaps

- Public MDX never documents `truncated`; only changelog + schema.
- Public MDX never restates closed-pane `agent_not_running`; only 0.7.5 changelog + pane-move case.
- `workspace.move_block` has no CLI in 0.8.2.
- Bundled SKILL.md under-describes automatic alt-screen paging that automation.mdx claims.
- Hermes min integration version disagrees between session-state (`2`) and integrations prose (`5`) **inside the v0.8.2 tag**.
- This worker did not inspect hook-script bodies (would require install or reading `~/.grok` / rewriting `~/.claude/settings.json`). Paths above are documentation claims for live probes to treat as unread until an owner-approved install.

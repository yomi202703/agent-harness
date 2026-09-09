# Public v0.9.0 docs for orchestrator claims (read-only)

Captured 2026-09-09. Authority for this round is **herdr 0.9.0 / protocol 22** (Homebrew cellar `/opt/homebrew/Cellar/herdr/0.9.0`, `herdr --version` = `herdr 0.9.0`). This file cites the **v0.9.0 tag**, not GitHub master.

Live probes must re-measure every numbered claim below. This worker ran `herdr --help` on groups/leaves only. It did not install/uninstall integrations, did not run `herdr machine` add/remove/connect, did not stop or update the server, and did not open `~/.grok` (no `auth.json`, no hooks).

## Sources

Prefer these tagged raw files. Local copies under `research/probes-0.9.0/docs/` were fetched this session from the tag (plus live HTML for comparison). The 0.9.0 changelog section is identical in the cellar bottle and `research/updates-2026-09-09/changelog-0.9.0-section.md`. Bundled skill bytes match the tag SKILL.md (`research/updates-2026-09-09/skill-v0.9.0.md`, `research/probes-0.9.0/herdr-skill-0.9.0.txt`, `research/probes-0.9.0/docs/herdr-skill-0.9.0.live.txt`).

| Role | URL / path |
| --- | --- |
| Agent automation | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agent-automation.mdx |
| Session state | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/session-state.mdx |
| Agent skill page | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agent-skill.mdx |
| CLI reference | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/cli-reference.mdx |
| Socket API | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/socket-api.mdx |
| Integrations | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/integrations.mdx |
| Agents | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agents.mdx |
| Connecting machines (#3670) | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/connecting-machines.mdx |
| Persistence and remote | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/persistence-remote.mdx |
| Concepts (multi-client, Done badges) | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/concepts.mdx |
| How to work with Herdr | https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/how-to-work.mdx |
| Bundled skill | https://github.com/herdrdev/herdr/blob/v0.9.0/skills/herdr/SKILL.md (raw: https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/skills/herdr/SKILL.md) |
| Changelog | `/opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md` (identical to https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/CHANGELOG.md for the 0.9.0 section) |
| Local copies | `research/probes-0.9.0/docs/` · `research/updates-2026-09-09/` |
| Live site (labels itself Latest 0.9.0) | https://herdr.dev/docs/agent-automation/ · https://herdr.dev/docs/session-state/ · https://herdr.dev/docs/integrations/ · https://herdr.dev/docs/agent-skill/ · https://herdr.dev/docs/connecting-machines/ · https://herdr.dev/docs/persistence-remote/ · https://herdr.dev/docs/concepts/ |

Tag: `v0.9.0` annotated tag `cca4af8` → commit `b99002a` (2026-09-07). Changelog header: `## [0.9.0] - 2026-09-07`.

CLI `--help` cited below is from `research/probes-0.9.0/cli/` harvested this session from this 0.9.0 binary. `--help` is contract lookup only.

GitHub **master** has already moved past the tag on `connecting-machines.mdx` (sidebar collapse / keyboard preview paragraphs) and `persistence-remote.mdx` (Windows remote hosts). The four requested live pages, plus live connecting-machines and persistence-remote, still match the v0.9.0 tag. See **Live herdr.dev vs v0.9.0 tag** at the end.

---

## 1. `done` = unseen idle; focusing marks seen; CLI reads do not; Done badges per client

**Re-measure:** turn-end sampling with and without `tab focus` / `agent focus`. Expect CLI/API `done` until an explicit focus command marks seen. CLI `agent get` / `agent read` must not flip `done` → `idle`. Changelog / docs now split TUI Done badges per client from the server seen-bit; probes should record whether socket `agent get` still returns the server bit.

**v0.9.0 agent-automation.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agent-automation.mdx

> `idle` and `done` both mean the agent is ready for input. The CLI/API uses the server's seen state: `done` is idle but not yet marked seen, explicit `pane focus` / `agent focus` commands mark the target seen, and reads do not. Each TUI client tracks viewed completions independently, so a client's Done badge can differ from the CLI or another client's badge.

**v0.9.0 cli-reference.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/cli-reference.mdx

> `idle` and `done` both mean ready for input. The CLI/API uses the server's seen state: `done` is idle but not yet marked seen, explicit `pane focus` / `agent focus` commands mark the target seen, and reads do not. Each TUI client tracks viewed completions independently, so its Done badge can differ from the CLI or another client.

**v0.9.0 concepts.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/concepts.mdx

> `done` | The agent finished and you have not looked at it yet.

> `idle` | The agent is finished or waiting and has been seen.

> Each client tracks which completions it has displayed. Viewing a completion in one client does not clear another client's Done badge. CLI/API statuses use the server's seen state, so they need not match a particular client's badge; both `idle` and `done` mean ready for input.

**v0.9.0 SKILL.md** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/skills/herdr/SKILL.md

> `idle` and `done` both mean the agent is ready for input. The CLI/API uses the server's seen state to distinguish them; explicit focus commands mark the target seen, while reads do not. Each TUI client tracks viewed completions independently, so its Done badge can differ from the CLI or another client's badge.

**v0.9.0 socket-api.mdx** (agent view filter) — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/socket-api.mdx

> Effective status values are `idle`, `working`, `blocked`, `done`, and `unknown`; `done` means idle and not yet seen.

**v0.9.0 agents.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agents.mdx

> A done agent stays visible until you view it.

**Live herdr.dev agrees** with the v0.9.0 tag on this claim. https://herdr.dev/docs/agent-automation/ still has the per-client Done badge paragraph quoted above (this was the live-vs-0.8.2 disagreement; it is now in the tag).

---

## 2. Alt-screen history reads for idle agents; `agent_not_idle` while working; recent reads include not-yet-scrolled viewport (#3444)

**Re-measure:** idle grok `agent read --source recent --lines 400` should page alt-screen history and restore the viewport; the same read while `working` should return `agent_not_idle`. Changelog #3444: a recent read of output that has not yet left the viewport must not return empty text (short turn, still on-screen).

**v0.9.0 agent-automation.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agent-automation.mdx

> Full-screen agents such as Claude Code and OpenCode render transcript history in the terminal's alternate screen instead of Herdr's host scrollback. For an idle, recognized agent at the bottom of its transcript, text reads from `recent` or `recent-unwrapped` automatically use the agent's mouse-scroll interface when `--lines` requests more than the visible screen. Herdr collects overlapping pages and returns the viewport to the bottom before completing the read.

> An explicit `agent read --lines N` that needs alternate-screen history returns `agent_not_idle` while the agent is working, blocked, or unknown; wait for idle and retry, or use `--source visible`. Other recent reads return the available screen and host scrollback as before.

> If a full response is still unavailable, ask the agent to write it as Markdown in a temporary directory and reply only with the file path, then read the file directly.

**v0.9.0 CHANGELOG 0.9.0 Fixed** — `/opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md`

> Recent pane reads now include output that has not yet scrolled off the viewport, instead of returning empty text. (#3444)

**#3444 is changelog-only.** None of the v0.9.0 MDX pages (`agent-automation`, `cli-reference`, `socket-api`) mention not-yet-scrolled viewport output. Live https://herdr.dev/docs/agent-automation/ also omits #3444. Probes should treat changelog as the contract for that fix.

**v0.9.0 SKILL.md** still under-describes automatic alt-screen paging (same gap as 0.8.2). It tells the agent that a larger `--lines` cannot recover alt-screen rows, then to use file-output only as a fallback:

> `--lines` asks Herdr for more rows from the pane's available screen and host scrollback. If increasing it does not reveal more of a completed response, the pane is probably running the agent on the terminal's alternate screen. Rows that leave the alternate screen do not enter Herdr's host scrollback, so a larger line count cannot recover them.

> After that failed read, ask the agent to write its complete response as Markdown in a temporary directory and reply only with the file path, then read the file directly. Use this only as a fallback; do not request file output in the initial prompt.

**Live herdr.dev agrees** with the tagged automation page on alt-screen + `agent_not_idle` + file fallback. The skill-vs-website gap is still in the v0.9.0 tag.

---

## 3. `agent prompt` returns `agent_blocked` without sending

**Re-measure:** blocked Claude pane + `agent prompt` → error `agent_blocked`, no composer text sent.

**v0.9.0 agent-automation.mdx**

> If the agent is already `blocked`, it returns `agent_blocked` without sending terminal input; inspect the dialog and use `agent send-keys` for a deliberate response.

> `agent prompt --wait` rejects an agent already `blocked` with `agent_blocked`, without sending input or starting a wait.

**v0.9.0 cli-reference.mdx**

> If the agent is already `blocked`, it returns `agent_blocked` without sending input.

**v0.9.0 socket-api.mdx**

> If the resolved agent is already `blocked`, `agent.prompt` returns `agent_blocked` without sending input or starting the wait.

**v0.9.0 SKILL.md**

> It rejects an agent already waiting at an approval or question dialog with `agent_blocked` before sending any input.

**0.9.0 CLI help** (`research/probes-0.9.0/cli/agent-prompt-help.txt`):

> If the agent is already blocked, submission is rejected with agent_blocked before any input is sent.

**Live herdr.dev agrees.** https://herdr.dev/docs/agent-automation/ still has the no-send reject.

---

## 4. `agent prompt --wait` requires observed working or blocked from a non-working agent (#3506 / #3685)

**Re-measure:** `agent prompt --wait` a `done` grok pane with a short task. `--wait` must not complete on an unrelated `idle`/`done`/session change; it must observe `working` or `blocked` first. Still not a completion signal (returns on first settle).

**v0.9.0 CHANGELOG 0.9.0 Fixed** — `/opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md`

> `agent prompt` now reliably sends the prompt and Enter before reporting successful submission. With `--wait`, prompts sent to a non-working agent require observed working or blocked activity, so unrelated state changes cannot complete the wait. Pending submissions fail cleanly if the terminal exits. (#3506, #3685)

**v0.9.0 agent-automation.mdx**

> Otherwise, it writes the prompt and delayed Enter as one ordered submission before waiting. For Codex on Windows, the delay grows with prompt size. The caller timeout includes submission time. If the prompt started from another non-working state, Herdr waits up to five seconds after submission to observe `working` or `blocked`. Otherwise, it returns `agent_prompt_stalled`; if the caller timeout expires first, it returns the normal `timeout` error. This prevents unrelated `idle`, `done`, or session changes from completing the wait. After Herdr observes activity, it waits for the requested settled status. It does not track individual turns. If the agent is already working, completion of that active turn may satisfy the wait.

> A timeout or `agent_prompt_stalled` does not prove that no input was sent. Read the agent before retrying to avoid submitting the same prompt twice.

**v0.9.0 cli-reference.mdx**

> With `--wait`, a prompt sent from another non-working state has up to five seconds after submission to produce an observed `working` or `blocked` state or Herdr returns `agent_prompt_stalled`; if the caller timeout expires first, Herdr returns the normal `timeout` error.

**v0.9.0 SKILL.md**

> With `--wait`, a prompt sent from a non-working state must produce observed `working` or `blocked` activity. After submission, Herdr waits up to five seconds for that activity; unrelated `idle`, `done`, or session changes do not satisfy this gate. It returns `agent_prompt_stalled` if no activity is observed, or `timeout` if the caller's timeout expires first.

**0.9.0 CLI help** (`agent-prompt-help.txt`):

> When an accepted submission starts from another non-working state, --wait requires an observed working or blocked state within 5000ms; otherwise it returns agent_prompt_stalled. A caller timeout that expires first returns timeout.

This is the 0.8.2 → 0.9.0 wait-gate change. v0.8.2 required *any* observed lifecycle change within 5s; v0.9.0 requires observed `working` or `blocked`.

**Live herdr.dev agrees** with the tag (same `--wait` paragraph on https://herdr.dev/docs/agent-automation/).

---

## 5. `events.subscribe` does NOT replay history (#1270); subscribe before snapshot

**Re-measure:** (a) change state, then subscribe → no replay of the prior event; (b) subscribe, then snapshot, then change → event arrives.

**v0.9.0 CHANGELOG 0.9.0 Changed** — `/opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md`

> New lifecycle event subscriptions now start with live events rather than replaying retained history. API clients should subscribe before taking their initial snapshot to avoid missing changes. (#1270)

**v0.9.0 socket-api.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/socket-api.mdx

> To avoid a bootstrap gap, first open `events.subscribe` on another connection and wait for its acknowledgement. Buffer that stream while calling `session.snapshot`, install the snapshot, then apply the buffered events in order and continue streaming.

> Lifecycle subscriptions start when the request is accepted and do not replay events retained before that point.

**Live herdr.dev:** the four requested pages do not host this claim (it lives on https://herdr.dev/docs/socket-api/, not fetched as a required live compare). Tagged socket-api.mdx is byte-identical to GitHub master as of this capture.

---

## 6. `workspace close --group` / `workspace_group_close_required`

**Re-measure:** closing a primary workspace that still has linked worktree workspaces without `--group` should return `workspace_group_close_required` and leave the group open. Do not close owner layout.

**v0.9.0 CHANGELOG 0.9.0 Changed**

> Closing a primary workspace with open worktree workspaces now requires explicit group intent: `workspace close --group` or `workspace.close` with `close_group: true`. Otherwise the whole group stays open. (#2874)

**v0.9.0 cli-reference.mdx**

> `herdr workspace close <workspace_id> [--group]`

> `workspace close` closes only Herdr state. Closing a primary workspace while linked-worktree workspaces are open requires `--group`; without it, the command leaves the group open and returns `workspace_group_close_required`.

**v0.9.0 socket-api.mdx**

> `workspace.close` rejects closing a primary workspace while linked-worktree workspaces are open unless its params include `"close_group": true`, returning `workspace_group_close_required` when explicit group intent is missing. An explicit group close emits one `workspace.closed` event for each workspace it closes.

**v0.9.0 SKILL.md**

> `workspace close --group` closes the primary workspace and its linked worktree workspaces; never add it merely to bypass `workspace_group_close_required`.

**0.9.0 schema** (`research/probes-0.9.0/schema/WorkspaceCloseParams.json`): optional boolean `close_group`.

**CLI `--help` gap on this 0.9.0 binary:** `herdr workspace close --help` prints only `Usage: herdr workspace close <workspace_id>` and does not list `--group`. Docs, changelog, skill, and schema all document the flag. Treat the MDX/schema as the contract; do not probe the mutating leaf to discover the flag.

**Live herdr.dev:** not on the four requested pages. Tagged cli-reference.mdx is identical to master.

---

## 7. `--no-session` removed

**Re-measure:** `herdr --help` must not list `--no-session`. All TUI launches attach to a background server.

**v0.9.0 CHANGELOG 0.9.0 Removed** — `/opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md`

> Removed the single-process `--no-session` mode. All terminal UI launches now attach to a background server; detach leaves panes running, while `server stop` ends the session.

**MDX:** none of the v0.9.0 tagged pages mention `--no-session` (grep over the fetched MDX set is empty).

**0.9.0 CLI help** (`research/probes-0.9.0/cli/herdr-help.txt`): no `--no-session`. Launch help is `herdr` / `herdr --session <name>` / `herdr --remote <ssh-target>`.

Older changelog rows still mention `--no-session` as history (0.6.x-era "escape hatch" / `keys.quit`); those are not current 0.9.0 behavior.

**Live herdr.dev agrees** by omission: the four requested pages do not document `--no-session`.

---

## 8. What `herdr integration install claude` would write (do not install)

**Do not install.** Docs + `--help` only.

**v0.9.0 integrations.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/integrations.mdx — section "Claude Code":

> The hook reports Claude Code session identity to the local Herdr socket on session start. Claude Code state comes from Herdr's screen manifest detection.

> Herdr uses `~/.claude` by default, or `CLAUDE_CONFIG_DIR` when set. The Claude config directory must already exist. Install writes `hooks/herdr-agent-state.sh` and updates `settings.json` with Herdr hook entries. Uninstall removes the matching hook entries and deletes the hook script.

Resolved Unix paths (default home; not verified on disk this round):

| Write | Path |
| --- | --- |
| Hook script | `~/.claude/hooks/herdr-agent-state.sh` |
| Hook registration | `~/.claude/settings.json` (Herdr hook entries) |

Role: **session identity only**. Resume command (session-state table): `claude --resume <id>`, minimum integration version `6`.

**0.9.0 CLI:** `herdr integration install` possible values include `claude` (`research/probes-0.9.0/cli/integration-install-help.txt`). This worker did not run `integration status` (leaf without `--help`).

**Live https://herdr.dev/docs/integrations/** Claude section matches the v0.9.0 tag (same `~/.claude` / `hooks/herdr-agent-state.sh` / `settings.json` sentences).

---

## 9. What `herdr integration install grok` would write (do not install; `~/.grok` not opened)

**Do not install. Do not list or open `~/.grok`.** Docs only.

**v0.9.0 integrations.mdx** — section "Grok CLI":

> The hook reports session identity through Grok's `SessionStart` hook while Grok CLI runs inside a Herdr pane. Grok state comes from Herdr's screen manifest detection.

> Herdr uses `~/.grok` by default, or `GROK_HOME` when set. The Grok config directory must already exist. Grok merges every `hooks/*.json` file in that directory, so install writes a self-contained `hooks/herdr.json` with the Herdr `SessionStart` entry next to `hooks/herdr-agent-state.sh` (`hooks/herdr-agent-state.ps1` on Windows), and never edits other hook files. Uninstall removes exactly those two Herdr-owned files.

Resolved Unix paths (default home; not verified on disk):

| Write | Path | Notes |
| --- | --- | --- |
| Hook config | `~/.grok/hooks/herdr.json` | self-contained `SessionStart` entry; does not edit other `hooks/*.json` |
| Hook script | `~/.grok/hooks/herdr-agent-state.sh` | Windows: `herdr-agent-state.ps1` |

Role: **session identity only**; state remains screen manifest (`agents.mdx`: "Grok CLI | screen manifest | session").

**0.9.0 CLI:** `grok` is in `herdr integration install` possible values. Prerequisite: "The Grok config directory must already exist." Install will not create `~/.grok`.

**Live https://herdr.dev/docs/integrations/** Grok section matches the v0.9.0 tag (same `hooks/herdr.json` + `herdr-agent-state.sh`, never edits other hook files).

---

## 10. Grok resume command and min integration version — cannot be measured without installing

**v0.9.0 session-state.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/session-state.mdx

Native restore table row:

> | Grok CLI | `1` | `grok --resume <id>` |

Surrounding contract:

> Herdr only resumes panes that reported a native session reference through a current official Herdr integration.

> Unsupported, missing, invalid, duplicated, or stale session references restore as normal shells in the saved pane directory.

**v0.9.0 integrations.mdx**

> After Grok emits a session start event, Herdr can use the reported session id to resume the pane with `grok --resume <id>`.

> Native session restore requires current Herdr integrations: … Grok CLI version `1` …

**Grok resume cannot be measured without installing the grok integration.** This worker did not run `herdr integration install grok`. A grok pane after `server stop` would restore as a normal shell until a current grok integration (min version `1`) has reported a session id.

**Live https://herdr.dev/docs/session-state/** still lists the same Grok row (`1` / `grok --resume <id>`).

Internal v0.9.0 inconsistency (not grok, but restore-table related): session-state table says Hermes Agent min version `2`; integrations.mdx prose says "Hermes Agent version `5`". Same disagreement as 0.8.2. Live session-state still shows Hermes `2`.

---

## 11. `herdr machine` (#3670): IDs, retargeting, `HERDR_*`

**Docs only. Do not run `machine add` / `remove` / `connect`.** `--help` on `herdr machine`, `machine list`, `machine add` only.

### What `herdr machine` is

**v0.9.0 CHANGELOG 0.9.0 Added**

> Manage Local and saved SSH machines from one Herdr window, with a combined agent list, machine-scoped navigation, notifications, and automatic reconnects. Add and manage connections with `herdr machine`; a disconnected machine does not interrupt the others. (#3670)

"Machine-scoped" in that sentence is **sidebar navigation**, not a new ID namespace.

**v0.9.0 connecting-machines.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/connecting-machines.mdx

> Keep your local work and remote agents in one Herdr window. Save an SSH machine once, then switch between its workspaces and Local without opening another client.

> Each machine keeps its own Herdr server, sessions, and running processes. A lost connection to one machine does not disconnect the others.

> Choose a machine or one of its workspaces in the sidebar. The selected machine receives your pane input and terminal size, and supplies the visible terminal content and graphics.

**0.9.0 CLI help** (`machine-help.txt`): subcommands `list`, `add`, `rename`, `remove`, `enable`, `disable`. `machine add` takes `--label` and optional `--remote-session`. This worker did not invoke any of those leaves without `--help`.

New docs page at tag time (not present in the 0.8.2 docs tree): `connecting-machines.mdx`. `persistence-remote.mdx` points at it:

> To keep Local and several SSH machines in one Herdr window, see Connecting machines. … Removing a saved machine only disconnects the client; it does not stop that machine's sessions.

### Are IDs machine-scoped?

**No. IDs and agent names remain server-scoped.** Two saved machines can both have `w1:p1`.

**v0.9.0 connecting-machines.mdx**

> Workspace, tab, pane IDs, and agent names are scoped to one server. Two machines may both contain `w1:p1` or an agent named `reviewer`.

**v0.9.0 cli-reference.mdx**

> Workspace, tab, pane IDs, and agent names belong to a single server.

**v0.9.0 SKILL.md**

> IDs and live agent names are scoped to one server. Two saved SSH machines can both have `w1:p1` or an agent named `reviewer`.

> `herdr machine list` lists saved connection profiles, not a cross-machine pane inventory; add `--json` for scripts.

### Does selecting a machine retarget CLI in an existing pane?

**No.**

**v0.9.0 agent-automation.mdx**

> IDs and agent names are scoped to one server; selecting another machine in the TUI does not retarget CLI commands running in an existing pane.

**v0.9.0 connecting-machines.mdx**

> Selecting a machine in the UI does not retarget CLI commands running in an existing pane: they still use that pane's inherited session and socket. For remote automation, run commands on the intended host against the intended session and read its IDs there.

**v0.9.0 cli-reference.mdx**

> Selecting a machine in the UI does not change the session or socket inherited by commands running in an existing pane. For remote automation, run the CLI on the intended host against the intended session and discover its IDs there.

**v0.9.0 SKILL.md**

> Selecting a machine in the TUI does not retarget commands running in your pane: they still use the inherited session and socket context. Run remote control commands on the intended host with its explicit session, and rediscover IDs there.

### `HERDR_*` env additions (`HERDR_BIN_PATH`)

**0.9.0 changelog does not add environment variables.** The CLI reference env table is unchanged from v0.8.2:

| Variable | Purpose (v0.9.0 cli-reference.mdx "Environment variables") |
| --- | --- |
| `HERDR_CONFIG_PATH` | Override the config file path. |
| `HERDR_SESSION` | Select a named session for CLI commands. |
| `HERDR_SOCKET_PATH` | Low-level socket path override. |
| `HERDR_PROCESS_DETECTION` | Linux process detection strategy: `native` (default) or opt-in `child-groups`. |
| `HERDR_ENV` | Set to `1` inside Herdr-managed pane processes. |
| `HERDR_PANE_ID` | Public pane id for the running pane process. |
| `HERDR_TAB_ID` | Public tab id for the running pane process. |
| `HERDR_WORKSPACE_ID` | Public workspace id for the running pane process. |
| `HERDR_LOG` | Set log filter. |
| `HERDR_DISABLE_SOUND` | Disable sound playback. |

**`HERDR_BIN_PATH` is documented, but not in that table, and is not a 0.9.0 addition** (same sentences already in the v0.8.2 integrations / cli-reference / socket-api pages):

**v0.9.0 integrations.mdx**

> An agent running in a Herdr pane inherits `HERDR_ENV`, `HERDR_PANE_ID`, `HERDR_BIN_PATH`, and `HERDR_SOCKET_PATH`.

> Use `HERDR_BIN_PATH` and the CLI wrappers for portable integrations.

**v0.9.0 cli-reference.mdx** (process-launch env, not the table)

> Herdr-managed variables such as `HERDR_SOCKET_PATH`, `HERDR_BIN_PATH`, `HERDR_ENV`, `HERDR_WORKSPACE_ID`, `HERDR_TAB_ID`, `HERDR_PANE_ID`, … stay authoritative when they conflict with caller-provided env.

**v0.9.0 socket-api.mdx** is internally inconsistent about pane vs plugin injection:

> Herdr also injects `HERDR_SOCKET_PATH`, `HERDR_ENV=1`, `HERDR_WORKSPACE_ID`, `HERDR_TAB_ID`, and `HERDR_PANE_ID` into managed pane processes.

> Herdr injects `HERDR_SOCKET_PATH`, `HERDR_BIN_PATH`, `HERDR_ENV=1`, `HERDR_PLUGIN_ID`, … (plugin action invoke)

Live probes should dump `HERDR_*` from a pane this round created (named env vars only; do not glob `~/.grok`) and record whether `HERDR_BIN_PATH` is actually present.

**Live herdr.dev agrees** with the tag on machine ID scope and non-retargeting (https://herdr.dev/docs/agent-automation/ and https://herdr.dev/docs/connecting-machines/).

---

## 12. Multi-client (#3526): independent workspace/tab views; IDs still server-scoped

**v0.9.0 CHANGELOG 0.9.0 Added**

> Multiple clients can now view different workspaces and tabs independently. Different tabs fit their viewing clients; when clients share a tab, the last one to interact with it controls its size. (#3526)

**v0.9.0 CHANGELOG 0.9.0 Changed** (client-local UI)

> The terminal UI now runs in each client, reducing redraw work in busy multi-client sessions and keeping themes, menus, copy mode, and other presentation settings local to the viewing machine. (#3487)

**v0.9.0 concepts.mdx** — https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/concepts.mdx — "Client and server"

> With one attached client, all tabs follow its size as before. With multiple clients, each can view its own workspace and tab. Different viewed tabs follow their respective clients; when clients view the same tab, the last one to focus, select, or interact with it controls that tab's pane sizes.

**v0.9.0 connecting-machines.mdx**

> Multiple Herdr clients can also view different tabs on the same server independently; see [Client and server](/docs/concepts/#client-and-server) for shared-tab sizing.

**v0.9.0 SKILL.md**

> Omitting a target may use the UI-focused pane, which can belong to the user or another client.

> Use `--current`, an explicit pane ID, or a unique agent name. Do not rely on another client's focused pane.

IDs remain **server-scoped** (same quotes as §11). Multi-client independence is a **view** split, not an ID split. Combined with §1: each TUI client's Done badge is independent of the CLI/API server seen-bit and of other clients.

**Live herdr.dev agrees** (concepts + connecting-machines still match the tag; master connecting-machines has extra keyboard-nav paragraphs that live has not shipped).

---

## 13. `agent wait` default `--until` set; `agent wait` on closed pane → `agent_not_running`

**Re-measure:** omit `--until` and confirm the default set; start `agent wait` then close **that** pane and expect `agent_not_running` promptly (not full timeout).

### Default `--until`

**v0.9.0 agent-automation.mdx**

> Standalone `agent wait` observes the current agent and returns immediately if its status already matches. Both commands default to `idle`, `done`, or `blocked`. Repeat `--until` to accept several exact states, for example `--until idle --until done`; use `--until unknown` explicitly when needed.

**v0.9.0 cli-reference.mdx**

> Standalone `agent wait` returns immediately when the current status matches. Both default to `idle`, `done`, or `blocked`; use `--until unknown` explicitly when needed.

**v0.9.0 SKILL.md**

> Without `--until`, standalone `agent wait` uses the same settled-state defaults as `agent prompt --wait`.

> For normal agent work, `--wait` is enough: it waits for the first settled `idle`, `done`, or `blocked` state. Do not repeat those defaults with `--until`.

**0.9.0 CLI help** (`agent-wait-help.txt`):

> Without --until, matches idle, done, or blocked. Use --until unknown explicitly when needed. Without --timeout, waits indefinitely.

### Closed pane → `agent_not_running`

The **closed-pane** sentence is **not restated in the 0.9.0 MDX pages**. It still lives in the shipped changelog under 0.7.5:

**CHANGELOG 0.7.5 Fixed** — `/opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md`

> `herdr agent wait` now returns `agent_not_running` promptly when its target pane closes instead of waiting for the full timeout. (#1439)

**v0.9.0 agent-automation.mdx** uses the same error for an in-progress wait after **pane move** (not close):

> New commands can still resolve the agent by name after the move, but a wait already in progress ends with `agent_not_running`.

**v0.9.0 socket-api.mdx**

> `agent.wait` is server-owned and event-driven. It pins the resolved pane occupant so a replacement cannot satisfy the wait.

**Live https://herdr.dev/docs/agent-automation/** still has the default `idle`/`done`/`blocked` set and the pane-move `agent_not_running` sentence. It still does not restate the closed-pane changelog line.

---

## Live herdr.dev vs v0.9.0 tag (disagreements)

Live pages were fetched 2026-09-09. The site version selector labels **Latest 0.9.0** (with Preview 0.8.2 / 0.8.0 / 0.7.5 …). The four requested live pages have **not** moved past 0.9.0 in body text. GitHub **master** has moved past the tag on two other pages; live still serves the tag text there.

| Surface | v0.9.0 tag | Live herdr.dev (2026-09-09) |
| --- | --- | --- |
| Version label | tag `v0.9.0` / changelog 2026-09-07 | "Documentation version **Latest 0.9.0**" |
| Agent automation, session-state, integrations | tagged MDX | **agree** with the tag on every numbered claim they host (`done`/badges, `--wait` gate, `agent_blocked`, grok/claude install paths, grok resume `1` / `grok --resume <id>`, alt-screen, default wait set) |
| Agent skill GitHub blob | agent-skill.mdx links [`skills/herdr/SKILL.md`](https://github.com/herdrdev/herdr/blob/master/skills/herdr/SKILL.md) **three times, all `master`** | https://herdr.dev/docs/agent-skill/ rewrites those three (plus the intro) to **https://github.com/herdrdev/herdr/blob/v0.9.0/skills/herdr/SKILL.md**. Live "Edit page" points at `master/docs/versions/0.9.0/website/src/content/docs/agent-skill.mdx`, a snapshot tree that **does not exist on the v0.9.0 tag** (404 on the tag; 200 on master) and whose source still says `master`. This is a site build transform, not a content move past 0.9.0. |
| Connecting machines | tag text; no collapse/keyboard-preview paragraphs | **agrees with the tag.** Master adds "Click the arrow beside any machine…" and keyboard-nav paragraphs; live does not have them. |
| Persistence / remote host | "Windows is not supported as the remote host." | **agrees with the tag.** Master now documents Windows x86_64 remote hosts that already have Herdr on `PATH`. |
| `#3444` not-yet-scrolled recent reads | changelog only | still **absent** from the four live pages |
| Hermes min integration version | session-state table `2` vs integrations prose `5` | live session-state still `2` (same internal disagreement) |
| `truncated: true` | still changelog + schema only (not asked this round; still absent from MDX) | still **absent** from the four live pages |

`herdr --skill` / the v0.9.0 SKILL.md blob is the release-matched copy (bytes match across tag, cellar-adjacent `updates-2026-09-09/skill-v0.9.0.md`, and `probes-0.9.0/herdr-skill-0.9.0.txt`). Do not install from GitHub `master` if it drifts; live currently pins the skill file to the v0.9.0 blob even though the tagged MDX source says `master`.

---

## Probe map (claim → tagged source → what to re-measure)

| # | Claim | Tagged source | Probe |
| --- | --- | --- | --- |
| 1 | `done` = unseen idle; focus marks seen; CLI reads do not; TUI Done badges per client | automation + cli-reference + concepts + SKILL | sample `agent get` through a grok turn; focus once, leave unfocused once; do not treat TUI badge as socket `done` |
| 2 | alt-screen idle read; `agent_not_idle` while working; #3444 viewport-still-visible recent read | automation + changelog 0.9.0 #3444 | idle `agent read --lines 400`; same read while working; short on-screen turn |
| 3 | `agent prompt` → `agent_blocked`, no send | automation + cli-reference + socket-api | blocked Claude + prompt |
| 4 | `--wait` requires observed `working` or `blocked` (#3506/#3685) | automation + cli-reference + changelog 0.9.0 | `prompt --wait` a `done` pane; confirm unrelated idle/done does not complete |
| 5 | subscribe does not replay; subscribe before snapshot (#1270) | socket-api + changelog 0.9.0 | change-then-subscribe vs subscribe-then-snapshot-then-change |
| 6 | `workspace close --group` / `workspace_group_close_required` | cli-reference + socket-api + changelog #2874 | only on layout the live-probe worker owns; CLI `--help` omits `--group` |
| 7 | `--no-session` removed | changelog Removed + `herdr --help` | already confirmed absent from this binary's `--help` |
| 8 | claude install writes `hooks/herdr-agent-state.sh` + `settings.json` | integrations.mdx | read-only; do not install |
| 9 | grok install writes `hooks/herdr.json` + `herdr-agent-state.sh` | integrations.mdx | read-only; do not install; do not open `~/.grok` |
| 10 | grok `--resume` / min v1 | session-state + integrations | **cannot measure without installing the grok integration** |
| 11 | `herdr machine`: IDs server-scoped, not machine-scoped; selecting a machine does not retarget CLI; `HERDR_BIN_PATH` documented but not a 0.9.0 env-table addition | connecting-machines + cli-reference + automation + SKILL | `--help` only for machine leaves; dump `HERDR_*` from a created pane |
| 12 | multi-client independent views; IDs still server-scoped (#3526) | changelog + concepts + connecting-machines | docs/`--help` only unless a second client is available |
| 13 | wait default `{idle,done,blocked}`; closed pane → `agent_not_running` | automation + wait `--help`; changelog 0.7.5 for close | omit `--until`; wait then close owned pane |

---

## Gaps

- Public MDX never documents #3444 (recent reads include not-yet-scrolled viewport); only changelog.
- Public MDX never restates closed-pane `agent_not_running`; only 0.7.5 changelog + pane-move case.
- `herdr workspace close --help` on this 0.9.0 binary omits `--group`; MDX, skill, changelog, and `WorkspaceCloseParams.close_group` document it.
- CLI env table omits `HERDR_BIN_PATH`; integrations say pane processes inherit it; socket-api pane-injection list omits it and only names it for plugins. Same shape as 0.8.2 — not a 0.9.0 addition.
- Bundled SKILL.md under-describes automatic alt-screen paging that automation.mdx claims.
- Hermes min integration version disagrees between session-state (`2`) and integrations prose (`5`) **inside the v0.9.0 tag**.
- Tagged agent-skill.mdx still points the skill file at GitHub `master`; the live site rewrites those URLs to the v0.9.0 blob. `docs/versions/0.9.0/` exists on master, not on the tag.
- GitHub master has moved past 0.9.0 on connecting-machines (keyboard/collapse) and persistence-remote (Windows remote hosts); live latest still matches the tag.
- This worker did not inspect hook-script bodies (would require install or reading `~/.grok` / rewriting `~/.claude/settings.json`). Paths above are documentation claims for live probes to treat as unread until an owner-approved install.
- Grok native restore **cannot be measured without `herdr integration install grok`**.

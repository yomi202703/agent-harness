# herdr vs subprocess vs subagents vs tmux vs seats

Pinned here: herdr **0.7.5** / protocol 17 (installed). seats launchers: `skills/seats/scripts/{dispatch,opus,codex}.py`.

Five objects, not four: **seats is not "subprocess plus files"**. It is a one-shot, depth-0, schema-gated panel runner on top of `claude -p` / `codex exec`. Plain subprocess is the raw CLI with no panel protocol.

## Comparison table

| Dimension | herdr-as-orchestrator (0.7.5) | plain subprocess (`claude -p` / `codex exec`) | in-session subagents | tmux | seats skill (this machine) |
|---|---|---|---|---|---|
| **Latency (start)** | Extra ~3 s per worker after the pane exists: CLI `agent start` blocks until `interactive_ready` (~3 s). `tab create` itself is cheap (~110 ms). Immediate `start` after create/split is `agent_pane_busy` (0 ms: 0/6; 250 ms: 4/4). Socket `agent.start` returns at once with `launch_pending` and is *not* ready. | Process exec. No pane, no shell-ready race, no 3 s interactive wait. First token is the CLI's own startup. | One tool call inside the parent turn. No extra process, no PTY. Parent can go `done`/`idle` while children still run. | `new-window` / `split-window` is a PTY; you still wait for the shell, then you still start the agent yourself. No agent-ready gate. | `subprocess.run` via `ThreadPoolExecutor`. `SEATS_PARALLEL` default **6**, cap **64**. No PTY. Timeout **1800 s** per seat (not a CLI flag). |
| **Latency (completion)** | `idle`/`done` is **not** completion. File protocol: brief names an absolute path; worker does tmp-then-`os.replace`; orchestrator waits on the file. Demo 2026-09-01: prompt exit 0 at +0, `wait working` +2.0 s, file +29.0 s while still `working`, `done` +31 s. Must also `wait --until working` after prompt (exit 0 is not delivery). | Process exit **is** completion. stdout/stderr are the report. `timeout` wrapper (seats 1800 s). | Parent tool-result arrival. No independent file unless the parent asked for one. herdr parent frame can show `7 subagents still running` while `get` is already `done`/`idle`. | You invent the signal (`wait-for` on a file, `pane-dead`, `capture-pane` scrape). Nothing in tmux knows the agent finished. | Process exit + per-seat JSON in `--dest` + `ledger.json`. A hole (`ok: false`, null/malformed findings) is a dead seat, never retried. |
| **Observability** | Live PTY + `agent list/get/explain/read` + events (`pane.agent_status_changed`). State is **screen-scraped** for Claude/Codex (integrations report **session identity only**; OpenCode also reports state). `agent explain` names the winning TOML rule. | Envelope on stdout (`--output-format json` / `--json`). No live view. Claude: `is_error` + `stop_reason`. Codex: JSONL events + `-o` last message. | Parent sees tool results and (in a TUI) a subagent panel. No pane id, no `agent explain`, no independent `agent read`. Shared transcript. | `capture-pane` / `pipe-pane`. Bytes, not agent state. You can watch; you cannot ask "is it blocked". | Per-seat file: `cost_usd`, `session_id`, `tokens`, `deny_rules`, payload. Run-level `ledger.json` + arithmetic screen (`refuted`, holes, cliff). No TUI. Progress line `[seats] ok/FAIL <id>` as each lands. |
| **Cost** | Multiplexer is free. Model cost is the TUI session: full interactive context (hooks, skills, CLAUDE.md) unless the spawn strips the equivalent switches. Multi-turn TUI accumulates history; a long-lived pane is a larger request than a one-shot `-p`. Orchestrator tokens are extra if a parent agent drives wait loops. | One request per process. Claude/codex: their own meters. No pane chrome. | Shares the **parent context**. Cheaper than re-briefing N workers; more expensive than a stripped `-p` with a short brief. No withhold: every child sees the parent's hunch. | Free multiplexer. Agent cost = whatever you launched in the pane (same as a raw TUI). | Ledger records `cost_usd` (opus) and tokens. Codex `cost_usd` is **None** (instrument absent, not free). `--baseline` spend enters the same total. Depth 0 and tool allow-lists are the cost controls (no nested spawn). |
| **Failure modes** | **Blast radius = the whole server.** 2026-09-02: bare `herdr server stop` SIGHUP/SIGKILL'd every pane child (launching Claude, three other Claude panes). Layout restored; Claude resumed. Other traps: `agent_pane_busy` (empty pane vs occupied look identical), prompt exit 0 ≠ delivery, `wait --until idle` hangs after successful work (get=`done`), no `agent.stop`, zero-arg CLI leaves **execute**. Containment for a herdr-driving worker must `--deny 'Bash(herdr server *)'` etc. at the dispatch site. | Permission cancel (headless, nobody to answer). `--permission-mode` cancels work and still exits 0. One bad `--tools` token **voids the whole allow-list** (22 tools, exit 0, empty stderr). `--deny` typo is inert. Timeout kills the process. No retry unless the caller writes one. | Attribution is the parent's. Nested spawn cannot be charged to a "seat". Parent `idle`/`done` while children run looks like completion. Shared cwd / shared tree. A subagent with write tools mutates the same tree the parent is judging. | `kill-server` is tmux's blast radius (that tmux server, not "every agent on the machine" unless they all live there). No detection of blocked vs working, so a hung agent looks like a quiet pane. No session-identity broker. | Dead seat = hole, never retry, never `findings: []`. `--tools` void, `--deny` misspell, permission cancel, 1800 s timeout, unparseable envelope, Isolation: one seat exception does not take the panel (`as_completed`). `KeyboardInterrupt` stops everything. |
| **HITL** | First-class. `blocked` is a human-facing prompt, not an error. Wait with `--until idle --until blocked --until done`. File-wait copy-paste exits **2** on `blocked` and must not eat it. Human attaches the pane and types. 0.8.2 skill (not this binary): `idle` also requires the tab was **seen** in focused Herdr UI; CLI reads do not mark seen. | None. Headless. A permission prompt with no approver **cancels**. No path for a human to answer mid-run. | HITL is the **parent** session. If the parent is a TUI, permission dialogs and questions land there. If the parent is itself headless `-p`, children inherit that. No pane to hand a human. | Human can attach and type any time. No `blocked` bit, so the orchestrator cannot wait for "needs a human" vs "still thinking". | **No stop point, no HITL, no escalation.** Skill text: "Nothing here waits for a yes." Owner asked; seats dispatch in the same turn. A write run's pause belongs to the merge, not to seats. |
| **Session resume** | Two different questions (§5.1). **Client detach**: PTY and child keep running; free. **Server stop**: structure restored, process memory not. Resume is the **agent's**, brokered by `agent_session`. 0.7.5 integrations here: claude v7 and codex v6 report identity. Incident: Claude panes resumed. Closing a pane discards identity. | Process exit ends it. Envelope may carry `sessionId` / `session_id` / Codex `thread_id`, but the launcher does not `--resume`. A new `-p`/`exec` is a new session. | Die with the parent. No pane identity to restore. Claude recap/`SubagentStop` can even revive an idle herdr pane if a reporter is naive (manual §5.2). | PTY persist across detach (same as herdr client-detach). After the agent process dies, tmux has a shell, not a conversation. No `agent_session`. | **No resume path** (`opus.py` / `codex.py` both say so). `session_id` is written into the seat file for audit, not for `--resume`. A dead seat is a hole. No TUI session exists to resume. |
| **Multi-agent layouts** | Native: workspace → tab → pane → optional agent. `pane split` / `tab create` / `workspace create`; named agents (`[a-z][a-z0-9_-]{0,31}`). Socket-only `layout.export`/`apply` exist and are **unmeasured** (manual §9). Sidebar lists every agent state. Addressing is pane id or assigned name, **never** kind (`agent get claude` → `agent_not_found` with three Claude panes). `agent start` requires an existing available shell pane; it never creates layout. | None. N processes, N stdout pipes. Layout is the caller's terminal or a dest directory of files. | No pane. Children are a panel inside the parent TUI. Cannot split, cannot focus a child as a first-class agent, cannot `agent wait` a child. | Windows / panes / sessions. You can tile N TUIs. No agent object, no names herdr would understand, no `agent list`. | No panes. Isolation is **withhold + tools + cwd/worktree**, not geometry. Inspection seats share a tree; writing seats get one worktree each (`git worktree add`). Caps: 12 inspection / 3 writing. Seats never co-edit one file. Completeness is a second wave, not a layout. |
| **Remote** | `herdr --remote <ssh-target> [--session <name>] [--remote-keybindings local\|server]`. Agents run on the remote server and survive local disconnect. `--handoff` is `live_handoff` from the ping handshake. `--no-session` is monolithic and gives up persistence. Named sessions: `herdr --session <name>`, `session attach/list/stop/delete`. | SSH the host and run the CLI there. No attach-over-SSH of a live TUI unless you wrap it in tmux/herdr yourself. | Wherever the parent is. No independent remote story. | `ssh … tmux attach`. The classic remote multiplexer. No agent-native restore on the far side. | Local `subprocess.run`. To run remotely you SSH and invoke `dispatch.py` there. No attach, no live-handoff. |

## What each object actually is

### herdr (orchestrator)

PTY multiplexer with agent-aware state scraping, a Unix-socket API larger than the CLI (89 schema methods, 90 live, 31 CLI-less including `layout.*` / `events.*` / `plugin.*`), and HITL via `blocked`. Completion contract is still **a file**, same as seats. The unique risks are **server-wide blast radius** and **false completion** (`idle`/`done` while work continues). Unique strengths: live view, `blocked`, layout, remote attach, Claude/Codex resume after a bounce.

### plain subprocess

`claude -p --model opus --output-format json --json-schema …`. `codex exec --sandbox … --json -o … --output-schema … -m gpt-5.6-sol -c model_reasoning_effort=high` (stdin closed). Containment is whatever flags you pass this time. No PTY, no HITL, no resume, no layout, no remote attach.

### in-session subagents

Share context, no isolation, no pane. Depth > 0. Parent state lies while they run. Use for breadth **inside** one agenda, not for a panel whose independence is the measurement.

### tmux

PTY persist, detach/attach, remote via SSH. **No agent state.** You can host the same TUIs herdr hosts; you cannot `wait --until blocked` or restore Claude via `agent_session`. Blast radius is that tmux server.

### seats

Subprocess opus/codex with `--deny`, `--disallowed-tools Agent`, file report, depth 0, **no PTY, no HITL, no resume of a TUI session**. Parallel files + ledger. Withhold is the product. A hole is a hole.

## When herdr is the better orchestrator

- A human may have to answer (`blocked`), or should be able to look at the live TUI.
- Workers must outlive the dispatcher (client detach) or be reachable over SSH (`--remote`).
- You need a visible multi-agent layout (tabs/splits/names), not a dest directory.
- Claude/Codex should come back after a herdr **server** bounce (0.7.5).

## When it is not

- One-shot measurement panel with withhold, depth 0, and a ledger: **seats**. herdr adds start-up race, false idle, and a server-shaped blast radius without buying isolation.
- Fire-and-forget structured job, no human, no live view: **plain `claude -p` / `codex exec`**.
- Nested helpers that should see the parent's files and hunch: **in-session subagents** (and then wait on a file, not on parent idle).
- Persist a PTY with zero agent semantics: **tmux**.

## Evidence

| Claim | Where |
|---|---|
| seats: subprocess, `--deny`, `--disallowed-tools Agent`, depth 0, 1800 s, parallel 6, no resume | `dispatch.py` `run`; `~/.claude/skills/seats/SKILL.md` |
| wait traps, file protocol, spawn race, prompt ≠ delivery | `harness/global/reference/herdr-manual.md` §4.1, §4.9–4.11 |
| detach vs server-stop; Claude/Codex resume; `--remote` | herdr-manual §5 |
| server-stop blast radius | `research/probes/incident-2026-09-02-server-stop.md` |
| 0.8.2 skill: `--help` only, never bare, never `server stop`, file-output is fallback | `research/probes/docs/upstream-skill-0.8.2.md` |
| integrations installed | `research/probes/live/integration-status.txt` |
| spawn retry timings | `research/probes/live/spawn-retry.json`; herdr-manual §4.9 |

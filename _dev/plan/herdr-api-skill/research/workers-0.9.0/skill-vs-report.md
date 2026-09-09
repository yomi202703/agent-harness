# Bundled skill 0.9.0 vs house findings

Pinned comparison: vendor skill `research/probes-0.9.0/herdr-skill-0.9.0.txt` (12600 bytes, sha256 `25a68bc36d9309048db89e7d168f2e04d1689d734c5d72cc3688bf4ff9db1e9f`) versus `REPORT.md` (herdr **0.7.5** / protocol **17**) and `REPORT-0.8.2.md` (herdr **0.8.2** / protocol **20**). The 0.9.0 text is **byte-identical** to `research/updates-2026-09-09/skill-v0.9.0.md` (upstream master copy) and to the live reprint `research/probes-0.9.0/docs/herdr-skill-0.9.0.live.txt`. Previous skill: `research/updates-2026-09-09/skill-v0.8.2.md` (10553 bytes, sha256 `237ad2ab2d8123e2bb37956d3a41eed141f2d22a7c36e415b7876c0397679099`). Treat the bundled skill as a claim set, not truth. This worker ran no herdr leaves; 0.9.0 live files already on disk under `research/probes-0.9.0/` are cited where they exist.

**Conclusion.** The 0.9.0 bundled skill is still a pane-local operator card. Versus 0.8.2 it rewords `done`/`idle` around a **server** seen-state plus **per-client TUI Done badges**, tightens `prompt --wait` so leftover `idle`/`done` cannot satisfy the five-second activity gate, adds `herdr machine`, and warns about `workspace close --group`. It does **not** change the alt-screen `--lines` paragraph, still never mentions events or `HERDR_BIN_PATH`, and still never mentions `--no-session`. The load-bearing house contract is still inverted: `--wait` is “enough,” file output is a fallback after a failed read, groups are discovered by running them with no subcommand, and `server stop` is allowed when the agent decides the user “intends.” Do not vendor `SKILL.md`. Do **not** occupy the directory name `herdr` — that 0.7.5/0.8.2 recommendation is withdrawn: `npx skills add herdrdev/herdr` `rm -rf`s a same-named directory.

Live 0.9.0 / protocol 22 this round (`research/probes-0.9.0/cli/version.txt`, `socket/ping.json`): herdr 0.9.0, protocol 22, `endpoint_protocol_generation: 1`, grok 1.0.24. Harvest `skill_bytes: 12600` (`harvest-summary.json`).

---

## Sources

| File | Role |
|---|---|
| `research/probes-0.9.0/herdr-skill-0.9.0.txt` | Vendor claim set (`herdr --skill`) |
| `research/probes-0.9.0/docs/herdr-skill-0.9.0.live.txt` | Live 0.9.0 re-print; **identical bytes** |
| `research/updates-2026-09-09/skill-v0.9.0.md` | Upstream master copy; **identical bytes** |
| `research/updates-2026-09-09/skill-v0.8.2.md` | Previous bundled skill |
| `REPORT.md` §B–§E, §H | 0.7.5 house findings |
| `REPORT-0.8.2.md` §9, §10 | 0.8.2 skill-vs-house verdict and design |
| `brief-0.9.0.md` item 9 | This task; also withdraws occupying the name `herdr` |
| `research/probes-0.9.0/live/*` | 0.9.0 measurements already on disk |

---

## 1. Diff vs the 0.8.2 skill text

Every orchestrator-facing sentence that changed (or that the brief named and that **did not** change). Quotes are from `skill-v0.8.2.md` and `herdr-skill-0.9.0.txt` / `skill-v0.9.0.md` (the latter two are identical).

### 1.1 `done` / seen (changed)

**0.8.2 (line 58):** "`idle` means the agent is ready for input and its tab has been seen in the focused Herdr UI. `done` is the same underlying idle state after unseen background work finishes. Focusing the tab or targeting the pane or agent with a focus command marks it seen. CLI reads do not mark it seen."

**0.9.0 (line 59):** "`idle` and `done` both mean the agent is ready for input. The CLI/API uses the server's seen state to distinguish them; explicit focus commands mark the target seen, while reads do not. Each TUI client tracks viewed completions independently, so its Done badge can differ from the CLI or another client's badge."

What changed for an orchestrator: `idle` is no longer defined as “ready **and** seen in the focused TUI.” Both states mean ready-for-input; the CLI/API distinction is the **server** seen bit; TUI Done badges are **per client** and may disagree with `agent get`. Reads still do not mark seen.

### 1.2 `--wait` (changed)

**0.8.2 example (lines 124–128), unchanged wrapper:** `herdr agent prompt reviewer "…" --wait --timeout 120000`. Then: "For normal agent work, `--wait` is enough: it waits for the first settled `idle`, `done`, or `blocked` state. Do not repeat those defaults with `--until`." That sentence is still in 0.9.0 (line 133).

**0.8.2 submission (line 128):** "`agent prompt` honors the pane's live bracketed-paste mode and sends text followed by encoded Enter after a short delay. It rejects an agent already waiting at an approval or question dialog with `agent_blocked` before sending any input."

**0.9.0 submission (line 133):** "`agent prompt` honors the pane's live bracketed-paste mode and sends text followed by encoded Enter as one ordered submission. It reports successful submission only after both have been written; that alone does not prove the agent started a turn. The submit delay grows with prompt size for Codex on Windows. It rejects an agent already waiting…"

**0.8.2 activity gate (line 130):** "A prompt sent from a non-working state must produce an observed lifecycle change within five seconds. Otherwise Herdr returns `agent_prompt_stalled` instead of waiting indefinitely. This wait tracks lifecycle state, not an individual turn; if the agent is already working, completion of the active turn may satisfy it."

**0.9.0 activity gate (line 135):** "With `--wait`, a prompt sent from a non-working state must produce observed `working` or `blocked` activity. After submission, Herdr waits up to five seconds for that activity; unrelated `idle`, `done`, or session changes do not satisfy this gate. It returns `agent_prompt_stalled` if no activity is observed, or `timeout` if the caller's timeout expires first. The caller timeout includes submission time. Without a timeout, the settled-state wait is indefinite after activity is observed. This wait tracks lifecycle state, not an individual turn; if the agent is already working, completion of the active turn may satisfy it."

**0.9.0 added (line 159):** "A timeout or stalled response does not prove the prompt was never delivered; do not blindly submit it again."

What changed: leftover `idle`/`done` can no longer pass the five-second **activity** gate. `--wait` still then matches first settled `idle`/`done`/`blocked`. Submission-ack is now explicitly not “turn started.” The happy-path recipe is still `prompt --wait`.

### 1.3 Alt-screen `--lines` (unchanged)

**Both (0.8.2 lines 183–185; 0.9.0 lines 187–190):** "`--lines` asks Herdr for more rows from the pane's available screen and host scrollback. If increasing it does not reveal more of a completed response, the pane is probably running the agent on the terminal's alternate screen. Rows that leave the alternate screen do not enter Herdr's host scrollback, so a larger line count cannot recover them." Then: "After that failed read, ask the agent to write its complete response as Markdown in a temporary directory and reply only with the file path… Use this only as a fallback; do not request file output in the initial prompt."

No skill-text change. Changelog #3444 (`changelog-0.9.0-section.md`) is a product change the skill does not mention: "Recent pane reads now include output that has not yet scrolled off the viewport, instead of returning empty text."

### 1.4 `herdr machine` (new in 0.9.0)

**0.8.2:** the discovery list (lines 30–39) ends at `herdr session`. No machine section.

**0.9.0 discovery list (line 40):** adds `herdr machine` as a group to run with no subcommand.

**0.9.0 (lines 91–93):** "IDs and live agent names are scoped to one server. Two saved SSH machines can both have `w1:p1` or an agent named `reviewer`. Selecting a machine in the TUI does not retarget commands running in your pane: they still use the inherited session and socket context. Run remote control commands on the intended host with its explicit session, and rediscover IDs there."

"`herdr machine list` lists saved connection profiles, not a cross-machine pane inventory; add `--json` for scripts. Only add, remove, enable, or disable profiles when the user asks. Removing a profile disconnects the client but does not stop remote sessions. Adding a machine uses the remote default session unless `--remote-session` is explicitly supplied. Setup asks before stopping an incompatible server and defaults to No; do not approve replacement without the user's consent. Experimental handoff is not part of `machine add`."

`--help` agrees the group exists: `cli/machine-help.txt` Commands list/add/rename/remove/enable/disable; `cli/machine-list-help.txt` `herdr machine list [OPTIONS]` with `--json`; `cli/machine-add-help.txt` `--remote-session`. Root help lists `herdr machine <subcommand>` (`cli/herdr-help.txt`). Not executed (forbidden).

### 1.5 Multi-client Done badges (new in 0.9.0; same paragraph as 1.1)

**0.8.2:** no per-client badge sentence. Seen/unseen was “focused Herdr UI.”

**0.9.0 (line 59):** "Each TUI client tracks viewed completions independently, so its Done badge can differ from the CLI or another client's badge."

### 1.6 Events (unchanged: absent both sides)

Neither skill mentions `events.subscribe`, `events.wait`, dotted vs underscored names, or replay. Changelog #1270 (`changelog-0.9.0-section.md`): "New lifecycle event subscriptions now start with live events rather than replaying retained history. API clients should subscribe before taking their initial snapshot to avoid missing changes."

### 1.7 `HERDR_BIN_PATH` (unchanged: absent both sides)

**Both (0.8.2 lines 70–73; 0.9.0 lines 71–74):** "Herdr injects the caller's context into each managed pane:" then `printf '%s\n' "$HERDR_WORKSPACE_ID" "$HERDR_TAB_ID" "$HERDR_PANE_ID"`. No `HERDR_BIN_PATH`, no `HERDR_SOCKET_PATH`.

### 1.8 `workspace close --group` (new in 0.9.0)

**0.8.2 (line 192):** "Do not close workspaces, tabs, panes, or sessions you did not create unless the user explicitly asked."

**0.9.0 (line 197):** that sentence plus: "`workspace close --group` closes the primary workspace and its linked worktree workspaces; never add it merely to bypass `workspace_group_close_required`."

### 1.9 `--no-session` (unchanged: absent both sides)

Neither skill mentions `--no-session`. Root help **did** list it on 0.8.2 and **does not** on 0.9.0.

**0.8.2 `research/probes-0.8.2/cli/herdr-help.txt` Options:** "`--no-session        Run monolithically (no server/client, escape hatch)`"

**0.9.0 `research/probes-0.9.0/cli/herdr-help.txt` Options:** `--session`, `--remote`, `--remote-keybindings`, `--handoff`, `--default-config`, `--skill`, `--version`, `--help`. No `--no-session`. `harvest-summary.json` `"root_has_no_session": false`. Changelog Removed: "Removed the single-process `--no-session` mode. All terminal UI launches now attach to a background server; detach leaves panes running, while `server stop` ends the session."

### 1.10 Other 0.9.0 skill additions (orchestrator-adjacent, not in the brief’s named list)

- Line 198: "`Use --trust-repository` only after the user has verified the repository. It grants per-request Git trust; it is not a routine retry for a failed worktree command." (`cli/worktree-create-help.txt` now lists `--trust-repository`.)
- Line 199: "Client and server versions can differ after an update. Check `herdr status` before relying on new server features. A missing method is not permission to stop or upgrade a server."

Discovery, `--wait` is enough, wait-until-idle-before-prompt, file-as-fallback, and `server stop` unless the user intends, are **still present**.

---

## 2. Skill rules that contradict REPORT.md / REPORT-0.8.2.md

Each item: skill quote, house quote, winner if already measured, else document-vs-document. 0.9.0 live files are cited when they exist.

### 2.1 `--wait` is enough (completion / settled-state)

**Skill 0.9.0 (lines 130–133, 135, 143):** example `herdr agent prompt reviewer "…" --wait --timeout 120000`. "For normal agent work, `--wait` is enough: it waits for the first settled `idle`, `done`, or `blocked` state. Do not repeat those defaults with `--until`." "This wait tracks lifecycle state, not an individual turn; if the agent is already working, completion of the active turn may satisfy it." "Without `--until`, standalone `agent wait` uses the same settled-state defaults as `agent prompt --wait`."

**REPORT.md §B / §D / §H:** "Without `--until`, `agent wait` already matches `idle, done, or blocked` (0.7.5 `--help`). Those defaults are the trap. Scripts must pass `--until` explicitly. Delivery wait is **only** `--until working`." "`--wait` on `agent prompt` tracks lifecycle, not a turn, and “if already working, that turn’s completion may satisfy it.” Never use `--wait` as completion." WRONG pair: `herdr agent prompt $T "$P" --wait`.

**REPORT-0.8.2.md §9:** "**REPORT.md wins.** `--wait` defaults idle/done/blocked; leftover `done` satisfies it." §10: "Do not copy the bundled `--wait` recipe."

**Winner: house.** The 0.9.0 activity-gate rewrite (2.2) stops leftover `idle`/`done` from **skipping** `--wait`, but the skill still treats first settle as the normal completion. CLI `--help` still documents that settle set: `cli/agent-prompt-help.txt` "It then matches idle, done, or blocked by default… It does not track turns"; `cli/agent-wait-help.txt` "Without --until, matches idle, done, or blocked." `cli/agent-start-help.txt` still prints `next: herdr agent prompt <TARGET> <TEXT> --wait`.

**0.9.0 live:** `live/delivery.json` `prompt_wait_five`: pre_status `done`, `observed_working: true`, `--wait` returned in **25.413 s** with `status_in_result: "done"`, `file_at_return: true`. That is first settled `done` after activity, not a named-file protocol. The same file’s `delivery` n=3 never used `--wait`; house `wait --until working` succeeded in 0.22–0.23 s after leftover `idle`/`done` in the prompt result.

### 2.2 Leftover `idle`/`done` as a `--wait` activity signal (narrowed, not gone)

**Skill 0.8.2:** "observed lifecycle change within five seconds" (could be leftover idle/done).

**Skill 0.9.0 (line 135):** "unrelated `idle`, `done`, or session changes do not satisfy this gate."

**REPORT.md / REPORT-0.8.2.md:** leftover `done` in the **prompt result** and leftover `done` satisfying **settled** `--wait`. 0.8.2 §9 table: leftover `done` satisfies `--wait`.

**Winner: mixed, measured.** The **activity gate** now agrees with the house that leftover idle/done is not “the agent started.” `cli/agent-prompt-help.txt`: "When an accepted submission starts from another non-working state, --wait requires an observed working or blocked state within 5000ms." `live/delivery.json` `prompt_wait_five.observed_working: true` and `wait-five-samples.json` status `done` → `working` at t=0.832 s. The **settled** `--wait` still returns `done` (2.1). House still does not use `--wait`.

### 2.3 File output only as a fallback after failed `--lines`

**Skill 0.9.0 (lines 187–190):** "Rows that leave the alternate screen do not enter Herdr's host scrollback, so a larger line count cannot recover them. After that failed read, ask the agent to write its complete response as Markdown in a temporary directory and reply only with the file path… Use this only as a fallback; do not request file output in the initial prompt."

**REPORT.md §B / §D:** "# completion = named report file existing (tmp-then-rename). Not idle/done/--wait/agent read." "The brief names an absolute path. Worker last act: write full bytes to `PATH.tmp`… `os.replace` onto `PATH`. Orchestrator never opens `.tmp`. **File existing is completion.**"

**REPORT-0.8.2.md §9:** "**REPORT.md wins.** File landed while `working`; read is inspection." Also: skill “larger `--lines` cannot recover alt-screen” **loses on 0.8.2** (40/40 markers via paging).

**Winner: house, re-measured on 0.9.0.** `live/turn-end.json`: file true at t=33.580 while `status=working`; `get=done` from t=41.489 through t=59.831 (`nofocus_status_end: "done"`, `focused: false`). `live/turn-nofocus.md` 560 bytes, 40 `MARK090_*` markers. CLI `agent read --source recent --lines 400` while done: exit 0, **40/40** markers, `truncated_cli: null`. Socket `agent.read` `truncated: false`, 40/40. `scroll.max_offset_from_bottom=0`. While `working`: `read_while_working.error_code=agent_not_idle` ("cannot read 400 lines while p090-g1 is working: its alternate-screen history can only be captured by scrolling while idle"). Host scrollback is still empty; paging recovered this short turn; the named file still landed first. Skill’s “cannot recover” sentence is **false on 0.8.2 and 0.9.0** for idle/done recent reads of a turn that fits. File-as-fallback remains the inverted protocol.

### 2.4 `done` = unseen idle, and that is what to wait on

**Skill 0.9.0 (line 59):** "`idle` and `done` both mean the agent is ready for input. The CLI/API uses the server's seen state to distinguish them…" Combined with `--wait` matching `done` (2.1) and “Wait until the agent becomes idle before prompting it” (line 124).

**REPORT.md §D / §H:** On 0.7.5, "`done` then flipped to `idle` without focus. 0.8.2 docs redefine `done` as unseen-idle — **do not copy onto 0.7.5**." Neither meaning is task completion. "Do not copy from 0.8.2 onto 0.7.5: seen/unseen `done`/`idle` definitions."

**REPORT-0.8.2.md §9:** "**Skill wins**" on the 0.8.2 **definition** (persist + focus flip). Completion remains the file. "`wait --until idle` on an unfocused finished grok is still a hang."

**Winner, definition: skill / REPORT-0.8.2, re-measured on 0.9.0.** `live/turn-end.json` unfocused grok: `get=done` through the 60 s window; `nofocus_explain_end.matched_rule.id=osc_title_idle`, `state=idle`; `status_after_cli_reads.status=done` (CLI get/explain/read did not mark seen); `focus_flip.status_while_focused=idle`, `status_after_restore=idle` (seen bit sticks). Per-client TUI badges were **not** measured (one CLI + one focus); that clause is document-vs-document plus changelog #3526.

**Winner, “wait on idle/done as completion”: house.** File at 33.6 s while `working`; `done` ~8 s later is unseen idle, not “brief finished.”

### 2.5 Wait until idle before prompting

**Skill 0.9.0 (line 124):** "A successful `agent start` returns only after Herdr detects the expected agent… Wait until the agent becomes idle before prompting it. Startup defaults to a 30-second timeout."

**REPORT.md §H:** "Do not copy from 0.8.2 onto 0.7.5: … “wait until idle before prompting” (idle appears before `interactive_ready`)." Prompt delivery leftover `idle`/`done`.

**REPORT-0.8.2.md §9:** "**REPORT.md wins** for post-turn `--until idle`." Unfocused finished pane sits in `done`.

**Winner: house.** 0.9.0 `live/spawn-retry.json` successful starts return `agent_status=idle` **and** `interactive_ready=true` together (p090-g1/g2/g3). After a `--no-focus` turn, `get=done` (`turn-end.json`). A later `herdr agent wait NAME --until idle` was **not** re-issued on 0.9.0; the hang itself is **0.8.2-measured** (`REPORT-0.8.2.md` §3.3). 0.9.0 live confirms the precondition (`get=done`, focused=false). Document-vs-document for the 0.9.0 wait command; 0.8.2-measured for the hang.

### 2.6 Run command groups with no subcommand for discovery

**Skill 0.9.0 (lines 22–43):** "Then print the relevant command group by running the group without a subcommand:" listing `herdr agent` … `herdr machine`. "Do not run bare `herdr` for discovery; it launches or attaches the TUI. Do not probe a mutating nested command by omitting arguments. Commands such as `herdr workspace create` are valid with defaults and will execute."

**REPORT.md §E / §H / incident:** "A CLI enumerator that “runs bare to harvest usage” is a foot-gun; 0.7.5 proved it." "`--help` only; never zero-arg leaves / `server stop` / `update`."

**REPORT-0.8.2.md §9:** "**REPORT.md wins.** Leaves still execute."

**Winner: house.** 0.9.0 `--help` still marks zero-arg executing leaves: `cli/workspace-create-help.txt` `Usage: herdr workspace create [OPTIONS]`; `cli/tab-create-help.txt` same; `cli/pane-zoom-help.txt` `Usage: herdr pane zoom [OPTIONS] [PANE_ID]`; `cli/server-stop-help.txt` `Usage: herdr server stop`; `cli/server-reload-config-help.txt` `Usage: herdr server reload-config`; `cli/server-update-agent-manifests-help.txt` optional `--json` only; `cli/worktree-create-help.txt` `Usage: herdr worktree create [OPTIONS]`. Root help still lists `herdr update` and `herdr server stop` as common commands (`cli/herdr-help.txt`). `cli/server-help.txt`: `herdr server [COMMAND]` with `stop` first; Advanced: "`herdr server` Run as headless server" (`cli/herdr-help.txt`). The skill added `herdr machine` to the same bare-group habit. Execution of those leaves was not repeated (forbidden). Help-shape: 0.9.0 measured; blast: 0.7.5 incident.

### 2.7 `server stop` if the user “intends”

**Skill 0.9.0 (line 200):** "Never run `herdr server stop` from an active session unless the user explicitly intends to stop the server and its pane processes."

**REPORT.md §C / §H / incident:** "Failure | **blast radius = whole server** (incident: `server stop` killed every pane)." "Never run `herdr server stop`, `herdr update`, or a herdr leaf with no arguments unless the owner named that command."

**REPORT-0.8.2.md §9:** "**REPORT.md wins.** Blast radius unchanged in session-state.mdx."

**Winner: house.** `cli/server-stop-help.txt` still has no required arguments. Not re-executed. Blast radius remains the 0.7.5 measurement `research/probes/incident-2026-09-02-server-stop.md`: "every pane child exited (SIGHUP / SIGKILL)"; "The blast radius of one worker's shell is the whole herdr instance." Changelog Removed restates: "`server stop` ends the session." 0.9.0 skill line 199 ("A missing method is not permission to stop or upgrade a server") does not close the “user intends” hole on `server stop` itself.

### 2.8 `agent get` / `agent read` as the result channel

**Skill 0.9.0 (lines 155–159):** "Read the result through the resolved agent: `herdr agent get reviewer` / `herdr agent read reviewer --source recent-unwrapped --lines 120`. If a wait fails or returns `blocked`, inspect `agent get` and `agent read` before deciding what input to send."

**REPORT.md §A / §D / §H:** "`agent read` / `pane read` is the current PTY frame, not a turn. No schema method returns a finished turn." WRONG: wait then `agent read`; CORRECT: `wait_report.py`.

**REPORT-0.8.2.md §4 / §9:** paging can recover a short finished grok turn; that is inspection, not completion.

**Winner: house.** 0.9.0 `turn-end.json` recovered 40/40 markers from `agent read` **after** `turn-nofocus.md` already existed; working-state read is `agent_not_idle`. `get`/`read` remain debug/HITL.

### 2.9 Events name-form / no-replay (skill silent; house and changelog contradict that silence)

The skill has no events rule, so this is an omission that collides with measured house rules rather than a quoted skill sentence.

**REPORT.md §B:** "Subscribe types are **dotted**… Delivered `EventKind` / `events.wait` `match_event.event` are **underscored**."

**REPORT-0.8.2.md §7.2:** same split; `workspace.reordered` subscribe-only.

**Changelog #1270:** subscribe does not replay history.

**0.9.0 live, measured:** `socket/events-name-form.json` — dotted `pane.agent_status_changed` / `workspace.reordered` → `subscription_started`; underscored → `invalid_request`. `events.wait` underscored `pane_agent_status_changed` → `wait_matched` on **current** `working`; dotted → `invalid_request`. `live/events-stream-30s-orch.json`: 30.131 s subscribe on orchestrator pane `w8T:pK`, `n: 1`, only `subscription_started` at t=0.104 (no replay of the already-working pane). Skill teaches none of this.

---

## 3. House findings the 0.9.0 skill lacks

Required set plus 0.9.0-only omissions. “Lacks” means no skill sentence states the house rule (a weaker neighbour does not count).

### 3.1 Named report-file completion (tmp-then-rename)

**REPORT.md §B / §D:** "completion = named report file existing (tmp-then-rename)." Table: file present → complete; absent+alive+idle/done hold → `protocol_violation`; absent+gone → `died`; absent+blocked → escalate.

**Skill:** no named path, no `.tmp`, no `os.replace`, no “orchestrator never opens `.tmp`.” File output appears only as the 2.3 fallback.

**0.9.0 live:** `live/turn-nofocus.md` and `live/turn-focus.md` exist as workers’ last act; `turn-end.json` file true at t=33.580 while still `working`. Confirms the REPORT protocol on 0.9.0.

### 3.2 Zero-arg executing leaves

**REPORT.md §C / §E / incident:** "Zero-arg leaves (`server stop`, `pane zoom`, `tab create`, `workspace create`, `update`, `server reload-config`, `server update-agent-manifests`) **execute**."

**Skill:** only "`herdr workspace create` are valid with defaults and will execute," plus “Do not probe a mutating nested command by omitting arguments,” then still teaches group-without-subcommand (2.6). Does not say: classify executing leaves from `--help` Usage; `--help` is the only contract lookup.

**0.9.0 live:** `--help` Usage lines in 2.6. Not re-executed. Help-shape measured; execution document-vs-document + 0.7.5 incident.

### 3.3 Blast radius of `server stop`

**REPORT.md §C / incident:** "blast radius = whole server… Containment is `--deny 'Bash(herdr server *)'` … **at `agent start`**." Incident: orchestrator grok, launching Claude, three other Claude panes all died; grok came back as bare zsh.

**Skill (lines 200–201):** "stop the server and its pane processes" / "Never kill the main Herdr process. Use named test sessions…" No statement that the blast radius includes panes the worker did not create, no grok-resume gap, no “one shell is the instance.”

**0.9.0:** not re-measured (forbidden). Changelog Removed: "`server stop` ends the session." Document-vs-document for 0.9.0 kill behaviour; 0.7.5 measured for the incident.

### 3.4 Deny flags at `agent start`

**REPORT.md §C / §E:** "Containment is `--deny 'Bash(herdr server *)'` (and `update*`, `session stop*`, `workspace close*`, `pane zoom*`) **at `agent start`**." "Grok after `--`: `-m grok-4.6 --effort high --always-approve --disallowed-tools Agent` plus those `--deny` patterns."

**Skill (lines 119–121):** "Pass native agent arguments only after `--`:" with an empty `-- <agent-args...>` example. No deny flags, no `--disallowed-tools Agent`.

**0.9.0 live:** `live/spawn-retry.json` argv of the house-dispatched grok workers includes those `--deny` flags plus `machine add/remove/connect` and `integration *`. The bundled skill still does not teach them.

### 3.5 Prompt exit 0 is not delivery

**REPORT.md §B / C020:** "Prompt delivery n=3… prompt exit 0 with result `idle` (n=1) or leftover `done` (n=2,3). `wait --until working` exit 0 all three. **Prompt exit 0 is not delivery.**"

**REPORT-0.8.2.md §6:** n=3 leftover `done` in 7–10 ms; `wait --until working` 0.62–0.63 s.

**Skill:** happy path is `prompt --wait`. New sentence that submission-ack “does not prove the agent started a turn” (line 133) is adjacent, not the house rule (`deliver.py` = prompt then `--until working`, never `--wait`).

**0.9.0 live, measured:** `live/delivery.json` `delivery` n=1 prompt exit 0 `prompt_status_in_result=idle`, wait working 0.2229 s; n=2 leftover `done`, wait 0.2268 s; n=3 leftover `done`, wait 0.2167 s; all `get_status=working`. `turn-end.json` `nofocus_prompt.exit=0` leftover `idle`, `to_working_s=0.6295`. `orch3-prompt.json` leftover `idle`; `orch3-wait-working.json` then `working`. Prompt dt clustered ~0.31 s (longer than 0.8.2’s 7–10 ms); exit 0 still leftover state.

### 3.6 `wait` matches `get`, not `explain`

**REPORT.md §D / §F:** "`wait` return | `get` matched `--until`; **not** explain." "`wait` matches `get`, not `explain`." "0 rules with `state = "done"`."

**Skill:** never mentions `agent explain`, never says `done` is not a manifest state.

**0.9.0 live, measured:** `turn-end.json` `nofocus_status_end=done`; `nofocus_explain_end` `matched_rule.id=osc_title_idle`, `state=idle`, `visible_idle=true`. Sample rows store `matched_rule: null` while `status` follows `get`. Same split on the focus run (`focus_status_end=done`, `focus_explain_end` idle rule).

### 3.7 Spawn `agent_pane_busy` retry

**REPORT.md §B / C017–C019:** Immediate start after `tab create --no-focus`: **0/3** busy; retry; discriminator `process-info` **name/argv0**, not substring `grok`.

**REPORT-0.8.2.md §2 / §10:** **1/3** busy; "Keep spawn retry."

**Skill:** "An available shell pane must be at its interactive prompt…" No `agent_pane_busy`, no retry, no process-info discriminator.

**0.9.0 live:** `live/spawn-retry.json` **3/3** immediate success (4.40 s, 3.96 s, 3.96 s), `interactive_ready: true`, `error_code: null`. `live/spawn-split.json` 1/1 success in 3.96 s. This n=3 did **not** hit `agent_pane_busy`. The skill still lacks the retry rule. Absence of a busy row this round is not a measurement that the race is gone (0.8.2 was 1/3). Document-vs-document for “must retry on 0.9.0”; 0.9.0-measured that immediate start **can** succeed; 0.8.2-measured that busy still existed on the previous binary.

### 3.8 No `agent.stop`

**REPORT.md §A / §E `budget.py` / C036:** "There is **no `agent.stop`**." Cleanup is close-the-created-set.

**Skill:** start/prompt/wait/get/read/send-keys. Never says stop does not exist.

**0.9.0 live, measured absent:** `cli/agent-help.txt` Commands: list, get, read, send-keys, prompt, rename, focus, wait, attach, start, explain — no stop. `schema/methods-catalog.json` / `socket/method-diff.json` protocol 22: `agent.list/get/read/explain/send_keys/rename/view.set/view.clear/focus/start/prompt/wait` — no `agent.stop`. Grep of `research/probes-0.9.0` for `agent.stop` / `agent stop`: no matches.

### 3.9 `--wait` is not a completion signal

Covered as contradiction 2.1. Restated because the brief requires it in this list.

**Skill:** "`--wait` is enough."

**REPORT.md §D:** "Never use `--wait` as completion."

**0.9.0 live:** `delivery.json` `prompt_wait_five` returned first `done` at 25.413 s after observing `working`; `file_at_return: true` on that 5-second-task probe because the worker had already written `wait-five.md`. That coincidence does not make `--wait` the named-file protocol. `turn-end.json` file-while-working (~8 s before `done`) is the counter-example: settle lags the file; a worker that settles without writing would still satisfy `--wait` (`protocol_violation` in the house table).

### 3.10 `--until idle` hangs on unfocused `done`

**REPORT.md §D:** "`--until idle` after a successful turn **hangs** because `get` is `done`."

**REPORT-0.8.2.md §3 / §10:** hang remains; always pass `--until idle --until done --until blocked` if waiting for settled state at all.

**Skill:** "Wait until the agent becomes idle before prompting it." `--wait` / default `agent wait` include `done`, but a state-specific `--until idle` is exactly the example shape ("Use `--until` only for a state-specific workflow").

**0.9.0 live:** no `agent wait --until idle` probe file. Precondition measured: unfocused finished grok is `get=done` (`turn-end.json` `nofocus_status_end`, `status_after_cli_reads`). Hang: **0.8.2-measured**; 0.9.0 wait command **document-vs-document**.

### 3.11 House skill cannot be named `herdr`

**REPORT.md §H:** "Ship an **original house skill named `herdr`**, not a vendor of `herdrdev/herdr`. Occupy the name so `npx skills add herdrdev/herdr` is an unmanaged collision."

**REPORT-0.8.2.md §9:** "Do not vendor `SKILL.md`. Occupy the name `herdr`."

**brief-0.9.0.md report format / §12 instruction:** "note the house skill cannot be named `herdr` — `npx skills add herdrdev/herdr` overwrites a same-named directory — so do not recommend occupying the name."

**`research/updates-2026-09-09/SUMMARY.md`:** "Skill directory/frontmatter name must not be `herdr`. Candidate: `herdr-ops`… `npx skills add herdrdev/herdr` installs to a directory named exactly `herdr`… the installer `rm -rf`s an existing directory of that name."

**w5 (`research/updates-2026-09-09/w5-skills-ecosystem.findings.json`):** installer `cleanAndCreateDirectory` "await rm(path, { recursive: true, force: true })"; "A house skill occupying ~/.agents/skills/herdr or ~/.claude/skills/herdr is not protected." herdrdev/herdr frontmatter `name: herdr`. Open issue vercel-labs/skills #1802 last-writer-wins.

**Skill 0.9.0 frontmatter:** `name: herdr`. No warning that a house skill of the same directory name is overwritten.

**Winner for the 0.9.0 house design: brief-0.9.0 / SUMMARY / w5, not REPORT.md §H.** Occupying `herdr` is withdrawn. This is document-vs-document among house documents (0.7.5/0.8.2 occupy vs 0.9.0 brief do-not-occupy); installer overwrite is a **read** of the skills installer, not a 0.9.0 herdr live probe.

### 3.12 Other load-bearing omissions

| House finding | House quote | Skill | 0.9.0 probe |
|---|---|---|---|
| Pin client+server version/protocol; fail closed | REPORT.md §E `pin_check.py`; REPORT-0.8.2.md §10 | No pin. Binary-in-PATH is authority. Line 199 only says check `herdr status` before new features. | `cli/version.txt` `herdr 0.9.0`; `socket/ping.json` protocol 22. Document-vs-document for the house pin rule. |
| Delivery wait is only `--until working` | REPORT.md §B | Opposite (`--wait` settled defaults) | `delivery.json` n=3 `--until working` 0.22 s; `turn-end.json` `to_working_s=0.6295` |
| `HERDR_BIN_PATH` injected into panes | object-model.md 0.8 docs; brief item 10 | printf only workspace/tab/pane ids | **measured:** `live/herdr-env-probe.txt` / `live/herdr-env.json` keys `HERDR_BIN_PATH`, `HERDR_ENV`, `HERDR_PANE_ID`, `HERDR_SOCKET_PATH`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`. `turn-nofocus.md` also prints `HERDR_BIN_PATH=/opt/homebrew/bin/herdr`. |
| `--no-session` removed | changelog; REPORT.md §A described it on 0.7.5 | never mentioned | `cli/herdr-help.txt` Options omit it; `harvest-summary.json` `root_has_no_session: false` |
| IDs scoped per server / TUI machine select does not retarget CLI | (new 0.9.0; skill actually **states** this, 1.4) | present | `--help` only for machine leaves. Retarget claim document-vs-document. Env probe was a **local** pane (`w8T:pS`), not a remote machine. |
| `workspace close --group` / `workspace_group_close_required` | changelog #2874; brief item 1 | present as a warning (1.8) | `cli/workspace-close-help.txt` is only `Usage: herdr workspace close <workspace_id>` — **no `--group` in CLI `--help`**. Schema `WorkspaceCloseParams.json` has optional `close_group`. Changelog names `workspace close --group`. Help-vs-schema-vs-skill; leaf not executed. |
| False occupied via PATH `~/.grok/bin`; match name/argv0 | REPORT.md §B | no process-info discriminator | not re-measured as a false-occupied row. `spawn-retry.json` process-info `name=grok-1.0.24-mac`, `argv0=grok`. |
| Socket `agent.start` returns `launch_pending`; stay on CLI | REPORT.md §B | CLI-only “returns after ready”; no socket warning | not in 0.9.0 live files cited here. Document-vs-document. |
| Created-set cleanup only; never close `$HERDR_PANE_ID` | REPORT.md §E `cleanup.py` | “Do not close … you did not create unless the user explicitly asked.” Weaker; allows owner-asked close of foreign panes; no created-file ledger. | document-vs-document |
| herdr vs seats | REPORT.md §C | “Do not use merely because a task could benefit from a background terminal…” No seats contrast. | document-vs-document |

---

## What this does to the house skill design

Keep REPORT.md’s mechanical recipe (`pin_check → spawn → deliver → wait_report → cleanup`). Adopt REPORT-0.8.2.md’s measured `done`=unseen-idle (re-confirmed on 0.9.0). Adopt the 0.9.0 `--wait` activity-gate fact for anyone reading vendor `--help`, but **do not** ship `prompt --wait` as completion. Use alt-screen paging for inspection; completion remains the named file.

**Withdraw REPORT.md §H / REPORT-0.8.2.md §9 “occupy the name `herdr`.”** Frontmatter and directory must not be `herdr`. `npx skills add herdrdev/herdr` deletes a same-named directory. Candidate in SUMMARY.md is `herdr-ops`; this worker does not rename, only records the collision.

Hot-path inversions of the 0.9.0 vendor card:

| Vendor 0.9.0 rule | House rule |
|---|---|
| `--wait` is enough (now with working/blocked activity gate) | never `--wait` as completion; delivery = `wait --until working` |
| file output after a failed `agent read` | named report file, tmp-then-rename, last act |
| wait until idle, then prompt | prompt after CLI start returns; do not `--until idle` on a `--no-focus` pane |
| `agent get` / `agent read` are the result | debug / HITL; `get` for waits, `explain` for why |
| run groups with no subcommand (now including `machine`) | `--help` only |
| `server stop` if the user intends | never; `--deny` at `agent start` |
| pane must already be a ready shell | retry `agent_pane_busy` with process-info name/argv0 (still teach; 0.9.0 n=3 did not hit it) |
| `name: herdr` | do not occupy that directory name |

0.9.0 does **not** retire those house rules. `done` still persists unseen. `--wait` still settles on idle/done/blocked. There is still no `agent.stop`. Events still split dotted/underscored and subscribe still does not replay. `HERDR_BIN_PATH` is now a measured injected env the vendor card omits.

---

## Evidence index

| Claim | File | Kind |
|---|---|---|
| 0.9.0 skill 12600 bytes, sha256 `25a68bc3…`, identical to master copy and live reprint | `probes-0.9.0/herdr-skill-0.9.0.txt`, `updates-2026-09-09/skill-v0.9.0.md`, `probes-0.9.0/docs/herdr-skill-0.9.0.live.txt` | read |
| 0.8.2 skill 10553 bytes, sha256 `237ad2ab…` | `updates-2026-09-09/skill-v0.8.2.md` | read |
| Sentence-level 0.8.2→0.9.0 skill diff | `diff -u skill-v0.8.2.md skill-v0.9.0.md` (this worker) | read |
| herdr 0.9.0 / protocol 22 | `cli/version.txt`, `socket/ping.json`, `harvest-summary.json` | measured |
| `--no-session` gone from root help | `cli/herdr-help.txt`; contrast `probes-0.8.2/cli/herdr-help.txt`; `harvest-summary.json` `root_has_no_session: false` | read (`--help`) |
| `herdr machine` group + `--json` / `--remote-session` | `cli/machine-help.txt`, `machine-list-help.txt`, `machine-add-help.txt` | read (`--help`) |
| `workspace close --help` has no `--group`; schema has `close_group` | `cli/workspace-close-help.txt`, `schema/WorkspaceCloseParams.json` | read |
| Zero-arg Usage lines | `cli/workspace-create-help.txt`, `tab-create-help.txt`, `pane-zoom-help.txt`, `server-stop-help.txt`, `server-reload-config-help.txt`, `server-update-agent-manifests-help.txt`, `worktree-create-help.txt` | read |
| `agent wait` / `prompt --wait` defaults idle/done/blocked; activity gate working/blocked | `cli/agent-wait-help.txt`, `cli/agent-prompt-help.txt` | read |
| No `agent.stop` | `cli/agent-help.txt`, `schema/methods-catalog.json`, `socket/method-diff.json` | measured (catalog) |
| Spawn 3/3 immediate, split 1/1; deny flags in argv | `live/spawn-retry.json`, `live/spawn-split.json` | measured |
| `HERDR_BIN_PATH` injected | `live/herdr-env-probe.txt`, `live/herdr-env.json`, `live/turn-nofocus.md` | measured |
| File while working; done persists; explain idle; reads do not mark seen; focus flips done→idle | `live/turn-end.json` | measured |
| Alt-screen 40/40; working → `agent_not_idle`; socket `truncated: false` | `live/turn-end.json` | measured |
| Delivery n=3 leftover idle/done + wait working ~0.22 s; `--wait` on done observed working then returned done | `live/delivery.json`, `live/wait-five-samples.json` | measured |
| Orchestrator leftover idle then wait working | `orch3-prompt.json`, `orch3-wait-working.json` | measured |
| Events dotted vs underscored; wait matches current state | `socket/events-name-form.json` | measured |
| Subscribe 30 s, no replay | `live/events-stream-30s-orch.json` | measured |
| Changelog `--wait` / Done badges / machine / `--group` / `--no-session` / events no-replay / recent reads | `updates-2026-09-09/changelog-0.9.0-section.md` | read |
| Occupying `herdr` overwrites | `brief-0.9.0.md`; `updates-2026-09-09/SUMMARY.md`; `w5-skills-ecosystem.findings.json` | read |
| Server-stop blast | `research/probes/incident-2026-09-02-server-stop.md` | measured (0.7.5) |
| 0.8.2 skill-vs-house table | `REPORT-0.8.2.md` §9; `workers-0.8.2/skill-vs-report.md` | read |

---

## Gaps

- This worker did not run herdr. Live files already on disk under `research/probes-0.9.0/` were produced by other 0.9.0 workers.
- `--until idle` hang was **not** re-issued on 0.9.0; only the `get=done` unfocused precondition was measured.
- `agent_pane_busy` did not appear in this 0.9.0 n=3; whether the race remains is open.
- Per-client TUI Done badges (two viewing clients) were not measured; CLI/API server seen-state was.
- `workspace close --group` is in the skill and changelog and schema (`close_group`) but **not** in `herdr workspace close --help`. Not executed.
- TUI “selecting a machine does not retarget pane CLI” is skill+docs only.
- Socket `agent.start` `launch_pending` not in the 0.9.0 live files cited here.
- `truncated: true` path: socket returned `truncated: false` on a turn that fit.
- Claude/codex deny-flag equivalents at `agent start --` still unmeasured (REPORT.md §G).

# Bundled skill vs first-round findings

Pinned comparison: vendor skill text `herdr-skill-0.8.2.txt` (byte-identical to `research/probes-0.8.2/docs/herdr-skill-0.8.2.live.txt` and `SKILL-v0.8.2.md`, 10553 bytes, sha256 `237ad2ab2d8123e2…`) versus `REPORT.md` (herdr **0.7.5** / protocol **17**). Live 0.8.2 probes cited below were already on disk under `research/probes-0.8.2/`; this worker ran no herdr leaves.

**Conclusion.** The 0.8.2 bundled skill is a CLI operator card for a human-adjacent agent inside a pane. It contradicts the house orchestrator contract on completion, wait, discovery, and seen/unseen `done`. It also omits the traps that took the first round down. Do not vendor it. Occupy the name `herdr` with an original house skill whose hot path is report-file completion, `--help` only, spawn retry, delivery `--until working`, and deny flags at `agent start`.

---

## Sources

| File | Role |
|---|---|
| `research/probes/docs/herdr-skill-0.8.2.txt` | Vendor claim set (`herdr --skill`) |
| `research/probes-0.8.2/docs/herdr-skill-0.8.2.live.txt` | Live 0.8.2 re-print; **identical bytes** |
| `REPORT.md` §B, §C, §D, §E, §G, §H | First-round house findings (0.7.5 measured) |
| `brief-0.8.2.md` item 10 | This task |

---

## 1. Bundled-skill rules that contradict REPORT.md

Each item: skill quote, REPORT.md quote, why a house skill cannot follow the vendor rule, and whether a 0.8.2 probe already confirms or refutes it.

### 1.1 Seen/unseen `idle` vs `done`

**Skill (line 58):** "`idle` means the agent is ready for input and its tab has been seen in the focused Herdr UI. `done` is the same underlying idle state after unseen background work finishes. Focusing the tab or targeting the pane or agent with a focus command marks it seen. CLI reads do not mark it seen."

**REPORT.md §D (line 135) / §B (line 76) / §H (line 263):** "`done` | engine write at turn end (`get`); **no** manifest rule, **no** `PaneAgentState` member | **not** “task finished”. This run: file already on disk while still `working`; `done` then flipped to `idle` without focus. 0.8.2 docs redefine `done` as unseen-idle — **do not copy onto 0.7.5**." And: "On 0.7.5, `done` is a turn-end flash, not the 0.8.2 “unseen idle until focused” object." And: "Do not copy from 0.8.2 onto 0.7.5: seen/unseen `done`/`idle` definitions."

**Why it matters.** A house skill that treats `idle` as "ready / finished" and `done` as "task complete" is wrong on both binaries, but for different reasons. On 0.7.5, `done` did not persist. On 0.8.2, `done` is unseen idle: a `--no-focus` worker the orchestrator never looks at will sit in `done`, so `wait --until idle` hangs. Neither meaning is "the brief is done."

**0.8.2 probe:** `research/probes-0.8.2/live/turn-end.json` **confirms the skill's 0.8.2 definition and refutes the 0.7.5 flash.** Unfocused grok `p082-g1`: file on disk at t=15.267 while `get=working`; `get=done` from t=19.47 through t=59.87 (`nofocus_status_end: "done"`, `focused:false`). `agent explain --json` at the same moment: `matched_rule.id=osc_title_idle`, `state=idle`. The focus run also ended `done` (`focus_status_end: "done"`); the brief restores focus to `w8T:t1`, so the probe tab is unseen again. Comparison of the *definitions* is therefore 0.8.2-live-confirmed; comparison of "is this completion?" remains REPORT.md's finding (file, not `done`).

### 1.2 "`--wait` is enough"

**Skill (lines 125–128):** example `herdr agent prompt reviewer "…" --wait --timeout 120000`. Then: "For normal agent work, `--wait` is enough: it waits for the first settled `idle`, `done`, or `blocked` state. Do not repeat those defaults with `--until`."

**REPORT.md §B (line 44) / §D (line 162) / §H (line 245):** "Without `--until`, `agent wait` already matches `idle, done, or blocked` (0.7.5 `--help`). Those defaults are the trap. Scripts must pass `--until` explicitly. Delivery wait is **only** `--until working`." And: "`--wait` on `agent prompt` tracks lifecycle, not a turn, and “if already working, that turn’s completion may satisfy it.” Never use `--wait` as completion." And the WRONG pair: "`herdr agent wait $T --until idle` or `herdr agent prompt $T "$P" --wait`, then `herdr agent read $T`."

**Why it matters.** The vendor recipe is exactly the hang/false-complete path. `--wait` returning `done` on an unfocused 0.8.2 pane means "unseen idle," not "worker finished the protocol." Leftover `done`/`idle` from a previous turn can also satisfy it (the skill admits this on line 130). House delivery is `prompt` then `wait --until working`. House completion is the named file.

**0.8.2 probe:** CLI contract **agrees with the skill, which is why the trap still exists.** `research/probes-0.8.2/cli/agent-prompt-help.txt`: "It then matches idle, done, or blocked by default." `agent-wait-help.txt`: "Without --until, matches idle, done, or blocked." `agent-start-help.txt` even prints `next: herdr agent prompt <TARGET> <TEXT> --wait`. `turn-end.json` `nofocus_prompt.exit=0` with `agent_status=idle`, then `wait --until working` exit 0 in 0.53 s — so the settled-state default is not the delivery signal. File existed ~4 s before `get` flipped to `done`.

### 1.3 File output is a fallback after alt-screen read

**Skill (lines 183–185):** "If increasing it does not reveal more of a completed response, the pane is probably running the agent on the terminal's alternate screen. Rows that leave the alternate screen do not enter Herdr's host scrollback, so a larger line count cannot recover them. After that failed read, ask the agent to write its complete response as Markdown in a temporary directory and reply only with the file path, then read the file directly. Use this only as a fallback; do not request file output in the initial prompt."

**REPORT.md §B (line 36) / §D (line 150) / §H (line 263):** "# completion = named report file existing (tmp-then-rename). Not idle/done/--wait/agent read." And: "The brief names an absolute path. Worker last act: write full bytes to `PATH.tmp` in the same directory, `os.replace` onto `PATH`. Orchestrator never opens `.tmp`. **File existing is completion.**" And: "Do not copy from 0.8.2 onto 0.7.5: … “file-output is a fallback after alt-screen read”."

**Why it matters.** The house protocol is the opposite of the vendor fallback. Request the named path in the initial prompt. Last act is tmp-then-rename. Never discover completion by reading the PTY, then asking for a file. The skill's "temporary directory and reply only with the file path" is also a different protocol (worker-chosen path, not orchestrator-named path).

**0.8.2 probe:** `turn-end.json` **confirms file-first, not read-first.** `file: true` at t=15.267 while `status=working`; `done` only at t=19.47. Read while `working` → `agent_not_idle` ("cannot read 400 lines while p082-g1 is working: its alternate-screen history can only be captured by scrolling while idle"). After `done`, `agent read --source recent --lines 400` recovered all 40 `MARK082_*` markers on this grok 1.0.24 viewport (`marker_count: 40`, `truncated: null`), and `pane get` still had `scroll.max_offset_from_bottom=0`. So host scrollback is still empty; this turn happened to fit. That does not make `agent read` a completion signal. The report file (`live/turn-nofocus.md`, 521 bytes, 40 markers) was already on disk.

### 1.4 Wait until idle before prompting

**Skill (line 120):** "A successful `agent start` returns only after Herdr detects the expected agent in the same pane and considers it ready for interactive input. … Wait until the agent becomes idle before prompting it. Startup defaults to a 30-second timeout."

**REPORT.md §H (line 263) / §B (line 74):** "Do not copy from 0.8.2 onto 0.7.5: … “wait until idle before prompting” (idle appears before `interactive_ready`)." And: "Prompt delivery n=3 on probe-g3: prompt exit 0 with result `idle` (n=1) or leftover `done` (n=2,3)."

**Why it matters.** After a `--no-focus` turn on 0.8.2, `get` is `done`, not `idle`. `herdr agent wait NAME --until idle` then hangs until someone focuses the tab. After a 0.7.5 turn, leftover `done` did the same to `--until idle`. The house recipe prompts from whatever non-blocked state `start` returned, then waits `--until working` for delivery. CLI `start` already waits for `interactive_ready`; a second idle wait is either redundant or a hang.

**0.8.2 probe:** `live/spawn-retry.json` successful starts return `agent_status=idle` **and** `interactive_ready=true` together (p082-g1/g2-retry/g3). That does not validate a later idle wait. `turn-end.json` after the first prompt: unfocused `get=done` for the rest of the 60 s window, while `explain.state=idle`. A follow-up `wait --until idle` on that pane is the hang. Document-vs-document for the 0.7.5 "idle before `interactive_ready`" timing; 0.8.2-live-confirmed for the post-turn hang.

### 1.5 Run command groups with no subcommand for discovery

**Skill (lines 22–42):** "The installed binary is the authority for command syntax. Start with: `herdr --help` Then print the relevant command group by running the group without a subcommand:" and lists `herdr agent`, `herdr pane`, `herdr workspace`, `herdr tab`, `herdr worktree`, `herdr terminal`, `herdr notification`, `herdr integration`, `herdr session`. Then: "Do not run bare `herdr` for discovery; it launches or attaches the TUI. Do not probe a mutating nested command by omitting arguments. Commands such as `herdr workspace create` are valid with defaults and will execute."

**REPORT.md §E (line 190) / §H (line 244) / incident:** "Incident requirement: classify zero-arg leaves as executing from `--help` (Usage has no required positional). A CLI enumerator that “runs bare to harvest usage” is a foot-gun; 0.7.5 proved it." And: "`--help` only; never zero-arg leaves / `server stop` / `update`." Incident file: the first orchestrator walked every CLI leaf bare; `server stop` killed the instance.

**Why it matters.** The skill knows `workspace create` executes, then still teaches a discovery style that is one omitted token away from a mutating leaf. `--help` is the only safe contract lookup. Group-without-subcommand happens to print usage for the groups the skill lists (`herdr workspace [COMMAND]`, `herdr session [COMMAND]`, `herdr agent [COMMAND]` in 0.8.2 `--help` files), but `herdr server` with no subcommand is documented on root help as "Run as headless server" — the same discovery habit does not generalize. House skill: never a leaf with no arguments; never a group without `--help`.

**0.8.2 probe:** `--help` still shows zero-arg executing leaves: `workspace-create-help.txt` `Usage: herdr workspace create [OPTIONS]`; `tab-create-help.txt` same; `pane-zoom-help.txt` `Usage: herdr pane zoom [OPTIONS] [PANE_ID]`; `server-stop-help.txt` `Usage: herdr server stop`; `server-reload-config-help.txt` `Usage: herdr server reload-config`; `worktree-create-help.txt` `Usage: herdr worktree create [OPTIONS]`; `server-update-agent-manifests-help.txt` optional `--json` only. This worker did not run those leaves. Comparison of "bare group is how you learn" vs "--help only" is document-vs-document plus 0.8.2 `--help` shape.

### 1.6 Completion via `agent get` / `agent read`

**Skill (lines 147–154):** "Read the result through the resolved agent: `herdr agent get reviewer` / `herdr agent read reviewer --source recent-unwrapped --lines 120`. If a wait fails or returns `blocked`, inspect `agent get` and `agent read` before deciding what input to send."

**REPORT.md §A (line 17) / §D (line 144) / §H (line 245):** "Grok 1.0.13 draws an alt-screen: `scroll.max_offset_from_bottom` stays 0; `agent read` / `pane read` is the current PTY frame, not a turn. No schema method returns a finished turn." And: "`agent read` / `pane read` | current frame | grok alt-screen; this run `max_offset=0`." And WRONG: wait then `agent read`; CORRECT: `wait_report.py`.

**Why it matters.** `get`/`read` are debug and blocked-HITL tools, not the completion channel. Pairing them with `--wait` (1.2) is the vendor happy path and the house WRONG pair.

**0.8.2 probe:** `turn-end.json` `nofocus_scroll`: `max_offset_from_bottom=0` still. Working-state read is `agent_not_idle` (stderr JSON). Idle/done read recovered the 40 markers **this** turn because they were still in the frame (`stdout_len=1693`). 0.7.5 `live-results.json` file held `PROBE_LINE_*` while pane read was the TUI chrome. House skill keeps file-primary on both results.

### 1.7 `server stop` allowed when the user "intends"

**Skill (line 193):** "Never run `herdr server stop` from an active session unless the user explicitly intends to stop the server and its pane processes."

**REPORT.md §C (line 112) / §H (line 244) / incident:** "Failure | **blast radius = whole server** (incident: `server stop` killed every pane)." And: "Never run `herdr server stop`, `herdr update`, or a herdr leaf with no arguments unless the owner named that command." Incident: one worker's inventory walk executed `server stop`; SIGHUP/SIGKILL on every pane child, including panes it did not create.

**Why it matters.** An orchestrator worker must not take "the user intends" from a prompt, a discovery walk, or a skill example. The house rule is never, plus deny flags at spawn (list 2.4). The skill's exception is how the incident happened (an agent decided the command was in scope).

**0.8.2 probe:** `server-stop-help.txt` still has no required arguments. Not re-executed (forbidden). Blast radius itself is 0.7.5 measured (`research/probes/incident-2026-09-02-server-stop.md`); 0.8.2 public `session-state.mdx` still says server restart does not keep processes.

---

## 2. REPORT.md findings the bundled skill lacks

The skill is silent on these, or mentions a weaker neighbour (alt-screen, `workspace create` executes, `server stop` kills "pane processes") without the house rule.

### 2.1 Report-file completion (tmp-then-rename)

**REPORT.md §B (line 36) / §D (lines 150–160):** "completion = named report file existing (tmp-then-rename)." Table: file present → complete; absent+alive+idle/done hold → `protocol_violation`; absent+gone → `died`; absent+blocked → escalate.

**Skill:** no named path, no `.tmp`, no `os.replace`, no "orchestrator never opens `.tmp`." File output appears only as the 1.3 fallback.

**Why it matters.** This is the whole house contract. Without it, agents will wait on `idle`/`done`/`--wait`/`agent read`.

**0.8.2 probe:** `turn-end.json` file at t=15.267 while still `working`; `live/turn-nofocus.md` and `live/turn-focus.md` exist as the workers' last act. Confirms the REPORT protocol on 0.8.2.

### 2.2 Zero-arg leaves execute

**REPORT.md §C (line 112) / §E (line 190) / incident:** "Zero-arg leaves (`server stop`, `pane zoom`, `tab create`, `workspace create`, `update`, `server reload-config`, `server update-agent-manifests`) **execute**." "A CLI enumerator that “runs bare to harvest usage” is a foot-gun."

**Skill (line 42):** only the example "`herdr workspace create` are valid with defaults and will execute," plus "Do not probe a mutating nested command by omitting arguments." It still tells the agent to run groups with no subcommand (1.5). It does not say: classify executing leaves from `--help` Usage; `--help` is the only contract lookup; `pane zoom` / `tab create` / `server stop` / `update` have no required positional.

**Why it matters.** Partial warning + discovery-by-bare-group is how the incident recurs.

**0.8.2 probe:** `--help` Usage lines cited in 1.5. `harvest.py` in this round used `--help` only. Document-vs-document for execution (not re-run); 0.8.2 `--help` still marks them as executing.

### 2.3 Blast radius: `server stop` kills everything

**REPORT.md §C (line 112) / incident:** "blast radius = whole server (incident: `server stop` killed every pane). … Containment is `--deny 'Bash(herdr server *)'` … **at `agent start`**." Incident: orchestrator grok, launching Claude, three other Claude panes all died; layout restored; Claude resumed; grok came back as bare zsh.

**Skill (line 193–194):** "stop the server and its pane processes" / "Never kill the main Herdr process. Use named test sessions for experiments that need an isolated server." No statement that the blast radius includes panes the worker did not create, no grok-resume gap, no "one shell is the instance."

**Why it matters.** A house skill that only says "don't, unless the user intends" will not contain a confused worker. The unit of failure is the server, not the pane.

**0.8.2 probe:** not re-measured (forbidden). `docs/session-state.mdx` (v0.8.2 public docs copy): "If the Herdr server stops and starts again, the original pane processes are gone." Document-vs-document for the kill; 0.8.2 docs still describe process death on server stop.

### 2.4 Deny flags at `agent start`

**REPORT.md §C (line 122) / §E (line 186):** "Containment is `--deny 'Bash(herdr server *)'` (and `update*`, `session stop*`, `workspace close*`, `pane zoom*`) **at `agent start`**, plus the same sentence in the brief." "Grok after `--`: `-m grok-4.7 --effort high --always-approve --disallowed-tools Agent` plus `--deny 'Bash(herdr server *)'` / `update*` / `session stop*` / `workspace close*` / `workspace create*` / `pane zoom*`."

**Skill (lines 116–117):** "Pass native agent arguments only after `--`:" with an empty `-- <agent-args...>` example. No deny flags, no `--disallowed-tools Agent`, no "pattern deny blocks a shape not an intent."

**Why it matters.** Prose in SKILL.md is not containment. The 2026-09-02 worker was already inside herdr when it ran `server stop`.

**0.8.2 probe:** `live/spawn-retry.json` argv of the live grok workers includes those `--deny` flags (house dispatch, not the vendor skill). The bundled skill still does not teach them.

### 2.5 Prompt exit 0 is not delivery

**REPORT.md §B (line 74) / table (line 59) / C020:** "Prompt delivery n=3 on probe-g3: prompt exit 0 with result `idle` (n=1) or leftover `done` (n=2,3). `wait --until working` exit 0 all three (3.96 s, 0.14 s, 0.22 s). **Prompt exit 0 is not delivery.**"

**Skill:** the happy path is `agent prompt … --wait` (1.2). It never says exit 0 on `prompt` without `--wait` only means bytes were accepted (or not even that). It does mention `agent_prompt_stalled` and `agent_blocked`.

**Why it matters.** `deliver.py` exit 0 must mean `working` observed, not `prompt` exit 0.

**0.8.2 probe:** `turn-end.json` `nofocus_prompt.exit=0` with `agent_status=idle` in the prompt result; `wait --until working` then exit 0 in 0.53 s. `orch2-prompt.json` same shape (`agent_prompted` while `idle`); `orch2-wait-working.json` then `working`. Confirms REPORT on 0.8.2. 0.7.5 n=3 remains `research/probes/live/live-results.json` `delivery_n3`.

### 2.6 `wait` matches `get`, not `explain`

**REPORT.md §D (line 139) / §F (line 196):** "`wait` return | `get` matched `--until`; **not** explain." And: "`wait` matches `get`, not `explain`." And: "0 rules with `state = "done"`."

**Skill:** never mentions `agent explain`, never says `done` is not a manifest state, never says `wait` is a `get` matcher. It tells the agent to `agent get` and `agent read` after waits, which is inspection, not this split.

**Why it matters.** On 0.8.2 an unfocused finished grok is `get=done` and `explain.state=idle` (`osc_title_idle`). Scripts that wait on explain-idle, or that treat explain as what `wait` saw, will mis-branch. `explain` is the debug record (`manifest_source`, `matched_rule`); `get` is what `wait` uses.

**0.8.2 probe:** **confirmed.** `turn-end.json` `nofocus_get_end` `agent_status=done`; `nofocus_explain_end` `matched_rule.id=osc_title_idle`, `state=idle`. Sample rows store `matched_rule: null` while `status` follows `get`. Same split on the focus run.

### 2.7 Spawn race / `agent_pane_busy`

**REPORT.md §B (lines 70–72) / C017–C019:** "Immediate `agent start` after `tab create --no-focus`: **0/3** `agent_pane_busy` (g1 255 ms, fg=`path_helper`+zsh; …). Success after retry. … retry vs occupied via `process-info` **name/argv0**, not substring `grok` (PATH contains `~/.grok/bin`)."

**Skill (lines 108–120):** "An available shell pane must be at its interactive prompt… Start a supported agent in that pane…" No `agent_pane_busy`, no retry, no `process-info` discriminator, no warning that immediate start after `tab create`/`pane split` races the shell.

**Why it matters.** `spawn.py` must retry busy-and-empty, and must not treat PATH `~/.grok/bin` as occupied. Changelog "start waits for shells" does not remove the error.

**0.8.2 probe:** **confirmed still present.** `live/spawn-retry.json`: p082-g2 immediate start `since_create_s=0.1349`, exit 1, `error_code=agent_pane_busy`, stderr JSON, fg=`zsh`; retry at +3.96 s exit 0. p082-g1 and p082-g3 succeeded on the first CLI start (~4.4 s / ~3.9 s). Split variant `spawn-split.json` succeeded in 3.98 s. n=1 busy out of 3 tab-create immediates; race is not gone.

### 2.8 Grok alt-screen unreadability

**REPORT.md §A (line 17) / §C (line 120) / §D (line 144):** "Grok 1.0.13 draws an alt-screen: `scroll.max_offset_from_bottom` stays 0; `agent read` / `pane read` is the current PTY frame, not a turn." "herdr adds spawn race, false idle, alt-screen unreadability, and a server-shaped blast radius." First-round file held all 20 `PROBE_LINE_*` rows; pane read was the TUI frame.

**Skill (lines 183–185):** generic alt-screen + file fallback (1.3). No grok, no `max_offset_from_bottom=0`, no "current frame ≠ turn," no `agent_not_idle` while working.

**Why it matters.** Even when a short marker list is still on screen after idle (2.1 / 1.3), overflow is unrecoverable and working-state reads are rejected. File-primary is the defense; grok is the agent that forces it.

**0.8.2 probe:** mixed. `max_offset_from_bottom=0` still (`turn-end.json` `nofocus_scroll`). Working read → `agent_not_idle`. Idle read recovered 40 markers on grok **1.0.24** because they fit the viewport. That refutes "markers are never in `agent read`" for this grok version and this short payload; it does not refute alt-screen / no host scrollback / not-a-turn. 0.7.5 unreadability of the full report body remains `live-results.json` `scroll`.

### 2.9 No `agent.stop`

**REPORT.md §A (line 17) / §E `budget.py` (line 184) / C036:** "There is **no `agent.stop`**." "`budget.py` … Must not | kill running workers (`agent.stop` does not exist)."

**Skill:** agent command list in prose is start/prompt/wait/get/read/send-keys. It never says stop does not exist, and never says the only kill is `pane close` on the created set.

**Why it matters.** A house `budget.py` that "stops extra workers" has no API. Cleanup is close-the-created-set, not `agent stop`.

**0.8.2 probe:** **confirmed absent.** `cli/agent-help.txt` Commands: list, get, read, send-keys, prompt, rename, focus, wait, attach, start, explain — no stop. `schema/methods-catalog.json` protocol 20 methods: `agent.list/get/read/explain/send_keys/rename/view.set/view.clear/focus/start/prompt/wait` — no `agent.stop`. `socket/method-diff.json` server list the same (plus `pane.graphics.stream`).

### 2.10 Other load-bearing REPORT findings with no skill line

These are also absent; kept shorter because the brief's required set is 2.1–2.9.

| REPORT finding | REPORT.md | Skill | 0.8.2 probe |
|---|---|---|---|
| Pin client+server version/protocol; fail closed | §B recipe; §E `pin_check.py`; §H | No pin. Binary-in-PATH is authority. | `cli/version.txt` `herdr 0.8.2`; `harvest-summary.json` protocol 20. Document-vs-document for the house pin rule. |
| Delivery wait is only `--until working` | §B line 45 | Opposite (`--wait` settled defaults) | `turn-end.json` and `orch2-wait-working.json` use `--until working` successfully. |
| False occupied via PATH `~/.grok/bin`; match `process-info` name/argv0 | §B line 72; §E spawn | No process-info discriminator | Not re-measured this file; spawn-retry uses name/argv0 in the 0.8.2 script. Document-vs-document for the PATH trap. |
| Socket `agent.start` returns immediately (`launch_pending`); stay on CLI | §B line 42 | "A successful `agent start` returns only after … ready" — CLI only, no socket warning | Not in the 0.8.2 live files listed above. Document-vs-document. |
| `events.subscribe` types dotted; delivered `EventKind` underscored | §B events row | Skill never mentions events | `probes-0.8.2/socket/events-name-form.json` exists (this worker did not re-parse it). |
| herdr vs seats: different shape, not a better seats | §C line 120 | Description says do not use merely for background/delegation, but no seats contrast | Document-vs-document. |
| Created-set cleanup only; never close `$HERDR_PANE_ID` | §E `cleanup.py` | "Do not close workspaces, tabs, panes, or sessions you did not create unless the user explicitly asked." Weaker: allows owner-asked close of foreign panes; no created-file ledger. | Document-vs-document. |

---

## What this does to the house skill design

Keep REPORT.md §H: original house `herdr`, not a vendor of this file. Do not put this SKILL.md in `vendor/` (completion and wait must diverge; vendored trees stay byte-identical).

Hot-path inversions of the vendor card:

| Vendor rule | House rule |
|---|---|
| `--wait` is enough | never `--wait` as completion; delivery = `wait --until working` |
| file output after a failed `agent read` | named report file, tmp-then-rename, last act |
| wait until idle, then prompt | prompt after CLI start returns; do not wait `idle` on a `--no-focus` pane |
| `agent get` / `agent read` are the result | debug / HITL only; `get` for waits, `explain` for why |
| run groups with no subcommand | `--help` only |
| `server stop` if the user intends | never; `--deny` at `agent start` |
| pane must already be a ready shell | retry `agent_pane_busy` with process-info name/argv0 |

0.8.2 does **not** retire those house rules. Spawn still races (2.7). `done` now persists unseen (1.1), which makes the vendor idle-wait *more* dangerous, not less. `wait` still tracks `get` not `explain` (2.6). There is still no `agent.stop` (2.9).

---

## Gaps

- This worker did not run herdr, except that the live files already on disk were produced by other 0.8.2 workers.
- Focus-then-restore in `turn-end.json` never sampled `get=idle`; cannot confirm or refute "focus marks seen" as a *sampled* transition, only that both runs ended `done` while `explain` said idle.
- Prompt-delivery n=3 on 0.8.2 is not in a dedicated `delivery_n3` file yet; only the one nofocus prompt + orch2 prompt/wait pair.
- Socket `agent.start` `launch_pending` not re-measured on protocol 20 in the files cited here.
- Claude/codex deny-flag equivalents still unmeasured (REPORT.md §G).

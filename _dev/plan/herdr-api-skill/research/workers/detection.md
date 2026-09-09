# Herdr state detection on this machine

**Question:** How does herdr state detection work here, how brittle is it, and how should a skill defend against drift?

**Conclusion.** Detection is a priority-ordered screen-scrape over per-agent TOML manifests. On this host (`herdr 0.7.5`, protocol 17) 19 agents are known; 105 rules are active (18 remotes + bundled grok); 0 rules produce `done`. Claude and Codex integrations report session identity only, so 100% of their state is scraped. OpenCode's plugin reports state. A known agent with no matching rule is documented to fall back to `idle` as `default_known_agent_idle_fallback` (public agents page + this binary + a 0.7.4 explain transcript); this worker did not reproduce a live no-match pane. Manifests update independently of the binary, already have, and already disagree with the operating manual's 2026-08-17 counts. A skill must pin versions, treat `explain` as the authority for *why*, treat `get` as the authority for `wait`, and never take `idle`/`done` as task completion.

This worker did not run `herdr server update-agent-manifests`.

---

## 1. Machine snapshot

| Item | Value |
|---|---|
| Binary | `herdr 0.7.5` (Homebrew, `/opt/homebrew/opt/herdr/bin/herdr`, 18_787_840 bytes) |
| Protocol | 17 |
| Homebrew | installed 0.7.5; stable bottle already 0.8.2 |
| Detection cache | `~/.local/state/herdr/agent-detection/status.toml` |
| Last remote check | `last_check_unix = 1788293055` (2026-09-01 20:04:15Z / 2026-09-02 01:04:15 local), `last_result = "checked"`; every agent `last_result = "current"` |
| Remote dir | 19 named files under `~/.local/state/herdr/agent-detection/remote/` |
| Local override | `~/.config/herdr/agent-detection/grok.toml` does not exist (named-path probe; directory was not listed) |
| Active grok source | bundled `2026.07.16.2` (remote `2026.07.16.1` is older; binary contains the ignore reason's versions) |
| Installed integrations | claude v7, codex v6, opencode v9 (all `current`). 11 others not installed. 0.7.5 `integration install` enum has no `grok` / `qwen` / `antigravity-cli` |

`AgentManifestInfo` in the schema exposes `active_version`, `cached_remote_version`, `source`, `source_kind`, `local_override_shadowing_remote`, `remote_update_result`, `warning`. `AgentInfo.screen_detection_skipped` is the lifecycle-authority flag.

---

## 2. Mechanism

### 2.1 Two enums, only one is complete

| Type | Values | Used by |
|---|---|---|
| `AgentStatus` | `idle`, `working`, `blocked`, `done`, `unknown` | `agent.wait`, `agent.get`, every status field |
| `PaneAgentState` | `idle`, `working`, `blocked`, `unknown` | `pane.report_agent` — what an integration may report |

`done` is in `AgentStatus` and is written onto `agent_status` at turn end. No integration can report it. No manifest rule produces it.

Two independent counts of `state = "done"`:

| Route | Scope | Count |
|---|---|---|
| `tomllib` parse of 19 named remotes | 104 rules | 0 |
| `[[rules]]` bracket count of the same files | 104 | 0 (and 0 `state = "done"` lines) |
| UTF-8 scan of `/opt/homebrew/opt/herdr/bin/herdr` | bundled manifests, 90 `[[rules]]` | 0 |

Confirmed: **0 rules with `state = "done"`**, matching the manual's expectation.

`wait` matches `get`, not `explain`. At turn end (manual §4.1, 2026-09-01): `get=done` while `explain` still names an idle rule. `--until idle` alone hangs after successful work. Include `done` in the wait set, then do not treat that return as "the brief is finished".

### 2.2 Pipeline

1. Identify the pane's foreground process (kind / aliases). A host-visible wrapper can hide it; `HERDR_AGENT=<agent>` is the 0.7.5 hint (`CHANGELOG` 0.7.5, public agents page).
2. If a **lifecycle authority** is installed and actively reporting, that source owns `idle`/`working`/`blocked` and screen rules are skipped (`AgentInfo.screen_detection_skipped`). OpenCode on this machine is the only installed authority that does this.
3. Otherwise evaluate the agent's TOML rules against a **detection snapshot** (recent bottom of the live buffer, plus OSC title/progress when the agent emits them). Scrolling the viewport does not change the snapshot (public agents page).
4. First matching rule by **priority descending** wins. `skip_state_update = true` claims the screen (transcript viewer, model picker) without changing state.
5. If nothing matches for a **known** agent: public docs say fall back to `idle` and label it `default_known_agent_idle_fallback` in explain. See §7.

Regions are named strings on each rule. Matchers compose: `contains`, `any`, `all`, `not`, `regex`, `line_regex`. Flags `visible_working` / `visible_blocker` / `visible_idle` mark chrome that is stronger than leftover scrollback. `min_engine_version` is a manifest-level floor (not 2 on all 19; see table).

`herdr agent explain <pane>` names the winning rule and quotes evidence. `herdr pane read --source detection` (also `agent read`) is the buffer the rules saw. Together they are the whole debugging loop.

### 2.3 `done` is not a rule and not a report

0.7.5 `CHANGELOG`: "Grok panes now preserve working and blocked state from terminal signals and pinned background-work status instead of falling back to idle mid-turn." That is the bundled extra rule in §6, which does **not** match Grok 1.0.13's chip. Turn-end `done` is a separate engine write (manual §4.1). Public 0.8.x skill text redefines `done` as "same underlying idle after unseen background work finishes, until the tab is focused"; that is newer than this binary and must not be copied into a 0.7.5 skill without re-measure.

---

## 3. Agents, versions, rule counts

Two count routes on remotes: `tomllib.loads(...).rules` and `^\[\[rules\]\]` both give the same per-file integers below. Bundled grok was parsed out of the binary (cut before the concatenated next manifest).

Active set = each remote except grok, plus bundled grok `2026.07.16.2`. **105 rules.** Manual §0/§2 said 98 (2026-08-17). Delta +7, mostly Claude 12→17.

| Agent | Remote ver | Bundled ver | Active source | min_engine (remote / bundled) | Rules (remote) | Active rules | States (b/w/i/u) |
|---|---|---|---|---|---:|---:|---|
| agy | 2026.06.24.1 | 2026.06.24.1 | remote (=) | 1 / 1 | 3 | 3 | 1/2/0/0 |
| amp | 2026.07.09.1 | 2026.07.09.1 | remote (=) | 2 / 2 | 6 | 6 | 2/3/1/0 |
| claude | **2026.08.29.1** | 2026.07.13.1 | remote (newer) | 2 / 2 | **17** | 17 | 6/6/3/2 |
| cline | 2026.06.10.1 | 2026.06.10.1 | remote (=) | 1 / 1 | 2 | 2 | 1/1/0/0 |
| codex | **2026.08.28.1** | 2026.07.18.1 | remote (newer) | **3** / 2 | 8 | 8 | 4/2/1/1 |
| copilot | **2026.08.29.1** | 2026.07.07.1 | remote (newer) | 1 / 1 | 3 | 3 | 1/2/0/0 |
| cursor | **2026.08.03.1** | 2026.06.10.1 | remote (newer) | 1 / 1 | 5 | 5 | 2/3/0/0 |
| devin | 2026.06.15.1 | 2026.06.15.1 | remote (=) | 1 / 1 | 7 | 7 | 2/3/2/0 |
| droid | 2026.06.10.1 | 2026.06.10.1 | remote (=) | 1 / 1 | 4 | 4 | 2/2/0/0 |
| gemini | 2026.06.10.1 | 2026.06.10.1 | remote (=) | 1 / 1 | 2 | 2 | 1/1/0/0 |
| **grok** | 2026.07.16.1 | **2026.07.16.2** | **bundled** | 2 / **3** | 13 | **14** | 5/6/3/0 |
| hermes | **2026.07.24.1** | 2026.06.10.1 | remote (newer) | 2 / 1 | 9 | 9 | 5/3/1/0 |
| kilo | 2026.06.10.1 | 2026.06.10.1 | remote (=) | 1 / 1 | 2 | 2 | 1/1/0/0 |
| kimi | 2026.06.10.1 | 2026.06.10.1 | remote (=) | 1 / 1 | 6 | 6 | 3/3/0/0 |
| kiro | **2026.08.01.1** | 2026.06.10.1 | remote (newer) | 1 / 1 | 5 | 5 | 2/2/1/0 |
| maki | 2026.07.09.2 | 2026.07.09.2 | remote (=) | 1 / 1 | 5 | 5 | 2/1/2/0 |
| opencode | 2026.06.10.1 | 2026.06.10.1 | remote (=) | 1 / 1 | 3 | 3 | 1/2/0/0 |
| pi | 2026.06.10.1 | 2026.06.10.1 | remote (=) | 1 / 1 | 1 | 1 | 0/1/0/0 |
| qodercli | 2026.06.10.1 | 2026.06.10.1 | remote (=) | 1 / 1 | 3 | 3 | 1/2/0/0 |
| **total** | 19 remotes, 104 rules | 19 bundled headers, 90 `[[rules]]` | 105 active | — | 104 | **105** | 42/46/14/3 |

`b/w/i/u` = blocked / working / idle / unknown. Active grok adds the extra working rule vs remote, so working 45→46.

Manual claim "min_engine_version (2 on all 19)" is **false** on current remotes: 14 at 1, 4 at 2 (amp, claude, grok, hermes), 1 at 3 (codex). Bundled grok is 3.

Public agents page also lists OMP, Qwen Code, MastraCode as supported agents. Those three have **no** remote manifest on this 0.7.5 cache. 0.7.5 can still install omp/mastracode as integrations.

Low rule count is less coverage, not simplicity: `pi` is one `contains = ["Working..."]`. `cline` has a priority `-10` catch-all `regex = ['(?s).+']` that marks **working** on any non-empty screen — the opposite of idle-fallback.

### 3.1 Claude active ladder (remote 2026.08.29.1, 17 rules)

Manual §2.2 still prints the 12-rule 2026-08-13 ladder. Current remote, by priority:

| Pri | Rule | State | Region |
|---:|---|---|---|
| 1100 | `osc_title_working` | working | `osc_title` |
| 1000 | `transcript_viewer` | unknown *(skip)* | `bottom_non_empty_lines(3)` |
| 980 | `live_blocked_form` | blocked | `after_last_horizontal_rule` |
| 980 | `dynamic_workflow_prompt` | blocked | `whole_recent` |
| 980 | `mcp_elicitation_prompt` | blocked | `whole_recent` |
| 975 | `btw_overlay_working` | working | `bottom_non_empty_lines(5)` |
| 970 | `live_turn_working` | working | `bottom_non_empty_lines(12)` |
| 965 | `background_shell_working` | working | `bottom_non_empty_lines(5)` |
| 965 | `background_agents_working` | working | `last_non_empty_above_prompt_box` |
| 965 | `background_mcp_task_working` | working | `bottom_non_empty_lines(12)` |
| 950 | `live_prompt_box` | idle | `prompt_box_body` |
| 900 | `model_picker_menu` | unknown *(skip)* | `whole_recent` |
| 850 | `bash_permission_prompt` | blocked | `whole_recent` |
| 840 | `generic_permission_prompt` | blocked | `after_last_horizontal_rule` |
| 300 | `legacy_no_prompt_blocker` | blocked | `whole_recent` |
| 250 | `osc_title_idle` | idle | `osc_title` (`^\x{2733} ` = ✳) |
| 250 | `osc_progress_idle` | idle | `osc_progress` |

Five rules are new since the manual table: `live_turn_working`, `background_shell_working`, `background_agents_working`, `background_mcp_task_working`, `mcp_elicitation_prompt`. `last_non_empty_above_prompt_box` does not appear as a string in the 0.7.5 binary (bundled manifests do not use it). Whether the 0.7.5 region parser accepts it is **unmeasured**; if it rejects the rule, Claude "Waiting for N background agents" can fall through toward idle.

### 3.2 Grok active ladder (bundled 2026.07.16.2, 14 rules)

| Pri | Rule | State | Region |
|---:|---|---|---|
| 1300 | `osc_title_blocked` | blocked | `osc_title` |
| 1200 | `option_dialog_blocked` | blocked | `whole_recent` |
| 1190 | `permission_hints_blocked` | blocked | `bottom_non_empty_lines(2)` |
| 1185 | `question_dialog_hints_blocked` | blocked | `bottom_non_empty_lines(2)` |
| 1180 | `permission_scope_selector` | blocked | `whole_recent` |
| **1170** | **`background_work_chip_working`** | working | **`top_non_empty_lines(1)`** |
| 1150 | `osc_progress_working` | working | `osc_progress` |
| 1100 | `osc_title_idle` | idle | `osc_title` |
| 1000 | `osc_title_working` | working | `osc_title` |
| 950 | `osc_progress_idle` | idle | `osc_progress` |
| 200 | `spinner_status_working` | working | `whole_recent` |
| 190 | `esc_cancel_hints_working` | working | `bottom_non_empty_lines(2)` |
| 120 | `waiting_tool_working` | working | `whole_recent` |
| 100 | `prompt_hints_idle` | idle | `bottom_non_empty_lines(2)` |

Remote `2026.07.16.1` is this ladder minus the 1170 rule, `min_engine_version = 2` instead of 3.

---

## 4. Regions (active 105)

Family rollup, two routes (sum of parsed `region` fields; family totals add to 105):

| Region family | n | Manual §2.2 (98 rules, 2026-08-17) |
|---|---:|---:|
| `whole_recent` | 43 | 43 |
| `bottom_non_empty_lines(N)` | 36 | 32 |
| `osc_title` | 14 | 14 |
| `osc_progress` | 3 | 3 |
| `after_last_prompt_marker` | 2 | 2 |
| `after_last_horizontal_rule` | 2 | 2 |
| `top_non_empty_lines(N)` | 2 | 1 (`(20)` only) |
| `prompt_box_body` | 1 | 1 |
| `last_non_empty_above_prompt_box` | 1 | 0 |
| `whole_recent_without_current_prompt_marker` | 1 | 0 |

Exact `bottom_non_empty_lines(N)`: `(8)=8`, `(5)=8`, `(6)=4`, `(14)=4`, `(3)=4`, `(2)=4`, `(12)=2`, `(1)=2`. Exact `top_non_empty_lines(N)`: `(20)=1` (codex `trust_directory`), `(1)=1` (grok chip).

Strings **present** in the 0.7.5 binary: `osc_title`, `osc_progress`, `prompt_box_body`, `after_last_horizontal_rule`, `after_last_prompt_marker`, `top_non_empty_lines`, `bottom_non_empty_lines`. Strings **absent** from the binary: `last_non_empty_above_prompt_box`, `whole_recent_without_current_prompt_marker`. Absence means bundled manifests do not use them; it does not by itself prove the parser rejects a remote TOML that does. Flag both as drift risks.

---

## 5. Matchers (active 105)

Top-level occupancy (a rule may carry more than one). Remote 104 counted by walking each rule dict; bundled grok extra adds one `line_regex`.

| Matcher | Rules using it at top level |
|---|---:|
| `contains` | 47 |
| `any` | 34 |
| `line_regex` | 27 |
| `regex` | 16 |
| `not` | 16 |
| `all` | 12 |

Nested occurrence counts on remotes (every dict/list, including inside `any`/`all`/`not`): `contains` 263, `any` 61, `line_regex` 46, `regex` 22, `not` 16, `all` 16. Nested counts are not 1:1 with rules; they show how bushy the boolean trees are (hermes/kimi/claude permission forms).

`skip_state_update` rules (3): claude `transcript_viewer`, claude `model_picker_menu`, codex `transcript_viewer`. All `state = "unknown"`.

---

## 6. Grok extra rule: `background_work_chip_working`

Extracted from this binary at offset 12033096. Not in remote `grok.toml`.

```toml
[[rules]]
id = "background_work_chip_working"
state = "working"
priority = 1170
region = "top_non_empty_lines(1)"
visible_working = true
line_regex = ['[⋅:⸬⁙.·]\s+[1-9][0-9]*\s+│']
```

Comment in the bundled manifest: Grok clears OSC busy signals while background work runs; the first non-empty row is pinned chrome whose animated chip shows the running-task count.

**It does not match Grok 1.0.13.** Manual §4.1, live: chrome is `◆ 1 │ 129K / 500K`, plus `◎ 1 command still running` and a `⁙ Task` panel. The regex wants a *centered-dot / colon / four-dots* spinner immediately before the count, not `◆`. Consequence: `osc_title_idle` (1100) wins on a spinner-less title; `get` flips `done` → `idle` while the command still runs; `wait --until idle` returns in 10 ms. Worse than the `done`/`idle` wait trap, because it succeeds wrongly.

Same shape on fan-out: a grok worker went `done` then `idle` with `7 subagents still running` still in the frame. `wait` cannot see panel text. Completion is the tmp-then-renamed report file.

0.7.5 CHANGELOG claimed this chip rule *fixed* mid-turn idle fallback. The rule shipped; the agent's chrome moved. That is the load-bearing brittleness example.

---

## 7. No-match behaviour (manual §9 was "unmeasured")

Public agents page <https://herdr.dev/docs/agents/> (fetched 2026-09-02):

> If no manifest rule matches for a known agent, Herdr falls back to `idle` and labels that fallback as `default_known_agent_idle_fallback` in explain output. This means unusual new agent prompts may initially show as `idle` instead of `blocked` until Herdr learns that screen shape. The misclassification affects only the visible status and waits. It should not make Herdr send input or take destructive action.

This 0.7.5 binary contains the literal `default_known_agent_idle_fallback` (offset 11956017). GitHub issue [#1631](https://github.com/ogulcancelik/herdr/issues/1631) (Kimi, herdr 0.7.4) shows `explain --json` with `matched_rule: null` and `fallback_reason: default_known_agent_idle_fallback` while the moon spinner + `Tip:` line was on screen — `moon_spinner_working` requires the moon glyph **alone** on the line (`^\s*(🌕|…)\s*$`), so `🌒   Tip: /goal…` misses and idle-fallback fires.

**Not live-measured on a pane in this worker.** Treat the fallback as documented-and-present-in-binary, not as a 2026-09-02 pane observation. Cline is the exception that proves the rule is per-manifest: its catch-all working regex means a non-empty Cline screen will not reach fallback.

Agents with **no idle rule at all** (idle, if it happens, is fallback or a lifecycle report): agy, cline, copilot, cursor, droid, gemini, kilo, kimi, opencode, pi, qodercli. Agents that *do* have idle rules: amp, claude, codex, devin, grok, hermes, kiro, maki.

---

## 8. Who reports state vs session

### 8.1 This machine (source-read of installed files + `integration status`)

| Integration | Installed | Version | Calls `pane.report_agent` (state) | Calls `pane.report_agent_session` (identity) |
|---|---|---|---|---|
| claude | yes | v7 | **no** | **yes** (`session` action only; skips subagents and `SubagentStop`) |
| codex | yes | v6 | **no** | **yes** (`SessionStart` only) |
| opencode | yes | v9 | **yes** (`idle`/`working`/`blocked`; maps `session.status`, `permission.*`, `question.*`; drops child sessions) | **yes** |
| pi, omp, copilot, devin, droid, kimi, kilo, hermes, qodercli, cursor, mastracode | no | — | n/a | n/a |
| grok | not in 0.7.5 install enum | — | n/a | n/a |

Claude hook path: `~/.claude/hooks/herdr-agent-state.sh` (copy also at `research/probes/docs/herdr-agent-state.sh`). Codex: `~/.codex/herdr-agent-state.sh`. OpenCode: `~/.config/opencode/plugins/herdr-agent-state.js`. All three refuse to run unless `HERDR_ENV=1` and the pane/socket vars are set.

For Claude and Codex on this machine, **100% of state is screen-scraped**. The integration exists for resume. That is the brief's biggest error (manual §2.3 / §7), confirmed by reading the hooks.

`PaneReportAgentParams.state` is `PaneAgentState` — no `done`. OpenCode cannot report turn-end `done` either.

### 8.2 Public docs (0.8.x surface; do not assume 0.7.5 ships it)

<https://herdr.dev/docs/agents/> and <https://herdr.dev/docs/integrations/>:

| Class | Agents | Effect |
|---|---|---|
| Lifecycle authority (state **and** session) when installed | Pi, OMP, Kimi, OpenCode, Kilo, MastraCode | Hooks own `idle`/`working`/`blocked`; **no** screen fallback for that authority |
| Session identity only | Claude, Codex, Copilot, Devin, Droid, Qoder, Qwen, Cursor, Hermes, Antigravity (`agy`), **Grok** | State still from screen manifests |
| Screen only (no integration) | Amp, Kiro, Maki | Screen only |
| Less tested | Gemini, Cline | Screen only |

Public install list adds `grok`, `qwen`, `antigravity-cli` that **0.7.5 `integration install --help` does not accept**. Public Claude restore pin says integration version `6`; this machine has v7. A 0.7.5 skill must take authority from this binary's help enum and the installed files, not from herdr.dev.

---

## 9. Brittleness

Detection is a rendering contract. An upstream UI change moves observable state with no herdr release. Measured and read failure modes:

1. **Glyph / chrome drift (grok chip, kimi moon+tip, claude spinner).** Claude ≥2.1.228 busy glyph is `◐` (U+25D0); ≤2.1.227 was Braille. The current claude rule already unions both. Grok 1.0.13 chip does not match the 1170 regex. Kimi tip-line moons do not match `moon_spinner_working`. Each miss looks like a calm idle.
2. **Remote manifests move under a pinned binary.** Claude 12→17, five new rules, one new region, between the manual's 2026-08-17 row and this cache. Codex remote is `min_engine_version = 3` while bundled was 2. Auto-check is on (`status.toml` `current`); `[update] manifest_check = false` is the only off switch (public page). `herdr server update-agent-manifests` reloads immediately — a skill must not run it.
3. **Newer-wins can pick a remote the engine may not fully parse.** `last_non_empty_above_prompt_box` and `whole_recent_without_current_prompt_marker` are live in remotes and absent from this binary's bundled text. Unmeasured: invalid-region behaviour (drop rule / drop manifest / ignore field).
4. **No-match is idle, not blocked, not unknown.** Strict blocked matching is deliberate (public page). New permission UIs wait as idle until a manifest learns them. Orchestrators that treat idle as "safe to prompt again" will type into a dialog the scraper did not see.
5. **`explain` state ≠ `get` status at turn end.** `done` is written without a rule. A canary that asserts explain-state == get-status will false-fail on every clean turn.
6. **Background work and subagents are invisible to wait.** Grok clears OSC busy, chip rule misses, frame still says `command still running` / `N subagents still running`. Hold-and-re-read the pane; complete on a file.
7. **Catch-alls and missing idle rules.** Cline is working if anything is on screen. Pi is working only if the literal `Working...` is visible; otherwise idle-fallback. Coverage is uneven by design.
8. **`skip_state_update` freezes the previous state** on transcript viewers / model pickers. A wait can sit on stale `working` while the human is scrolling history.
9. **Lifecycle vs screen split.** Installing OpenCode (already true here) *stops* using the 3-rule opencode manifest. Installing a future grok session hook (0.8.x) would **not** stop screen detection. A skill that assumes "integration installed ⇒ event-driven state" is wrong for Claude/Codex/Grok.
10. **Process identity ≠ state.** gVisor / wrappers / inner tmux make the pane look like a shell (`HERDR_AGENT`, `HERDR_PROCESS_DETECTION=child-groups` are the documented escapes; the latter is Linux-leaning and server-env). Wrong kind ⇒ wrong manifest ⇒ idle-fallback.

The manual's 98-rule / 12-rule-claude / `min_engine_version=2` rows are already stale on this disk. That is the argument for a mechanical pin, not a paragraph in SKILL.md.

---

## 10. Recommended skill self-check (explain-based canary)

Do **not** wait on detection as completion. Detection is a *liveness classifier*. Completion is the atomic report file named in the brief (manual §4.11).

### 10.1 What to pin

Ship a small pin file (not prose) recording, for every kind the skill will spawn (at least `grok` and `claude` here):

- herdr version + protocol
- active manifest `source_kind` + `active_version`
- expected winning rule ids for three screens: idle, working, blocked
- expected *absence* of `default_known_agent_idle_fallback` on those three screens
- grok: assert bundled extra rule `background_work_chip_working` exists in explain's evaluated-rule list **and** that it is **not** trusted as a completion signal

Read pins from `herdr agent explain --json` / text plus `AgentManifestInfo` if the socket returns it. The 0.7.5 schema does **not** define an explain-result object (method `agent.explain` is in the 89-method catalog; result shape is undocumented in `herdr-schema.json`). Parse the live CLI JSON; do not invent fields. Public page lists: agent, final state, screen-detection-skipped, manifest source/version, cached remote version, local-override shadowing, remote update status, matched rule, visible flags, matcher/region evidence, skip reason, idle fallback reason.

### 10.2 Hot-path canary (per spawned pane, cheap)

After `agent start` returns `interactive_ready`, before the first prompt:

```text
herdr agent explain "$T" --json
herdr agent get "$T"
```

Pass if:

- `agent` kind is the kind we started
- a rule matched (`matched_rule` not null) **or** (only for agents whose pin says they idle via fallback, e.g. pi) fallback is `default_known_agent_idle_fallback`
- for grok/claude idle start: rule is in the idle pin set (`osc_title_idle` / `live_prompt_box` / `prompt_hints_idle`), **not** fallback
- `active_version` equals the pin (or is in a short allow-list)
- Claude/Codex: `screen_detection_skipped` is false (their hooks must not have become lifecycle authorities without a skill revision)

Fail closed: do not prompt; write a diagnostic that includes explain text + `agent read --source detection --lines 40`.

### 10.3 Mid-turn / end-turn canary (the one that catches chip drift)

When `wait --until idle --until blocked --until done` returns:

1. `get` status. If `blocked`, stop for a human. Do not eat it.
2. `explain --json`. Record rule id, evidence, fallback_reason.
3. If `fallback_reason == default_known_agent_idle_fallback` **and** detection buffer contains permission/spinner/subagent chrome (gutter `┃`, `[stop]`, `esc:cancel`, `command still running`, `subagents still running`, `do you want to proceed`, moon+`Tip:`): treat as **misclassified working/blocked**, not completion. Re-wait or escalate.
4. If grok and evidence is a spinner-less title while detection buffer has `◆ N │` / `◎ N command` / `Task` / `Subagents`: known chip miss. Hold ~3 s, `get` again; if `working` resumed, wait again. Either way, **do not complete**.
5. If `get=done` and explain names an idle rule: expected turn-end split. Continue the hold loop; still wait on the file.
6. `agent read --source detection` is diagnostic only. On grok it is an alt-screen (`max_offset_from_bottom` stays 0); it cannot replace the report file.

### 10.4 Offline / CI check (no live pane)

A script the skill can run at install or in tests, against **named** files only:

- parse `status.toml` + each `remote/<agent>.toml`
- count `state = "done"` (expect 0)
- count `[[rules]]` per agent and diff against the pin
- for grok: remote version must be `2026.07.16.1` with 13 rules; binary (or a recorded bundled extract) must contain `background_work_chip_working` / `2026.07.16.2`
- for claude: expect 17 rules including the five post-manual ids; flag `last_non_empty_above_prompt_box`
- refuse to glob `~/.grok` or any credential dir

Do not fetch remotes. Do not call `update-agent-manifests`.

### 10.5 What the skill should tell the model

Hot path only:

- Wait `--until idle --until blocked --until done`.
- `blocked` is a human prompt, not an error.
- After a terminal-looking state, hold ~3 s and re-`get`.
- Then wait on the named report file (same-dir tmp, `os.replace`).
- If the pane looks wrong, `explain` then `--source detection`, then stop guessing.

Keep rule tables and version pins in a reference file the hot path loads only on mismatch.

---

## 11. Manual claims — verdicts

| Manual claim | Verdict |
|---|---|
| Detection is screen-scraping, priority-ordered, per-agent TOML; 19 agents | **Confirmed** (19 remote files + 19 bundled headers) |
| 98 rules on this machine | **Stale** — 105 active as of this cache |
| Grok remote `2026.07.16.1` ignored; bundled `2026.07.16.2` used | **Confirmed** (status.toml + binary versions + extra rule extract) |
| Grok extra rule `background_work_chip_working` at 1170, `top_non_empty_lines(1)`, regex `[⋅:⸬⁙.·]\s+[1-9][0-9]*\s+│` | **Confirmed** in binary; remote lacks it |
| That rule does not match Grok 1.0.13 `◆ 1 │` | **Confirmed** by manual §4.1 live row (this worker did not re-spawn) |
| 0 rules with `state = "done"` | **Confirmed** (parse + brackets + binary) |
| Claude 12-rule ladder | **Stale** — remote 2026.08.29.1 has 17 |
| `min_engine_version` 2 on all 19 | **Refuted** — remotes 1/2/3; bundled grok 3 |
| Region frequencies in §2.2 | **Stale** — `bottom_non_empty_lines` 32→36; two new region names |
| Claude/Codex integrations report identity not state | **Confirmed** by reading both hooks |
| OpenCode plugin reports state | **Confirmed** (`reportState` → `pane.report_agent`) |
| No-match behaviour unmeasured (§9) | **Docs+binary+issue now fill the claim**; still **unmeasured on a live pane in this worker**. Public name: `default_known_agent_idle_fallback` |

---

## 12. Evidence index

| Claim | File / URL | How |
|---|---|---|
| Mechanism, wait traps, chip miss | `harness/global/reference/herdr-manual.md` §2, §4.1, §9 | read |
| Remote manifests, versions, rules | `~/.local/state/herdr/agent-detection/remote/*.toml` (19 named) | read + `tomllib` + `[[rules]]` |
| Cache status | `~/.local/state/herdr/agent-detection/status.toml` | read |
| Bundled grok 2026.07.16.2, extra rule, fallback string, 0 `state = "done"` | `/opt/homebrew/opt/herdr/bin/herdr` | byte extract |
| Bundled vs remote version table | same binary headers vs remotes | compared |
| Claude/Codex/OpenCode report split | `~/.claude/hooks/herdr-agent-state.sh`, `~/.codex/herdr-agent-state.sh`, `~/.config/opencode/plugins/herdr-agent-state.js`; probe copy `research/probes/docs/herdr-agent-state.sh` | read |
| Installed integrations | `research/probes/live/integration-status.txt` | read |
| 0.7.5 install enum (no grok) | `research/probes/cli/integration-install-help.txt` | read |
| Enums, `PaneReportAgentParams`, `AgentManifestInfo`, `screen_detection_skipped` | `research/herdr-schema.json` | parse |
| Idle fallback name | https://herdr.dev/docs/agents/ | fetch |
| Lifecycle vs session table | https://herdr.dev/docs/integrations/ | fetch |
| Fallback in explain JSON | https://github.com/ogulcancelik/herdr/issues/1631 | fetch |
| Chip rule intent | Cellar `CHANGELOG.md` 0.7.5 ("pinned background-work status") | read |
| No grok local override | `~/.config/herdr/agent-detection/grok.toml` | named miss |
| herdr version | `research/probes/cli/version.txt` | read |

---

## 13. Gaps

- Live no-match pane on this 0.7.5 server (to see explain JSON field names first-hand).
- Whether 0.7.5 accepts `last_non_empty_above_prompt_box` / `whole_recent_without_current_prompt_marker`.
- Whether bundled grok `min_engine_version = 3` is a hard reject on some engine builds; on this host the 2026-09-01 spawn used bundled 2026.07.16.2, so it loaded.
- Codex as spawned kind (manual: unmeasured).
- 0.8.0/0.8.2 detection after upgrade (Homebrew already there).
- OpenCode live: confirm `screen_detection_skipped=true` while the plugin reports.
- Grok 0.8.x session integration (not installable on 0.7.5).

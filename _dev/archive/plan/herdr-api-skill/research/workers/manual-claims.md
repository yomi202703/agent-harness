# Manual claims extract

Worker: document-analysis only. No live herdr mutations. Sources read in full: `harness/global/reference/herdr-manual.md` (645 lines) and the Herdr-manual bullets in `harness/global/CLAUDE.md`. Cross-checks used already-captured probes under `research/probes/` (schema, CLI `--help`, socket ping/method-diff, detection listings, cellar README/CHANGELOG, upstream 0.8.2 skill snapshot, incident-2026-09-02). This worker did not re-run agents or waits.

## Load-bearing: CLAUDE.md vs manual on `done`

This is the skill-shape fork. Do not copy the CLAUDE.md `done` paragraph into SKILL.md.

| Source | What it says about `done` / wait vocabulary |
|---|---|
| CLAUDE.md Herdr bullets (still current) | Never wait on `done`. It validates and nothing emits it, so the mistake is silent and blocks until timeout. Wait on `idle`, or `--until idle --until blocked` for work that may stop for a human. "This is the one trap an unaided model hits by default." |
| Manual 2026-08-17 (withdrawn by the manual itself) | "`done` is inert" / never emitted. Same claim CLAUDE.md still carries. |
| Manual 2026-09-01 §4.1 and §8 | `done` **is** written onto `agent_status` at turn end. `get` says `done` while `explain` still names an idle rule. `wait` matches `get`, not `explain`. `--until idle` alone times out after successful work. Include `done`. |
| 0.7.5 CLI `--help` captured 2026-09-02 (`research/probes/cli/agent-wait-help.txt`) | Without `--until`, `agent wait` already matches `idle`, `done`, or `blocked`. |
| 0.8.2 public skill (`research/probes/docs/upstream-skill-0.8.2.md`) | `idle` = ready for input **and** the tab has been seen in focused Herdr UI. `done` = the same underlying idle after **unseen** background work finishes. Focusing marks seen; CLI reads do not. That is a different object than 0.7.5 "turn-end status with no manifest rule." |

Skill implication: a skill that ships CLAUDE.md will hang after a successful turn on 0.7.5. A skill that ships 2026-09-01 will wait on `done` as turn-end. A skill that ships 0.8.2 will treat `done` as unseen-idle, not turn-end, and will treat file-output as a fallback rather than the completion protocol. Re-derive on the installed binary before choosing; do not merge the three.

Related 0.8.2 skill-shape forks (not the same as the CLAUDE.md contradiction, but they change the hot path): file-output is a fallback after alt-screen read fails (manual §4.11 makes the tmp-then-rename file the primary completion signal); `agent prompt --wait` already waits for settled idle/done/blocked and must not also pass those as `--until` (manual recipe uses a separate `agent wait`); bare leaves must not be used for contract lookup (manual §0 recommended it; incident-2026-09-02 refuted it for zero-arg leaves).

## Status legend

| Token | Meaning |
|---|---|
| §8-confirmed | Manual §8 cites a measurement (version, n, probe). This worker did not re-measure. |
| withdrawn | Manual itself withdraws the 2026-08-17 row. |
| CLAUDE.md-contradicted | Global instruction still asserts the opposite. Load-bearing when on `done`. |
| 0.8.2-docs-contradicted | Upstream v0.8.2 skill / README / changelog describes different behaviour or meaning. Version-skew, not a 0.7.5 refutation. |
| schema-agrees / cli-help-agrees | Already-captured 0.7.5 schema or `--help` matches the claim. |
| cli-help-disagrees | 2026-09-02 `--help` on the same 0.7.5 binary disagrees with a 2026-08-17 wording. |
| incident-refuted | `research/probes/incident-2026-09-02-server-stop.md` shows the claim is false for some leaves. |
| unmeasured | Manual §9 or n=1 / not isolated. |
| docs-split | Homebrew formula vs upstream README disagree (license). |

Where to verify: `schema` = `herdr api schema` / `research/herdr-schema.json`; `cli` = leaf `--help` only; `live` = spawn/wait/read (orchestrator, not this worker); `docs` = manifests, hooks, cellar, 0.8.2 skill.

## Claims

| ID | section | claim | where to verify | likely status |
|---|---|---|---|---|
| C001 | intro | All constants in the manual were taken against herdr 0.7.5 (Homebrew, arm64) speaking protocol 17 on a live mac-main server. | cli (`herdr --version`, `herdr status`); schema (ping handshake) | §8-confirmed; cli-help-agrees (`research/probes/cli/version.txt`, `herdr-status.json`: 0.7.5 / protocol 17) |
| C002 | intro | The Homebrew formula license for this install is Apache-2.0. | docs (brew formula / `brew info`) | cli/docs-agrees for the formula (`research/probes/brew-info.txt` License Apache-2.0); docs-split with cellar README which states AGPL-3.0-or-later dual-license |
| C003 | intro | Object-model, detection, and CLI-surface rows are dated 2026-08-17; spawn-race, turn-end, prompt-delivery, and report-channel rows in §4.1 and §4.9–§4.11 are dated 2026-09-01 on the same 0.7.5 binary and protocol. | docs (manual §8) | §8-confirmed as provenance; not independently re-dated here |
| C004 | intro | 2026-09-01 claude was 2.1.252 (manifest remote 2026.08.29.1). | live (agent --version); docs (named manifest files / `detection-status.toml`) | §8-confirmed; detection-status.toml has claude 2026.08.29.1 |
| C005 | intro | The 2026-09-01 rows supersede the 2026-08-17 claim that `done` is never emitted. | live (`agent get`/`wait` at turn end) | withdrawn (old claim); §8-confirmed (new claim); **CLAUDE.md-contradicted (load-bearing)** |
| C006 | intro | Homebrew's formula was already on 0.8.0 at the 2026-08-17 measurement and this machine had not been upgraded, so every constant is a 0.7.5 figure and must be re-measured after upgrade. | docs (`brew info`) | brew-info now reads installed 0.7.5, stable 0.8.2 — directionally consistent (formula still ahead); 0.8.0-at-that-date not re-checked |
| C007 | intro | Protocol moves between point releases, so method count and the `done` finding are the first rows to re-derive after upgrading. | live + schema after upgrade | unmeasured on 0.8.x; 0.8.2-docs-contradicted on `done` *meaning* (see preamble) |
| C008 | §0 | Hot-path discover commands are `herdr agent list` and `herdr pane current`. | cli | cli-help-agrees |
| C009 | §0 | Drive one agent with `agent prompt`, `agent wait --until working` (delivery), `agent wait --until idle --until blocked --until done` (settled), `agent read --source recent`, and `agent explain`. | cli; live | §8-confirmed as the 2026-09-01 recipe; **CLAUDE.md-contradicted** on including `done`; 0.8.2-docs-contradicted on treating file-output as primary and on `prompt --wait` vs a separate wait |
| C010 | §0 | At turn end `agent get` reports `done` while `agent explain` still names an idle rule, and `wait` matches `get` not `explain`, so `--until idle` alone times out after successful work. | live | §8-confirmed (grok 2/2, claude 1/1; live worker wait-done 10 ms vs wait-idle timeout 2000); **CLAUDE.md-contradicted (load-bearing)** |
| C011 | §0 | `blocked` is a human-facing prompt, not an error. | live; docs (manifests) | §8-confirmed as wiring rule; 0.8.2 skill agrees (`agent_blocked` without sending input) |
| C012 | §0 | `idle`/`done` does not mean the worker finished the task; a worker can sit in either while a background command or Task panel is still running. | live | §8-confirmed (trap B); 0.8.2-docs-contradicted on the *definition* of `done` (unseen idle vs turn-end) |
| C013 | §0 | After a wait returns, hold about 3 s and re-read; if status went back to `working`, wait again. | live | §8-confirmed on the three controlled completion runs (hold already had the completion token on screen) |
| C014 | §0 | The pane is not a report channel: name an absolute path in the brief; the worker writes it atomically (same-directory temp, then `os.replace`); the orchestrator waits on that file. | live | §8-confirmed as the 2026-09-01 protocol; **0.8.2-docs-contradicted** (file-output is a fallback after alt-screen read fails) |
| C015 | §0 | `agent read` / `pane read` return the current PTY frame, not a transcript. | schema; live | §8-confirmed; schema-agrees (`ReadSource` has no transcript/turn resource) |
| C017 | §0 | `pane split` / `tab create` return a `pane_id` before the pane is an available shell. | live | §8-confirmed |
| C018 | §0 | Immediate `agent start` is exit 1 `agent_pane_busy` ("not an available shell"), the same code as a pane that already has an agent. | live; cli | §8-confirmed (7–10 ms, JSON on stderr, stdout may be empty) |
| C019 | §0 | Retrying `agent_pane_busy` a handful of times works (250 ms was 4/4; 0 ms was 0/6); stop if `process-info` already shows the agent. | live | §8-confirmed (full delay table in §4.9) |
| C020 | §0 | `agent prompt` exit 0 is not delivery; the result is the current `agent_info`, often still `idle`. | live | §8-confirmed (18/18 delivered grok prompts still returned `idle`) |
| C021 | §0 | Over the socket, `agent.start` returns at once with `launch_pending: true` and does not do the CLI's ~3 s wait for `interactive_ready`; prompting straight after is `agent_not_ready`. | live (socket) | §8-confirmed (1/1 on 2026-09-01) |
| C022 | §0 | A fan-out worker goes `done`/`idle` while its subagents run (`7 subagents still running` in the frame, no file). | live | §8-confirmed (n=1, `w8S:p3`); unmeasured whether resume needs a prompt |
| C023 | §0 | Addressing is by `pane_id` (`w7G:p1`) or a name assigned with `herdr agent rename`, not by agent kind. | cli; live | §8-confirmed (`agent get claude` → `agent_not_found` with three Claude panes); cli-help-agrees (0.8.2 skill also: unique live name or pane ID) |
| C024 | §0 | An agent inside a pane addresses itself from `HERDR_PANE_ID`, `HERDR_WORKSPACE_ID`, `HERDR_TAB_ID`, `HERDR_SOCKET_PATH`, and `HERDR_ENV=1`. | live (env); docs (hooks) | §8-confirmed as the integration contract; hook source agrees (`HERDR_ENV=1` guard) |
| C025 | §0 | Exit codes are 0 success, 1 API-level error (JSON `{"error":{"code":…}}` on stdout; `agent_pane_busy` also seen on stderr with empty stdout), and 2 usage error. | cli; live | §8-confirmed |
| C026 | §0 | A timed-out wait is exit 1 with `code: "timeout"`. | live | §8-confirmed (exit-code row) |
| C027 | §0 | `--help` on a leaf command works; running a leaf with no arguments prints its usage line and exits 2, and that is the fastest contract lookup. | cli | **incident-refuted** for zero-arg leaves (`server stop`, `pane zoom`, `tab create`, `workspace create`, … execute); **0.8.2-docs-contradicted** (do not probe mutating nested commands by omitting arguments); holds only for leaves with required positionals |
| C028 | §0 | The socket API is the real surface and is larger than the CLI: 89 methods in the bundled schema, 31 with no CLI subcommand, including the entire `plugin.*` (11), `events.*` (2), and `layout.*` (3). | schema; cli | §8-confirmed; schema-agrees (`research/probes/socket/method-diff.json`: schema_n=89); 31-without-CLI is a CLI-diff claim — `pane focus` exists as directional neighbor focus, so the `pane.focus` "missing" row is nuanced |
| C029 | §0 | The wire protocol is newline-delimited JSON over a Unix socket at `$HERDR_SOCKET_PATH`. | schema; live (socket) | §8-confirmed |
| C030 | §0 | `params` is required on every request, including `ping`; omitting it is `invalid_request`, not a default. | live (socket) | §8-confirmed; probe `socket/ping-missing-params.json` exists to re-read |
| C031 | §0 | `herdr api schema --output schema.json` writes the full 248 KB JSON Schema for protocol 17. | cli | schema file on disk is 248358 bytes; cli-help-agrees that the command exists |
| C032 | §0 | The schema is authoritative but not complete: the server accepts one method the schema omits. | schema + live (bad-method) | §8-confirmed; method-diff.json: extra `pane.graphics.stream` |
| C033 | §0 | Detection is screen-scraping, priority-ordered, per-agent, shipped as remotely-updated TOML manifests — 19 agents, 98 rules on this machine. | docs (named manifests); cli (`agent explain`) | §8-confirmed; 19 remote toml files listed in `detection-remote-ls.txt`; this worker did not re-count 98 rules |
| C034 | §0 | `herdr agent explain <pane>` names the winning rule and quotes the evidence. | cli; live | §8-confirmed |
| C035 | §0 | An installed integration does not mean event-driven state: Claude and Codex integrations report session identity only and never call `pane.report_agent`; for those agents 100% of state comes from screen-scraping; OpenCode's plugin does report state. | docs (hooks); live | §8-confirmed (claude hook 101 lines, only `pane.report_agent_session`; captured hook agrees); this is the brief's biggest error per the manual |
| C036 | §0 | There is no `agent.stop` among the 89 schema methods; you close the pane or send keys. | schema | §8-confirmed; schema-agrees (no `agent.stop` in method-diff lists) |
| C037 | §1.1 | Hierarchy is workspace → tab → pane → (optionally) agent. | schema; docs | schema-agrees (object types exist); 0.8.2 docs agree |
| C038 | §1.1 | IDs are composite: workspace `w<id>`, tab `<workspace>:t<n>`, pane `<workspace>:p<n>`, terminal `term_<hex>`. | live (`agent list` / `pane list`) | §8-confirmed by example records; schema/cli to re-confirm grammar |
| C039 | §1.1 | A pane ID carries its workspace but not its tab; ask `pane get` for the tab. | schema; live | unmeasured as a negative (tab absent from pane_id) except by the listed examples |
| C040 | §1.1 | An agent is not a separate object with its own ID; it is a pane herdr has recognised, addressed by the pane's ID. | schema | schema-agrees (agent methods take pane/name targets) |
| C041 | §1.1 | `agent list` and `pane list` return the same records; `pane list` adds `scroll`, `agent list` filters to recognised panes. | live; schema | §8-claimed; verify by diffing list payloads (this worker did not) |
| C042 | §1.2 | Targets resolve as pane IDs or as names assigned via `herdr agent rename <target> <name>`. | cli | cli-help-agrees |
| C043 | §1.2 | Agent kind is not an address: `herdr agent get claude` returns `agent_not_found` even with three live Claude panes. | live | §8-confirmed |
| C044 | §1.3 | Every process herdr launches gets `HERDR_ENV=1`, `HERDR_PANE_ID`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`, and `HERDR_SOCKET_PATH` (example socket `~/.config/herdr/herdr.sock`). | live (env) | §8-confirmed as the integration contract; `herdr-status.json` socket path `~/.config/herdr/herdr.sock` |
| C045 | §1.3 | `HERDR_ENV=1` is the guard the shipped integrations test first; a hook outside herdr sees none of these and must no-op. | docs (hooks) | captured claude hook: `[ "${HERDR_ENV:-}" = "1" ] \|\| exit 0`; 0.8.2 skill agrees (stop if not inside Herdr) |
| C046 | §1.4 | `agent list` records include `agent`, `agent_status`, `agent_session`, `pane_id`, `tab_id`, `workspace_id`, `terminal_id`, `cwd`, `foreground_cwd`, `terminal_title`, `terminal_title_stripped`, `focused`, `revision`, `state_change_seq`. | schema; live | schema-agrees (`AgentInfo`); §8-confirmed by a measured record |
| C047 | §1.4 | `agent_session.value` is the agent's own session id (for Claude Code, the session UUID, verified against this pane's own); `kind` is `id` or `path`; `source` names the reporter. | live; schema | §8-confirmed |
| C048 | §1.4 | Route work by `cwd`; `foreground_cwd` follows child processes and is diagnostic only. | live | §8-claimed (example: language-server install tree); not a second-route re-measure |
| C049 | §1.4 | `terminal_title` carries the spinner glyph the top-priority rules match on; `_stripped` is for display. | docs (manifests); live | §8-confirmed (`osc_title_working` evidence) |
| C050 | §1.4 | `revision` and `state_change_seq` are monotonic, the latter global; compare `state_change_seq` between polls instead of diffing records. | schema; live | §8-claimed; schema has the fields; monotonicity is a live property |
| C051 | §2.1 | `AgentStatus` values are `idle`, `working`, `blocked`, `done`, `unknown` and are used by `agent.wait`, `agent.prompt --until`, and every status field. | schema; cli | schema-agrees; cli-help-agrees (`agent-wait-help.txt` possible values) |
| C052 | §2.1 | `PaneAgentState` values are `idle`, `working`, `blocked`, `unknown` and are what an integration is allowed to report via `pane.report_agent`. | schema; cli | schema-agrees; cli-help-agrees (`pane-report-agent-help.txt` has no `done`) |
| C053 | §2.1 | No integration can report `done` and no manifest rule produces it (19 manifests, 0 rules with `state = "done"`). | docs (manifests); schema | §8-confirmed; schema-agrees that `PaneAgentState` lacks `done` |
| C054 | §2.1 | The engine nonetheless writes `done` onto `agent_status` at turn end: `get` says `done`, `explain` still names an idle rule, and `wait` matches `get`. | live | §8-confirmed; **CLAUDE.md-contradicted (load-bearing)**; 0.8.2-docs-contradicted on *why* `done` exists (unseen-idle vs engine-written turn-end) |
| C055 | §2.2 | On this machine 19 manifests are active; 18 were fetched remotely into `~/.local/state/herdr/agent-detection/remote/`; grok's is served from the bundled copy because cached remote 2026.07.16.1 is older than bundled 2026.07.16.2. | docs (named files; `detection-status.toml`) | §8-confirmed; `detection-remote-ls.txt` lists 19 toml files including grok.toml; status.toml grok cached_version 2026.07.16.1 |
| C056 | §2.2 | Manifests update independently of the binary via `herdr server update-agent-manifests`, so detection can change under a pinned herdr. | cli; docs | cli-help-agrees the command exists; do not run it (mutating) |
| C057 | §2.2 | Rule counts: `claude` 12, `hermes` 9, `codex` 8, `devin` 7, down to `pi` 1; a low count is less coverage, not simplicity. | docs (named manifests, grep `[[rules]]`) | §8-confirmed; this worker did not re-count |
| C059 | §2.2 | Regions in use by frequency: `whole_recent` 43, `bottom_non_empty_lines(N)` 32, `osc_title` 14, `osc_progress` 3, `after_last_prompt_marker` 2, `after_last_horizontal_rule` 2, `prompt_box_body` 1, `top_non_empty_lines(20)` 1. | docs (manifests) | §8-confirmed; this worker did not re-count |
| C060 | §2.2 | Matchers in use are `contains`, `any`, `line_regex`, `regex`, `not`, `all`; `skip_state_update` lets a rule claim a screen without changing state. | docs (manifests) | §8-confirmed |
| C061 | §2.2 | A top-level `min_engine_version` of 2 is present on all 19 manifests. | docs (manifests) | §8-confirmed; this worker did not re-read all 19 |
| C062 | §2.2 | Claude ladder by priority: 1100 `osc_title_working` working; 1000 `transcript_viewer` unknown skip; 980 `live_blocked_form`/`dynamic_workflow_prompt` blocked; 975 `btw_overlay_working` working; 950 `live_prompt_box` idle; 900 `model_picker_menu` unknown skip; 850 `bash_permission_prompt` blocked; 840 `generic_permission_prompt` blocked; 300 `legacy_no_prompt_blocker` blocked; 250 `osc_title_idle`/`osc_progress_idle` idle. | docs (named `claude.toml`) | §8-confirmed |
| C063 | §2.2 | `blocked` at 980 outranks `idle` at 950, so a confirmation dialog beats a ready-looking prompt box. | docs (claude.toml) | §8-confirmed (follows from C062) |
| C064 | §2.2 | There is no catch-all: even the 250 floor is a positive match (`osc_title_idle` on `^\x{2733} `, Claude's idle glyph), corroborated on a live pane. | live; docs | §8-confirmed |
| C065 | §2.2 | What a pane reports when nothing matches is unmeasured. | live | unmeasured (§9) |
| C066 | §2.3 | Claude integration is installed here at v7, calls `pane.report_agent_session` (identity) and does not call `pane.report_agent` (state). | docs (`~/.claude/hooks/herdr-agent-state.sh`); cli (`integration status`) | §8-confirmed; captured hook header `HERDR_INTEGRATION_VERSION=7` and only `pane.report_agent_session` |
| C067 | §2.3 | Codex integration is installed here at v6, same identity-only pattern. | docs (codex hook); cli | §8-confirmed; this worker did not re-read the codex hook |
| C068 | §2.3 | OpenCode integration is installed here at v9 and calls both `pane.report_agent` and `pane.report_agent_session`. | docs (plugin); cli | §8-confirmed; this worker did not re-read the plugin |
| C069 | §2.3 | The Claude hook is `~/.claude/hooks/herdr-agent-state.sh`, 101 lines, and for Claude Code all state is screen-scraped; the integration exists for resume. | docs | §8-confirmed; captured hook exists and is session-only |
| C070 | §2.3 | `◐` (U+25D0) is the Claude ≥2.1.228 busy spinner; ≤2.1.227 used Braille. | docs (manifest + changelog); live | §8-claimed; cellar CHANGELOG 0.7.4 notes Amp/Codex/Claude active-turn UI variants |
| C071 | §2.3 | State is a rendering artifact: an upstream UI change moves workers' observable state with no change to herdr, and the manifest pins behaviour to agent point releases. | docs | §8-confirmed as the detection model |
| C072 | §2.3 | `herdr pane read --source detection` shows the buffer the rules saw; with `agent explain` that is the whole debugging loop. | cli; live | §8-confirmed; **cli-help-agrees now** (`pane-read-help.txt` and `agent-read-help.txt` list `detection`) — this contradicts C108's 2026-08-17 wording that CLI usage advertised only three sources |
| C073 | §3.1 | CLI command groups are `agent`, `pane`, `tab`, `workspace`, `worktree`, `session`, `integration`, `config`, `channel`, `notification`, `server`, `api` (12). | cli | cli-help-agrees; top-level extras exist (`status`, `update`, `completion`) not in the 12 |
| C074 | §3.1 | Output is one JSON object on stdout: `{"id":"cli:<group>:<verb>","result":{…}}` or `{"id":…,"error":{"code":…,"message":…}}`. | live; cli | §8-confirmed by measured records; probe JSON files use this envelope |
| C075 | §3.1 | `herdr agent wait <target> [--until STATUS]... [--timeout MS]` is the wait contract. | cli | cli-help-agrees |
| C076 | §3.1 | `--until` is repeatable and returns on whichever comes first. | cli; live | cli-help-agrees ("repeat for more than one state") |
| C077 | §3.1 | Omit `done` and a turn-end hangs the waiter. | live | §8-confirmed; **CLAUDE.md-contradicted (load-bearing)** |
| C078 | §3.1 | Without `--until`, `agent wait` matches `idle`, `done`, or `blocked` (CLI help, not stated in the manual body). | cli | cli-help-agrees (`agent-wait-help.txt`); **manual omission**; default already includes `done`, so CLAUDE.md's "never wait on done" fights the CLI default too |
| C079 | §3.1 | `agent start --kind` accepts manifest ids `claude`, `codex`, `opencode`, `pi`, `gemini`, `cursor`, `hermes`, `amp`, `droid` (confirmed) and rejects `aider`. | cli; live | §8-confirmed for the listed set; cli-help lists 21 kinds (`pi, claude, codex, gemini, cursor, devin, agy, cline, omp, mastracode, opencode, copilot, kimi, kiro, droid, amp, grok, hermes, kilo, qodercli, maki`); `aider` absent from that list |
| C080 | §3.1 | Kind is validated before the pane, so probe with an invalid pane. | live | §8-confirmed |
| C081 | §3.1 | `agent start --timeout` is bounded `3000 < ms ≤ 300000`. | cli; live | cli-help-agrees max 300000 and default 30000; **lower bound 3000 exclusive is not in `--help`** — verify live; 0.8.2 skill says default timeout 30s |
| C082 | §3.1 | Installable integrations (14: `pi`, `omp`, `claude`, `codex`, `copilot`, `devin`, `droid`, `kimi`, `opencode`, `kilo`, `hermes`, `qodercli`, `cursor`, `mastracode`) and the 19 detection manifests are different sets. | cli; docs | cli-help-agrees (`integration-install-help.txt` has exactly those 14) |
| C083 | §3.1 | `gemini`, `amp`, `agy`, `kiro`, `maki`, `cline` detect without an integration; `omp`/`mastracode` have an integration without a detection manifest. | cli + docs | follows from C082 vs the 19 remote toml names; schema/docs-agrees as a set difference |
| C084 | §3.2 | The bundled schema declares 89 methods for protocol 17. | schema | §8-confirmed; method-diff.json schema_n=89 |
| C085 | §3.2 | 31 schema methods have no CLI subcommand, grouped as plugin (11), pane (6: `focus`, `send_input`, `graphics.set/clear/info`, `clear_agent_authority`), layout (3), events (2), agent (2: `view.set/clear`), client (2: `window_title.*`), others (5: `ping`, `popup.close`, `server.live_handoff`, `tab.move`, `workspace.move`). | schema vs cli | §8-confirmed as of 2026-08-17 CLI walk; `herdr pane focus --direction` exists (neighbor), so socket `pane.focus` "missing" is not the same command; re-diff before treating 31 as exact |
| C086 | §3.2 | The push model (`events.subscribe` / `events.wait`) is socket-only; there are 25 event kinds; `pane_output_changed` carries no text; nothing in the 89 methods returns a turn. | schema | schema-agrees (`EventKind` has 25 underscored names; `pane_output_changed` fields in §8: pane_id, revision, workspace_id); SubscriptionEventKind in schema has only 3 dotted subscribe types |
| C087 | §3.2 | `layout.export` / `layout.apply` take a recursive `LayoutNode` (one call instead of a sequence of splits) and were never round-tripped. | schema; live | schema-agrees the methods exist; unmeasured (§9) as a round-trip |
| C088 | §3.2 | `plugin.*` is 11 methods, no CLI, unexplored. | schema; cli | schema-agrees; unmeasured (§9) |
| C089 | §3.3 | Request shape is `{"id": <string>, "method": <string>, "params": <object>}` over `AF_UNIX`/`SOCK_STREAM`; both `id` and `params` are required. | live (socket) | §8-confirmed |
| C090 | §3.3 | A well-formed `ping` returns `{"type":"pong","version":"0.7.5","protocol":17,"capabilities":{"live_handoff":true,"detached_server_daemon":true}}`. | live (socket) | §8-confirmed; `socket/ping.json` matches |
| C091 | §3.3 | A malformed request comes back with `"id":""`, so a response router needs a fallback. | live (socket) | §8-confirmed |
| C092 | §3.3 | An unknown-method error enumerates every accepted method. | live (socket) | §8-confirmed; method-diff used this |
| C093 | §4.1 | `herdr agent wait … --until bogus` is exit 2: `invalid agent status: bogus (expected idle, working, blocked, done, or unknown)`. | cli; live | §8-confirmed; cli-help-agrees the five values |
| C094 | §4.1 | Trap A: at turn end grok and claude report `done` on `get` while `explain` still names an idle rule (grok t=56.7s `osc_title_idle`; claude t=21.5s `live_prompt_box`). | live | §8-confirmed (grok 2, claude 1, three-sleep tasks that did finish) |
| C095 | §4.1 | `wait --until done` returned exit 0 at that instant; `wait --until idle` (with or without `blocked`) never returned and was killed with the pane. | live | §8-confirmed; **CLAUDE.md-contradicted (load-bearing)** |
| C096 | §4.1 | Same on a live worker: `wait --until done` 10 ms, `wait --until idle --timeout 2000` timeout. | live | §8-confirmed |
| C097 | §4.1 | The 2026-08-17 row "`done` is inert" was a 3 s wait against a pane that was not finishing, and is withdrawn. | docs (manual §4.1/§8) | withdrawn; **CLAUDE.md still publishes the withdrawn row (load-bearing)** |
| C098 | §4.1 | Recommended wait line is `herdr agent wait "$T" --until idle --until blocked --until done --timeout 900000`. | live | §8-confirmed as the 0.7.5 hang-avoidance; 0.8.2-docs-contradicted if `prompt --wait` is used (do not also pass those as `--until`); CLAUDE.md would omit `done` |
| C101 | §4.1 | `osc_title_idle` (1100) wins on a spinner-less title even with `◎ 1 command still running` and a `⁙ Task` panel in the buffer. | live | §8-confirmed |
| C102 | §4.1 | Measured live: `get` flipped `done` → `idle` with the command still running; `wait --until idle` exit 0 in 10 ms (succeeds wrongly — worse than trap A). | live | §8-confirmed |
| C103 | §4.1 | A clean task with no background work does not flicker (`working` ~55 s, then `done` once). | live | §8-confirmed (the three controlled runs) |
| C105 | §4.1 | When those subagents returned (~6 min / ~+8 min in §8) the worker went `working` again and wrote the file by the §4.11 path. | live | §8-confirmed (n=1) |
| C106 | §4.1 | A prompt sent meanwhile did not interrupt the subagents (n=1); whether the resume needs a prompt was not isolated. | live | unmeasured (n=1, not isolated); §9 repeats this |
| C107 | §4.1 | No event means "the task is done"; `pane.agent_status_changed` reports the same field `wait` sees. | schema; live | schema-agrees the event exists; §8-confirmed no turn/transcript resource |
| C108 | §4.1 | Completion is a file the worker was asked to write (§4.11), not a terminal-looking state. | live | §8-confirmed as the 0.7.5 protocol; **0.8.2-docs-contradicted** (file-output is fallback) |
| C109 | §4.1 | The 3 s hold is the interval that, on the three controlled runs, already had the completion token on screen; detection was correct in every flicker caught; the failure is using the state as a completion signal. | live | §8-confirmed |
| C110 | §4.2 | `events.subscribe` → `subscriptions[].type` uses dotted form (`pane.agent_status_changed`); delivered event `event` and `events.wait` → `match_event.event` use underscored form (`pane_agent_status_changed`). | schema | schema-agrees (`SubscriptionEventKind` dotted vs `EventKind` underscored) |
| C111 | §4.2 | Subscribe with the underscored form and the error is `missing field 'type'` (reads as structural, not a spelling). | live (socket) | §8-claimed; verify socket |
| C112 | §4.2 | Pane-scoped subscriptions also require `pane_id`. | schema; live | schema (verify required fields); live to confirm the error |
| C113 | §4.3 | Exit 0 = success; 1 = API-level error (JSON on stdout, includes wait timeouts); 2 = usage error (plain text on stderr; unknown command, bad flag, missing args). | cli; live | §8-confirmed |
| C114 | §4.3 | CLI-side validation errors are not always JSON (`pane read --source bogus` prints `Error: Custom { kind: Other, error: "invalid read source: bogus" }`). | live | §8-confirmed |
| C115 | §4.3 | `herdr … \| head -1; echo $?` reports `head`'s status; every exit code in the manual was taken with output redirected, not piped. | live | §8-confirmed as measurement method |
| C116 | §4.4 | Agent-scoped methods are `list, get, read, explain, send_keys, rename, view.set, view.clear, focus, start, prompt, wait`; there is no `agent.stop`. | schema | schema-agrees |
| C117 | §4.4 | To end a worker: `pane.close` (discards session identity and resume) or `agent send-keys <target> C-c` / the agent's quit sequence to keep the pane. | schema; live | schema-agrees the methods; live semantics of close vs keys |
| C118 | §4.5 | The schema's request union has 89 variants; the server's own method enumeration lists 90; the extra one is `pane.graphics.stream` and it is live (reaches parameter validation). | schema + live (socket) | §8-confirmed; method-diff.json: in_server_not_schema = `pane.graphics.stream` |
| C119 | §4.6 | `ReadSource` in the schema is `visible`, `recent`, `recent_unwrapped`, `detection`, but every CLI usage string advertises only the first three. | schema; cli | schema-agrees the four values; **cli-help-disagrees** on 2026-09-02: both `pane read` and `agent read` `--help` list `detection` |
| C120 | §4.6 | `herdr pane read … --source detection --lines 3` is exit 0 and is the buffer the engine saw; `visible` is not the same view. | live | §8-confirmed |
| C121 | §4.6 | CLI spells `recent-unwrapped`, schema `recent_unwrapped` (the §4.2 name slippage in a third form). | schema; cli | schema-agrees; cli-help-agrees |
| C122 | §4.7 | `pane send-text` writes literal text to the PTY; `agent prompt` submits through the agent's input model. | cli; live | §8-claimed; cli-help distinguishes the verbs |
| C123 | §4.7 | `pane.send_input` is a CLI-less third path, semantics unmeasured. | schema; live | schema-agrees the method exists; unmeasured (§9) |
| C124 | §4.7 | Prompting a `working` agent does not interrupt it. | live | §8-confirmed |
| C126 | §4.7 | claude 2.1.252 (1/1): no queue chrome; text sits in the `❯` box until Enter. | live | §8-confirmed (n=1) |
| C128 | §4.8 | Every `worktree` verb, including `list`, fails with `not_git_worktree` when the *workspace's* cwd is outside a Git work tree, not the caller's shell cwd. | live | §8-confirmed; incident log also saw `worktree.list` / `worktree.create` `not_git_worktree` |
| C129 | §4.9 | `pane.split` exit 0 hands back a full `pane_info` with a new `pane_id`, which is not "a shell is running in it". | live | §8-confirmed |
| C130 | §4.9 | Immediate `agent start` against that id returns `agent_pane_busy` / "not an available shell", exit 1 in 7–10 ms, JSON on stderr (stdout may be empty). | live | §8-confirmed |
| C131 | §4.9 | The pane is empty because zsh is still inside `path_helper` / `brew shellenv`; `shell_pid` is present at ~11 ms and is not the gate; `zsh`-only foreground at 135 ms was still busy. | live (`pane process-info`) | §8-confirmed |
| C132 | §4.9 | grok `agent start` after `pane split --no-focus`: 0 ms 0/6 (plus separate 0/8); 50 ms 1/6; 100 ms 3/6; 250 ms 4/4; 500 ms 4/4; 1000 ms 4/4. | live | §8-confirmed |
| C133 | §4.9 | Retrying 40 ms apart: 6/6 on attempt 3–4 (~75–135 ms), then `start` blocks ~3.0 s. | live | §8-confirmed |
| C134 | §4.9 | `tab create --no-focus` is the same race (0/4 immediate). | live | §8-confirmed |
| C135 | §4.9 | An occupied pane returns the identical `agent_pane_busy` error; only `process-info` tells them apart (`path_helper`/`bash`/`zsh` = not ready, `grok-1.0.13-mac`/`claude` = occupied). | live | §8-confirmed |
| C136 | §4.9 | No event signals "shell available". | schema; live | §8-claimed (negative); schema has no such event name in EventKind |
| C137 | §4.10 | During CLI `agent start` (~250–320 ms in, 6/6 grok): `agent_status=idle`, `launch_pending=true`, no `interactive_ready`; `agent prompt` then is exit 1 `agent_not_ready`. | live | §8-confirmed |
| C138 | §4.10 | CLI `start` returns ~3030 ms later with `interactive_ready=true`; `idle` appears earlier and is not enough; no event tracks `interactive_ready`. | live; schema | §8-confirmed; schema has the `AgentInfo` fields; EventKind has no interactive_ready event |
| C139 | §4.10 | After CLI `start` returns, immediate `agent prompt` delivered 18/18 on grok (0–5000 ms delays, including 4/4 at ~534 chars) and 5/5 on claude. | live | §8-confirmed |
| C140 | §4.10 | The earlier lost-prompt-after-`start` did not reproduce on grok 1.0.13 / herdr 0.7.5; it is unreproduced, not refuted. | live | unmeasured / unreproduced (§8 last line, §9) |
| C141 | §4.10 | All 18 delivered prompts returned a full `agent_info` with `agent_status=idle` — the same shape as an undelivered one — so delivery is confirmed only by `wait --until working` (short timeout) or a pane read. | live | §8-confirmed; 0.8.2 skill instead uses `prompt --wait` plus `agent_prompt_stalled` after 5 s (cellar CHANGELOG 0.7.5 also documents that stall) |
| C142 | §4.10 | Over the socket, `agent.start` returned at once with `agent_status: "unknown"`, `launch_pending: true`, no `interactive_ready` (2026-09-01, 1/1), and an immediate `agent.prompt` was `agent_not_ready`. | live (socket) | §8-confirmed (n=1) |
| C143 | §4.10 | Socket client must poll `agent.get` for `interactive_ready` or re-prompt after `wait --until working` timeout (prompt +0 s → `agent_not_ready`; wait 15 s → timeout; re-prompt → `working` 2 s later). | live (socket) | §8-confirmed (n=1) |
| C144 | §4.11 | No method returns a finished turn's text; `ReadSource` is `visible`, `recent`, `recent_unwrapped`, `detection`; `--source scrollback` is exit 1 `invalid read source`. | schema; live | §8-confirmed; schema-agrees; cli-help-agrees (no scrollback) |
| C145 | §4.11 | `--lines N` cannot reach past `pane.scroll.max_offset_from_bottom`; `scrollback_limit_bytes` (10 MB) and `pane_history` are not the bound. | schema; live | §8-confirmed as grok alt-screen behaviour; 10 MB figure is a config/docs claim — verify in config.toml.redacted / schema |
| C150 | §4.11 | Claude 2.1.252 is different: `max_offset` grew to 47 and `recent --lines 400` recovered all 40 (`visible` 33/40); a small Claude pane still loses the head of a turn. | live | §8-confirmed |
| C151 | §4.11 | `pane.output_changed` carries no text; `session.snapshot` is layout. | schema | §8-confirmed; schema-agrees |
| C152 | §4.11 | Vendor transcripts on disk (`~/.claude/projects/<dash-encoded-cwd>/<session-uuid>.jsonl`, joined from `agent_session.value`) are recoverable by named path, but an orchestrator should not parse them to learn that a brief finished. | docs | §8-claimed as path grammar; do not glob to verify |
| C153 | §4.11 | The brief names an absolute report path; the worker's last act is an atomic write of full bytes to `REPORT.tmp` in the same directory, then `os.replace(tmp, REPORT)`; never append; the orchestrator never opens the `.tmp`; `REPORT` existing is the completion signal. | live | §8-confirmed (grok probe: file +29.0 s while still `working`; `.tmp` gone; all 40 lines; Claude sibling +9.7 s); **0.8.2-docs-contradicted** as *primary* protocol (0.8.2: fallback after alt-screen read fails) |
| C154 | §4.11 | File-absent taxonomy: present = complete; absent + alive + `working` = still working; absent + alive + `idle`/`done` held = finished and wrote nothing (protocol violation); absent + gone = died before writing. | live | §8-confirmed as the recommended contract |
| C155 | §4.11 | The file protocol does not fix undelivered prompts (§4.10), the spawn race (§4.9), or a `blocked` agent. | live | §8-claimed (negative); follows from the other traps |
| C156 | §5.1 | Client detaches, server lives: nothing happens to the work; the PTY and its child keep running. | live; docs | §8-claimed; 0.8.2 README agrees ("detach, agents keep running") |
| C157 | §5.1 | Server stops: running processes are gone; herdr restores structure (workspaces, tabs, panes, layout, working directories), not process memory, and does not checkpoint Unix processes. | live | §8-claimed; **incident-2026-09-02 confirms**: server stop killed every pane child; layout restored; Claude resumed via session identity; grok came back as bare zsh |
| C158 | §5.1 | `herdr status` reports client and server halves and `compatible`; `compatible` is a protocol check; a client/server protocol split after an upgrade presents as everything hanging. | cli | cli-help-agrees; `herdr-status.json` shows compatible: yes on 0.7.5/17; cellar CHANGELOG 0.7.5 adds machine-readable `protocol_mismatch` |
| C159 | §5.2 | Session resume is the agent's, brokered by herdr via `agent_session`: the Claude integration pushes `agent_session_id` and `agent_session_path` at session boundaries and herdr hands them back on restore. | docs (hooks); live | §8-confirmed; incident confirms Claude resumed and grok did not |
| C160 | §5.2 | Closing a pane discards that identity; an agent without an integration cannot resume after a server restart because herdr never learned its session id. | live | §8-claimed; incident is a real grok-no-resume case after server bounce (not a clean pane-close) |
| C161 | §5.2 | If you write a reporter: ignore subagent events (`agent_id` present → exit 0), refuse `SubagentStop` (Claude recap revives an idle pane), fail silently on any error, and send a monotonic `seq` (`time.time_ns()`) or concurrent reports race. | docs (hooks) | §8-claimed from hook source; captured hook should be re-read for each rule before treating as exact |
| C162 | §5.3 | `herdr --session <name>` uses or creates a named persistent session; `session attach/list/stop/delete` manage them. | cli | cli-help-agrees |
| C163 | §5.3 | `herdr --remote <ssh-target>` attaches over SSH; agents run remotely and survive local disconnect. | cli; docs | cli-help-agrees the flag; unmeasured here (manual §8: remote server not measured) |
| C164 | §5.3 | `--handoff` is the `live_handoff` capability from the `ping` handshake. | cli; schema | ping.json has `live_handoff: true`; `herdr update --handoff` exists |
| C165 | §5.3 | `--no-session` runs monolithically and gives up everything in §5.1. | cli | cli to confirm the flag; live semantics unmeasured here |
| C166 | §5.4 | Config lives at `~/.config/herdr/config.toml` (`HERDR_CONFIG_PATH` overrides); socket `~/.config/herdr/herdr.sock`; logs `herdr.log` plus client/server logs; manifests under `~/.local/state/herdr/agent-detection/remote/*.toml` and `status.toml`. | docs (named files) | status.json socket path agrees; detection-status.toml exists; do not glob |
| C167 | §5.4 | `herdr config check` validates config.toml; `herdr server reload-config` reloads it in the running server without a restart. | cli | cli-help-agrees; reload-config is mutating — do not run to verify |
| C168 | §6 | Cheapest stuck-wait check is trap A: waiting on `idle` alone after the worker finished, with `get` = `done`; add `--until done`. | live | §8-confirmed; **CLAUDE.md-contradicted (load-bearing)** — CLAUDE.md's "one trap" is the withdrawn inverse |
| C169 | §6 | If `wait` returned while the pane still shows work, that is trap B; read the pane for `command still running` / `subagents still running` and wait on the report file. | live | §8-confirmed |
| C170 | §6 | `agent_not_found` means addressed by kind or pane not recognised; `agent_pane_busy` means new pane or occupied one (`process-info` tells them apart). | live | §8-confirmed (restates §1.2 and §4.9) |
| C171 | §6 | `pane process-info` is the ground truth beneath detection; if the agent is not in it, stop debugging state. | live | §8-claimed |
| C173 | §7 | The conceptual brief's "wait until done" returns at turn end (2026-09-01) but `done` is not "task finished" under background work, and `--until idle` alone is the hang. | live | §8-confirmed; **CLAUDE.md-contradicted** on the hang direction |
| C174 | §7 | There is no stop in a start/prompt/wait/read/stop lifecycle. | schema | schema-agrees (restates C036) |
| C175 | §7 | "Lifecycle integration gives higher-quality state" is false for Claude and Codex (identity only; state 100% screen-scraped) and holds for OpenCode. | docs | §8-confirmed (restates C035) |
| C176 | §7 | The brief guessed ~14 methods; the surface is 89, including `layout.*`, `plugin.*`, `worktree.*`. | schema | schema-agrees 89 |
| C177 | §7 | `blocked` is a per-agent priority-ranked rule, not a general heuristic. | docs (manifests) | §8-confirmed |
| C178 | §7 | Confirmed from the conceptual brief: orchestrator → herdr → PTY → CLI agent → repo layering; the two-scenario persistence model; treat the existing CLI as the canonical agent implementation. | docs | judgment/confirmation, not a measurement |
| C179 | §8 | 2026-08-17 rows: herdr 0.7.5 / protocol 17, live server, three Claude panes, read-only. 2026-09-01 rows: same binary, grok 1.0.13 (`5e9a58528b76`) manifest bundled 2026.07.16.2, claude 2.1.252 manifest remote 2026.08.29.1; probes in isolated workspace `w8P`, closed afterwards. | docs (manual §8) | provenance; not re-derived |
| C180 | §8 | Not measured: 0.8.0, a remote server, Codex as the spawned kind. | live | unmeasured (still true as of this extract; Homebrew stable is now 0.8.2) |
| C181 | §9 | 0.8.0: Homebrew is ahead of installed 0.7.5; re-derive method count and the `done` finding first after upgrading. | docs; live after upgrade | unmeasured on 0.8.x; brew-info now says stable 0.8.2; 0.8.2 skill already redefines `done` |
| C182 | §9 | `plugin.*` (11), `agent.view.*`, `pane.graphics.*` plus unlisted `graphics.stream`, `popup.close`, `client.window_title.*` are named only. | schema; live | schema-agrees they exist; unmeasured behaviour |
| C183 | §9 | `layout.export` / `apply` never round-tripped; highest-value unmeasured item for multi-agent work. | live | unmeasured |
| C184 | §9 | `done` origin: written at turn end with no rule and no `PaneAgentState` member; whether 0.8.0 splits "turn ended" from "task finished" is the row to re-derive. | live on 0.8.x; 0.8.2 docs | unmeasured on this binary's successor; **0.8.2 skill answers with a different split** (seen vs unseen idle), which is not the 0.7.5 get-vs-explain split |
| C185 | §9 | Post-`start` lost prompt: unreproduced (18/18 delivered); re-check on a cold first launch. | live | unmeasured / unreproduced |
| C186 | §9 | Codex spawn: split-race and turn-end rows were grok and claude only. | live | unmeasured |
| C187 | §9 | No-match behaviour (what a pane reports when no rule fires) is unmeasured and decides whether an unrecognised screen is safe to dispatch into. | live | unmeasured |
| C188 | §9 | Detection under load / small panes is unmeasured (small alt-screen panes are a measured *report* failure, §4.11, not a detection one). | live | unmeasured (detection); §8-confirmed (report failure) |

## CLAUDE.md Herdr-section claims (not in the manual)

These are what the owner wants moved into a skill. Verdicts are against the 2026-09-01 manual and 0.7.5 CLI, not against a new live run.

| ID | claim | where to verify | likely status |
|---|---|---|---|
| G001 | The manual is `~/harness/agent-harness/harness/global/reference/herdr-manual.md`; §0 operator card, §2 state detection, §4 wiring traps, §6 triage. | docs | true as a pointer |
| G002 | Read it before wiring anything on herdr, before waiting on an agent state, and before reading a stuck wait as a herdr failure; take every detail from there, never from herdr's name or shape. | docs | policy; agrees with the manual's own intro |
| G003 | Herdr is the terminal runtime this machine's agents run inside: it launches CLI coding agents in managed panes, detects which agent is in each, tracks its state, and exposes prompt/wait/read over a CLI and a Unix socket. | docs | true as a description; undersells the 89-method socket surface |
| G004 | A claude session here is normally already in a pane, and addresses itself from `HERDR_PANE_ID` and `HERDR_SOCKET_PATH`. | live (env) | agrees with manual §1.3 (also `HERDR_ENV`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`) |
| G005 | Never wait on `done`. It validates and nothing emits it, so the mistake is silent and blocks until timeout. | live; cli | **REFUTED by manual 2026-09-01 §4.1/§8 (withdrawn 2026-08-17 row). Load-bearing. CLI default wait already includes `done`.** |
| G006 | Wait on `idle`, or `--until idle --until blocked` for work that may stop for a human. | live | **REFUTED as the hang-avoidance recipe** (idle-alone hangs after successful work). `blocked` as human-facing is still right. |
| G007 | This is the one trap an unaided model hits by default; the rest are in §4. | docs | stale: the default trap on 0.7.5 is now omitting `done`, which is what G005/G006 instruct the model to do |
| G008 | Enumerate the contract, never assume it: `herdr api schema --output <path>` costs no model call, and the socket API is larger than the CLI. | schema; cli | agrees with manual §0/§3/§4.5 |
| G009 | Every constant in the manual is pinned to `herdr 0.7.5` / protocol 17, and protocol moves between point releases, so re-derive after an upgrade. | docs | agrees with manual intro and §9 |

## Skill-shape notes (for the orchestrator, not extra claims)

1. **Do not move CLAUDE.md's `done` paragraph into SKILL.md.** It is the withdrawn 2026-08-17 row and it inverts the 2026-09-01 hang.
2. On 0.7.5, the CLI default for `agent wait` already matches `idle, done, or blocked`. An explicit `--until idle --until blocked --until done` is redundant with the default but documents intent; `--until idle` alone is the hang.
3. 0.8.2 public docs do not confirm 2026-09-01 `done`; they redefine it (seen vs unseen). File-output primacy is also 0.7.5-local. Pin the skill to a herdr version or re-derive before copying either recipe.
4. Bare-leaf contract lookup (manual §0) is unsafe; 0.8.2 skill and incident-2026-09-02 agree: `--help` only.
5. `detection` as a CLI read source is no longer undocumented on this 0.7.5 binary (`--help` lists it). Drop that "undocumented" wording if the skill cites §4.6.
6. `agent start --kind` help lists 21 kinds, not the 10 the manual confirmed live. Treat the help enum as the allow-list; keep `aider` rejected.
7. License: Homebrew formula Apache-2.0; upstream README AGPL-3.0 dual-license. Do not put "Apache-2.0" in a skill without saying "Homebrew formula".

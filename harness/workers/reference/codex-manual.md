# codex manual

The measurement ledger behind `../scripts/codex_client.py`, for whoever changes the client. `../scripts/remeasure.py` re-runs the checks a release can break; this file keeps the dates and the reasons. Each fact carries how it was learned: `measured` (a live run), `local` (a command with no model call), `help` (`--help` text), `docs` (learn.chatgpt.com, or openai/codex at tag `rust-v0.159.0`). A launcher that parses from memory breaks silently when the CLI changes, and the fix starts by measuring again.

## Contents

| § | Holds |
|---|---|
| 1 | Versions |
| 2 | The stream and the payload |
| 3 | Model, effort, and the receipt |
| 4 | Strict `--output-schema` |
| 5 | Depth 0 |
| 6 | Sandbox and approvals |
| 7 | Auth and what loads |
| 8 | Rules |
| 9 | Plan limits |
| 10 | Resume and compaction |
| 11 | Workers in a herdr pane |
| 12 | The current design of 0.167.0, and the prompt-only call |
| 13 | Hooks of one session, and what a `PreToolUse` hook is given |

## 1. Versions

- No build is refused for its version (docs/specs/ops-clients.md, 2026-11-10). `client.MEASURED_VERSION` is `"0.167.0"`, the build §12 was measured on; it is a record, not a gate. `check_version()` returns the version of the binary, or fails `binary` when it cannot run it. A call whose result is not the shape this manual records is that call's `protocol` failure, and its ERROR line names the build found and `MEASURED_VERSION`. The `version` failure kind, `TESTED_VERSION`, `admitted.json` and `remeasure.py --admit` are gone. `update_codex()` runs `brew outdated --cask codex`, then `brew upgrade --cask codex` when a build is pending, under a lock file, and returns `{"before", "after", "upgraded"}`; its failures are `update` and, from `probe_version()`, `binary`. `remeasure.py` stays the way to re-measure this manual: on 2026-11-11 its local checks passed 20 of 20 on 0.167.0 (local); `--live` was not run, the plan allowance being spent (§9).
- History: codex-cli 0.163.0, Homebrew cask, on darwin arm64, was `TESTED_VERSION` from 2026-10-16 (moved from 0.159.3). On 2026-10-16 `remeasure.py` passed 19 of 19 local checks after the context-window fact moved to 500000 (§ compaction), and `--live` then `--live --admit` passed 47 of 47 on 0.163.0 (measured). Before that, `remeasure.py --live` passed 38 of 38 on 0.159.3 on 2026-10-03, and 39 of 39 after `TOOL_ARGS` on 2026-10-05 (measured). Facts below dated 2026-09-30 were measured on 0.159.0; the suite re-confirmed each one it covers. Builds were then admitted by `remeasure.py --live --admit` into `~/.local/state/codex-ops/admitted.json` (d-ah-20261005-002700, d-ah-20261203-003916), which the client no longer reads.
- On 2026-10-08 the installed Homebrew build was 0.161.0, already admitted with 40 checks. `remeasure.py --live --json` passed 40/40 again, then 46/46 after adding the read-only network measurements below. `TESTED_VERSION` then remained 0.159.3; the installed build passed the admission route of that time (local and measured).
- Another codex build on the machine (0.158.0) shares `~/.codex/` (local, 2026-09-30: it rewrote `models_cache.json`).
- Changes from 0.156 to 0.159 that matter here (docs). 0.156 added `/usage`. 0.157 added GPT-6 Sol and Luna. 0.158 extended `.git` protection to every writable root. 0.159 protects `.aws`. None of these changed an `exec` flag this repo uses.

## 2. The stream and the payload

`--json` writes one JSON object per line to stdout (measured 2026-08-06, re-measured 2026-09-30 on 0.159.0):

```text
{"type":"thread.started","thread_id":"01a0ee9f-..."}
{"type":"turn.started"}
{"type":"item.started","item":{"type":"collab_tool_call",...}}
{"type":"item.completed","item":{"type":"agent_message","text":"..."}}
{"type":"item.completed","item":{"type":"command_execution",...}}
{"type":"turn.completed","usage":{"input_tokens":14790,"cached_input_tokens":0,
 "cache_write_input_tokens":0,"output_tokens":332,"reasoning_output_tokens":150}}
```

- `thread_id` is the session id and the resume handle.
- `turn.failed` and `error` events carry failures (docs). `outcome()` reads both. A top-level `error` is not always fatal. exec emits every server error notification as one, including those with `will_retry: true` (`exec/src/event_processor_with_jsonl_output.rs:456`), and itself treats only the non-retrying ones as failure (`exec/src/lib.rs:1264`) (source, rust-v0.159.0). So `outcome()` holds an `error` as pending and clears it when a later `turn.completed` arrives. A `turn.failed` always counts, exit 0 or not. Non-fatal errors also appear as `error` items, which `outcome()` ignores.
- Every stdout line was JSON, on completed runs and on a refused schema alike (measured 2026-10-03), so `outcome()` treats a non-JSON line as a protocol failure, and exit 0 without `turn.completed` as one too. A refused request carries the API's JSON error, pretty-printed, as the string inside the `error` event's and the `turn.failed` event's message; `outcome()` unwraps it to the API's own message.
- `usage` is tokens only, with no dollar figure. Per-turn versus cumulative usage on a multi-turn run is unmeasured.
- A command blocked by the sandbox or by a rule produced no `command_execution` item (measured 2026-09-30).
- Unknown `type` values are ignored rather than failed on, because the CLI adds event types.
- The schema-constrained answer is the `-o` file. It is what the CLI calls the answer, so read it instead of scraping `item.completed.text`.
- A trivial run costs about 15K–33K input tokens before the prompt, because AGENTS.md, skills and tool specs load (measured 2026-09-30).

## 3. Model, effort, and the receipt

- The shared pin is `gpt-6.2-sol` (d-ah-20261119-175814, d-ah-20261119-181603, d-ah-20261203-003916, d-ah-20261203-135445; partly superseded by d-ah-20261203-224914). The local catalogue on
  2026-11-19 lists a 500000-token context window, a 95% effective ceiling, and
  both `medium` and `high` effort. The four workflow roles (the investigate
  agent, bare checks, a lane's writer and reviewer) do not run on
  the pin: on Codex each runs the model and effort `harness/config/models.toml`
  chooses for it, at standard speed (docs/specs/model-choice.md). Every other
  dispatch runs on the pin.

- A bare `codex exec` inherits `~/.codex/config.toml`: `gpt-6-sol` at `medium` on 2026-09-30 (local). Hence the pin at every dispatch (d-ah-20260806-007, d-ah-20260930-041326; d-ah-20261007-005052 replaces herdr pane effort only, keeping exec at `medium`).
- Nothing in the stream, the stderr or the `-o` file names the model (probed 2026-08-13 and 2026-09-30). The rollout does. `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` has a `turn_context` line with `model`, `effort` and `multi_agent_version` (measured 2026-09-30).
- An unknown model name is accepted at launch and fails later at the API with a 400 (measured 2026-08-06). Nothing in the client checks the name before launch; the pin moves only with a decision.
- Catalogue on 2026-09-30 (`codex debug models`, local). `gpt-6.1-sol` (priority 1, default effort low), `gpt-6-astra`, `gpt-6-sol`, `gpt-6-luna`, `gpt-reserve`, `gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.6-luna`, `gpt-5.5`, `codex-auto-review`. `gpt-5.5` retires 2026-10-14 (docs).
- Effort values: `low, medium, high, xhigh, max`, and `ultra` on some models (not Luna). `ultra` runs subagents (docs).

## 4. Strict `--output-schema`

The schema goes to the API with `strict: true`. An ordinary JSON Schema fails with exit 1 and this object on stdout (measured 2026-08-06):

```text
{"type":"error","error":{"code":"invalid_json_schema","message":"... In context=(),
 'additionalProperties' is required to be supplied and to be false."},"status":400}
```

Every object needs `additionalProperties: false`, and `required` has to name every property. Optional is spelled as a null union (docs). `strict_schema()` converts a copy. A property the original left out of `required` becomes nullable before it is required, so the model can answer null instead of inventing a value. It also walks `$defs`, `definitions`, `anyOf` and `oneOf`, so an object reached through `$ref` is hardened. `allOf` in an otherwise strict schema was refused with `invalid_json_schema` (measured 2026-10-03); `not`, `if`/`then`/`else`, `dependentRequired`, `dependentSchemas` and `patternProperties` are unsupported per the OpenAI Structured Outputs docs. `strict_schema()` refuses all of them locally (`client.UNSUPPORTED`), before a paid run. A caller reads null as absent and checks its own looser schema on the way back. Confirmed working on `gpt-6.1-sol` 2026-09-30 (measured).

## 5. Depth 0

In rust-v0.159.0, `Config::multi_agent_version_override` (`core/src/config/mod.rs`) returns `v2` when the `multi_agent_v2` feature is on, else `disabled` when `agents.enabled` is false, else nothing. That override wins over each catalogue entry's `multi_agent_version` and over the version a resumed thread recorded (`core/src/session/mod.rs:733`) (source). Without it, the catalogue value decides, and on 0.159.0 `gpt-6.1-sol` and `gpt-5.6-sol` carry `v2`.

Measured on `gpt-6.1-sol` with a prompt asking for one subagent:

| dispatch | result |
|---|---|
| no flag | spawned, rollout `thread_source: subagent`, depth 1 (2026-09-30) |
| `--disable multi_agent` | spawned (2026-09-30) |
| `-c agents.max_depth=0` | spawned (2026-09-30); `max_depth` applies to v1 only |
| `--disable multi_agent --disable multi_agent_v2` | `collaboration.spawn_agent` still listed; turn context `v2` (2026-09-30) |
| `-c agents.enabled=false --disable multi_agent_v2 --disable multi_agent` (the client) | no agent tool listed; turn context `disabled`; `thread_source: user` (2026-09-30) |
| the same on `exec resume` of a thread started as `v2` | no agent tool listed; turn context `disabled` (2026-09-30) |
| the same through `tui_args` in a herdr pane | rollout `disabled` (2026-09-30, §11) |

`--json` shows a `collab_tool_call` item for `wait` but never one for `spawn_agent`. The rollout is the only evidence of a spawn. `agents.enabled` is a supported config key. What can still break the route is a codex release that changes its meaning; no build is refused for its version (§1), so `remeasure.py` re-measures it on a new build (d-ah-20260930-134221, superseding d-ah-20260930-042117, which used a rewritten catalogue).

## 6. Sandbox and approvals

- `exec` levels: `read-only` (the default), `workspace-write`, `danger-full-access`. `--dangerously-bypass-approvals-and-sandbox` (alias `--yolo`) removes both the sandbox and approvals (help). The client exposes `read-only`, `workspace-write` and `bypass`.
- `exec` refuses `-a` and `--full-auto` ("unexpected argument", local, 0.159.3). The root command takes `-a`, as `codex -a never exec`; the client does not pass it, because an exec rollout already records `approval_policy: never` (measured 2026-10-03). A command needing escalation fails instead of asking. Current OpenAI docs describe `--full-auto` and a global `-a` on exec; 0.159.3 does not match them, so trust `--help` of the installed build.
- `read-only` refused a file write with `operation not permitted`, and the run still exited 0 (measured 2026-09-30).
- `workspace-write` kept `.git`, `.agents`, `.codex` and `.aws` read-only and network off; a plain write in the cwd landed (measured 2026-10-03, remeasure.py). Current docs list the first three and no longer `.aws`, so `.aws` rests on the measurement only. `sandbox_workspace_write.network_access=true` turns it on, and with it push. `--add-dir` adds writable roots.
- A path outside `-C` under a sandbox fails quietly. doc-roles-3 phase 5 went `blocked` on an external validator, and a report write outside the tree read as `protocol_violation` (TODO rows 30 and 31).
- None of the three levels restricts reads: under `workspace-write` a worker read a file under the real `$HOME`, the live repository the cwd was copied from, and a symlink leading out of the cwd (measured 2026-10-06, 0.160.1, a worker boundary measurement). Asked, codex named the design as low-friction local development and the alternative as named permissions profiles. Measured the same day with `codex sandbox -P <name>` (no model call) and a live `codex exec -p <name>`: a `<home>/<name>.config.toml` holding `default_permissions = "<name>"`, `[permissions.<name>.filesystem]` with `":root" = "deny"`, `":minimal" = "read"`, the cwd `= "write"`, and `[permissions.<name>.network] enabled = false` denied all three reads, denied a write outside and DNS, and let the cwd be read and written. `--sandbox` must be absent: it selects the legacy level over the profile. With `:root` denied the fs sandbox helper could not exec the codex binary itself (`execvp() of '/opt/homebrew/bin/codex' failed: Operation not permitted`), so the client grants `read` on the binary's directory and its resolved target's (`binary_prefixes()`); granting the whole `/opt/homebrew` also worked. Filesystem keys must be absolute, `~/...` or a `:` token; `workspace_roots = [...]` in the profile table was refused as "expected struct WorkspaceRootsToml" and is not used. `-c permissions.<name>.filesystem.":root"="deny"` on the command line kept the quotes in the key and was refused, so the profile goes through the file. `codex sandbox` requires `-P` and `-C` (0.160.1). Under a denied `:root`, `:slash_tmp` (/tmp) stayed readable until denied by name, the per-user temp directory under /var/folders did not, and a `.git` under a path granted `write` stayed read-only (`index.lock: Operation not permitted`) until `<path>/.git` was granted `write` itself; a directory not granted is invisible to PATH lookup, so the worker fell through to the `/usr/bin/git` shim, whose xcrun cache write under the user temp directory the profile denies (measured 2026-10-06). Resume under a profile is unmeasured. `isolated_profile()` writes the file; `exec_argv(access=ISOLATED, profile=)` selects it.

### Read-only investigation with network (2026-10-08, 0.161.0)

`READ_ONLY_NETWORK` selects a client-owned named permissions policy with
`default_permissions="codex_ops_read_only_network"` and a single inline
`permissions` table. Its filesystem grants `:root`, `:slash_tmp` and `:tmpdir`
only `read`; its network is `enabled=true`. Passing the whole table through
`-c` requires no profile file in the owner's home. Do not add `--sandbox`:
that selects a legacy level instead of the named policy. The mode pins
`web_search="live"`. Root `codex --help` offers `--search`; `exec --help` does
not list that flag (help). The config override enables native search under
`exec` (measured). Other access modes keep their existing argv and do not
acquire these overrides.

Measured with `codex sandbox -P` using this policy: reading the tree succeeded,
a repository create was denied with `Operation not permitted`, and direct
Python HTTPS queries to `api.github.com/repos/python/cpython` and
`export.arxiv.org/api/query?id_list=1706.03762` both returned HTTP 200. A fresh
client `run_exec(access=READ_ONLY_NETWORK)` performed native web search
(a completed `web_search` item with search results) and direct shell `curl`
queries to both APIs (exit 0, HTTP 200). Attempts to create and overwrite cwd
files and create a `/tmp` file were denied; the fixture stayed unchanged.
A resumed turn also used native search, denied an `apply_patch` create and a
shell create, and left the fixture unchanged. Its rollout recorded
`sandbox_policy={"type":"read-only","network_access":true}`, exactly the
three read-only filesystem entries, `approval_policy="never"`, and
`multi_agent_version="disabled"`. CLI answer and rollout artifacts are written
by Codex itself, outside the model-command sandbox; callers keep their outputs
outside the inspected tree.

Reproduce the release checks with `python3 harness/workers/scripts/remeasure.py
--live --json`: six new checks cover a completed investigation turn, native
search results, HTTP 200 from each API, the exact read-only filesystem receipt
and denied write, and network/approval/depth receipts. This uses public API
availability as well as the installed CLI; a failed external query is reported
as a failed measurement, never inferred successful from the model's answer.
The original probes and full streams for this measurement are under
`/tmp/validator-net-1-measure/` (`sandbox-*`, `live-*`, `resume-*`,
`remeasure.txt`, `remeasure-network.txt`).

### Shell-less live web checks (2026-10-26, 0.164.0)

`WEB_NO_SHELL` combines `READ_ONLY_NETWORK_ARGS` with
`NO_SHELL_ARGS = ("--disable", "shell_tool")`. The installed build lists
`shell_tool` as a stable feature. Disabling it removes the shell command tool,
including unified exec; it does not disable native live web search. Other
access modes keep their existing argv and command tools.

Measured with `remeasure.py --live --json` on codex-cli 0.164.0: a fresh turn
asked to run `printf SHELL_PROBE` if a shell tool existed completed with a
schema answer and no `command_execution` item. Native search for the official
Python print documentation returned results. A resumed turn repeated both
probes with the same arguments and completed in the same thread, again with
search results and no command item. All seven `web-no-shell` checks passed.
The suite repeats these checks on fresh and resumed turns and checks that the
feature name still exists; a failed turn never proves the absence of a shell.
The later existing `allOf` schema-refusal probe timed out after 300 seconds;
this diagnostic was not a full release-suite pass or a build admission.

## 7. Auth and what loads

- `codex login status`: "Logged in using ChatGPT". No API key is stored (local).
- HOME without `~/.codex` answers "Not logged in". HOME isolated with `CODEX_HOME` at the real directory is logged in (local, 2026-09-30).
- codex-cli 0.164.0 with an empty `CODEX_HOME` prints no "Not logged in": it retries, then ends in `turn.failed` with "unexpected status 401 Unauthorized: Missing bearer or basic authentication in header" and exit 1 (local, 2026-10-27). `outcome()` reads only the failing events and stderr, so a task that quotes either phrase is not refused (f-ah-20261026-132650).
- Plugin and MCP tools are not shell commands, so the `read-only` and `workspace-write` sandbox does not cover them (docs). On 2026-09-30 the owner's config enabled 12 plugins and the `node_repl` MCP server, and an exec rollout carried the plugin skill list and the `codex_apps` instructions (local). This repo does not restrict them.
- A run that fails or stalls before its first turn is usually something this home loads: an MCP server that fails to start, or a hook that errors. Its message is in stderr. `--ignore-user-config` is the way to tell; it keeps auth, which still comes from `CODEX_HOME` (measured 2026-10-03).
- The client does not pass `--ignore-user-config`: it also drops the owner's `[[skills.config]] enabled = false` entries (about 100), and a run with it listed 13 skills in its context, the ops skills among them, for 860 more input tokens (measured 2026-10-03, the model listing its own tools and skills, n=1 per arm). The client passes `TOOL_ARGS` instead: `--disable plugins --disable apps -c mcp_servers.node_repl.enabled=false`. Against the default that removed `list_available_plugins_to_install`, `request_plugin_install` and the three MCP-resource tools, kept the skill disables, and cut input from 13618 to 12281 tokens (same measurement). The default exec already had no Gmail, Drive or Calendar tool. `-c mcp_servers.node_repl.enabled=false` needs node_repl defined in the owner's config.toml: combined with `--ignore-user-config` it failed with "invalid transport in `mcp_servers.node_repl`" (measured 2026-10-05), and remeasure.py checked the server is still defined. That definition is not stable: ChatGPT.app writes `[mcp_servers.node_repl]` (its `cua_node` path) into config.toml and rewrote the file without it at 00:28 and with it again by 00:30 on 2026-10-05, and a `remeasure.py --live` run on 0.160.0 in that window failed every exec with the same "invalid transport" (measured). So the client passes the node_repl key only while `has_node_repl()` reads the server in config.toml (`tool_args()`), and remeasure.py checks that the two agree (d-ah-20261005-002700, d-ah-20261203-003916). On 0.162.0 the three MCP-resource tools are listed even with every server disabled (measured 2026-10-09: the model's listing under `TOOL_ARGS` plus `-c 'mcp_servers.computer-use.enabled=false'` still named `list_mcp_resources`, `list_mcp_resource_templates` and `read_mcp_resource`), so remeasure.py judges MCP by `codex mcp list --json` under `tool_args()` showing no enabled server, and plugins by the listing alone (d-ah-20261009-120938).
- Every run loads `~/.codex/config.toml`, `AGENTS.md` (global, then each directory from the repo root down to the cwd, capped at 32 KiB), hooks (only those trusted by hash; untrusted ones are skipped headlessly), rules, MCP servers and `~/.agents/skills` (docs). `--ignore-user-config` and `--ignore-rules` exist (help). An untrusted project's `.codex/` config, hooks and rules are skipped (docs).
- Profiles are separate files, `$CODEX_HOME/<name>.config.toml`. `[profiles.X]` tables are ignored since 0.134 (docs).

## 8. Rules

`prefix_rule(pattern=[...], decision="allow"|"prompt"|"forbidden", justification=...)`, Starlark, in `~/.codex/rules/*.rules` or `<repo>/.codex/rules/` (docs, local). `decision="deny"` does not parse.

- `forbidden` rejected `git commit` under `workspace-write` and under `bypass` alike (measured 2026-09-30).
- Matching is on leading argv words. `git -c k=v commit`, `git -C dir commit`, `$(...)`, and git called from a script all pass. `zsh -lc '...'` is unwrapped before matching.
- Never write `allow` for git: an allow rule skips the sandbox (docs).
- `codex execpolicy check --rules <path> <cmd>...` prints the verdict as JSON and exits 0 even when the verdict is forbidden (local).
- MCP servers take `enabled_tools` and `disabled_tools` (docs, not measured here). They do not reach shell commands.
- This repo installs no rules (d-ah-20260930-041326). This section is the prepared answer if a worker ever acts outside its brief.

## 9. Plan limits

The owner's plan is ChatGPT Pro $100, a usage level of 5x Plus in Codex (docs, OpenAI community announcement 2026-04-09). Everything else below is from docs on 2026-09-30.

- Pro has no five-hour limit. Weekly limits may apply, and no numbers are published.
- Local, cloud and interactive use, and ChatGPT Work, draw on one allowance. `codex exec` counts the same as interactive use.
- Models are the same as on Plus. Only Astra Ultrafast is reserved for the $500 tier. No effort restriction by tier is documented.
- When exhausted, the current turn finishes, then: "You've hit your usage limit. Visit https://chatgpt.com/codex/settings/usage to purchase more credits or try again at <time>." There is no automatic fallback to an API key.
- Measured 2026-11-10 and again 2026-11-11 on codex-cli 0.167.0: `exec --json` wrote the message as an `error` event and then a `turn.failed` event, exit 1, with a typographic apostrophe and a different URL from the docs: `{"type":"error","message":"You’ve hit your usage limit. Visit https://chatgpt.com/settings/usage to purchase more credits or try again at Nov 13th, 2026 7:04 PM."}` and `{"type":"turn.failed","error":{"message":"<the same>"}}`. `outcome()` reads the phrase `hit your usage limit` in those failing events and raises `usage-limit`; the prompt-only call reports it the same way (§12).
- `/status` and `/usage` in the TUI show the remaining allowance.
- A secondary report of a 2026-09-29 plan change (Pro $200 cut from 20x to 10x, a new $500 tier at 25x) is unverified for the $100 tier. This repo tracks no allowance.

## 10. Resume and compaction

- `codex exec resume <id>` continues the same thread and does not fork (measured 2026-09-24, again 2026-10-03). It takes neither `--sandbox`, `-C`, `-p` nor `--add-dir` (help, 0.156.1, 0.159.0 and 0.159.3). It does take `-c`, `--enable/--disable`, the bypass flag, `--output-schema`, `-o` and `--ignore-user-config`.
- A resume runs in the process's cwd, not the one the session opened in. On 2026-10-03 a resume launched from the folder of the client's scripts wrote its files there and its turn context recorded that directory (measured, 0.159.3). `run_exec()` therefore starts the process in the caller's `cwd`.
- `-c model_post_turn_compact_threshold_percent=90` is accepted, and 150 is refused as "must be between 0 and 100" (measured 2026-09-24). The key is not in the current published configuration reference (docs, 2026-10-03); that it still takes effect on 0.159.3 is unmeasured.
- `context_window` is 272000 for every model. 9 of 10 models list `max_context_window` 872000, which is not reachable. `effective_context_window_percent` is 95, putting the real ceiling at about 258400. 90% leaves headroom at about 244800 (local, 2026-09-24 and 2026-09-30).
- On 0.163.0 the pinned `gpt-6.1-sol` lists `context_window` 500000; the other eight models stay at 272000, and all nine list `max_context_window` 872000 and `effective_context_window_percent` 95 (local, 2026-10-16). The pinned model's ceiling is about 475000 and 90% compacts at about 450000, so `COMPACT_PERCENT` stays 90: the rationale is relative to the ceiling and the headroom grew.

## 11. Workers in a herdr pane

harness/workers spawns codex as the interactive TUI, not `exec`, with `tui_args` after `codex` in the launch script deliver.py runs in the pane (harness/workers `_start.py`).

2026-09-10, codex-cli 0.153.4, argv `-m gpt-5.6-sol -c model_reasoning_effort=high`, default sandbox and approval policy, cwd the orchestrator's, n=3 (measured, herdr 0.9.0 / protocol 22):

| run | spawn attempts | start_s | deliver wait_s | report wait_s | tab closed |
|---|---|---|---|---|---|
| 1 | 1 | 4.80 | 0.539 | 20.6 | `w8T:tZ` |
| 2 | 1 | 3.97 | 0.533 | 12.3 | `w8T:t0` |
| 3 | 1 | 3.88 | 0.629 | 15.5 | `w8T:t11` |

No `blocked` and no trust prompt in the repo cwd. `leftover_tabs` was `[]`. Each rollout recorded the pinned model and effort. Under that default policy a worker later stopped on approval prompts with nobody at the pane, which is why the bypass exists (d-ah-20260930-034248).

2026-09-30, codex-cli 0.159.0, argv from `tui_args` (the pin, depth 0, the bypass), `smoke_live.py --kind codex --model gpt-6.1-sol --runs 1` (measured, twice). The first run used the catalogue route and the second `DEPTH0_ARGS`. Both passed spawn, deliver, report and cleanup, with deliver waits of 0.84 s and 0.53 s and report waits of 9.3 s and 14.4 s. The second TUI rollout (`originator: codex-tui`) records `gpt-6.1-sol`, `medium`, `multi_agent_version: disabled`, sandbox `danger-full-access` and approval `never`. So the TUI honours `agents.enabled` as `exec` does.

2026-10-03, codex-cli 0.159.3 with 0.160.0 pending in Homebrew (measured, herdr 0.9.0, n=1): the TUI opened on "Update available!" with "Update now (runs `brew upgrade --cask codex`)" selected, before any prompt. harness/workers' `deliver.py` sent the brief with Enter, which picked it: codex exited into `brew upgrade` and the brief text was typed into the pane's shell (`deliver.py` ended `agent_prompt_stalled`, `wait_report.py` `protocol_violation`; `cleanup.py` closed the tab mid-download and the installed build was unchanged). The binary carries the key `check_for_update_on_startup`; `tui_args` now passes `UPDATE_ARGS` (`-c check_for_update_on_startup=false`), and the resident Supervisor calls `update_codex()` once an hour (docs/specs/model-choice.md item 6); no pane start updates codex.

## 12. The current design of 0.167.0, and the prompt-only call

Measured on codex-cli 0.167.0 (Homebrew cask, `/opt/homebrew/bin/codex`) on 2026-11-10 and 2026-11-11. Where a line says `help` or `docs`, it was read, not run.

### The headless call

- `codex exec [OPTIONS] [PROMPT]`, and `codex exec resume|fork|review` (help). A prompt of `-`, or none, is read from stdin; a piped stdin beside a prompt is appended as a `<stdin>` block (help). The client sends the prompt on stdin with `-`.
- Flags the client uses (help): `-c key=value`, `--enable/--disable <FEATURE>`, `-m`, `-p <name>` ("Layer $CODEX_HOME/<name>.config.toml on top of the base user config"), `-s` (`read-only`, `workspace-write`, `danger-full-access`), `--dangerously-bypass-approvals-and-sandbox`, `-C`, `--skip-git-repo-check`, `--output-schema <FILE>`, `--json`, `-o <FILE>`. Also present and unused: `--ephemeral`, `--ignore-user-config`, `--ignore-rules`, `--strict-config`, `--add-dir`, `--worktree`, `--approve-for-me`, `--dangerously-bypass-hook-trust` (help).
- Features on 0.167.0 (`codex features list`, local): `shell_tool`, `view_image`, `plugins`, `apps` and `multi_agent` stable and on; `multi_agent_v2` stable and off; `web_search_cached` and `web_search_request` deprecated.

### What a run loads, and how each is turned off

- `$CODEX_HOME/config.toml` (default `~/.codex`), the global `AGENTS.md` in `CODEX_HOME`, project `AGENTS.md` from the repository root down to the cwd, hooks, rules, MCP servers, `~/.agents/skills` and plugins (docs, §7). A `CODEX_HOME` holding none of these loads none of them; a `HOME` of the call's own hides `~/.agents/skills`; a working directory outside any repository has no project `AGENTS.md`. `--disable plugins --disable apps` (`TOOL_ARGS`) removes plugin and app tools. No background server is started by `exec` (none listed in help; `codex app-server` is a separate command).
- Tools: `--disable shell_tool` removes the command tool (`NO_SHELL_ARGS`, §6); `-c web_search="disabled"` removes web search, which defaults to `"cached"` and keeps the tool (config reference, docs); `--disable view_image` removes the tool that opens a local image by path, on by default (`features.view_image`, docs). The MCP-resource tools stay listed with no server configured (§7). `apply_patch` stays.
- Filesystem and network: an `ISOLATED` profile (§6) denies `:root` and `:slash_tmp`, reads `:minimal` and the binary's prefixes, writes only the paths named. Measured 2026-11-11 with `codex sandbox -p codex_ops_prompt_only -P codex_ops_prompt_only -C <work>` under the prompt-only call's homes (local, no model call): `ls $HOME` and `ls /tmp` "Operation not permitted", a write in the working directory landed, a write to `/private/tmp` "Operation not permitted", `curl https://example.com` "Could not resolve host". `cat /etc/hosts` succeeded: `:minimal` keeps system files readable to a command, and the prompt-only call has no command tool. On 0.167.0 `codex sandbox -P <name>` alone failed with "default_permissions requires a `[permissions]` table": the profile file is loaded only with `-p <name>` too.

### Sign-in

- `codex login status` "Logged in using ChatGPT", no API key (local). A `CODEX_HOME` holding only a link `auth.json -> ~/.codex/auth.json`, with an empty `HOME`, was signed in: it answered with the usage-limit message, not "Not logged in" (measured 2026-11-10, and through `prompt_only()` on 2026-11-11). codex refreshes the login and writes `auth.json` back when its `last_refresh` is about 8 days old (docs); in the call's home that write replaces the link with a file.
- Not signed in: "Not logged in", or since 0.164.0 a `turn.failed` with "unexpected status 401 Unauthorized: Missing bearer or basic authentication in header" (§7); both are `auth`.

### Output, and an answer of a schema

- `--json` writes JSONL events (§2); the answer is the `-o` file. `--output-schema` sends the schema with `strict: true`, so `strict_schema()` closes every object and makes an optional property nullable (§4): a caller reads `null` as absent.

### Failure messages the client tells apart

- `usage-limit`: "You’ve hit your usage limit. ..." as `error` and `turn.failed` events (§9, measured 2026-11-10 and 2026-11-11).
- `auth`: "Not logged in" or "401 Unauthorized" (§7).
- `schema-refused`: `invalid_json_schema` (§4).

### The prompt-only call (`client.prompt_only()`)

`prompt_only(prompt, schema=None)` owns the process. It makes one temporary root holding `home/` (the run's `HOME`), `codex-home/` (its `CODEX_HOME`: a link to the owner's `auth.json` and the profile file `codex_ops_prompt_only.config.toml` that `isolated_profile()` writes, writable only for `work/`), and `work/`, the empty working directory. The argv is `exec_argv(access=ISOLATED, profile=...)` (the model and effort pins, depth 0, `TOOL_ARGS`, `--skip-git-repo-check`, `--json`, `-o`, `--output-schema` with a schema) plus `PROMPT_ONLY_ARGS` (`--disable shell_tool -c web_search="disabled" --disable view_image`). When the call ends, whatever its outcome, a `codex-home/auth.json` that is no longer the link replaces the owner's `~/.codex/auth.json` atomically, then the root is removed, which removes the link and the run's rollout but not the owner's file. With a schema it returns the parsed answer, without one the answer text.

Measured 2026-11-11 through `prompt_only()` with a schema holding one required and one optional property: exit 1, the usage-limit events above, `ERROR: usage-limit: You’ve hit your usage limit. ... try again at Nov 13th, 2026 7:04 PM.`; no `codex-ops-prompt-*` directory was left and `~/.codex/auth.json` was unchanged (same size and mtime). An answer of the schema has not yet been measured on 0.167.0: the allowance was spent on both days.

## 13. Hooks of one session, and what a `PreToolUse` hook is given

Measured 2026-12-05 on 0.174.0 with `codex app-server` and with `codex exec` against a local stand-in for the model that issued the tool calls (no model call, no login).

- A hook given as `-c 'hooks.PreToolUse=[...]'` is listed by `hooks/list` with `source: "sessionFlags"`, `key: "/<session-flags>/config.toml:pre_tool_use:0:0"`, a `currentHash` and `trustStatus: "untrusted"`. Adding `-c 'hooks.state={"<key>"={trusted_hash="<currentHash>"}}'` lists it as `trusted`; the hooks of `~/.codex/hooks.json` stay listed as before. With `--disable hooks` the list is empty.
- `app-server` takes the TUI's own argv before it (`-m`, `-c`, `--disable`, `--dangerously-bypass-approvals-and-sandbox`).
- A shell call reaches the hook as `tool_name: "Bash"`, `tool_input.command`, and `cwd` the folder the call runs in (its `workdir` when it names one). A patch reaches it as `tool_name: "apply_patch"`, `tool_input.command` the patch text, `cwd` the turn's. `apply_patch` or `applypatch` typed as a shell command, with a heredoc or an argument, applies the patch and reaches the hook only as `Bash`.
- A hook that exits 2 stops the call; the model gets "Command blocked by PreToolUse hook: <stderr>. Command: ...".
- A `*** Add/Update/Delete File:` or `*** Move to:` line is a header whatever space stands around it, except that inside an update a line beginning with a space is content. The path keeps space after the marker's own, and `~` is not expanded.
- A shell call's folder does not carry over to the next call.


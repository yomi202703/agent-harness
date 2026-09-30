# codex-ops design (2026-09-30)

One place for what this repo knows about calling the OpenAI Codex CLI, on the pattern already used twice: `grok-ops` for the knowledge an LLM reads before calling a vendor CLI, and `chatgpt-app/scripts/client.py` for the code several skills share through a relative symlink and a `requires` edge (d-ah-20260930-020741). Settled with the owner in conversation on 2026-09-30, without a grill ledger.

## Why

Codex facts live in five call sites and four prose locations, and they have drifted:

- Model pinned to `gpt-5.6-sol` in `seats/scripts/runtimes.py:120`, `exsource/scripts/dispatch.py:26`, `grill/scripts/regen.py:72` and `:591`; herdr-ops takes the caller's model. The catalogue's priority-1 model is now `gpt-6.1-sol`, `~/.codex/config.toml` says `gpt-6-sol`.
- Effort is `medium` in seats and regen, `high` in exsource and herdr-ops. No decision moved the latter two. `regen.py:72-73` holds dead `high` constants beside the live `medium` Engine row.
- Measured facts (`strict_schema`, resume refusing `--sandbox`/`-C`, the compaction key, context window) sit only in `seats/scripts/codex.py` comments, the `runtimes.py` note and `seats/reference/codex-json.md`, measured on 0.156.1 or earlier. The installed CLI is 0.159.0.
- Docs claim containment codex does not have: `grill-exec/SKILL.md:60` (TODO row 29), `exsource/SKILL.md:13,19`, the `regen.py` docstring, herdr contract section 9. They claim "codex has no subagent primitive", false on 0.159.0 where `multi_agent` is stable and on.
- `exsource/scripts/dispatch.py` runs codex under a temporary HOME holding only `~/.grok`, which very likely hides `~/.codex/auth.json`. Unmeasured; no positive test covers that path.

Raw research, 2026-09-30: scratchpad `codex-local.md` (local measurement, four live runs), `codex-repo.md` (call-site and decision inventory), `codex-web.md` (official docs at learn.chatgpt.com, openai/codex at `rust-v0.159.0`).

## Owner rulings

- Model: every codex dispatch pins `gpt-6.1-sol`. The second sanctioned pair of d-ah-20260806-007 (`gpt-5.6-luna` at `max`) is retired with the old model.
- Effort: `medium` at every codex dispatch. seats, exsource, grill regen and herdr-ops alike. chatgpt-app keeps `max` (極高); it is a different product path and this skill does not touch it.
- herdr codex workers stay on `--dangerously-bypass-approvals-and-sandbox` (d-ah-20260930-034248 stands).
- No codex `forbidden` rules. Containment is the harness's job: the brief, the phase check, and the driving session's review. The rules mechanism is documented in the manual as measured, not installed.
- No plan-quota tracking. The usage-limit error is documented in the FAQ and nothing more.
- Depth 0: enforced, see below.
- Recorded as d-ah-20260930-041326 (supersedes d-ah-20260806-007).

## Shape

```text
skills/codex-ops/                 targets = ["claude", "codex"]
├── SKILL.md                      hot-path operator card, "Checked <date> against codex-cli <ver>"
├── reference/faq.md              symptom -> cause -> move
├── reference/codex-manual.md     measurement ledger; absorbs seats/reference/codex-json.md
└── scripts/
    ├── client.py                 shared by symlink
    └── tests/test_client.py
```

`targets` must include codex: `skillctl._requires_errors` requires a required skill to cover every target of its requirer, and grill and herdr-ops target both. codex-ops covers codex as a called runtime only. The target surface (`render_harness.py`, `harnessctl.py`, `harness/agents/codex/*.toml`, `~/.agents/skills`) is out of scope.

### SKILL.md hot path (content, not final wording)

- The operator card: `codex exec -m gpt-6.1-sol -c model_reasoning_effort=medium --json ... </dev/null`, with the sandbox chosen from three named levels.
- Pin both model and effort at the dispatch site; a bare `codex exec` inherits `~/.codex/config.toml` and the transcript cannot show it (d-ah-20260806-007).
- `exec` has no `-a` and no `--full-auto`; its approval policy is always `never`. Sandbox default is `read-only`.
- `workspace-write` makes `.git`, `.agents`, `.codex`, `.aws` read-only and turns network off, so commit and push fail there. The bypass flag removes both.
- Codex has no per-tool allow or deny list. `prefix_rule(... decision="forbidden")` rules exist and hold under the bypass flag (measured), but this repo does not install any.
- `--output-schema` is sent strict: every object needs `additionalProperties: false` and every property in `required`. Use `client.strict_schema`.
- `exec resume` takes neither `--sandbox`, `-C`, `-p` nor `--add-dir`; pin through `-c`.
- Close stdin. "Reading additional input from stdin..." on stderr is printed even when it is closed.
- Codex loads `~/.codex/AGENTS.md`, hooks, MCP servers and `~/.agents/skills` on every run. `--ignore-user-config` and `--ignore-rules` exist.
- Usage: on the owner's ChatGPT sign-in, `codex exec` draws on the same plan allowance as interactive use. Exhausted reads "You've hit your usage limit ..."; there is no automatic fallback to an API key.

### client.py exports

The client holds argv, schema and envelope knowledge; running the process stays with the caller, as in chatgpt-app.

- Constants: `MODEL = "gpt-6.1-sol"`, `EFFORT = "medium"`, `SANDBOXES = ("read-only", "workspace-write", "bypass")`, `COMPACT_PERCENT`, `BYPASS_FLAG`, `MIN_VERSION`.
- Builders: `exec_command(prompt, *, sandbox, cwd=None, schema_path=None, last_message_path=None, resume_id=None, extra_config=())` refusing an empty model or effort and emitting the resume form correctly; `tui_args(model=MODEL, effort=EFFORT)` for herdr's interactive spawn, bypass included.
- Schema: `strict_schema(schema)`.
- Envelope: `iter_events`, `usage_from_events`, `last_agent_message`, `read_last_message`, `schema_error`, `exit_hole`. LF splitting only.
- Environment: `env_for(...)` that keeps codex auth reachable when a caller isolates HOME, via `CODEX_HOME` or by copying `auth.json`; which one is decided by measuring the exsource path.

## Migration

| caller | today | after |
|---|---|---|
| seats `codex.py`, `runtimes.py`, `probe_v2.py` | own argv, `strict_schema`, parsers | import `codex_client`; `runtimes.py` reads `MODEL`/`EFFORT` from it |
| exsource `dispatch.py` | own constants at `high`, stdout scraping, HOME with only `.grok` | `exec_command`, `env_for`, `last_agent_message`; a positive test of the codex path |
| grill `regen.py` | Engine row plus dead constants, stdin left open | `exec_command`, stdin closed, dead constants removed |
| herdr-ops `flags.py` | `codex_args(model, effort)`, default effort `high` | `tui_args`; codex effort default `medium` |

Each caller gets `scripts/codex_client.py -> ../../codex-ops/scripts/client.py` and `requires = ["codex-ops"]`. `seats/reference/codex-json.md` moves into the manual and seats points at it.

Doc fixes in the same change: `grill-exec/SKILL.md:60` states that codex workers have no deny flags and run with no sandbox, and points at codex-ops (closes TODO row 29). `exsource/SKILL.md:13,19`, the `regen.py` docstring, the `codex.py` docstring ("There is no resume path"), the "no subagent primitive" sentences in `codex.py`, `codex-json.md` and the runtimes note, and herdr contract section 9.

## Verification

- `python3 -m pytest` over codex-ops, seats, exsource, grill and herdr-ops tests; `scripts/skillctl.py validate --all`.
- Live, on the owner's plan: one `exec_command` run per sandbox level with `--output-schema` on `gpt-6.1-sol`, confirming the model string in the session record; one exsource codex-substitute run to settle the HOME question; one herdr `smoke_live.py --kind codex`.

## Verification results (2026-09-30)

- Offline tests: codex-ops 15, seats 838 (was 835), exsource 259 plus 2 skipped (was 248), grill 88 (was 80), herdr-ops 43 (was 38), grill-exec 44 (was 42). `scripts/check.py` exit 0. `skillctl validate` passes for all six skills.
- Live seats run and resume: `run_codex_worker` returned a schema payload. The rollout shows `gpt-6.1-sol`, `medium`, `multi_agent_version: disabled` and `read-only`, and resume continued the same thread with the same settings.
- Live exsource codex substitute (`code-github`): logged in and answered on `gpt-6.1-sol`/`medium`. The worker could not reach GitHub because of the read-only sandbox (TODO row).
- Live herdr `smoke_live.py --kind codex --model gpt-6.1-sol --runs 1`: spawn, deliver, report and cleanup all passed. The TUI rollout shows `gpt-6.1-sol`, `medium`, `multi_agent_version: disabled`, `danger-full-access` and approval `never`, so the depth-0 route of the time was honoured by the TUI too.

## Depth 0 (settled, then replaced)

Replaced by `agents.enabled=false` after the review below. The original route: enforced through the catalogue (d-ah-20260930-042117). `--disable multi_agent`, `-c agents.max_depth=0` and disabling both multi-agent features were each measured not to stop a spawn on `gpt-6.1-sol`: the catalogue's per-model `multi_agent_version` wins. The client writes a copy of the catalogue without that key and passes it as `model_catalog_json`, together with `--disable multi_agent`. The rollout then reads `multi_agent_version: disabled`, and no `collaboration.*` tool is listed. The catalogue is read with `codex debug models`, not from `~/.codex/models_cache.json`, because a 0.158.0 codex on the same machine rewrote that file without `gpt-6.1-sol` during the work.

## Review through chatgpt-app (2026-09-30)

A max-effort ChatGPT review of the skill came back as sound-with-fixes, with 10 findings. Each was checked against the rust-v0.159.0 source and live runs before acting.

- Applied:
  - Depth 0 moved to the supported `-c agents.enabled=false --disable multi_agent_v2 --disable multi_agent` (d-ah-20260930-134221 supersedes d-ah-20260930-042117). The catalogue copy is gone. Fresh exec, resume of a `v2` thread and the herdr TUI all recorded `disabled`.
  - `check_version()` replaces the dead `MIN_VERSION` and takes over the callers' refusal path.
  - `strict_schema()` makes formerly optional properties nullable and walks `$defs`.
  - The hot path reads `-o` only when `hole()` is None.
  - FAQ entries were added for version mismatch, config start-up failure, and exit 0 without the work.
- Not applied:
  - "A top-level `error` is always fatal": the source emits retrying errors as top-level `error` too (manual §2).
  - Restricting plugins and MCP inherited through `CODEX_HOME`: the owner declined. The manual records the fact in §7.
  - Passing the prompt on stdin: prompts are far below `ARG_MAX`.

## Out of scope, queued separately

- `render_harness.py` `MODEL_MAP` maps opus to `gpt-5.6`, which is not in the catalogue, and sonnet to `gpt-5.6-terra` (target surface).
- TODO rows 30 and 31 (paths outside the work tree under a sandbox). Moot for herdr workers under the bypass; still true for sandboxed runs. The manual records the symptom; the rows stay.

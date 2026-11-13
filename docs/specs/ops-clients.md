# ops clients

## Scope

The three command-line agent clients, `skills/codex-ops`, `skills/opencode-ops`
and a new `skills/claude-ops`, each work on the build installed on this
machine and each offer a prompt-only call: a headless call whose model can
reach nothing outside the prompt the caller passes and the agent's own
system text. The work is complete when every one
of the three can be called: a live prompt-only call with a schema, made on
this machine, returns from claude-ops an answer of that schema, from
opencode-ops one JSON object holding the properties the schema's top-level
`required` names, and from codex-ops returns an answer of that schema as
`strict_schema` widens it (an optional property may be `null`) or ends in the
usage-limit failure kind while the owner's codex allowance is spent.

`skills/herdr-ops` and `skills/chatgpt-app` are not changed by this work.

### The current design of each agent, in each manual

Each client's manual (`skills/codex-ops/reference/codex-manual.md`,
`skills/opencode-ops/reference/opencode-manual.md`,
`skills/claude-ops/reference/claude-manual.md`) has a section on the current
design of the installed build, measured on that build and dated: the
subcommands and flags of its headless call, what a run loads (configuration,
instruction files, hooks, rules, MCP servers, skills, plugins, background
server) and how each can be turned off, how it signs in, its output formats
and how an answer of a schema is returned, and the messages of its failures
that the client tells apart (auth, spent allowance). Where a fact
was read from help or docs rather than run, the section says so. Each client
is built on what its section records.

### The prompt-only call, in every client

- The call takes the prompt, and optionally a JSON Schema the answer is
  asked to follow. With a schema, it returns the parsed answer object; without one, it
  returns the answer text.
- The model can reach nothing outside the prompt: it has no tool that runs
  commands, reaches the network or reaches an MCP server, no file tool that
  reaches beyond an empty working directory of the call's own, and it is
  given none of the owner's or the project's instruction files (`AGENTS.md`,
  `CLAUDE.md` and the agent's global rules), hooks, MCP servers, skills or
  plugins. A tool the agent lists with nothing behind it is allowed: the one
  an agent adds to return a schema answer (claude's `StructuredOutput`),
  codex's MCP-resource tools with no MCP server configured, opencode's
  `skill` tool with no skill installed, and an agent's file tools (opencode's
  `read`, `glob`, `grep`, `edit`, `write`; codex's `apply_patch`) confined
  to the call's empty working directory.
- Every directory a call makes for itself (its working directory, and for
  codex its `HOME` and `CODEX_HOME` with the login link and the run's
  rollout, for opencode its `HOME` and `XDG_CONFIG_HOME`) is
  removed when the call ends, whatever its outcome. Removal removes the
  link, not the owner's file it points to. When codex has refreshed the
  login during the call and the call's `auth.json` is no longer that link,
  the refreshed `auth.json` replaces the owner's `~/.codex/auth.json` before
  the home is removed (codex refreshes and writes back `auth.json` when its
  `last_refresh` is about 8 days old; docs).
- Each client signs in with the login the owner already uses for that agent:
  the owner's subscription for codex-ops and claude-ops, OpenCode's own
  free tier for opencode-ops. No client requires an API key environment
  variable, and none signs in by itself.
- A refusal or failure is the client's error with its ERROR and NEXT lines, as
  codex-ops and opencode-ops report today.
- With a schema, codex and claude enforce it themselves (codex
  `--output-schema` through the existing `strict_schema`, claude
  `--json-schema`), and the client returns the agent's parsed answer
  without validating it again. A codex answer carries `null` for a property
  the caller's schema left optional, as `strict_schema` makes it; the caller
  reads `null` as absent. The client adds no JSON Schema validator and no
  dependency outside the standard library.
- No client refuses a build for its version. Each manual records the build
  its facts were measured on; a call whose result is not the recorded shape
  is that call's `protocol` failure, and its report names the build. For
  codex-ops this applies to every builder, so `check_version` no longer
  refuses a build outside `TESTED_VERSION` and `admitted.json`, and the
  `version` failure kind is gone from all three clients. `update_codex`
  brings a Homebrew codex up to date and no longer runs
  `remeasure.py --live --admit` or records the build in `admitted.json`;
  its failures are `update` and, from `probe_version`, `binary`. `remeasure.py` stays as the way to
  re-measure the manual.
- A spent or throttled usage allowance is reported as its own failure kind,
  distinct from an auth failure and from a process failure, wherever the
  agent's message for it has been measured and recorded in the client's
  manual.

### codex-ops

- `skills/codex-ops/scripts/client.py` offers the prompt-only call as a
  function that owns the process, so a caller does not build a profile, a
  home or an argv itself. The run is an `ISOLATED` run whose profile reads
  and writes only the call's empty working directory (with the codex
  binary's prefixes and `:minimal`, as `isolated_profile` grants) and turns
  network off; the command tool is removed (`NO_SHELL_ARGS`) and the web
  search tool is removed with `-c web_search="disabled"` (codex's
  `web_search` defaults to `"cached"`, which keeps the tool; config
  reference docs), and the `view_image` tool, which opens local images by
  path and is on by default, is removed with `--disable view_image`
  (`features.view_image`, config reference docs), so `apply_patch` can
  reach only that directory. It loads none of the owner's `AGENTS.md`, hooks, rules, MCP servers, skills
  (`~/.agents/skills`) or plugins; the owner's codex login is used.
- The run's `HOME` and `CODEX_HOME` are directories of the call's own, not
  the owner's; its codex home holds the owner's login as a link to the
  owner's `~/.codex/auth.json` and none of the owner's `config.toml`,
  `AGENTS.md`, hooks, rules or MCP servers. On 2026-11-10, codex 0.167.0
  run so (an empty `HOME`, a `CODEX_HOME` holding only that link) was signed
  in: it answered with the usage-limit message, not "Not logged in".
- The model and effort are the client's existing pins. The existing
  `run_exec`, `exec_argv`, `outcome`, `isolated_profile`, `tui_args`,
  `find_thread`, `queue_argv` and `update_codex` keep their behaviour apart
  from the version check and `update_codex`'s admission above, so `skills/herdr-ops/scripts/codex_client.py`
  callers need no change.
- The prompt-only call reports a spent allowance as the client's existing
  `usage-limit` kind, as `outcome` does today. The message the installed
  codex gives for it is recorded with its date in
  `skills/codex-ops/reference/codex-manual.md` §9; on 2026-11-10, codex
  0.167.0 `exec --json` wrote it as an `error` event and a `turn.failed`
  event: "You’ve hit your usage limit. Visit
  https://chatgpt.com/settings/usage to purchase more credits or try again
  at <time>."
- `skills/codex-ops/SKILL.md` names the prompt-only call.

### opencode-ops

- `skills/opencode-ops/scripts/client.py` works on the installed opencode
  (2.2.6 on 2026-11-10): the measured facts in
  `skills/opencode-ops/reference/opencode-manual.md` are re-measured on that
  build. On that build a client connects by default to one shared background
  server per user account, which owns configuration, permissions and tool
  execution, and permission rules are `action`/`resource`/`effect` entries
  (opencode docs, `opencode run --help`). The client's permission handling
  (`permission_env`, `check_permissions`) is replaced: `run()` and
  `run_command()` run on a private server (`--standalone`) and carry the
  caller's permission rules, in that grammar, inline in the environment
  variable `OPENCODE_CONFIG_CONTENT`, checked before dispatch as
  `permission_env` checks today: a rule set with an `ask` effect is a
  `permission` refusal, since no one answers an ask in an unattended run.
  opencode starts every agent from a base policy of `*`/`*` allow with
  `read` asks for `*.env` and `*.env.*` (permissions docs), so the client
  puts one `*`/`*` allow before the caller's rules, which turns those asks
  into allows, and appends a `subagent` deny and a `question` deny (which
  would wait on a person at the terminal) unless the caller's rules name
  that action. With no rules given (`permission=None`, the default), the
  rule set is that `*`/`*` allow and those two denies;
  `OPENCODE_PERMISSION` is no longer read.
  The client reads the rules it was given; it runs no probe. The variable is
  one `run_command()` returns with the
  argv for a process-owning caller to pass; no file is written. On
  2026-11-10 opencode 2.2.6 listed such a variable's content as a
  configuration source in `opencode debug config --standalone`, and a rule
  given in a run's own configuration on a private server was enforced (a
  denied action was refused) with the owner's `HOME`. The owner's and the
  project's configuration on this machine hold no agent permission rules,
  which opencode would append after the caller's (checked 2026-11-10);
  a configuration that adds them is not handled. `opencode
  debug agent <name>`, which `check_permissions` calls, no longer exists
  (`opencode debug agents` lists every agent).
- The client offers the prompt-only call. It runs on a private server
  (`--standalone`), not the owner's shared one, with `HOME` and
  `XDG_CONFIG_HOME` directories of the call's own, an empty working
  directory of its own outside any repository, and its configuration inline
  in `OPENCODE_CONFIG_CONTENT`, as for `run()`. So none of the
  owner's global configuration (`~/.config/opencode`), instruction files
  (found from the working directory upward and in the global
  configuration), MCP servers or plugins reach it. On 2026-11-10, opencode
  2.2.6 run so listed only that configuration and the empty config directory
  in `opencode debug config`, and the model, asked, quoted only OpenCode's
  own system text before the prompt (measured with the configuration in a
  file named by `OPENCODE_CONFIG`); on 2026-11-11, with the same rules given
  in `OPENCODE_CONFIG_CONTENT`, a `read` of `/etc/hosts` was refused with
  "Permission denied: external_directory" and no shell tool was offered.
- That configuration's permission rules allow every action and then deny
  `external_directory`, `shell`, `webfetch`, `websearch`, `execute`,
  `subagent`, `experimental_image_generate` and `question` (which would ask
  a person at the terminal). The file tools stay listed,
  confined to the empty working directory: OpenCode's free tier refuses a
  call whose file tools are denied. On 2026-11-10, with every action denied,
  or with `read`, `glob`, `grep` and `edit` among others denied,
  `opencode/glm-5.3-flash-free` and `opencode/deepseek-v4.1-flash-free`
  failed with the error type `provider.free-limit`, which is therefore not
  a spent-allowance message and stays unrecognised as one ("Free usage limit
  reached. ..."), while the same model answered a call with the default
  tools at the same time; with the rules above (`question` denied too) both
  answered, and a `read`
  of `/etc/hosts` and of a file under the owner's home failed with
  "Permission denied: external_directory", as did a `glob` and a `grep` with
  the path `~/harness/agent-harness`.
- opencode takes no schema option (`opencode run --help` on 2.2.6), so with
  a schema the prompt-only call puts the schema in the prompt, after the
  caller's prompt, with the instruction to answer with only one JSON object
  of that schema. The answer text (the joined `text` events, as
  `read_output` reads them) must be that one JSON object, holding every
  property the schema's top-level `required` names; an answer that is not
  one JSON object, or lacks one of those properties, is a `payload` failure,
  as a codex answer that is not JSON is. The whole answer text, stripped of
  surrounding whitespace, is parsed; a fenced block or a lead-in sentence
  around the object is not unwrapped. On 2026-11-11, asked so with a
  two-property schema, `opencode/glm-5.3-flash-free` and
  `opencode/deepseek-v4.1-flash-free` each answered with the bare object
  only. Nothing
  further of the schema is checked.
- The prompt-only call's model is `opencode/glm-5.3-flash-free` or
  `opencode/deepseek-v4.1-flash-free`, as the caller chooses;
  `opencode/glm-5.3-flash-free` when the caller names none.
- The model pin `MODEL` of the client's other calls is a model that answers
  on the installed build. The current pin
  `opencode/muse-spark-1.3-contributor-free` is not in `opencode models` on
  2.2.6; `opencode/glm-5.3-flash-free` is, and answered on 2026-11-10,
  including with `subagent` (the 2.x name of `task`) denied, as `run()`
  denies it by default.
- `registry.toml` `[skills.opencode-ops]` is `enabled = true`.
- `skills/opencode-ops/SKILL.md` names the prompt-only call.

### claude-ops

- Create `skills/claude-ops/SKILL.md`, `skills/claude-ops/scripts/client.py`
  and `skills/claude-ops/reference/claude-manual.md`, shaped as codex-ops and
  opencode-ops are: the client is the one place a caller learns how to call
  `claude`; its refusals and failures are one error type whose report is an
  ERROR line and a NEXT line; the manual records the measured facts and their
  dates, and the build they were measured on (`claude` 2.1.322 on
  2026-11-10).
- The prompt-only call runs `claude -p` on the owner's subscription login, not
  `--bare` (which needs an API key), with `--safe-mode` (no CLAUDE.md,
  skills, plugins, hooks, MCP servers, custom commands or agents),
  `--tools ""` (no built-in tool), `--strict-mcp-config`,
  `--no-session-persistence` and `--output-format json`, in an empty
  working directory of the call's own; with a schema, `--json-schema`, and
  the answer is the result's `structured_output`. On 2026-11-10, `claude`
  2.1.322 run with these flags and a schema on the subscription login, in
  this repository's checkout, answered in
  `structured_output`, its context was 3117 input tokens, and the model
  named `StructuredOutput` as its only tool. The model is the CLI's default unless
  the caller names one.
- claude-ops judges a call from the `--output-format json` result: a result
  with `is_error` false is an answer, its `structured_output` with a schema
  and its `result` without one; with a schema and no `structured_output`, it
  is a `payload` failure. Its failure kinds are `argument`, `binary`,
  `auth`, `usage-limit`, `exit`, `protocol`, `payload` and `timeout`, with
  the meanings they have in codex-ops. `auth` and `usage-limit` are told
  apart only by their messages measured on the installed build and recorded
  in `skills/claude-ops/reference/claude-manual.md`; an unrecorded error
  result is `exit` with its text.
- `skills/claude-ops/scripts/script_ownership.json` exists, as the other ops
  skills have one.
- `registry.toml` gains `[skills.claude-ops]` with
  `source = "skills/claude-ops"` and `enabled = true`.

## Owned paths

- `AGENTS.md`
- `CLAUDE.md`
- `README.md`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-skill.md`
- `docs/specs/failure-group-f-ah-20261005-012844.md`
- `docs/specs/failure-group-f-ah-20261005-013019.md`
- `docs/specs/failure-group-f-ah-20261005-013020.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-commands.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/absorbed-agency-agents.md`
- `harness/global/reference/governance-failures.md`
- `harness/supervisor/wake_codex.py`
- `registry.toml`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/harnessctl.py`
- `scripts/seams.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/claude-ops/SKILL.md`
- `skills/claude-ops/reference/claude-manual.md`
- `skills/claude-ops/scripts/client.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/leak-check/scripts/collect.py`
- `skills/opencode-ops/SKILL.md`
- `skills/opencode-ops/reference/opencode-manual.md`
- `skills/opencode-ops/scripts/client.py`
- `skills/opencode-ops/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_harnessctl.py`
- `tests/test_skill_lifecycle.py`


## Execution notes

- 2026-11-11, lane 200840-1. Each client offers `prompt_only(prompt, schema=None, ...)`. Live on this machine: claude-ops 2.1.322 returned `structured_output` of the schema (only tool `StructuredOutput`, about 2.8K tokens of context); opencode-ops 2.2.6 returned the bare object with every required property from both free models; codex-ops 0.167.0 ended in `usage-limit` ("You’ve hit your usage limit. ... try again at Nov 13th, 2026 7:04 PM."), as the allowance is spent. No call left a temporary directory; `~/.codex/auth.json` was unchanged.
- opencode 2.2.6 takes the run's directory from `PWD`, not the process cwd. Without setting `PWD`, a prompt-only call's `glob` listed the caller's checkout. Both `run_command()` and `prompt_only()` now set `PWD`. `prompt_only()` also sets `TMPDIR` to a directory of its own, because the system text approves `<TMPDIR>/opencode` for external access (opencode manual §2, §5).
- The prompt-only rule list adds a deny for `opencode_*` to the denies the Scope names. Without it, the model had `opencode_session_move` ("Move a session to another directory") and other OpenCode tools. `opencode_worktree_remove` stays listed even when denied by name. It removes only a worktree of the call's own project, and that project has none (opencode manual §8).
- `run_command()` now returns `(argv, env)`. opencode 2.2.6 dropped `--dir`, so the process must start in `cwd` with that env.
- claude-ops: the only recorded failure message is the auth message, "Not logged in · Please run /login". No spent-allowance message has been measured, so `USAGE_LIMIT_MESSAGES` is empty.

# claude manual

The measurement ledger behind `../scripts/client.py`, for whoever changes the
client. Each fact carries how it was learned: `measured` (a live model call),
`local` (a command with no model call), `help` (`claude --help` text), `docs`
(code.claude.com documentation). A launcher that parses from memory breaks
silently when the CLI changes, and the fix starts by measuring again.

## 1. Versions

- `claude --version` printed `2.1.322 (Claude Code)` at
  `~/.local/bin/claude` on 2026-11-10 and 2026-11-11 (local).
  `client.MEASURED_VERSION` is `"2.1.322"`. It is a record, not a gate:
  `check_version()` refuses no build for its version, and a call whose
  result is not the shape below is that call's `protocol` failure, whose
  ERROR line names the build found and this one.

## 2. The current design of the installed build (2.1.322, 2026-11-11)

### The headless call

- `claude -p` (`--print`) prints the response and exits; without a
  positional prompt it reads the prompt from stdin (help). The client sends
  the prompt on stdin and closes it: `--tools <tools...>` takes a list, so a
  prompt placed on argv right after it would be read as a tool name.
- `--output-format json` writes one result object to stdout (help;
  measured). Its fields include `type: "result"`, `subtype`, `is_error`,
  `result` (the answer text), `structured_output` (with `--json-schema`),
  `api_error_status`, `terminal_reason`, `usage`, `modelUsage` (keyed by the
  model that answered), `num_turns`, `total_cost_usd` and `session_id`
  (measured 2026-11-10).
- `--json-schema <schema>` takes a JSON Schema string (only with `--print`,
  help). With it the answer is the result's `structured_output`; `result`
  holds the same object as a JSON string (measured).
- `--model <model>` takes an alias (`fable`, `opus`, `sonnet`, `haiku`) or a
  full name (help). Without it the CLI's default answered: `modelUsage`
  named `claude-opus-5-5`; with `--model haiku` it named `claude-haiku-5-5`
  (measured 2026-11-11).
- `--no-session-persistence` keeps the session off disk (only with
  `--print`, help).

### What a run loads, and how each is turned off

- `--safe-mode`: "Start with all customizations (CLAUDE.md, skills,
  installed plugins, hooks, MCP servers, custom commands and agents, output
  styles, workflows, custom themes, keybindings, and more) disabled ...
  Admin-managed (policy) settings still apply. Auth, model selection,
  built-in tools and plugins, and permissions work normally" (help).
- `--tools ""` disables every built-in tool (help: `""` disables all,
  `default` keeps the default set).
- `--strict-mcp-config` uses only MCP servers from `--mcp-config` (help);
  the client passes no `--mcp-config`, so none.
- `--bare` skips hooks, LSP, plugin sync, auto-memory, keychain reads and
  CLAUDE.md discovery, but signs in strictly with `ANTHROPIC_API_KEY` or an
  `apiKeyHelper`, never OAuth or the keychain (help). The client does not
  pass it: the owner signs in with a subscription.
- `--restricted` removes command-running tools and ignores user, project and
  local settings (help); not used, since `--tools ""` already removes every
  built-in tool.
- No background server is involved in `claude -p` (none is named in help).

Measured 2026-11-10 and 2026-11-11 with
`-p --safe-mode --tools "" --strict-mcp-config --no-session-persistence
--output-format json --json-schema <schema>` in an empty temporary
directory: the answer was in `structured_output`, the model listed
`StructuredOutput` as its only tool and named no file, and the context was
2842 input tokens (2 + 2840 cache creation) on 2026-11-10 and 2794 on
2026-11-11. Without a schema the context was about 2251 tokens and, asked to
quote any CLAUDE.md, AGENTS.md or memory content in its context, the model
answered `NONE` (measured 2026-11-11). On 2026-11-10 the same flags in this
repository's checkout gave 3117 input tokens (as recorded in
`docs/specs/ops-clients.md`).

### Sign-in

- The owner's subscription login (OAuth, kept in the keychain) signs a `-p`
  call in; no API key is involved (measured). The client removes
  `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` from the call's
  environment, so a key in the owner's shell cannot replace that login
  (docs: an API key in the environment takes precedence over the
  subscription). `result` carried `credential_expires_at` (measured).

## 3. The prompt-only call

`client.PROMPT_ONLY_ARGS` is
`-p --safe-mode --tools "" --strict-mcp-config --no-session-persistence
--output-format json`, plus `--json-schema` with a schema and `--model` when
the caller names one. The process starts in an empty directory of its own
(`tempfile.mkdtemp`), removed when the call ends whatever its outcome.

## 4. How a result is judged

`client.judge()` reads the one result object:

1. stdout not one `{"type": "result", "is_error": <bool>}` object: `exit`
   when the exit code is non-zero, else `protocol` naming the build.
2. `is_error` true: the `result` text is matched exactly against the
   recorded messages (§5): `auth`, `usage-limit`, else `exit` with the text.
3. `is_error` false: with a schema, `structured_output` (missing is
   `payload`); without one, `result` (empty is `payload`). The client does
   not validate the schema answer again.

Failure kinds: `argument`, `binary`, `auth`, `usage-limit`, `exit`,
`protocol`, `payload`, `timeout`, with the meanings they have in codex-ops.

## 5. Failure messages the client tells apart

- Not signed in (measured 2026-11-11, 2.1.322): with `HOME` an empty
  directory and no API key, exit 1 and a result with `is_error: true`,
  `terminal_reason: "api_error"`, `api_error_status: null` and
  `result: "Not logged in · Please run /login"`. `client.AUTH_MESSAGES`
  holds that text.
- Spent allowance: **not measured** on 2.1.322; the owner's allowance was
  not spent on 2026-11-10 or 2026-11-11. `client.USAGE_LIMIT_MESSAGES` is
  empty, so such a result is `exit` with its text until its exact message is
  measured and recorded here. Do not infer it from keywords.

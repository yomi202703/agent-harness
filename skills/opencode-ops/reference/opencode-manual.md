# opencode manual

The measurement ledger behind `../scripts/client.py`, for whoever changes
the client. Each fact carries how it was learned: `measured` (a live model
call), `local` (a command with no model call), `help` (`--help` text),
`docs` (opencode.ai/docs, fetched 2026-10-07). All measurements below were
taken on 2026-10-07 on opencode 1.18.35 at /opt/homebrew/bin/opencode,
unless a line says otherwise. A launcher that parses from memory breaks
silently when the CLI changes, and the fix starts by measuring again.

## 1. Versions

- `opencode --version` prints `1.18.35` (local). `client.TESTED_VERSION` is
  `"1.18.35"`, and `check_version()` refuses any other build, patch
  included. Command: `opencode --version` -> `1.18.35`.
- `which opencode` -> `/opt/homebrew/bin/opencode` (local).
- `opencode --version` writes the version to stdout with exit 0; a missing
  binary raises `OpencodeOpsError("binary")` (local, covered by tests with a
  fake script).

## 2. The non-interactive run command

- `opencode run [message..]` runs opencode with a message and exits (help).
  Full `opencode run --help` output on 1.18.35 (local):

```text
opencode run [message..]

run opencode with a message

Positionals:
  message  message to send                                                     [array] [default: []]

Options:
  -h, --help         show help                                                             [boolean]
  -v, --version      show version number                                                   [boolean]
      --print-logs   print logs to stderr                                                  [boolean]
      --log-level    log level                  [string] [choices: "DEBUG", "INFO", "WARN", "ERROR"]
      --pure         run without external plugins                                          [boolean]
      --command      the command to run, use message for args                               [string]
  -c, --continue     continue the last session                                             [boolean]
  -s, --session      session id to continue                                                 [string]
      --fork         fork the session before continuing (requires --continue or --session) [boolean]
      --share        share the session                                                     [boolean]
  -m, --model        model to use in the format of provider/model                           [string]
      --agent        agent to use                                                           [string]
      --format       format: default (formatted) or json (raw JSON events)
                                          [string] [choices: "default", "json"] [default: "default"]
  -f, --file         file(s) to attach to message                                            [array]
      --title        title for the session (uses truncated prompt if no value provided)     [string]
      --attach       attach to a running opencode server (e.g., http://localhost:4096)      [string]
  -p, --password     basic auth password (defaults to OPENCODE_SERVER_PASSWORD)             [string]
  -u, --username     basic auth username (defaults to OPENCODE_SERVER_USERNAME or 'opencode')
                                                                                            [string]
      --dir          directory to run in, path on remote server if attaching                [string]
      --port         port for the local server (defaults to random port if no value provided)
                                                                                            [number]
      --variant      model variant (provider-specific reasoning effort, e.g., high, max, minimal)
                                                                                            [string]
      --thinking     show thinking blocks                                                  [boolean]
  -i, --interactive  run in direct interactive split-footer mode          [boolean] [default: false]
      --auto         auto-approve permissions that are not explicitly denied (dangerous!)
                                                                          [boolean] [default: false]
```

- The docs CLI page says the same: "`opencode run [message..]`. Run opencode
  in non-interactive mode by passing a prompt directly. ... This is useful
  for scripting, automation, or when you want a quick answer without
  launching the full TUI." (docs, https://opencode.ai/docs/cli/, fetched
  2026-10-07).
- `--` ends option parsing and the words after it remain the message
  (measured on 1.18.35, local, 2026-10-25, with an unknown model id so no
  model ran): `opencode run --format json -m nonexistent/none --agent build
  --dir <d> --` and the same without `--` both exit 1 with "You must provide
  a message or a command", while `... -- hello` and `... -- --version` pass
  that check and exit 1 with an `error` event from the session, so a
  dash-led prompt is not read as a flag. The client always passes `--`
  before the prompt.
- Bare `opencode [project]` starts the TUI (help); the client never invokes
  it without `run`.

## 3. The model pin and the receipt

- `client.MODEL` is `"opencode/muse-spark-1.3-contributor-free"`, passed as
  `-m` on every dispatch.
- A bare `opencode run` without `-m` inherits the `model` key of the resolved
  config. On this machine `opencode debug config` shows
  `"model": "openrouter/sakana/fugu-ultra"` (local), so the `-m` pin is the
  only receipt that a run used the contributor-free model. Measured: a run
  with no `-m` succeeded on the configured default (prompt answered
  `default-model-probe`, 2026-10-07).
- `opencode models` lists `opencode/muse-spark-1.3-contributor-free` among the
  `opencode/*-free` models (local, 2026-10-07).
- The `step_finish` event carries per-run `tokens` (`total`, `input`,
  `output`, `reasoning`, `cache`) and `cost`. The pinned-model probe below
  cost 0 with ~13.5K input tokens (measured).

## 4. Machine-readable output

- `--format json` writes raw JSON events, one object per line, to stdout
  (help; measured). Live run through the client (measured 2026-10-07):

```sh
opencode run --format json -m opencode/muse-spark-1.3-contributor-free \
  --dir /tmp/opencode-probe "Reply with exactly: probe-ok"
# exit 0, stdout:
{"type":"step_start","timestamp":1791343949522,"sessionID":"ses_eeb9498c0ffePFi6E0QLB6pTB9","part":{"id":"prt_1146b76ce001zIYtWUrr2aEv0O","messageID":"msg_1146b6a06001MoAD9PHjBvmkjd","sessionID":"ses_eeb9498c0ffePFi6E0QLB6pTB9","type":"step-start"}}
{"type":"text","timestamp":1791343949640,"sessionID":"ses_eeb9498c0ffePFi6E0QLB6pTB9","part":{"id":"prt_1146b7743001hu05wYFk5rMfYy","messageID":"msg_1146b6a06001MoAD9PHjBvmkjd","sessionID":"ses_eeb9498c0ffePFi6E0QLB6pTB9","type":"text","text":"probe-ok","time":{"start":1791343949635,"end":1791343949639},"metadata":{"openai":{"itemId":"msg_01a1146b76b67626a3e41f94ec7c65f7"}}}}
{"type":"step_finish","timestamp":1791343949756,"sessionID":"ses_eeb9498c0ffePFi6E0QLB6pTB9","part":{"id":"prt_1146b77b2001PFz1zufHq0OjMK","reason":"stop","messageID":"msg_1146b6a06001MoAD9PHjBvmkjd","sessionID":"ses_eeb9498c0ffePFi6E0QLB6pTB9","type":"step-finish","tokens":{"total":13634,"input":13502,"output":12,"reasoning":7,"cache":{"write":0,"read":113}},"cost":0}}
```

- `read_output()` joins the `part.text` of every `{"type":"text"}` event.
  That is the answer; nothing else on stdout names the model.
- `--format default` is human-formatted text (help); the client never uses
  it, because it is not machine-readable.

## 5. Working directory

- `--dir` is the "directory to run in" (help). The client always passes it,
  resolved absolute, and starts the process in the same directory.
- `--attach` makes `--dir` a path on the remote server (help); the client
  never passes `--attach`, so `--dir` is always local.

## 6. File and shell permissions, and how to restrict them

- opencode gates tool calls through a `permission` config with three
  actions: `"allow"` (run), `"ask"` (prompt), `"deny"` (block) (docs,
  https://opencode.ai/docs/permissions/, fetched 2026-10-07).
- Defaults are permissive: most permissions default to `"allow"`;
  `doom_loop` and `external_directory` default to `"ask"`; `read` is
  `"allow"` except `*.env` files, which are denied (docs).
- Permission keys are tool names plus guards: `read`, `edit` (covers
  `write`, `edit`, `apply_patch`), `glob`, `grep`, `bash`, `task`,
  `external_directory`, `todowrite`, `webfetch`, `websearch`, `lsp`,
  `skill`, `question`, `doom_loop` (docs). The agents reference says `read`,
  `edit`, `glob`, `grep`, `list`, `bash`, `task`, `external_directory`,
  `lsp`, and `skill` accept either a shorthand action or a pattern object,
  and the remaining keys shorthand only (docs,
  https://opencode.ai/docs/agents/#permissions). Measured here on
  2026-10-07: `edit`/`bash` shorthand via `OPENCODE_PERMISSION` in the
  resolved config, and `task` in both shorthand and pattern-object form,
  each followed by a passing live run (see §8).
- `external_directory` fires when a tool touches paths outside the project
  working directory, so keeping inputs and outputs inside `--dir` keeps the
  run inside the allowed workspace (docs).
- Restriction route the client uses: the `OPENCODE_PERMISSION` environment
  variable carries inlined JSON permissions config (docs,
  https://opencode.ai/docs/cli/#environment-variables). Measured
  (local, 2026-10-07):

```sh
OPENCODE_PERMISSION='{"edit":"deny","bash":"deny"}' opencode debug config
# -> "permission": { "edit": "deny", "bash": "deny" }
```

- `--auto` auto-approves permissions "that are not explicitly denied", and
  explicit `"deny"` rules are still enforced (docs). The client never passes
  `--auto`, so an `ask` stops the run instead of acting; combine with
  `deny` rules for a run that can read but cannot write or shell out.
- What `ask` does with nobody watching (measured live 2026-10-07, pinned
  model, cwd `$TMPDIR/oc-probe/work`): a prompt to read
  `$TMPDIR/oc-probe/outer/note.txt` (outside `--dir`) produced a `tool_use`
  event for `read` with `state.status: "error"` and `state.error: "The user
  rejected permission to use this specific tool call."`; the run exited 0
  without stalling and without ever showing a dialog. With
  `OPENCODE_PERMISSION='{"external_directory": {"<outer>/*": "allow"}}'`
  the same prompt completed the read and answered `alpha`. So in
  non-interactive `run`, `ask` is an auto-reject: pre-allow every outside
  path the run needs.
- The default agent is `build` with all tools enabled; `--agent plan`
  selects the restricted planning agent (file edits and bash ask by
  default) (docs, https://opencode.ai/docs/agents/). Measured: a
  `--agent plan` run of a toy prompt succeeded on the pinned model
  (2026-10-07).
- Rule order: "Rules are evaluated by pattern match, with the last matching
  rule winning", and "Agent permissions are merged with the global config,
  and agent rules take precedence" (docs, https://opencode.ai/docs/permissions/,
  fetched 2026-10-25).
- The resolved rules of one agent, after config, agent defaults and
  `OPENCODE_PERMISSION` merge, are printed locally without a model by
  `opencode debug agent <agent>` run in the dispatch directory. Measured on
  1.18.35 (local, 2026-10-25): exit 0, stdout one JSON object whose `name` is
  the agent and whose `permission` is an ordered list of objects with string
  `permission`, `pattern` and `action` keys. Inline rules land after the
  built-in defaults and keep their given order, e.g.
  `OPENCODE_PERMISSION='{"edit":{"*":"ask","a.txt":"allow"},"task":"deny"}'`
  ends `... edit/*/ask, edit/a.txt/allow, task/*/deny, ...`. The built-in
  `build` defaults include `ask` rules (`doom_loop`/`*`, `read`/`*.env`,
  `read`/`*.env.*`), so the client refused a map holding only the default
  task denial (`ERROR: permission: resolved doom_loop/* may ask ...`) and
  accepted one adding `"*":"allow"` and `read` denials for both patterns.

## 7. How a failed run shows itself

- Bad model id (measured 2026-10-07): exit 1, and stdout carries the error
  as a JSON event:

```sh
opencode run --format json -m no-such-provider/no-such-model --dir /tmp/opencode-probe "hi"
# exit 1, stdout:
{"type":"error","timestamp":1791343953368,"sessionID":"ses_eeb947c9fffe242ODatpQbYPI6","error":{"name":"UnknownError","data":{"message":"Unexpected server error. Check server logs for details.","ref":"err_57dadc17"}}}
```

- Bad flag (local, 2026-10-07): `opencode run --bogus-flag ...` exits 1
  printing usage text to stdout/stderr, with no JSON events at all.
  `hole()` keeps the exit code and the stderr tail (`"exit 1: ..."`), or
  stdout when stderr is empty, and `run()` reports kind `"exit"`. A parse
  diagnostic cannot override a non-zero exit, including when stderr is
  empty or contains words such as "not JSON".
- Free-tier origin refusal (measured 2026-10-07): exit non-zero with a
  `{"type":"error"}` event whose unwrapped message is `Error from provider
  (Console): OpenCode's free tier can only be used from within OpenCode`
  (HTTP 403 from `https://opencode.ai/zen/v1/responses`). Observed once in
  about ten live runs that day; the next identical run seconds later
  succeeded. That is the whole frequency record: one sighting, one recovery.
  `hole()` surfaces the unwrapped provider message; `run()` maps it to a
  dedicated `OpencodeOpsError` kind `"origin-refused"` (not `"usage-limit"`,
  not `"auth"`): the provider refused this client origin, which is not the
  quota being spent and not a login problem.
- Client classification policy (local regression checks, 2026-10-07;
  tested CLI version 1.18.35): parse stdout once into object events,
  error messages, answer text and a possible parse failure. One ordered
  decision is shared by `hole()` and `run()`:
  1. Any `{"type":"error"}` event fails, even alongside answer text with
     exit 0. Preserve the error message, exit code and stderr.
  2. Otherwise any non-zero exit fails, preserving its code and stderr
     (stdout if stderr is empty). Match the unwrapped provider message or
     whole stripped stderr/stdout exactly against the measured origin
     refusal in this section; that is `origin-refused`. An exactly matched
     measured quota message would be `usage-limit`. All other process or
     provider failures are `exit`; no keyword guessing for quota or auth.
  3. Only exit 0 without error events can be `protocol`: a non-JSON line,
     non-object JSON value or malformed text event.
  4. Exit 0 with a valid stream but no nonblank answer text is `payload`
     (`"exit 0 without answer text"`); otherwise return the joined text.
  The same exact-message categories apply to error-event failures in step
  1. `read_output()` applies the exit-0 decision and also refuses partial
  text with error events. These are client rules tested with constructed
  inputs, not claims of additional live CLI observations.
- Quota message: **UNKNOWN** on 2026-10-07, opencode 1.18.35. The existing
  live-run ledger (§4, this section, §8) records no quota refusal; the
  round-2 test string "You hit your usage limit, reset at 5pm" was a
  constructed input, not an observation. `QUOTA_MESSAGES` is empty, so
  `usage-limit` recognition stays inactive until a real message is
  measured and entered here. "Free tier quota exceeded" is another
  constructed regression input: it is `exit`, never `origin-refused`.
  No new network measurement was made in round 3.
- Local command for these rules (2026-10-07, client pins 1.18.35):
  `python3 -m unittest discover -s skills/opencode-ops/scripts/tests -t skills/opencode-ops/scripts -q`.
  Result: exit 0, `Ran 49 tests`, `OK`.
  Tests fake the runner/binary, cover each decision branch and exercise the
  inactive quota branch with an explicitly test-only message allowlist.
- A completed run is not a successful task: check the file the task had to
  write.

## 8. Subagents, and how to stop them

- Subagents are invoked by the primary agent through the `task` tool, or
  manually by `@` mentioning them (docs, https://opencode.ai/docs/agents/).
  Built-in subagents: `general` (full tool access), `explore` and `scout`
  (read-only) (docs).
- To stop subagents: deny the `task` permission. `permission.task` controls
  which subagents an agent can invoke via the Task tool with glob patterns;
  `"task": {"*": "deny"}` removes subagents from the Task tool description
  so the model will not attempt to invoke them (docs,
  https://opencode.ai/docs/agents/#task-permissions). Both the object form
  and the shorthand were measured live on 2026-10-07: `OPENCODE_PERMISSION`
  set to `{"task":{"*":"deny"}}` and to `{"task":"deny"}` each show up in
  `opencode debug config` as given, and a toy run of the pinned model
  through the client exits 0 with answer text under each
  (`task-obj`, `task-short`). Either form is accepted; the client examples
  use the shorthand.
- There is no CLI flag that selects subagent depth; the permission route is
  the only one (docs; no depth flag appears in `opencode run --help`).

## 9. What to do on a non-zero exit

- Keep stdout and stderr. `hole()` and `run()` use the same parsed outcome
  and ordered decision (§7); `run()` never infers a kind from `hole()`'s
  prose. An error event always fails; a non-zero exit never becomes a
  protocol failure. A generic process failure keeps its exit code and
  stderr, using stdout only when stderr is empty. Diagnostic words such as
  "author", "auth", "free tier", "quota" or "not JSON" cannot change its
  kind.
- `origin-refused` (the free-tier 403): wait, retry once; if it repeats,
  fall back to a paid model. Do not re-login.
- `usage-limit`: reserved for an exact measured quota message; none has
  been observed (UNKNOWN, 2026-10-07, 1.18.35). Until then quota-looking
  failures stay `exit`; inspect their actual message before deciding to
  wait or change models.
- Auth refusal classification is also unmeasured and stays `exit`.
  If the message calls for login, the owner runs `opencode auth login`
  once; nothing here signs in.
  Credentials live in `~/.local/share/opencode/auth.json` (docs,
  https://opencode.ai/docs/cli/#login).
- `exit` / `protocol` / `payload`: inspect the captured failure before
  retrying. A process or provider failure stays `exit`; only a malformed
  exit-0 stream calls for the `protocol` advice to re-measure the manual.
- A caller timeout surfaces as `OpencodeOpsError("timeout")`; rerun with a
  longer timeout.

## 10. What "contributor-free" means for the data sent

- The Zen docs list `Muse Spark 1.3 Contributor Free` as Free input /
  output / cached reads "for a limited time" while the team collects
  feedback (https://opencode.ai/docs/zen/, fetched 2026-10-07).
- The data term, from the same page's model-specific terms: "**Muse Spark
  1.3 Contributor Free:** Heavily discounted token pricing in exchange for
  permission to use your prompts and completions to train future Meta
  models." A mirrored Zen reference states it identically and adds
  "training use for Muse Spark Contributor" to the model-specific terms
  (https://open-code.ai/en/docs/zen, fetched 2026-10-07).
- Practical reading: prompts and completions — including code and files the
  agent reads in the run's directory — may be used to train future Meta
  models. Use the pinned free model for toy prompts, learning, and
  open-source work only; keep proprietary code, credentials-adjacent
  material, and regulated data off it.
- Auth on this machine: `opencode auth list` shows an `OpenAI oauth`
  credential plus `OPENROUTER_API_KEY` and `GEMINI_API_KEY` environment
  entries (local, 2026-10-07); the Zen free models route through
  `https://opencode.ai/zen/v1` (seen in the 403's response metadata
  above). No file from this repository was sent to any network service for
  these measurements; every live prompt was a harmless toy prompt (mostly
  `Reply with exactly: …`, plus one read of a one-word scratch file)
  run in /tmp/opencode-probe (round 1) or $TMPDIR/oc-probe (round 2).

## 11. Sessions

- `-c/--continue`, `-s/--session`, and `--fork` continue or fork a session
  (help). The client never passes them: every `run()` starts a fresh
  session, so runs do not inherit earlier context.
- `opencode session list`, `opencode export [sessionID]`, and
  `opencode stats` exist for inspecting past sessions (help); the client
  does not parse them.

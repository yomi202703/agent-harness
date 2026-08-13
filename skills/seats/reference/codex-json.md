# codex exec, measured

What `codex.py` parses, and the command that measured it. Written 2026-08-06
against the codex CLI on darwin. This file exists for the same reason
`grok-json.md` and `opus-json.md` do: a launcher that parses an envelope from
memory breaks silently when the CLI changes, and the fix starts by measuring
again.

## The command

```bash
codex exec \
  --sandbox read-only \
  --skip-git-repo-check \
  --json \
  --output-schema /tmp/schema.json \
  -o /tmp/last-message.json \
  -m gpt-5.6-sol \
  -c model_reasoning_effort=high \
  "<prompt>"
```

stdin must be closed. Left open, codex prints `Reading additional input from
stdin...` to stderr and waits.

`-m` and `-c model_reasoning_effort` are always emitted and `build_command`
raises rather than omitting either (d-ah-20260806-007). A bare `codex exec`
inherits `~/.codex/config.toml`, which on this machine is sol at effort medium,
and nothing downstream can tell that apart from a deliberate choice: the seat
file records `runtime: codex` either way. The other sanctioned pair is
`-m gpt-5.6-luna -c model_reasoning_effort=max`, passed explicitly by the
caller. An unknown model name is accepted at launch and fails later at the API
with a 400, so a rename surfaces mid-run rather than as a launch error.

## The stream

`--json` puts one JSON object per line on stdout. Measured on a trivial run:

```
{"type": "thread.started", "thread_id": "019fd4fa-3db0-7601-846e-cd90c17b574a"}
{"type": "turn.started"}
{"type": "item.completed", "item": {"id": "item_0", "type": "agent_message",
 "text": "{\"answer\":\"ok\"}"}}
{"type": "turn.completed", "usage": {"input_tokens": 19354,
 "cached_input_tokens": 0, "cache_write_input_tokens": 0,
 "output_tokens": 15, "reasoning_output_tokens": 0}}
```

- `thread.started.thread_id` is the session id. It is what `session_id` on the
  returned `WorkerResult` carries.
- `turn.completed.usage` reports tokens and nothing else. There is no dollar
  figure anywhere in the stream, so `cost_usd` is None on every codex result.
  None means the instrument is absent, not that the run was free.
- There is no model receipt either, and this is the runtime that needs one
  most. Probed 2026-08-13 across the `--json` stream, stderr, the `-o` payload
  file and `codex exec --help`: nothing names the model that answered. grok
  and claude both report it as the keys of `modelUsage`, so `resolved_model`
  on a codex `WorkerResult` is always None and the seats table prints `-`.
  That is a measured absence rather than a gap in the launcher, and re-probing
  it is only worth a run against a new CLI build. The consequence is the one
  this file already names above: a bare `codex exec` inherits
  `~/.codex/config.toml` and nothing downstream can tell that from a
  deliberate choice. Forcing `-m`, which `build_command` already does, is the
  whole defence, because no second route checks it after the fact.
- Unknown `type` values are ignored rather than treated as failures: the CLI
  adds event types, and a launcher that failed on one would break on upgrade.

## The payload

The schema-constrained object is written to the `-o` file, not to the stream.
Reading it from the file rather than scraping `item.completed.text` is
deliberate: the file is what the CLI itself calls the answer.

## The strict-schema requirement

`--output-schema` is passed straight to the API's structured output, which
rejects an ordinary JSON Schema:

```
{"type": "error", "error": {"type": "invalid_request_error",
 "code": "invalid_json_schema",
 "message": "Invalid schema for response_format 'codex_output_schema': In
  context=(), 'additionalProperties' is required to be supplied and to be
  false.", "param": "text.format.schema"}, "status": 400}
```

Exit code 1, and the error object is on stdout rather than stderr. Every
object in the schema needs `additionalProperties: false`, and strict form also
requires `required` to name every declared property. `codex.strict_schema()`
does that conversion on a copy; the payload floor still checks the caller's
own schema, so `looked_at` stays optional in what the launcher accepts back.

## What codex cannot do

No per-tool allow list. `claude -p` has `--tools`, grok has a permission mode;
`codex exec` has only the sandbox. A read-only codex seat can still run shell
commands and open files its catalogue entry did not name, so it is over-granted
relative to its entry. `codex.granted_note()` names the excess rather than
letting the catalogue's word stand.

Depth 0 is not at risk: `codex exec` has no subagent primitive at all.

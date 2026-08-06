# claude -p --json-schema envelope (measured)

Measured on mac-main, 2026-07-31, against `--model opus` (the envelope reported
`claude-opus-5`). Re-measure before trusting any of it against a newer Claude
Code build. This file exists for the same reason as `grok-json.md` beside it: the
seat launcher must not guess key names, and when the envelope changes this is
the baseline that shows what changed.

Command:

    claude -p 'Reply with the single word ok.' --model opus \
      --output-format json \
      --json-schema '{"type":"object","properties":{"word":{"type":"string"}},"required":["word"]}'

`--output-format json` is required. Without it the CLI prints text and the
schema-constrained object never appears as a document.

Observed stdout, one JSON document, keys in the order returned (session id
redacted, costs and token counts shown as shape only):

    {
      "is_error": false,
      "duration_api_ms": <int>,
      "num_turns": 3,
      "stop_reason": "tool_use",
      "session_id": "<uuid, 36 chars>",
      "total_cost_usd": <float>,
      "usage": { "input_tokens": <int>, "cache_creation_input_tokens": <int>,
                 "cache_read_input_tokens": <int>, "output_tokens": <int>,
                 "server_tool_use": {...}, "service_tier": <str>,
                 "cache_creation": {...}, "inference_geo": <str>,
                 "iterations": [<1 item>], "speed": <str> },
      "modelUsage": { "claude-opus-5": { "inputTokens": <int>, "costUSD": <float>,
                                         "contextWindow": <int>, "provider": <str>, ... } },
      "permission_denials": [],
      "terminal_reason": "completed",
      "fast_mode_state": <str>,
      "fast_mode_disabled_reason": <str>,
      "subtype": "success",
      "api_error_status": null,
      "result": "{\"word\":\"ok\"}",
      "structured_output": { "word": "ok" },
      "ttft_ms": <int>,
      "type": "result",
      "duration_ms": <int>,
      "uuid": "<uuid>"
    }

Findings:

- The schema-constrained object is nested under `structured_output`. This is
  the authoritative key path.
- `result` carries the same object double-encoded as a JSON string. Reading it
  instead of `structured_output` would work today and is still wrong: it is the
  transcript's last message, not the CLI's statement of structured output.
- The key is `structured_output`, snake_case. grok's is `structuredOutput`,
  camelCase. The two CLIs do not share a spelling, which is the reason a shared
  extractor across both was not attempted.
- `session_id` is a 36-character UUID. grok calls the same thing `sessionId`.
- Cost is `total_cost_usd`, the same name grok uses, and is a float.
- Exit code on the success path: 0. Whole stdout is one JSON document, no
  preceding prose lines.

`stop_reason` on a successful structured run is `tool_use`, not `end_turn`.
Structured output is delivered as a tool call, so the turn's stop reason is the
tool call rather than the end of the turn. Do not gate on `stop_reason`: the one
measured success value is exactly the value that reads like a failure. Gate on
`is_error` and on the payload's own required keys, and surface `stop_reason` in
the error string so a reader can tell one failure from another.

`num_turns` was 3 for a one-word answer. A turn count is not a work count here.

Not measured, and therefore not coded against:

- the envelope on a schema violation. grok carries `structuredOutputError` for
  this case; whether Claude Code has an equivalent key is unknown, so the
  launcher validates the payload's required keys itself rather than trusting a
  field it has never seen.
- the envelope on a non-zero exit, on a permission denial (the success probe
  returned `permission_denials: []`), and on a timeout.

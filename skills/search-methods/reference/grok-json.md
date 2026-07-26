# grok -p --json-schema envelope (measured)

Measured on 2026-07-26 with grok 0.2.112 on mac-main.

Command:

    grok -p 'Return the single word ok as the field named status.' \
      -m grok-4.5 --effort high --max-turns 3 \
      --json-schema '{"type":"object","properties":{"status":{"type":"string"}},"required":["status"]}'

Observed stdout, verbatim:

    {
      "text": "{\"status\":\"ok\"}",
      "stopReason": "EndTurn",
      "sessionId": "019f9caf-a10b-74c2-90e2-152e33492921",
      "requestId": "4936704c-a41c-497e-966a-bcf682fc5666",
      "thought": "The user wants me to return a JSON object with a field named \"status\" containing the single word \"ok\". This matches the response format specified in the system message.",
      "usage": {
        "input_tokens": 14434,
        "cache_read_input_tokens": 5248,
        "output_tokens": 47,
        "reasoning_tokens": 37,
        "total_tokens": 19729
      },
      "num_turns": 1,
      "total_cost_usd": 0.0307244,
      "total_cost_usd_ticks": 307244000,
      "modelUsage": {
        "grok-4.5-build": {
          "inputTokens": 14434,
          "outputTokens": 47,
          "cacheReadInputTokens": 5248,
          "modelCalls": 1,
          "costUSD": 0.0307244
        }
      },
      "structuredOutput": {
        "status": "ok"
      }
    }

Findings:

- The schema-constrained object is nested under `structuredOutput`.
- Lines preceding the JSON: none. The whole stdout is one JSON document.
- Exit code on success: 0. On schema violation: not measured in this probe (success path only).
- The same schema object also appears double-encoded as a JSON string in the `text` field; `structuredOutput` is the authoritative key path.
- A failed or truncated turn that prints only a prose narration line (no JSON) is not a successful empty result: extract_payload must return None so the caller records ok False / unparseable.

stopReason:

- Observed value on a successful turn: `EndTurn` only.
- The CLI is known to end a turn early without producing structured output; when no payload can be extracted, `run_worker` includes the envelope's `stopReason` in the error string so an early stop is distinguishable from malformed output at a glance.
- Do not whitelist acceptable stop reasons. The only measured value so far is `EndTurn`; guessing the rest would be a constant with no measurement behind it. Surface whatever the envelope carries.

`worker.extract_payload` parses exactly this shape (prefer `structuredOutput`, else bare object, else last balanced JSON object scan) and falls back to scanning for the last balanced JSON object, so a future CLI change degrades to a parse failure rather than to a silently wrong payload.

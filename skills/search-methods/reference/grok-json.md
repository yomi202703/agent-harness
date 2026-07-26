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

## Second measurement: cancelled acquisition worker (2026-07-26)

A 60-turn git-surface acquisition worker was probed directly on 2026-07-26.
Command shape: the same `grok -p ... --json-schema <acquire schema>` path as
`worker.build_command`, with `max_turns=60` on the git surface for window
2026-07. The run was cancelled mid-turn (turn 7 of 60) after authenticating
`gh`, running GitHub searches, and starting to read promising issues.

Keys and values observed that the first (success-path) probe did not show:

- `structuredOutputError`: `"model did not produce structured output"`
- `num_turns`: `7` (partial progress against a 60-turn budget)
- `thought`: multi-turn tool narration (auth, search, issue reads in progress)
- `stopReason`: `Cancelled` (not only `EndTurn`)
- `structuredOutput`: `null`
- `text`: a schema-shaped placeholder, concatenated twice:

      { "queries": [], "hits": 0, "capped": false, "sightings": [] }{ ... same ... }

Finding: while `structuredOutput` is null, `text` can still hold a
schema-shaped object that every required key of the acquire schema accepts.
`extract_payload` would then return that placeholder and `run_worker` would
report `ok`. A cancelled run therefore reads as a worker that searched and
found nothing. The empty-queries gate in acquire caught this specific payload
by luck; a placeholder with any non-empty `queries` list would have closed a
surface on a cancelled run.

That is why `structuredOutputError`, when present and non-empty, is now a
failure in `run_worker` (before payload extraction and the required-keys
floor): it is the CLI's own statement that no schema-constrained output was
produced, and looking for one in `text` goes behind the CLI's back.

`stopReason` is still not whitelisted. Only `EndTurn` was measured on the
success path; this probe adds `Cancelled`, but guessing a full allow-list would
still be a constant with no complete measurement behind it. Gate on
`structuredOutputError` and surface whatever `stopReason` the envelope carries
in the error string so a cancelled run is diagnosable from the ledger without
re-running.

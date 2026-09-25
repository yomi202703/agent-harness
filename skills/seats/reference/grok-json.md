# grok -p --json-schema envelope (measured)

Measured with grok 0.2.112 on mac-main. Re-measure before trusting any of it against a newer grok build.

Two of its constants have already moved on 1.0.0, so read those from `skills/grok-ops/reference/grok-manual.md` instead of from here: `stopReason` is now `end_turn` rather than `EndTurn` (manual 4.1), and a multi-object `text` field takes its last object rather than its first (manual 4.3b). The rest of this file has not been re-measured on 1.0.0.

Command:

    grok -p 'Return the single word ok as the field named status.' \
      -m grok-4.7 --effort high --max-turns 3 \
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
        "grok-4.7-build": {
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

`worker.extract_payload` parses exactly this shape (prefer `structuredOutput`, else bare object, else a scan for the last top-level balanced JSON object), so a future CLI change degrades to a parse failure rather than to a silently wrong payload. Last beats first: 0.2.112 restates an answer by concatenating identical copies, where either copy is the answer, while 1.0.0 can emit a `pending` placeholder before the real one. Only the last object is right on both (manual 4.3b).

## Second measurement: cancelled acquisition worker (2026-07-26)

A 60-turn git-surface acquisition worker was probed directly on 2026-07-26. Command shape: the same `grok -p ... --json-schema <acquire schema>` path as `worker.build_command`, with `max_turns=60` on the git surface for window 2026-07. The run was cancelled mid-turn (turn 7 of 60) after authenticating `gh`, running GitHub searches, and starting to read promising issues.

Keys and values observed that the first (success-path) probe did not show:

- `structuredOutputError`: `"model did not produce structured output"`
- `num_turns`: `7` (partial progress against a 60-turn budget)
- `thought`: multi-turn tool narration (auth, search, issue reads in progress)
- `stopReason`: `Cancelled` (not only `EndTurn`)
- `structuredOutput`: `null`
- `text`: a schema-shaped placeholder, concatenated twice:

      { "queries": [], "hits": 0, "capped": false, "sightings": [] }{ ... same ... }

Finding: while `structuredOutput` is null, `text` can still hold a schema-shaped object that every required key of the acquire schema accepts. `extract_payload` would then return that placeholder and `run_worker` would report `ok`. A cancelled run therefore reads as a worker that searched and found nothing. The empty-queries gate in acquire caught this specific payload by luck; a placeholder with any non-empty `queries` list would have closed a surface on a cancelled run.

A non-empty `structuredOutputError` is a failure in `run_worker`, before payload extraction and the required-keys floor: it is the CLI's own statement that no schema-constrained output was produced, and looking for one in `text` goes behind the CLI's back.

`stopReason` is still not whitelisted. Only `EndTurn` was measured on the success path; this probe adds `Cancelled`, but guessing a full allow-list would still be a constant with no complete measurement behind it. Gate on `structuredOutputError` and surface whatever `stopReason` the envelope carries in the error string so a cancelled run is diagnosable from the ledger without re-running.

## Third measurement: cancelled turn is recoverable via --resume (2026-07-26)

The same git-surface cancelled envelope above was not a lost run. The grok unified log for session `019f9d4f-9831-7330-bc6a-cc918eada7e2` (`~/.grok/logs/unified.jsonl`) showed the run reached `shell.turn.inference_done` at `loop_index: 7` with `prompt_tokens: 38829`, then `shell.handle_prompt.done` with `ok: true` and `total_elapsed_ms: 79658`. There was no error, no limit, and no cancellation event in that log. The envelope's `total_tokens: 199797` is a sum across turns, not a single request, so a context limit is ruled out by measurement. The turn simply ended after a successful tool call (early turn-end), and the work was still in the session.

Resuming that exact session with the same schema and a finish instruction returned, in one turn:

    stopReason: EndTurn, num_turns: 1, structuredOutputError: None
    22 queries, 73 hits, 6 sightings

Command shape that recovered it (explicit session id, never `--continue`):

    grok --resume <sessionId> -p "<finish instruction>" -m grok-4.7 \
      --effort high --max-turns 30 --permission-mode auto \
      --json-schema '<same schema>'

`--resume` with an explicit session id is required. `--continue` / `-c` picks the most recent session for the working directory, and several workers run concurrently from the same directory, so `-c` can attach to another worker's session. `--resume` names the session and cannot cross.

Rule: `run_worker` finishes an interrupted turn before it reports failure by resuming the same session (up to `max_resumes`, default 2) and asking only for structured emission of work already done. That is not a silent retry: a retry re-runs the work; a resume continues the same session. The resume count is returned on `WorkerResult` and written into attempt logs so a recovered cancelled turn is never invisible.

## Fourth measurement: `grok inspect --json`, the resolved environment (2026-08-13)

Measured on grok 1.0.0. This one is not the `-p` envelope: it is the other
half of containment. `deny_rules` on a `WorkerResult` records what the
dispatch site asked for; `grok inspect` records the environment the ask landed
in, and the two are not the same. It costs one subprocess and no model call.

    grok inspect --json          # "the configuration Grok discovers for this directory"

Top-level keys observed: `grokVersion`, `channel`, `cwd`, `projectRoot`,
`projectTrusted`, `projectInstructions`, `permissions`, `loginPolicy`,
`hooks`, `skills`, `agents`, `plugins`, `marketplaces`, `mcpServers`,
`lspServers`, `configSources`, `externalCompat`, `configWarnings`.

`grok.inspect_environment` keeps ten of them and drops the rest on purpose.
`skills` alone was 105 entries on this machine and `projectInstructions` names
paths into the operator's home; a ledger that recorded them would accumulate a
copy of someone's config as a side effect of recording permissions.

### The count is per directory, and the spread is large

Same machine, same minute:

    ~/harness/agent-harness    permissions.loaded 86
    ~/.claude                  permissions.loaded 40
    a fresh mktemp dir         permissions.loaded 40, projectRoot null

This is why the capture is keyed by launcher root rather than taken once for
the run. A panel whose writing seat sits in its own worktree has two resolved
environments, and reporting the run root's for both would attribute one seat's
containment to another.

### `permissions.sources` is not full provenance

The field names *some* of the files, and reconciling the counts shows which
are missing. In `agent-harness`, `sources` listed one file:

    ~/harness/agent-harness/.claude/settings.local.json   46 rules
    ~/.claude/settings.json                               17 rules  (not named)
    ~/.claude/settings.local.json                         23 rules  (not named)
                                                          ---------
                                                          86 = loaded

and under `~/.claude`, `sources` listed one file holding 23 rules while
reporting 40 loaded -- 17 + 23, the same two user-level files.

Both sums reconcile exactly, so the **count is sound and the list is partial**.
Read `sources` as "files inspect named", never as "where the rules came from".
The seats screen says `(1 source named)` rather than `from 1 file` for this
reason alone.

Counted by loading each named settings file and summing the lengths of its
`permissions.*` arrays -- a second route to a number that inspect reports
once, and the route that caught the partial list.

### `projectTrusted` has no observed false

Every directory probed reported `true`, including a fresh `mktemp` directory
with `projectRoot: null`. A committed deny rule is inert until its folder is
trusted and 1.0.0 has no flag to grant that, so the field is worth recording;
but nothing here establishes what a false looks like or when it appears. The
seats screen prints the flag and does not interpret it.

### `externalCompat.cells`

Thirteen cells, `{vendor, surface, enabled, source}`, flattened to
`vendor.surface -> enabled`. Read them **against** `permissions.loaded`, not
instead of it: the `claude.rules` cell is measured to display OFF while the
rules still load (`grok-manual.md` §4.3d). A cell says what was asked for; the
count says what happened.

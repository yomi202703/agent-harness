#!/usr/bin/env python3
"""Launch one opus worker and return its schema-constrained payload.

seats runs every seat on grok except the refuter, which must sit on a
different vendor: an all-grok panel buys breadth but not independence, and a
seat meant to kill the other seats' claims is exactly where that matters.

arena/scripts/worker.py hardcodes the grok binary. It is not generalised
here. arena is its only caller, and pushing a runtime axis into a shared
module hands arena a branch it never asked for -- the same reason gh-seek's
reading budget was kept out of vet.py.

There is no resume path. A resume asks a live session to emit work it already
did; the failure it recovers from was measured on grok, not here. Until the
same interruption is measured on this CLI, a dead opus seat is a hole.

Schema shape is validated before any command is built or any runner is
called. A schema without a non-empty required list of strings raises
ValueError (caller programming error), not a WorkerResult: a seats
orchestrator that treated every failure as one dead seat would otherwise run
many seats against a broken schema before anyone noticed.

The payload floor is presence-and-not-null only: every name in
schema["required"] must be a key of a dict payload whose value is not None.
Wrong types still pass. There is no JSON Schema validator in the standard
library; inventing a partial one would be worse than this honest limit.

The envelope this parses is recorded in reference/opus-json.md with the
command that measured it.
"""

import json
import subprocess
import sys
import os

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))),
    "arena", "scripts",
))

# Import WorkerResult and the schema gate from arena's worker. _validate_schema
# is a private name; importing it is still right. The lesson (a schema that
# demands nothing disables the payload floor) lives there, and a second copy
# would let the two drift apart. Do not "clean up" this import by re-copying
# the function into this module.
from worker import WorkerResult, _validate_schema  # noqa: E402

MODEL = "opus"
TIMEOUT = 900
PAYLOAD_KEY = "structured_output"
SESSION_KEY = "session_id"
COST_KEY = "total_cost_usd"

# Catalogue for the refuter seat (reference/seats.md): tools: read, grep.
# --tools bounds availability; --allowedTools bounds what may run without
# asking. Both must match the catalogue. Glob is not listed there.
REFUTER_TOOLS = "Read,Grep"
REFUTER_ALLOWED_TOOLS = "Read Grep"

# Diagnostic envelope fields to surface when is_error is true. Payload is
# never put in the error string; reference/opus-json.md says gate on is_error
# and surface stop_reason so one failure is distinguishable from another.
_ERROR_DIAG_KEYS = (
    "stop_reason",
    "subtype",
    "terminal_reason",
    "api_error_status",
)


def build_command(prompt, schema, model=MODEL):
    _validate_schema(schema)
    try:
        schema_json = json.dumps(schema)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "schema must be JSON serialisable "
            f"(argument 'schema'): {exc}"
        ) from exc
    return [
        "claude", "-p", prompt,
        "--model", model,
        "--output-format", "json",
        "--tools", REFUTER_TOOLS,
        "--allowedTools", REFUTER_ALLOWED_TOOLS,
        "--json-schema", schema_json,
    ]


def _subprocess_runner(cmd, timeout):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def _missing_required(payload, schema):
    """Return missing required key names, or a not-an-object marker.

    Presence-and-not-null floor only: a required key whose value is None
    counts as missing. Wrong types still pass (no full JSON Schema check).
    """
    if not isinstance(payload, dict):
        return ["(payload is not an object)"]
    return [
        name for name in schema["required"]
        if name not in payload or payload[name] is None
    ]


def _cost_usd(envelope):
    """Extract total_cost_usd; bool is not a cost (isinstance(True, int))."""
    cost = envelope.get(COST_KEY)
    if isinstance(cost, bool):
        return None
    if isinstance(cost, (int, float)):
        return float(cost)
    return None


def _error_from_envelope(envelope):
    """Build a diagnostic error string from measured envelope fields only."""
    parts = []
    for key in _ERROR_DIAG_KEYS:
        if key not in envelope:
            continue
        value = envelope[key]
        if value is None:
            continue
        parts.append(f"{key}={value}")
    if parts:
        return "is_error: " + ", ".join(parts)
    return "is_error: true"


def run_opus_worker(prompt, schema, label, timeout=TIMEOUT, runner=None):
    # Validate schema before building or running: malformed schema is a
    # programming error (ValueError), not a dead-seat WorkerResult.
    runner = runner or _subprocess_runner
    cmd = build_command(prompt, schema)
    try:
        code, stdout, stderr = runner(cmd, timeout)
    except Exception as exc:
        return WorkerResult(False, None, f"{type(exc).__name__}: {exc}", label)
    if code != 0:
        return WorkerResult(
            False, None, f"exit {code}: {(stderr or '').strip()[:400]}", label,
        )
    try:
        envelope = json.loads(stdout)
    except (TypeError, ValueError):
        return WorkerResult(
            False, None, f"unparseable envelope: {(stdout or '').strip()[:400]}",
            label,
        )
    if not isinstance(envelope, dict):
        return WorkerResult(False, None, "envelope is not an object", label)
    session_id = envelope.get(SESSION_KEY) or None
    cost = _cost_usd(envelope)
    if envelope.get("is_error"):
        return WorkerResult(
            False, None, _error_from_envelope(envelope), label,
            cost_usd=cost, invocations=1, session_id=session_id,
        )
    payload = envelope.get(PAYLOAD_KEY)
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (TypeError, ValueError):
            return WorkerResult(
                False, None, f"payload is not JSON: {payload[:400]}", label,
                cost_usd=cost, invocations=1, session_id=session_id,
            )
    missing = _missing_required(payload, schema)
    if missing:
        return WorkerResult(
            False, None, f"missing required keys: {', '.join(missing)}", label,
            cost_usd=cost, invocations=1, session_id=session_id,
        )
    return WorkerResult(True, payload, None, label, cost_usd=cost,
                        invocations=1, session_id=session_id)

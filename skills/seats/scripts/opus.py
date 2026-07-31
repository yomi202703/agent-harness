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

from worker import WorkerResult  # noqa: E402

MODEL = "opus"
TIMEOUT = 900
PAYLOAD_KEY = "structured_output"
SESSION_KEY = "session_id"
COST_KEY = "total_cost_usd"


def build_command(prompt, schema, model=MODEL):
    return [
        "claude", "-p", prompt,
        "--model", model,
        "--output-format", "json",
        "--allowedTools", "Read Grep Glob",
        "--json-schema", json.dumps(schema),
    ]


def _subprocess_runner(cmd, timeout):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def _missing_required(payload, schema):
    required = schema.get("required") or []
    if not isinstance(payload, dict):
        return list(required)
    return [name for name in required if name not in payload]


def run_opus_worker(prompt, schema, label, timeout=TIMEOUT, runner=None):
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
    cost = envelope.get(COST_KEY)
    cost = cost if isinstance(cost, (int, float)) else None
    if envelope.get("is_error"):
        return WorkerResult(
            False, None, str(envelope.get(PAYLOAD_KEY))[:400], label,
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

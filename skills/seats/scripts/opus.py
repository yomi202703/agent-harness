#!/usr/bin/env python3
"""Launch one opus worker and return its schema-constrained payload.

One runtime per module, which is why this file exists. Pushing a runtime axis
into the shared launcher would hand every seat a branch it never asked for; a
second CLI is better as a second module than as a flag, and which module a
seat gets is the `launcher` field in runtimes.py.

This is the runtime a `contrast` seat lands on when the panel's default is an
OpenAI one: a panel drawn from a single provider buys breadth but not
independence, and the seat meant to kill the other seats' claims is exactly
where that matters.

There is no resume path in the sense worker.py means. A resume asks a live
session to emit work it already did; the failure it recovers from was measured
elsewhere, not here. Until the same interruption is measured on this CLI, a
dead opus seat is a hole.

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

import inspect
import json
import subprocess

# Import WorkerResult and the schema gate from worker.py, this skill's shared
# launcher. _validate_schema is a private name; importing it is still right.
# The lesson (a schema that demands nothing disables the payload floor) lives
# there, and a second copy would let the two drift apart. Do not "clean up"
# this import by re-copying the function into this module.
import runtimes
from worker import (WorkerResult, _validate_schema, _usage_from_envelope,
                    _model_from_envelope)

# Declared once, in this plan's row in the table.
MODEL = runtimes.get("opus").model
TIMEOUT = 1800
PAYLOAD_KEY = "structured_output"
SESSION_KEY = "session_id"
COST_KEY = "total_cost_usd"

# Abstract catalogue tokens -> Claude Code tool names. Allow list, never deny
# list: a seat must not open seats (depth 0). Claude Code has no spawn_subagent
# equivalent in this map either. Both --tools (availability) and
# --allowedTools (what may run without asking) receive the mapped names.
_OPUS_TOOL_MAP = {
    "read": ("Read",),
    "grep": ("Grep",),
    "list": ("Glob",),
    "shell": ("Bash",),
    "edit": ("Edit",),
    "web": ("WebSearch", "WebFetch"),
}

# Diagnostic envelope fields to surface when is_error is true. Payload is
# never put in the error string; reference/opus-json.md says gate on is_error
# and surface stop_reason so one failure is distinguishable from another.
_ERROR_DIAG_KEYS = (
    "stop_reason",
    "subtype",
    "terminal_reason",
    "api_error_status",
)


def map_tools(tools):
    """Map abstract catalogue tools to Claude Code names.

    tools is an iterable of abstract tokens, or None (no binding). An unknown
    token raises ValueError naming it -- never a silent omission.
    """
    if tools is None:
        return None
    mapped = []
    for token in tools:
        names = _OPUS_TOOL_MAP.get(token)
        if names is None:
            raise ValueError(
                f"unmapped tool token {token!r} "
                f"(known: {', '.join(_OPUS_TOOL_MAP)})"
            )
        mapped.extend(names)
    return mapped


def build_command(prompt, schema, tools=None, model=MODEL, resume=None):
    """Build a claude -p command.

    resume is a session id from an earlier run's envelope; `claude -p --resume
    <sid>` continues that session (measured 2026-09-02: same session_id back,
    earlier turns recalled, structured_output returned, prompt cache read).
    It is a continuation path, never recovery of a failed run.

    tools is an iterable of abstract catalogue tokens. When present and
    non-empty, both --tools (comma-separated) and --allowedTools
    (space-separated) receive the mapped Claude Code names. Empty or None
    omits both flags.
    """
    _validate_schema(schema)
    try:
        schema_json = json.dumps(schema)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "schema must be JSON serialisable "
            f"(argument 'schema'): {exc}"
        ) from exc
    cmd = [
        "claude", "-p", prompt,
        "--model", model,
        "--output-format", "json",
    ]
    mapped = map_tools(tools)
    if mapped:
        cmd.extend(["--tools", ",".join(mapped)])
        cmd.extend(["--allowedTools", " ".join(mapped)])
    cmd.extend(["--json-schema", schema_json])
    if resume:
        cmd.extend(["--resume", str(resume)])
    return cmd


def _subprocess_runner(cmd, timeout, cwd=None):
    proc = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd,
        stdin=subprocess.DEVNULL,  # claude -p waits 3s for piped stdin otherwise
    )
    return proc.returncode, proc.stdout, proc.stderr


def _call_runner(runner, cmd, timeout, cwd=None):
    """Invoke runner; pass cwd only when the runner accepts it.

    Contract: injected runners are (cmd, timeout) -> (code, stdout, stderr).
    The default runner also takes cwd=None and forwards it to subprocess.run.
    Signature inspection keeps the two-arg contract working without a
    try/except that would swallow TypeError raised inside a runner.
    """
    try:
        sig = inspect.signature(runner)
    except (TypeError, ValueError):
        return runner(cmd, timeout)
    params = sig.parameters
    if "cwd" in params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    ):
        return runner(cmd, timeout, cwd=cwd)
    return runner(cmd, timeout)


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


def run_opus_worker(prompt, schema, label, tools=None, timeout=TIMEOUT,
                    runner=None, cwd=None, permission="read", resume=None):
    # permission is accepted and unused: dispatch passes it to every launcher
    # uniformly, and this runtime has no measured deny-rule route. Adding
    # claude deny flags here without measuring them would put an unverified
    # containment claim in the run record, which is worse than the honest gap
    # the empty deny_rules leaves.
    # Validate schema before building or running: malformed schema is a
    # programming error (ValueError), not a dead-seat WorkerResult.
    runner = runner or _subprocess_runner
    cmd = build_command(prompt, schema, tools=tools, resume=resume)
    try:
        code, stdout, stderr = _call_runner(runner, cmd, timeout, cwd=cwd)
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
    tokens = _usage_from_envelope(envelope)
    # claude spells the receipt the same way grok does: modelUsage keyed by
    # the model that answered (reference/opus-json.md). codex has no
    # equivalent on any surface, measured 2026-08-13, so codex results carry
    # None here and the ledger prints "-".
    ran = _model_from_envelope(envelope)
    if envelope.get("is_error"):
        return WorkerResult(
            False, None, _error_from_envelope(envelope), label,
            cost_usd=cost, invocations=1, session_id=session_id,
            tokens=tokens, resolved_model=ran,
        )
    payload = envelope.get(PAYLOAD_KEY)
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (TypeError, ValueError):
            return WorkerResult(
                False, None, f"payload is not JSON: {payload[:400]}", label,
                cost_usd=cost, invocations=1, session_id=session_id,
                tokens=tokens, resolved_model=ran,
            )
    missing = _missing_required(payload, schema)
    if missing:
        return WorkerResult(
            False, None, f"missing required keys: {', '.join(missing)}", label,
            cost_usd=cost, invocations=1, session_id=session_id,
            tokens=tokens, resolved_model=ran,
        )
    return WorkerResult(True, payload, None, label, cost_usd=cost,
                        invocations=1, session_id=session_id,
                        tokens=tokens, resolved_model=ran)

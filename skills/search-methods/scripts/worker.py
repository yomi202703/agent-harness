"""Launch one grok worker and return its schema-constrained payload.

A worker failure is data, not an exception: the caller records the window as
`partial` and the saturation counter skips it. Never retry silently and never
substitute a default payload, because either would make a dead worker look like
a worker that found nothing.

KeyboardInterrupt and SystemExit propagate through run_worker (only Exception
is caught), intentionally, so interruption is not swallowed.

The envelope this parses is recorded in reference/grok-json.md with the command
that measured it.
"""

import json
import subprocess
from dataclasses import dataclass

MODEL = "grok-4.5"
EFFORT = "high"
TIMEOUT = 900


@dataclass
class WorkerResult:
    ok: bool
    payload: dict
    error: str
    label: str


def build_command(prompt, schema, label, model=MODEL, effort=EFFORT, max_turns=25):
    try:
        schema_json = json.dumps(schema)
    except (TypeError, ValueError) as exc:
        # Schema is authored in-repo, never worker data: a non-serialisable
        # value is a caller bug. Fail loudly rather than turning it into a
        # WorkerResult failure.
        raise ValueError(
            "schema must be JSON serialisable "
            f"(argument 'schema'): {exc}"
        ) from exc
    return [
        "grok", "-p", prompt,
        "-m", model,
        "--effort", effort,
        "--max-turns", str(max_turns),
        "--permission-mode", "auto",
        "--json-schema", schema_json,
    ]


def extract_payload(stdout):
    """Return the schema-constrained object, or None if unparseable.

    Measured envelope (reference/grok-json.md): whole stdout is one JSON
    document whose schema object lives under the key structuredOutput.
    Bare objects and leading-noise-then-object remain supported so unit tests
    and degraded CLI shapes still parse without inventing a default payload.
    """
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict):
        structured = parsed.get("structuredOutput")
        if isinstance(structured, dict):
            return structured
        # Bare schema object (no measured envelope keys).
        if "structuredOutput" not in parsed and "stopReason" not in parsed:
            return parsed
        # Envelope present but no usable structuredOutput: try text field.
        raw_text = parsed.get("text")
        if isinstance(raw_text, str):
            try:
                inner = json.loads(raw_text)
            except json.JSONDecodeError:
                inner = None
            if isinstance(inner, dict):
                return inner
        return None
    decoder = json.JSONDecoder()
    last = None
    for index in range(len(text)):
        if text[index] != "{":
            continue
        try:
            candidate, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict):
            last = candidate
    if last is None:
        return None
    structured = last.get("structuredOutput")
    if isinstance(structured, dict):
        return structured
    if "structuredOutput" not in last and "stopReason" not in last:
        return last
    return None


def _parse_envelope(stdout):
    """Return the top-level JSON object if stdout is one, else None."""
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict):
        return parsed
    return None


def _missing_required_keys(payload, schema):
    """Return required key names absent from payload.

    This is not a full JSON Schema validator. The whole check is: payload must
    be a dict, and every name in schema["required"] (when present) must be a
    key of that dict. Extra keys, types, and nested schemas are not checked.
    """
    if not isinstance(payload, dict):
        return ["(payload is not an object)"]
    if not isinstance(schema, dict):
        return []
    required = schema.get("required")
    if not isinstance(required, list):
        return []
    return [name for name in required if name not in payload]


def _subprocess_runner(cmd, timeout):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def run_worker(prompt, schema, label, model=MODEL, effort=EFFORT, max_turns=25,
               timeout=TIMEOUT, runner=None):
    runner = runner or _subprocess_runner
    # build_command raises ValueError on a non-serialisable schema (caller bug);
    # that must not be folded into WorkerResult.
    cmd = build_command(prompt, schema, label, model, effort, max_turns)
    try:
        code, stdout, stderr = runner(cmd, timeout)
    except Exception as exc:
        return WorkerResult(False, None, f"{type(exc).__name__}: {exc}", label)
    if code != 0:
        return WorkerResult(False, None, f"exit {code}: {stderr.strip()[:400]}", label)
    envelope = _parse_envelope(stdout)
    if envelope is not None:
        env_error = envelope.get("error")
        if isinstance(env_error, str) and env_error.strip():
            return WorkerResult(False, None, env_error, label)
    payload = extract_payload(stdout)
    if payload is None:
        snippet = (stdout or "").strip()[:400]
        stop = None
        if envelope is not None:
            stop = envelope.get("stopReason")
        if stop:
            err = f"unparseable payload (stopReason={stop}): {snippet}"
        else:
            err = f"unparseable payload: {snippet}"
        return WorkerResult(False, None, err, label)
    missing = _missing_required_keys(payload, schema)
    if missing:
        return WorkerResult(
            False, None,
            f"missing required keys: {', '.join(str(k) for k in missing)}",
            label,
        )
    return WorkerResult(True, payload, None, label)

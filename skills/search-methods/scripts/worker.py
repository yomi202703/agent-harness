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


def _validate_schema(schema):
    """Fail loudly on a malformed schema before any command is built.

    Every schema in this project is authored in-repo, never worker data.
    A malformed schema is a programming error. The required-keys floor in
    run_worker only checks names listed under schema["required"]; a schema
    that demands nothing gives that floor nothing to check, and a worker
    could then return the envelope itself or an empty object and read as an
    answer. Requiring a non-empty required list of strings is deliberate.
    """
    if not isinstance(schema, dict):
        raise ValueError(
            "schema must be a dict "
            f"(argument 'schema'): got {type(schema).__name__}"
        )
    if "required" not in schema:
        raise ValueError(
            "schema must include a non-empty 'required' list "
            "(argument 'schema')"
        )
    required = schema["required"]
    if not isinstance(required, list):
        raise ValueError(
            "schema['required'] must be a list "
            f"(argument 'schema'): got {type(required).__name__}"
        )
    if len(required) == 0:
        raise ValueError(
            "schema['required'] must be non-empty "
            "(argument 'schema'): an empty required list disables the "
            "payload floor"
        )
    for index, name in enumerate(required):
        if not isinstance(name, str):
            raise ValueError(
                "schema['required'] entries must be strings "
                f"(argument 'schema'): index {index} is "
                f"{type(name).__name__}"
            )


def build_command(prompt, schema, label, model=MODEL, effort=EFFORT, max_turns=25):
    # Schema shape first: malformed required would skip or crash the floor.
    _validate_schema(schema)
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


def _first_balanced_object(text):
    """Return the first balanced JSON object in text, or None.

    First beats last: when the model restates the same answer by concatenating
    copies (or emits a second divergent object), the first is the one it
    committed to. Taking the last would flip the answer under restatement.
    """
    if not text:
        return None
    decoder = json.JSONDecoder()
    for index in range(len(text)):
        if text[index] != "{":
            continue
        try:
            candidate, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict):
            return candidate
    return None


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
                # Concatenated restatements of the schema object make whole-
                # field loads fail; take the first balanced object (first beats
                # last: see _first_balanced_object).
                inner = _first_balanced_object(raw_text)
            if isinstance(inner, dict):
                return inner
        return None
    # Raw stdout fallback: first balanced object (first beats last for the
    # same restatement reason as the text-field path above).
    first = _first_balanced_object(text)
    if first is None:
        return None
    structured = first.get("structuredOutput")
    if isinstance(structured, dict):
        return structured
    if "structuredOutput" not in first and "stopReason" not in first:
        return first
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


def _structured_output_error_message(envelope):
    """Return a failure message if structuredOutputError is present, else None.

    Empty, whitespace-only, or falsy non-string values are treated as absent.
    A truthy non-string (for example a dict) counts as present and is rendered
    with repr. The envelope's stopReason is always surfaced so a cancelled run
    is diagnosable from the ledger; stopReason is not whitelisted (only EndTurn
    has been measured on the success path; see reference/grok-json.md).
    """
    so_err = envelope.get("structuredOutputError")
    if so_err is None:
        return None
    if isinstance(so_err, str):
        if not so_err.strip():
            return None
        err_text = so_err
    elif so_err:
        err_text = repr(so_err)
    else:
        return None
    stop = envelope.get("stopReason")
    return f"structuredOutputError: {err_text} (stopReason={stop})"


def _missing_required_keys(payload, schema):
    """Return required key names absent from payload.

    This is not a full JSON Schema validator. The whole check is: payload must
    be a dict, and every name in schema["required"] must be a key of that
    dict. Extra keys, types, and nested schemas are not checked. Schema shape
    (dict, non-empty required list of strings) is enforced in build_command.
    """
    if not isinstance(payload, dict):
        return ["(payload is not an object)"]
    return [name for name in schema["required"] if name not in payload]


def validate_object_list(items, required_fields):
    """Return problems for list elements missing required names or not objects.

    run_worker floors a payload on the schema's top-level required keys only.
    Stages that then walk a list of objects must check each element's shape
    themselves; this helper is that shared check. Each problem names the index
    and the missing or wrongly typed field. A well formed list returns [].

    Callers differ on purpose: merge raises on any problem because it writes to
    the ledger and must not act on a batch it does not understand; crosscheck
    records a problem as an unevaluated finding and keeps good rows, because it
    only produces a report.
    """
    if not isinstance(items, list):
        return [f"expected list, got {type(items).__name__}"]
    problems = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            problems.append(
                f"index {index}: expected object, got {type(item).__name__}"
            )
            continue
        for name in required_fields:
            if name not in item:
                problems.append(f"index {index}: missing field {name!r}")
    return problems


def _subprocess_runner(cmd, timeout):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def run_worker(prompt, schema, label, model=MODEL, effort=EFFORT, max_turns=25,
               timeout=TIMEOUT, runner=None):
    runner = runner or _subprocess_runner
    # build_command raises ValueError on a malformed or non-serialisable
    # schema (caller bug); that must not be folded into WorkerResult.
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
        # structuredOutputError is the CLI's statement that no schema-
        # constrained output was produced. Looking in text would go behind
        # the CLI's back (a cancelled run can leave a schema-shaped
        # placeholder there). Gate before extract_payload and the required-
        # keys floor so the error names the cancellation, not a missing key.
        so_error_msg = _structured_output_error_message(envelope)
        if so_error_msg is not None:
            return WorkerResult(False, {}, so_error_msg, label)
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

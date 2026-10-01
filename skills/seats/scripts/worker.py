"""The shared worker machinery: schema gate, envelope parsing, usage, cost.

Every launcher (grok.py, opus.py, codex.py, chatgpt.py) imports the parsing
half of this module rather than re-copying it. The launching half below still
builds one CLI's argv and is kept because it is the vehicle the shared parsers
are tested through; no dispatch path calls it. A seat is launched by its own
runtime's launcher, chosen from the table in runtimes.py.

A worker failure is data, not an exception: the caller records the failure and
carries on with it recorded. Never retry silently and never substitute a
default payload, because either would make a dead worker look like a worker
that found nothing.

This launcher was written for `search-methods`, moved to `arena` on 2026-07-31
when that skill was retired (d-ah-20260731-001), and moved here on 2026-08-06
when `arena` was retired in turn (d-ah-20260806-002). seats is its only caller
now, so there is still exactly one copy.

Resume is not a silent retry. A retry re-runs the work and can make a dead
worker look like a worker that found nothing. A resume continues the SAME
session (via --resume with an explicit session id) and asks only for the
structured emission of work already done. It is used when an interrupted turn
left recoverable work in the session but no usable structured payload. The
resume count is returned on WorkerResult so the attempt is never invisible.

KeyboardInterrupt and SystemExit propagate through run_worker (only Exception
is caught), intentionally, so interruption is not swallowed.

The envelope this parses is recorded in reference/grok-json.md with the command
that measured it.
"""

import json
import subprocess
from dataclasses import dataclass

MODEL = "grok-4.7"
EFFORT = "high"
TIMEOUT = 1800

# Measured finish instruction for an interrupted acquisition turn. Must not
# invite new work: only the structured emission of work already done.
FINISH_INSTRUCTION = (
    "Finish now. Emit the structured result for the work you already did: the "
    "queries you ran, the total hits, whether the count looked capped, and every "
    "sighting you confirmed. Do not start new searches."
)


@dataclass
class WorkerResult:
    ok: bool
    payload: dict
    error: str
    label: str
    resumes: int = 0
    # What this call consumed. `cost_usd` is the sum over every invocation the
    # call made, the first plus each resume, because a resume is billed
    # separately and reporting only the last one would understate a run that
    # needed two. None means no invocation reported a cost, which is not the
    # same as a run that cost nothing: a gate that renders "instrument absent"
    # as a real value is a failure shape this harness has already been bitten
    # by, so the absent case stays absent.
    cost_usd: "float | None" = None
    invocations: int = 0
    # The session the last invocation ran under, kept because the resume path
    # otherwise has no record of which session it would resume after the
    # process exits.
    session_id: "str | None" = None
    # Normalised token counts, summed over every invocation this call made,
    # under the same rule cost_usd already follows: None is an absent
    # instrument, not zero. Three keys, not the envelope verbatim, because the
    # three CLIs spell usage differently and nothing downstream should learn
    # three spellings. Cumulative across turns, which is why it cannot answer
    # "did one request cross 200k" -- see _usage_from_envelope.
    tokens: "dict | None" = None
    # What actually answered, read off the CLI's own receipt rather than off
    # the request. See _model_from_envelope: the launcher's `model` argument
    # says what was asked for, and only this says what replied. None is an
    # absent instrument, under the same rule as cost_usd and tokens.
    resolved_model: "str | None" = None
    # The containment this call launched under, as the rules actually placed
    # on the command line. Recorded because grok-manual.md §9.4's open item is
    # that no dispatcher records the mode it ran under, so "was that seat
    # contained?" is unanswerable for the whole history. A launcher that
    # passes no rules leaves this an empty tuple, which is a different claim
    # from None: empty means measured-and-none, None means never reported.
    deny_rules: "tuple | None" = None
    # What the sandbox grants beyond the seat's catalogue tools, as one
    # sentence, or "" when nothing exceeds. A launcher whose containment is a
    # coarse level rather than a per-tool allow list over-grants by
    # construction, and until this reached the row the sentence naming it was
    # computed by codex.granted_note and shown to nobody: the function had no
    # production caller at all while its own docstring said it was "returned on
    # the result so a reader of a run directory sees the over-grant". None is
    # an absent instrument, under the same rule as deny_rules.
    granted_beyond: "str | None" = None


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


def _schema_json(schema):
    """Validate and serialise schema, or raise ValueError naming schema."""
    _validate_schema(schema)
    try:
        return json.dumps(schema)
    except (TypeError, ValueError) as exc:
        # Schema is authored in-repo, never worker data: a non-serialisable
        # value is a caller bug. Fail loudly rather than turning it into a
        # WorkerResult failure.
        raise ValueError(
            "schema must be JSON serialisable "
            f"(argument 'schema'): {exc}"
        ) from exc


def build_command(prompt, schema, label, model=MODEL, effort=EFFORT, max_turns=25):
    # No --permission-mode flag. Under auto the CLI cancels shell commands
    # while still exiting 0; under acceptEdits it cancels file creation the
    # same way, and dontAsk reproduces on 1.0.0 in a trusted cwd with no
    # --allow form able to lift it. A cancelled turn can return a fluent
    # sentence describing work it never did, so the flag costs the caller the
    # side effect and the evidence at once (d-ah-20260731-015, superseded by d-ah-20260802-011,
    # skills/grok-ops/reference/grok-manual.md §4.2). A headless run that must
    # not stall on approval takes --always-approve, which is a different
    # subsystem, paired with a bound --tools.
    # Schema shape first: malformed required would skip or crash the floor.
    schema_json = _schema_json(schema)
    return [
        "grok", "-p", prompt,
        "-m", model,
        "--effort", effort,
        "--max-turns", str(max_turns),
        "--json-schema", schema_json,
    ]


def build_resume_command(session_id, schema, label, model=MODEL, effort=EFFORT,
                         max_turns=25):
    """Build a resume command for an interrupted session.

    Uses --resume with an explicit session id, never -c/--continue: several
    workers run concurrently from the same directory, so --continue can attach
    to another worker's session. --resume names the session and cannot cross.
    """
    schema_json = _schema_json(schema)
    return [
        "grok",
        "--resume", session_id,
        "-p", FINISH_INSTRUCTION,
        "-m", model,
        "--effort", effort,
        "--max-turns", str(max_turns),
        "--json-schema", schema_json,
    ]


def _last_balanced_object(text):
    """Return the last top-level balanced JSON object in text, or None.

    Last beats first. Two shapes put more than one object in a text field and
    they point opposite ways, so only one choice is right in both:

    - Restatement (measured on 0.2.112): the model concatenates two copies of
      the same object. The copies are identical, so either one is the answer.
    - Pending placeholder (measured on 1.0.0): the model emits a "pending"
      placeholder first and the real answer after it, leaving structuredOutput
      null. Only the last object is the answer.

    Taking the first therefore returns a placeholder on the newer shape while
    gaining nothing on the older one.

    Scanning is top-level only: after an object decodes, the cursor jumps past
    it rather than into it, so a nested child is never mistaken for a sibling.
    A naive last-match scan would return the innermost object of a single
    nested one (grok-manual.md 4.3b).
    """
    if not text:
        return None
    decoder = json.JSONDecoder()
    last = None
    index = 0
    while index < len(text):
        if text[index] != "{":
            index += 1
            continue
        try:
            candidate, end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            index += 1
            continue
        if isinstance(candidate, dict):
            last = candidate
        index += end
    return last


def extract_payload(stdout):
    """Return the schema-constrained object, or None if unparseable.

    Measured envelope: whole stdout is one JSON document whose schema object
    lives under the key structuredOutput. Bare objects and
    leading-noise-then-object remain supported so unit tests and degraded CLI
    shapes still parse without inventing a default payload.

    The text field is read only when the envelope carries no
    structuredOutputError. That gate lives in _evaluate_run, before this
    function, because a cancelled run can leave a schema-shaped placeholder in
    text that satisfies every required key (grok-manual.md 4.4). Reaching text
    past a live error would report a healthy worker that found nothing.

    reference/grok-json.md was measured on 0.2.112 and records the opposite
    rule for multi-object text. The manual supersedes it; see
    _last_balanced_object.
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
                # More than one object in the field makes a whole-field load
                # fail; take the last (see _last_balanced_object).
                inner = _last_balanced_object(raw_text)
            if isinstance(inner, dict):
                return inner
        return None
    # Raw stdout fallback: last balanced object, for the same reason as the
    # text-field path above.
    last = _last_balanced_object(text)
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


def _session_id_from_envelope(envelope):
    """Return a non-empty sessionId string from envelope, else None."""
    if not isinstance(envelope, dict):
        return None
    sid = envelope.get("sessionId")
    if isinstance(sid, str) and sid.strip():
        return sid
    return None


def _cost_from_envelope(envelope):
    """Return the invocation's cost in USD as a float, else None.

    None and 0.0 are different answers. None means the envelope carried no cost
    field at all, so this invocation's cost is unknown; 0.0 means the CLI
    reported zero. Summing them as if both were numbers would turn "we never
    measured this" into "this was free", which is the shape of failure where an
    absent instrument prints a real value.

    `total_cost_usd_ticks` is preferred when present because it is an integer
    and does not accumulate float error over a summed run; the reference
    envelope in `reference/grok-json.md` carries 307244000 ticks beside
    0.0307244 dollars, so one tick is 1e-9 USD.
    """
    if not isinstance(envelope, dict):
        return None
    ticks = envelope.get("total_cost_usd_ticks")
    if isinstance(ticks, int) and not isinstance(ticks, bool):
        return ticks / 1e9
    cost = envelope.get("total_cost_usd")
    if isinstance(cost, bool):
        return None
    if isinstance(cost, (int, float)):
        return float(cost)
    return None


# The three usage spellings measured in reference/{grok,opus}-json.md and
# codex-ops' codex-manual.md §2,
# mapped onto one vocabulary. cache_creation_input_tokens (opus only) has no
# twin in the other two and is deliberately dropped rather than folded into
# cached_input_tokens: summing unlike things to make a column line up is how a
# ledger starts lying.
_USAGE_KEYS = {
    "input_tokens": ("input_tokens",),
    "cached_input_tokens": ("cache_read_input_tokens", "cached_input_tokens"),
    "output_tokens": ("output_tokens",),
}


def _int_or_none(value):
    """Return value as int, or None. bool is not an int here (True is not 1)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _model_from_envelope(envelope):
    """Return the model that actually answered, as reported by the CLI.

    This is deliberately not the model the dispatch asked for. `model` is a
    request; this is a receipt. They come apart in two ways that both cost:
    a dispatch that pins nothing gets whatever the vendor currently defaults
    to, and the vendor moved that default on 2026-08-12 without any dispatch
    saying so. The field is the key of `modelUsage`, so it tracks what ran
    rather than echoing what was asked (grok-manual.md §7).

    grok and claude both spell it as the keys of `modelUsage` (grok-json.md,
    opus-json.md), so one reader serves both. The codex launcher's envelope
    has no such block (codex-ops' codex-manual.md §3 says where the receipt
    is instead), so its results report None here.

    None means the envelope carried no such block, the absent-instrument case
    `cost_usd` and `tokens` already handle the same way: absent is not the
    same as a run that used no model. It is deliberately not backfilled from
    the launcher's `model` argument, which would put a request where a receipt
    belongs -- the one thing this field exists to prevent.
    """
    if not isinstance(envelope, dict):
        return None
    usage = envelope.get("modelUsage")
    if not isinstance(usage, dict):
        return None
    names = sorted(k for k in usage if isinstance(k, str) and k.strip())
    if not names:
        return None
    return ",".join(names)


def _merge_models(running, one):
    """Union two receipts, because a resume can land on a different model.

    Keeping both is the point. A run whose first turn answered on one model
    and whose resume answered on another is a real thing the ledger should be
    able to say out loud, not something to average away by keeping the last.
    """
    if running is None:
        return one
    if one is None or one == running:
        return running
    return ",".join(sorted(set(running.split(",")) | set(one.split(","))))


def _usage_from_envelope(envelope):
    """Return normalised token counts for one invocation, or None.

    None means the envelope carried no usable usage block at all -- the same
    distinction _cost_from_envelope draws, for the same reason: rendering an
    absent instrument as a real value is a failure this harness has already
    been bitten by.

    These counts are CUMULATIVE ACROSS TURNS, measured: reference/grok-json.md
    records total_tokens 199797 for a seven-turn run and states it is a sum,
    not a single request. The price cliff is per request, so this
    number cannot say which request crossed it. It supports only the one-sided
    test: every turn's prompt is at most the cumulative input, so cumulative
    input under 200k proves no request crossed. Above it, the honest answer is
    unknown. Do not add a cliff:yes path here later.
    """
    if not isinstance(envelope, dict):
        return None
    usage = envelope.get("usage")
    if not isinstance(usage, dict):
        return None
    out = {}
    for name, sources in _USAGE_KEYS.items():
        value = None
        for key in sources:
            value = _int_or_none(usage.get(key))
            if value is not None:
                break
        out[name] = value
    if all(v is None for v in out.values()):
        return None
    return out


def _add_tokens(running, one):
    """Sum two token dicts where None means unknown rather than zero."""
    if one is None:
        return running
    if running is None:
        return dict(one)
    return {
        name: _add_cost(running.get(name), one.get(name))
        for name in _USAGE_KEYS
    }


def _add_cost(running, one):
    """Sum two costs where None means unknown rather than zero."""
    if one is None:
        return running
    return one if running is None else running + one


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


def clip_stderr(text, limit=400):
    """Clip a failing process's stderr without dropping the exception line.

    A head-only clip is the wrong end for a Python traceback: the frames come
    first and the exception type and message come last, so a 400-character head
    of ask.py's crash reports the call that raised and never what was raised.
    Over the limit, keep the head for the first line (which is often the runtime
    saying where it started) and the tail for the diagnosis, with the drop
    marked so nobody reads the join as contiguous output.
    """
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    head = max(limit // 4, 1)
    tail = limit - head
    return f"{text[:head]}\n[... {len(text) - limit} chars dropped ...]\n{text[-tail:]}"


def _evaluate_run(code, stdout, stderr, schema):
    """Classify one subprocess result.

    Returns (ok, payload, error, session_id). session_id is a non-empty string
    from the envelope when present, else None. A non-zero exit is a hard fail
    without a session id so it is not resumed as if the turn merely truncated.
    """
    if code != 0:
        return False, None, f"exit {code}: {clip_stderr(stderr)}", None
    envelope = _parse_envelope(stdout)
    session_id = _session_id_from_envelope(envelope)
    if envelope is not None:
        env_error = envelope.get("error")
        if isinstance(env_error, str) and env_error.strip():
            return False, None, env_error, session_id
        # structuredOutputError is the CLI's statement that no schema-
        # constrained output was produced. Looking in text would go behind
        # the CLI's back (a cancelled run can leave a schema-shaped
        # placeholder there). Gate before extract_payload and the required-
        # keys floor so the error names the cancellation, not a missing key.
        so_error_msg = _structured_output_error_message(envelope)
        if so_error_msg is not None:
            return False, {}, so_error_msg, session_id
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
        return False, None, err, session_id
    missing = _missing_required_keys(payload, schema)
    if missing:
        return (
            False, None,
            f"missing required keys: {', '.join(str(k) for k in missing)}",
            session_id,
        )
    return True, payload, None, session_id


def run_worker(prompt, schema, label, model=MODEL, effort=EFFORT, max_turns=25,
               timeout=TIMEOUT, runner=None, max_resumes=2):
    runner = runner or _subprocess_runner
    # build_command raises ValueError on a malformed or non-serialisable
    # schema (caller bug); that must not be folded into WorkerResult.
    cmd = build_command(prompt, schema, label, model, effort, max_turns)
    try:
        code, stdout, stderr = runner(cmd, timeout)
    except Exception as exc:
        return WorkerResult(
            False, None, f"{type(exc).__name__}: {exc}", label, resumes=0,
        )

    # Cost is read from the same stdout _evaluate_run classifies, rather than
    # threaded through its return, so its contract stays four values. A failed
    # invocation still cost money, so it is summed whatever the verdict.
    envelope = _parse_envelope(stdout)
    cost = _cost_from_envelope(envelope)
    tokens = _usage_from_envelope(envelope)
    ran = _model_from_envelope(envelope)
    invocations = 1

    ok, payload, error, session_id = _evaluate_run(code, stdout, stderr, schema)
    if ok:
        return WorkerResult(True, payload, None, label, resumes=0,
                            cost_usd=cost, invocations=invocations,
                            session_id=session_id, tokens=tokens,
                        resolved_model=ran)

    # Resume continues the same session; it is not a silent retry of the work.
    resumes = 0
    while resumes < max_resumes and session_id:
        resumes += 1
        resume_cmd = build_resume_command(
            session_id, schema, label, model, effort, max_turns,
        )
        try:
            code, stdout, stderr = runner(resume_cmd, timeout)
        except Exception as exc:
            return WorkerResult(
                False, None, f"{type(exc).__name__}: {exc}", label,
                resumes=resumes, cost_usd=cost, invocations=invocations,
                session_id=session_id, tokens=tokens, resolved_model=ran,
            )
        resumed_env = _parse_envelope(stdout)
        cost = _add_cost(cost, _cost_from_envelope(resumed_env))
        tokens = _add_tokens(tokens, _usage_from_envelope(resumed_env))
        ran = _merge_models(ran, _model_from_envelope(resumed_env))
        invocations += 1
        ok, payload, error, session_id = _evaluate_run(
            code, stdout, stderr, schema,
        )
        if ok:
            return WorkerResult(True, payload, None, label, resumes=resumes,
                                cost_usd=cost, invocations=invocations,
                                session_id=session_id, tokens=tokens,
                                resolved_model=ran)

    if resumes > 0 and error:
        error = f"{error} (resumes={resumes})"
    return WorkerResult(False, payload, error, label, resumes=resumes,
                        cost_usd=cost, invocations=invocations,
                        session_id=session_id, tokens=tokens,
                        resolved_model=ran)

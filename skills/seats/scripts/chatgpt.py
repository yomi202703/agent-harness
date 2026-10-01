#!/usr/bin/env python3
"""Launch one seat on the ChatGPT desktop app and return its findings payload.

The fourth runtime, and unlike the other three it is not an agent CLI. It is
the owner's signed-in ChatGPT.app, driven over its debug port by
`skills/chatgpt-app/scripts/ask.py`, and it is here for one reason: a
consumer ChatGPT carries a product search layer that the agent runtimes do
not, and the owner reads its answers as a different thing from codex's even
though both are OpenAI (d-ah-20260915-009, superseded by d-ah-20260918-001). That makes it a second vendor for
corroboration in the sense seats cares about ── a different distribution ──
without pretending the model is different.

What it costs, stated rather than hidden:

- No tool allow list. ChatGPT decides for itself whether to search. The
  catalogue's `tools` line is enforced here only by refusal: a seat carrying
  anything but `web` raises before any command is built, because the app
  cannot read the tree and a seat that expects to would return commentary.
- No model pin. `resolved_model` records `chatgpt:<model>/<effort>` from
  ask.py --meta, so the ledger says what ran and a run where either changed
  mid-panel is visible rather than silent.
- No cost, no session id, no token count. All three stay None ── an absent
  instrument, never zero.
- Nothing about reaching the app lives here. Parallel runs, instances,
  effort, the argv and the reply repair are chatgpt-app's, and this file
  takes them from `chatgpt_client.py`, a link to chatgpt-app/scripts/
  client.py (registry `requires`, d-ah-20260930-020741).

The schema is enforced the same way the grok manual's OUTPUT CONTRACT idiom
does it: written into the prompt, and the answer taken as the last balanced
JSON object in the reply text (a chat reply may open with prose and a code
fence, and the first balanced object in it can be an example). The payload
floor is then the same presence-and-not-null check the other launchers use.
"""

import inspect
import json
import os
import subprocess
import tempfile

import chatgpt_client
from chatgpt_client import last_balanced_object  # noqa: F401  (tests read it here)
from chatgpt_client import escape_controls as escape_raw_controls
from worker import WorkerResult, _validate_schema, clip_stderr

TIMEOUT = 900
RUNTIME = "chatgpt"
# The only catalogue tool token the app can honour. Everything else needs the
# tree, which the app cannot see.
ALLOWED_TOOLS = frozenset({"web"})

# Where ask.py lives: chatgpt-app's own client says, through the
# chatgpt_client.py symlink (registry `requires`). The env var is for tests.
ASK_ENV = "SEATS_CHATGPT_ASK"

CONTRACT_HEAD = (
    "OUTPUT CONTRACT. Reply with exactly one JSON object and nothing else: no "
    "prose before it, no prose after it, no code fence. It must match this "
    "JSON Schema (required keys are required; `findings: []` is a valid "
    "answer):\n"
)


def ask_path():
    return os.environ.get(ASK_ENV) or chatgpt_client.ASK


def check_tools(tools):
    """Raise ValueError naming any token the app cannot honour."""
    if tools is None:
        return
    bad = sorted(set(tools) - ALLOWED_TOOLS)
    if bad:
        raise ValueError(
            f"chatgpt runtime cannot grant {', '.join(repr(t) for t in bad)}: "
            f"the app has no tool allow list and cannot read the tree "
            f"(allowed: {', '.join(sorted(ALLOWED_TOOLS))})"
        )


def build_prompt(brief, schema):
    _validate_schema(schema)
    try:
        schema_json = json.dumps(schema)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"schema must be JSON serialisable (argument 'schema'): {exc}"
        ) from exc
    return f"{brief.rstrip()}\n\n{CONTRACT_HEAD}{schema_json}\n"


def build_command(prompt, meta_path, timeout=TIMEOUT, ask=None):
    """python3 ask.py --new --timeout N --meta META <prompt>.

    --new every time: a seat must not inherit the previous seat's turns.
    Not --temporary: the run's chats stay in the owner's history, which the
    owner does not need kept clean (d-ah-20260930-015957).
    No --effort: ask.py's default is 極高, the level the owner runs on.
    """
    return chatgpt_client.command(prompt, meta_path, timeout,
                                  ask=ask or ask_path(), python="python3")


def extract_payload(reply, schema=None):
    """The object a reply commits to, repaired the way chatgpt-app says.

    `escape`, not `collapse`: a seat quotes the passages it judged, and a
    wrapped quotation keeps its line breaks.
    """
    missing = (lambda c: _missing_required(c, schema)) if schema else None
    return chatgpt_client.parse_reply(reply, repair="escape", missing=missing)


def _partial_reply(stdout, limit=300):
    """What had arrived when a non-zero exit discarded the reply.

    ask.py prints the partial text to stdout and the TIMEOUT line to stderr,
    so a hole that kept only stderr threw away the one measurement that
    separates a reasoning model still working from a generation that stopped:
    how much text existed when the deadline fired. poll_reply's own docstring
    says a reasoning model can sit for minutes with the stop button visible
    and no text, so an empty partial is not a stall either. The length is
    evidence and not a verdict, which is why it is recorded and not read.
    """
    text = (stdout or "").strip()
    if not text:
        return " -- no partial reply on stdout"
    return f" -- partial reply {len(text)} chars: {text[:limit]}"


def _decode_error(reply):
    """Why the whole reply did not parse as one object, or None if it did.

    parse_reply falls back to the last balanced object when the reply itself is
    not valid JSON, so a seat that answered correctly and then broke its own
    envelope arrives here as a sub-object missing the required key. Measured
    r43: the seat quoted a man-page sentence containing ("="), whose unescaped
    double quotes ended the string early, and the fallback returned the last
    finding on its own -- reported as "missing required keys: findings" over a
    reply whose findings array was right there. The key alone sends the next
    session to the wrong question; the decode position names the character that
    did it.
    """
    text = (reply or "").strip()
    if not text:
        return "empty reply"
    errs = []
    for name, source in (("as printed", text),
                         ("control-escaped", escape_raw_controls(text))):
        try:
            parsed = json.loads(source)
        except json.JSONDecodeError as exc:
            errs.append(f"{name}: {exc.msg} at line {exc.lineno} col {exc.colno}")
            continue
        if isinstance(parsed, dict):
            return None
        errs.append(f"{name}: parsed as {type(parsed).__name__}, not an object")
    return "; ".join(errs)


def _missing_required(payload, schema):
    if not isinstance(payload, dict):
        return ["(payload is not an object)"]
    return [name for name in schema["required"]
            if name not in payload or payload[name] is None]


def _subprocess_runner(cmd, timeout, cwd=None):
    proc = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _call_runner(runner, cmd, timeout, cwd=None):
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


def run_chatgpt_worker(prompt, schema, label, tools=None, timeout=TIMEOUT,
                       runner=None, cwd=None, permission="read"):
    # Caller bugs raise before anything runs: a seat this runtime cannot
    # honour, or a malformed schema, is not a dead seat. permission is passed
    # by dispatch to every launcher uniformly; here it can only be "read",
    # because the app has no tree to write to.
    if permission != "read":
        raise ValueError(
            f"chatgpt runtime is read-only; got permission {permission!r}"
        )
    check_tools(tools)
    full_prompt = build_prompt(prompt, schema)
    ask = ask_path()
    if runner is None and not os.path.isfile(ask):
        return WorkerResult(
            False, None,
            f"chatgpt-app skill not found at {ask} (set {ASK_ENV})", label,
        )
    runner = runner or _subprocess_runner
    fd, meta_path = tempfile.mkstemp(prefix="seats-chatgpt-", suffix=".json")
    os.close(fd)
    cmd = build_command(full_prompt, meta_path, timeout=timeout, ask=ask)
    try:
        try:
            code, stdout, stderr = _call_runner(runner, cmd, timeout + 60,
                                                cwd=cwd)
        except Exception as exc:
            return WorkerResult(
                False, None, f"{type(exc).__name__}: {exc}", label,
            )
        meta = chatgpt_client.read_meta(meta_path)
    finally:
        try:
            os.unlink(meta_path)
        except OSError:
            pass
    label_ = chatgpt_client.model_label(meta)
    ran = f"{RUNTIME}:{label_}" if label_ else None
    if code != 0:
        return WorkerResult(
            False, None,
            f"exit {code}: {clip_stderr(stderr)}{_partial_reply(stdout)}",
            label, invocations=1, resolved_model=ran,
        )
    payload = extract_payload(stdout, schema)
    if payload is None:
        return WorkerResult(
            False, None,
            f"no JSON object in reply: {(stdout or '').strip()[:400]}", label,
            invocations=1, resolved_model=ran,
        )
    missing = _missing_required(payload, schema)
    if missing:
        # The object is kept in the error, not discarded. A reply that parsed
        # and then lost its key is the one failure this runtime gives no other
        # evidence for: stdout is gone by the time the round lands, so a bare
        # "missing required keys: findings" leaves the next session guessing at
        # whether the seat answered under a different key, nested the answer, or
        # returned an empty object. The sibling "no JSON object" path already
        # carries its reply for the same reason.
        try:
            shape = json.dumps(payload, ensure_ascii=False)[:300]
        except (TypeError, ValueError):
            shape = repr(payload)[:300]
        keys = ', '.join(str(k) for k in payload)[:200] \
            if isinstance(payload, dict) else '(not an object)'
        decode = _decode_error(stdout)
        why = f" -- whole reply did not parse: {decode}" if decode else ""
        return WorkerResult(
            False, None,
            f"missing required keys: {', '.join(missing)}"
            f" -- reply keys: {keys}{why} -- reply: {shape}", label,
            invocations=1, resolved_model=ran,
        )
    return WorkerResult(True, payload, None, label, invocations=1,
                        resolved_model=ran)

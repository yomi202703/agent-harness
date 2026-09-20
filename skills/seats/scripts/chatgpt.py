#!/usr/bin/env python3
"""Launch one seat on the ChatGPT desktop app and return its findings payload.

The fourth runtime, and unlike the other three it is not an agent CLI. It is
the owner's signed-in ChatGPT.app, driven over its debug port by
`skills/chatgpt-app/scripts/ask.py`, and it is here for one reason: a
consumer ChatGPT carries a product search layer that the agent runtimes do
not, and the owner reads its answers as a different thing from codex's even
though both are OpenAI (d-ah-20260915-009). That makes it a second vendor for
corroboration in the sense seats cares about ── a different distribution ──
without pretending the model is different.

What it costs, stated rather than hidden:

- No tool allow list. ChatGPT decides for itself whether to search. The
  catalogue's `tools` line is enforced here only by refusal: a seat carrying
  anything but `web` raises before any command is built, because the app
  cannot read the tree and a seat that expects to would return commentary.
- No model pin. The app's picker decides; `resolved_model` records what the
  picker showed (via ask.py --meta) so the ledger says what ran, and a run
  where it changed mid-panel is visible rather than silent.
- No cost, no session id, no token count. All three stay None ── an absent
  instrument, never zero.
- Parallel seats are the launcher's business no longer. `ask.py` locks the
  window it uses with an flock and starts a headless instance of its own when
  every window is busy (d-ah-20260920-124227), so two chatgpt seats in one panel,
  and panels in separate sessions, spread over separate conversations instead
  of queueing. `resolved_model` still records what each one ran on, and
  `--meta` now names the instance that answered.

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

from worker import WorkerResult, _validate_schema

TIMEOUT = 900
RUNTIME = "chatgpt"
# The only catalogue tool token the app can honour. Everything else needs the
# tree, which the app cannot see.
ALLOWED_TOOLS = frozenset({"web"})

# Where ask.py lives. realpath first, because this file is reached through the
# ~/.claude/skills symlink and a sibling skill is only a sibling in the repo.
ASK_ENV = "SEATS_CHATGPT_ASK"
_ASK_DEFAULT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.realpath(__file__)))),
    "chatgpt-app", "scripts", "ask.py",
)

CONTRACT_HEAD = (
    "OUTPUT CONTRACT. Reply with exactly one JSON object and nothing else: no "
    "prose before it, no prose after it, no code fence. It must match this "
    "JSON Schema (required keys are required; `findings: []` is a valid "
    "answer):\n"
)


def ask_path():
    return os.environ.get(ASK_ENV) or _ASK_DEFAULT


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
    Not --temporary: it goes through System Events and steals focus, which a
    panel must not do to the owner mid-run; the run's chats stay in history.
    """
    return [
        "python3", ask or ask_path(),
        "--new", "--timeout", str(int(timeout)),
        "--meta", meta_path,
        prompt,
    ]


def last_balanced_object(text):
    """Last balanced JSON object in text, or None.

    Last beats first here, the opposite of worker._first_balanced_object: a
    chat reply that ignores "no prose" tends to put an example or a restated
    fragment first and the committed answer last, and the contract asks for
    the object to close the reply. Copied from skills/exsource/scripts/
    dispatch.py rather than imported (cross-skill imports break across the
    symlink install surface, d-ah-20260906-001).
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


def extract_payload(reply):
    text = (reply or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return last_balanced_object(text)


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


def _read_meta(path):
    try:
        with open(path, encoding="utf-8") as handle:
            meta = json.load(handle)
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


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
        meta = _read_meta(meta_path)
    finally:
        try:
            os.unlink(meta_path)
        except OSError:
            pass
    ran = None
    if meta and isinstance(meta.get("model"), str) and meta["model"].strip():
        ran = f"{RUNTIME}:{meta['model'].strip()}"
    if code != 0:
        return WorkerResult(
            False, None, f"exit {code}: {(stderr or '').strip()[:400]}", label,
            invocations=1, resolved_model=ran,
        )
    payload = extract_payload(stdout)
    if payload is None:
        return WorkerResult(
            False, None,
            f"no JSON object in reply: {(stdout or '').strip()[:400]}", label,
            invocations=1, resolved_model=ran,
        )
    missing = _missing_required(payload, schema)
    if missing:
        return WorkerResult(
            False, None, f"missing required keys: {', '.join(missing)}", label,
            invocations=1, resolved_model=ran,
        )
    return WorkerResult(True, payload, None, label, invocations=1,
                        resolved_model=ran)

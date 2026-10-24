#!/usr/bin/env python3
"""Compatible send/reply/fetch argv, metadata and structured reply parsing.

Callers own process execution. For detached agent orchestration use agent.py.
"""
import importlib.util
import json
import os
import re
import sys

# realpath, because a caller imports this file through its symlink and
# __file__ is then the link, not this directory.
HERE = os.path.dirname(os.path.realpath(__file__))
ASK = os.path.join(HERE, "ask.py")

# A client is also imported through symlinks in other skills. Keep its
# outcome registry private and leave the caller's module search path intact.
_outcomes_spec = importlib.util.spec_from_file_location(
    "_chatgpt_app_client_outcomes", os.path.join(HERE, "outcomes.py"))
_outcomes = importlib.util.module_from_spec(_outcomes_spec)
_outcomes_spec.loader.exec_module(_outcomes)
EXIT_MEANING = _outcomes.EXIT_MEANING


def prompt_path_for(meta_path):
    """Where send_command writes the prompt: beside --meta, named after it."""
    return f"{meta_path}.prompt"


def send_command(prompt, meta_path, timeout, effort=None, ask=None,
                 python=None):
    """argv for one send: a new conversation, its id on stdout, --meta.

    `effort` None leaves ask.py's default, which is 極高 (`max`). There is no
    way to name a window or conversation here: send_command opens a new one.
    reply_command continues an issued id with the same prompt-file route.

    The prompt is written to `prompt_path_for(meta_path)`, readable by its
    owner only, and the argv names it with --prompt-file; it is never an
    argument (2026-10-13). An argument is bounded by the OS: one argv of at
    most 1048576 bytes here (ARG_MAX on macOS), and 131072 bytes for one
    argument on Linux, so the R2 outside check's 1.8 MB of material failed
    with E2BIG before ask.py started. Always, not above a size: one route
    for every send, so the route large material needs is the one every
    ordinary send exercises, there is no per-OS threshold to keep right, and
    the prompt never shows in the process table. A file, not stdin, because
    a caller runs this argv as it is and passes no input. The caller owns
    the directory --meta is in, as it already does for --meta itself.
    """
    path = prompt_path_for(meta_path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    # The creation mode does not restrict an already existing prompt file.
    try:
        os.fchmod(fd, 0o600)
    except OSError:
        os.close(fd)
        raise
    with os.fdopen(fd, "wb") as handle:
        handle.write(prompt.encode("utf-8"))
    cmd = [python or sys.executable, str(ask or ASK)]
    cmd += ["--timeout", str(int(timeout)), "--meta", str(meta_path)]
    if effort:
        cmd += ["--effort", effort]
    cmd += ["--prompt-file", path]
    return cmd


def fetch_command(conversation_id, ask=None, python=None):
    """argv for fetching the conversation a send issued, by its id alone."""
    return [python or sys.executable, str(ask or ASK), "fetch",
            str(conversation_id)]


def reply_command(conversation_id, prompt, meta_path, timeout, effort=None,
                  ask=None, python=None):
    """Continue an issued conversation; identical file, deadline and outputs.

    The id is the only selector. ask.py proves the new last stored user
    message exactly, then waits for the reply.
    """
    cmd = send_command(prompt, meta_path, timeout, effort, ask, python)
    cmd[2:2] = ["reply", str(conversation_id)]
    return cmd


def conversation_id(stdout):
    """The id a send printed, or None when stdout is not exactly one id."""
    lines = [line.strip() for line in (stdout or "").splitlines() if line.strip()]
    if len(lines) != 1 or any(ch.isspace() for ch in lines[0]):
        return None
    return lines[0]


def read_fetch(stdout):
    """The conversation a fetch printed, or None if it is not one."""
    try:
        got = json.loads(stdout or "")
    except ValueError:
        return None
    if not isinstance(got, dict) or not isinstance(got.get("turns"), list):
        return None
    return got


def latest_reply(conversation):
    """The conversation's latest assistant text, whoever asked for it."""
    for turn in reversed((conversation or {}).get("turns") or []):
        if isinstance(turn, dict) and (turn.get("assistant") or "").strip():
            return turn["assistant"]
    return ""


def read_meta(path):
    """The --meta object ask.py wrote, or None if it is missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as handle:
            meta = json.load(handle)
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def model_label(meta):
    """`<model>/<effort>` from --meta, `<model>` from one older than 26.924.

    None when meta names no model. The picker's model is usually 最新, the
    app's own auto choice; the effort is what ask.py pinned.
    """
    if not isinstance(meta, dict):
        return None
    model = meta.get("model")
    if not isinstance(model, str) or not model.strip():
        return None
    effort = meta.get("effort")
    if isinstance(effort, str) and effort.strip():
        return f"{model.strip()}/{effort.strip()}"
    return model.strip()


ATTEMPTS = os.path.expanduser("~/.local/state/chatgpt-app/issued.jsonl.attempts")


def attempt_outcome(invocation_id):
    """The outcome ask.py recorded for the attempt run under this invocation id, or None."""
    try:
        names = os.listdir(ATTEMPTS)
    except OSError:
        return None
    for name in names:
        try:
            with open(os.path.join(ATTEMPTS, name), encoding="utf-8") as handle:
                row = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(row, dict) and invocation_id and row.get("invocation_id") == invocation_id:
            return row.get("outcome")
    return None


def failure_detail(code, stderr="", stdout="", *, meta=None, phase="send",
                   issued_id=None, known_id=None, timed_out=False, attempt=None):
    """Preserve the complete diagnostic and issuance evidence across callers.

    Only this request's printed id, its --meta (written at issuance) or
    `issued_id` prove it was issued. `known_id`, a continued conversation's
    earlier id, is kept but proves nothing about this request. Connection
    and deadline diagnostics are classified before presentation truncates
    anything. An unknown send is deliberately different from a proven
    pre-send refusal; `attempt`, ask.py's recorded attempt outcome, proves
    nothing was sent when it ended before any click (`safe_before_click`, or
    `composer_dirty` when typed text was left in the composer).
    """
    diagnostic = stderr or ""
    if isinstance(diagnostic, bytes):
        diagnostic = diagnostic.decode("utf-8", errors="replace")
    if isinstance(stdout, bytes):
        stdout = stdout.decode("utf-8", errors="replace")
    issued = conversation_id(stdout) or (meta or {}).get("conversation_id") or issued_id
    # ask.py prints a progress line for every retried read, including ones
    # that recovered; those lines name no failure and are not classified.
    lower = "\n".join(line for line in diagnostic.lower().splitlines()
                      if "; read retry " not in line)
    not_sent = not issued and (code in (2, 3, 6, 7, 8) or attempt in ("safe_before_click", "composer_dirty") or any(word in lower for word in
        ("nothing sent", "nothing was sent", "before ask.py started", "nothing typed or sent")))
    if code == 12 or re.search(r"\bhttp[ /:]*(?:status[ :]*)?429\b|too many requests", lower):
        kind = "http_429"
    elif ("cdp" in lower and any(word in lower for word in
          ("socket", "connect", "closed", "refused", "endpoint", "dropped", "reachable"))):
        kind = "cdp_connection_error"
    elif timed_out or any(word in lower for word in ("timeout", "timed out", "deadline")):
        kind = "timeout"
    elif issued:
        kind = "sent_unsettled"
    elif not_sent:
        kind = "before_send"
    else:
        kind = "send_unknown"
    return {"kind": kind, "phase": phase, "exit_code": code,
            "conversation_id": issued or known_id,
            "send_state": "issued" if issued else "not_sent" if not_sent else "unknown",
            "diagnostic": diagnostic}


def exit_hole(code, stderr=""):
    """A hole string for a non-zero exit: ask.py's own message when it gave one."""
    text = (stderr or "").strip()[:400]
    meaning = EXIT_MEANING.get(code, f"exit {code}")
    return f"{meaning}: {text}" if text else meaning


def last_balanced_object(text):
    """Last balanced JSON object in text, or None.

    Last, not first: a chat reply that ignores "no prose" tends to put an
    example or a restated fragment first and the committed answer last.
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


_CONTROL_ESCAPES = {"\n": "\\n", "\r": "\\r", "\t": "\\t",
                    "\b": "\\b", "\f": "\\f"}


def escape_controls(text):
    """Escape raw control characters inside JSON strings; keep what they said.

    A model quoting a long passage wraps it, and the newline lands inside the
    string literal, which strict JSON rejects. Only characters inside
    string literals change, and backslash escapes are honoured, so a reply
    that is already valid JSON round-trips unchanged.
    """
    out = []
    in_string = False
    escaped = False
    for ch in text or "":
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch == '"':
            in_string = not in_string
            out.append(ch)
            continue
        if in_string and ch in _CONTROL_ESCAPES:
            out.append(_CONTROL_ESCAPES[ch])
            continue
        if in_string and ord(ch) < 0x20:
            out.append("\\u%04x" % ord(ch))
            continue
        out.append(ch)
    return "".join(out)


def collapse_controls(text):
    """Undo what the app's rendering does inside JSON strings; drop it.

    A bare URL is rendered as a link and comes back as `"\\nhttps://…\\n"`,
    and a citation chip lands inside a string as `\\nReddit\\n`
    (r-20260915-smoke-chatgpt). Inside every string literal, runs of control
    characters become one space, and a string that then starts with a URL is
    trimmed to the URL. Text outside strings is untouched.
    """
    out = []
    in_str = False
    escaped = False
    buf = []
    for ch in text or "":
        if in_str:
            if escaped:
                buf.append(ch)
                escaped = False
            elif ch == "\\":
                buf.append(ch)
                escaped = True
            elif ch == '"':
                value = re.sub(r"[ \t]*[\x00-\x1f]+[ \t]*", " ", "".join(buf))
                stripped = value.strip()
                if stripped.startswith(("http://", "https://")):
                    value = stripped.split(" ")[0]
                out.append(value)
                out.append('"')
                in_str = False
                buf = []
            else:
                buf.append(ch)
        else:
            out.append(ch)
            if ch == '"':
                in_str = True
                buf = []
    if in_str:
        out.append("".join(buf))
    return "".join(out)


_CLOSERS = ":}]"
# What may begin a JSON value, for deciding whether a quote before a comma is
# closing a string or sitting inside one.
_VALUE_STARTS = '"{[-0123456789'
_LITERALS = ("true", "false", "null")


def _closes_a_string(rest):
    """Whether a `"` whose remainder is `rest` (already lstripped) closes one.

    `:}]` and end of text are unambiguous. A comma is not: in valid JSON a
    comma after a closing quote is followed by the next member or element, so
    a comma followed by something that cannot begin one -- `"see "x", y"` --
    says the quote was inside the string after all. This is what makes the
    ambiguous case decidable; a review refuted the claim that nothing could on
    2026-10-02.
    """
    if not rest:
        return True
    if rest[0] in _CLOSERS:
        return True
    if rest[0] != ",":
        return False
    after = rest[1:].lstrip()
    return (not after or after[0] in _VALUE_STARTS
            or any(after.startswith(word) for word in _LITERALS))


def _escape_inner_quotes_span(source):
    """The repair over one span known to be the object, not the prose."""
    out = []
    in_string = False
    escaped = False
    index = 0
    while index < len(source):
        ch = source[index]
        index += 1
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch != '"':
            out.append(ch)
            continue
        if not in_string:
            in_string = True
            out.append(ch)
            continue
        if _closes_a_string(source[index:].lstrip()):
            in_string = False
            out.append(ch)
        else:
            out.append('\\"')
    return "".join(out)


def escape_inner_quotes(text):
    """Escape a bare `"` inside a JSON string; keep the string one string.

    A reply that quotes a source inline writes `the file says "nothing" here`
    and does not escape it, so every repair downstream mis-tracks which side of
    a string literal it is on and the whole object is lost (measured 2026-09-30
    on the doc-roles-3 `outside` re-run: three findings recorded as `missing
    required keys: findings`).

    Which `"` is structural is decidable without guessing: in valid JSON the
    next non-whitespace character after a closing quote is one of `:,}]`, or the
    text ends. A `"` followed by anything else cannot be closing anything, so it
    is content and is escaped.

    A comma is the one closer that is not decisive, and this docstring used to
    claim no rule could resolve it: `"see "x", y"` reads as one string holding a
    quoted `x`, or as a string ending at `x` followed by junk. A review refuted
    that on 2026-10-02, and it was right -- in valid JSON a comma after a
    closing quote is followed by the next member or element, so a comma followed
    by something that cannot begin one says the quote was inside the string.
    `_closes_a_string` is that test. What stays undecidable is a quote before a
    comma whose next token could legally start a member, `"see "x", "y"`, where
    the two readings really are the same characters.

    Only the span from the first `{` to the last `}` is touched. Prose around
    the object has its own quotes -- `He said "ok". Here is the answer:` -- and
    treating the first of them as a string opener inverted the tracking for
    everything after it, which escaped the object's own structural quotes
    (refuted by a review on 2026-10-02, measured on exactly that reply).
    """
    source = text or ""
    start, end = source.find("{"), source.rfind("}")
    if start < 0 or end < start:
        return source
    return (source[:start]
            + _escape_inner_quotes_span(source[start:end + 1])
            + source[end + 1:])


REPAIRS = {"escape": escape_controls, "collapse": collapse_controls}


def parse_reply(text, repair="escape", missing=None):
    """The JSON object a reply commits to, or None.

    The reply as printed is tried first, then the repaired text, so a reply
    that is already valid is never reinterpreted. `repair` picks what a raw
    control character inside a string was: `escape` keeps it (a wrapped
    quotation), `collapse` drops it (link and chip rendering). A bare `"` inside
    a string breaks the tracking both repairs rely on, so a third candidate runs
    `escape_inner_quotes` first and then the chosen repair. With `missing`,
    a function from an object to the list of keys it lacks, the candidate
    missing fewest wins, the earlier one on a tie.
    """
    text = (text or "").strip()
    if not text:
        return None
    candidates = []
    repaired = REPAIRS[repair]
    for source in (text, repaired(text), repaired(escape_inner_quotes(text))):
        try:
            parsed = json.loads(source)
        except json.JSONDecodeError:
            parsed = None
        if not isinstance(parsed, dict):
            parsed = last_balanced_object(source)
        if parsed is not None:
            if missing is None:
                return parsed
            candidates.append(parsed)
    if not candidates:
        return None
    score = missing
    return min(candidates, key=lambda c: len(score(c)))

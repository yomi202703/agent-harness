#!/usr/bin/env python3
"""The one place a caller in another skill learns how to use ask.py.

seats (the `outside` seat) runs ask.py as a subprocess and reads its reply as
JSON. It and exsource (retired 2026-10-03) each used to carry their own copy of the argv, the --meta reading and the reply repair, and the copies
drifted: the raw-newline bug was fixed twice, separately, and an app update
left both repeating facts about ask.py that were no longer true
(d-ah-20260930-015443). They now reach this file through a relative symlink,
`<skill>/scripts/chatgpt_client.py -> ../../chatgpt-app/scripts/client.py`,
and declare `requires = ["chatgpt-app"]` in registry.toml, which
`skillctl validate` checks (d-ah-20260930-020741).

Running the process stays with the caller: seats injects a runner for its
tests. What lives here is
what ask.py decides: how it is invoked, what --meta holds, what its exit codes
mean, and what the app does to a JSON reply on the way out.
"""
import json
import os
import re
import sys

# realpath, because a caller imports this file through its symlink and
# __file__ is then the link, not this directory.
HERE = os.path.dirname(os.path.realpath(__file__))
ASK = os.path.join(HERE, "ask.py")

# What each non-zero exit of ask.py means, for a caller's hole string. Exit 1
# is not "the owner's app is open without a debug port": ask.py grows a
# headless instance for that itself, so never tell anyone to quit the app.
EXIT_MEANING = {
    1: "no ChatGPT instance could be reached or started",
    2: "usage error",
    3: "not signed in",
    4: "temporary chat could not be entered",
    5: "reply timed out (partial text printed)",
    6: "every window was busy",
    7: "the reasoning effort could not be set (nothing was sent)",
}


def command(prompt, meta_path, timeout, new=True, effort=None, ask=None,
            python=None):
    """argv for one ask.py run: a fresh chat, the reply on stdout, --meta.

    `effort` None leaves ask.py's default, which is 極高 (`max`). Every ask.py
    prompt is a fresh chat since 2026-10-03; `--new` stays in the argv
    because it is accepted and callers' tests pin it. Continuing a
    conversation needs a named window, which no caller has, so `new=False`
    is refused rather than quietly turned into a fresh chat.
    """
    if not new:
        raise ValueError("ask.py continues a conversation only with "
                         "--continue --window ID; client callers run fresh")
    cmd = [python or sys.executable, str(ask or ASK)]
    cmd.append("--new")
    cmd += ["--timeout", str(int(timeout)), "--meta", str(meta_path)]
    if effort:
        cmd += ["--effort", effort]
    cmd.append(prompt)
    return cmd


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
    string literal, which strict JSON rejects (seats rounds 39-46 of the
    doc-ops-skill loop lost five replies this way). Only characters inside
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
    ambiguous case decidable; a seat refuted the claim that nothing could on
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
    quoted `x`, or as a string ending at `x` followed by junk. A seat refuted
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
    (refuted by a seat on 2026-10-02, measured on exactly that reply).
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

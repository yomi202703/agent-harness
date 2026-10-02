#!/usr/bin/env python3
"""The one place a caller in another skill learns how to use ask.py.

seats (the `outside` seat) and exsource (the `web-chatgpt` source) both run
ask.py as a subprocess and read its reply as JSON. Each used to carry its own
copy of the argv, the --meta reading and the reply repair, and the copies
drifted: the raw-newline bug was fixed twice, separately, and an app update
left both repeating facts about ask.py that were no longer true
(d-ah-20260930-015443). They now reach this file through a relative symlink,
`<skill>/scripts/chatgpt_client.py -> ../../chatgpt-app/scripts/client.py`,
and declare `requires = ["chatgpt-app"]` in registry.toml, which
`skillctl validate` checks (d-ah-20260930-020741).

Running the process stays with the caller: seats injects a runner for its
tests, and exsource kills the process group on a timeout. What lives here is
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
}


def command(prompt, meta_path, timeout, new=True, effort=None, ask=None,
            python=None):
    """argv for one ask.py run: a fresh chat, the reply on stdout, --meta.

    `effort` None leaves ask.py's default, which is 極高 (`max`).
    """
    cmd = [python or sys.executable, str(ask or ASK)]
    if new:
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


_CLOSERS = ":,}]"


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
    is content and is escaped. The one case this cannot resolve is a bare quote
    that happens to sit before a comma or a brace -- `"see "x", y"` reads as a
    string that ends at `x` -- and no rule can, because the two readings are the
    same characters. It is a repair, not a parser.
    """
    out = []
    in_string = False
    escaped = False
    index = 0
    source = text or ""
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
        rest = source[index:].lstrip()
        if not rest or rest[0] in _CLOSERS:
            in_string = False
            out.append(ch)
        else:
            out.append('\\"')
    return "".join(out)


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

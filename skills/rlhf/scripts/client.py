#!/usr/bin/env python3
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
ASK = os.path.join(HERE, "ask.py")

_outcomes_spec = importlib.util.spec_from_file_location(
    "_chatgpt_app_client_outcomes", os.path.join(HERE, "outcomes.py"))
_outcomes = importlib.util.module_from_spec(_outcomes_spec)
_outcomes_spec.loader.exec_module(_outcomes)
EXIT_MEANING = _outcomes.EXIT_MEANING


def prompt_path_for(meta_path):
    return f"{meta_path}.prompt"


def send_command(prompt, meta_path, timeout, effort=None, ask=None,
                 python=None, files=()):
    path = prompt_path_for(meta_path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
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
    for attached in files:
        cmd += ["--file", str(attached)]
    cmd += ["--prompt-file", path]
    return cmd


def fetch_command(conversation_id, ask=None, python=None):
    return [python or sys.executable, str(ask or ASK), "fetch",
            str(conversation_id)]


def reply_command(conversation_id, prompt, meta_path, timeout, effort=None,
                  ask=None, python=None, files=()):
    cmd = send_command(prompt, meta_path, timeout, effort, ask, python, files)
    cmd[2:2] = ["reply", str(conversation_id)]
    return cmd


def conversation_id(stdout):
    lines = [line.strip() for line in (stdout or "").splitlines() if line.strip()]
    if len(lines) != 1 or any(ch.isspace() for ch in lines[0]):
        return None
    return lines[0]


def read_fetch(stdout):
    try:
        got = json.loads(stdout or "")
    except ValueError:
        return None
    if not isinstance(got, dict) or not isinstance(got.get("turns"), list):
        return None
    return got


def latest_reply(conversation):
    turns = (conversation or {}).get("turns") or []
    last = turns[-1] if turns else None
    text = last.get("assistant") if isinstance(last, dict) else None
    return text if text and text.strip() else ""


def read_meta(path):
    try:
        with open(path, encoding="utf-8") as handle:
            meta = json.load(handle)
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def model_label(meta):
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
    text = (stderr or "").strip()[:400]
    meaning = EXIT_MEANING.get(code, f"exit {code}")
    return f"{meaning}: {text}" if text else meaning


def last_balanced_object(text):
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
_VALUE_STARTS = '"{[-0123456789'
_LITERALS = ("true", "false", "null")


def _closes_a_string(rest):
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
    source = text or ""
    start, end = source.find("{"), source.rfind("}")
    if start < 0 or end < start:
        return source
    return (source[:start]
            + _escape_inner_quotes_span(source[start:end + 1])
            + source[end + 1:])


REPAIRS = {"escape": escape_controls, "collapse": collapse_controls}


def parse_reply(text, repair="escape", missing=None):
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

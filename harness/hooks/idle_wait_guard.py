#!/usr/bin/env python3
from __future__ import annotations

import ctypes
import ctypes.util
import json
import os
import re
import shlex
import sys
from collections.abc import Mapping

SEPARATORS = {";", "&&", "\n", "|"}
TRAILERS = {"echo", "printf", "date", "true", ":"}
PEEKS = {"tail", "head", "cat", "grep", "wc", "ls", "date", "stat", "ps"}
DURATION = re.compile(r"(\d+(?:\.\d+)?)([smhd]?)\Z")

OPERATORS = (";;", ";", "&&", "&", "||", "|&", "|", "(", ")")
REDIRECTS = ("&>>", "&>", ">>", ">|", ">&", ">", "<<<", "<<-", "<<", "<&", "<>", "<")
COMMAND_OPENERS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "time"}
WRAPPERS = {"command", "builtin", "exec", "nohup", "time", "env", "!"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
VALUE_OPTIONS = frozenset("FGPUgtud")
RESTRICTING_OPTIONS = frozenset("FGPUgtu")
SIGNAL = re.compile(r"-(\d+|(SIG)?[A-Z]{2,}[A-Z0-9]*)")

RULE_SELF = "rule-4 self-matching-wait"


class Word:
    __slots__ = ("raw", "value", "dynamic", "subs")

    def __init__(self) -> None:
        self.raw = ""
        self.value = ""
        self.dynamic = False
        self.subs: list[str] = []

    @property
    def odd(self) -> bool:
        raw = self.raw
        return any(c in raw for c in "<>`") or (not raw.startswith("'") and re.search(r"\$\((?!\()", raw) is not None)


class Part(list):
    writes = False


def _balanced(text: str, start: int, opener: str = "(", closer: str = ")") -> int:
    depth, i = 1, start
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "'" and opener == "(":
            end = text.find("'", i + 1)
            if end < 0:
                return len(text)
            i = end + 1
            continue
        if c == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
            continue
        if c == opener:
            depth += 1
        elif c == closer:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text)


def _word(text: str, i: int, ok: list[bool]) -> tuple[Word, int]:
    word = Word()
    n = len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n;&|()<>":
            break
        start = i
        if c == "\\":
            if i + 1 < n:
                if text[i + 1] != "\n":
                    word.value += text[i + 1]
                i += 2
            else:
                word.value += c
                i += 1
        elif c == "'":
            end = text.find("'", i + 1)
            if end < 0:
                ok[0] = False
                end = n
            word.value += text[i + 1:end]
            i = end + 1
        elif c == '"':
            i += 1
            while i < n and text[i] != '"':
                d = text[i]
                if d == "\\" and i + 1 < n:
                    if text[i + 1] in '$`"\\':
                        word.value += text[i + 1]
                    elif text[i + 1] != "\n":
                        word.value += d + text[i + 1]
                    i += 2
                elif d == "$" and text[i + 1:i + 2] == "(":
                    end = _balanced(text, i + 2)
                    if text[i + 2:i + 3] != "(":
                        word.subs.append(text[i + 2:end])
                    word.dynamic = True
                    i = end + 1
                elif d == "`":
                    end = text.find("`", i + 1)
                    end = n if end < 0 else end
                    word.subs.append(text[i + 1:end])
                    word.dynamic = True
                    i = end + 1
                elif d == "$" and re.match(r"[A-Za-z_{0-9@*#?!$-]", text[i + 1:i + 2] or " "):
                    word.dynamic = True
                    i += 2
                else:
                    word.value += d
                    i += 1
            if i >= n:
                ok[0] = False
            i += 1
        elif c == "$" and text[i + 1:i + 2] == "(":
            end = _balanced(text, i + 2)
            if text[i + 2:i + 3] != "(":
                word.subs.append(text[i + 2:end])
            word.dynamic = True
            i = end + 1
        elif c == "$" and text[i + 1:i + 2] == "{":
            end = _balanced(text, i + 2, "{", "}")
            word.dynamic = True
            i = end + 1
        elif c == "$" and text[i + 1:i + 2] == "'":
            end = i + 2
            while end < n and text[end] != "'":
                end += 2 if text[end] == "\\" else 1
            word.value += text[i + 2:end]
            i = end + 1
        elif c == "$" and re.match(r"[A-Za-z_0-9@*#?!$-]", text[i + 1:i + 2] or " "):
            word.dynamic = True
            i += 2
        elif c == "`":
            end = text.find("`", i + 1)
            end = n if end < 0 else end
            word.subs.append(text[i + 1:end])
            word.dynamic = True
            i = end + 1
        else:
            word.value += c
            i += 1
        word.raw += text[start:min(i, n)]
    return word, i


def lex(text: str) -> tuple[list[tuple], bool]:
    tokens: list[tuple] = []
    ok = [True]
    i, n = 0, len(text)
    heredocs: list[tuple[str, bool]] = []
    while i < n:
        c = text[i]
        if c in " \t\r":
            i += 1
            continue
        if c == "\n":
            if not tokens or tokens[-1] != ("op", "\n"):
                tokens.append(("op", "\n"))
            i += 1
            for delimiter, strip in heredocs:
                while i < n:
                    end = text.find("\n", i)
                    end = n if end < 0 else end
                    line = text[i:end]
                    i = min(end + 1, n)
                    if (line.lstrip("\t") if strip else line) == delimiter:
                        break
            heredocs = []
            continue
        if c == "#":
            while i < n and text[i] != "\n":
                i += 1
            continue
        operator = next((o for o in OPERATORS if text.startswith(o, i)), None)
        if operator == "&" and text.startswith("&>", i):
            operator = None
        if operator is not None:
            tokens.append(("op", operator))
            i += len(operator)
            continue
        fd = ""
        j = i
        while j < n and text[j].isdigit():
            j += 1
        if j > i and j < n and text[j] in "<>":
            fd, i, c = text[i:j], j, text[j]
        redirect = next((r for r in REDIRECTS if text.startswith(r, i)), None) if c in "<>&" else None
        if redirect is not None:
            i += len(redirect)
            while i < n and text[i] in " \t":
                i += 1
            target, i = _word(text, i, ok)
            tokens.append(("redir", fd, redirect, target))
            if redirect in ("<<", "<<-"):
                ok[0] = False
                heredocs.append((target.value, redirect == "<<-"))
            elif redirect == "<<<":
                ok[0] = False
            continue
        word, i = _word(text, i, ok)
        if not word.raw:
            i += 1
            continue
        tokens.append(("word", word))
    return tokens, ok[0]


def _redirect(part: Part, op: str, target: Word) -> bool:
    if op in ("<<", "<<-", "<<<"):
        return False
    if op in (">&", "<&"):
        if re.fullmatch(r"\d+-?|-", target.raw):
            return True
        if op == ">&":
            part.writes = True
        return True
    if op == "<":
        return True
    if target.raw.strip("'\"") == "/dev/null" and not target.dynamic:
        return True
    part.writes = True
    return True


def _parts(command: str) -> list[Part] | None:
    tokens, ok = lex(command)
    if not ok:
        return None
    parts: list[Part] = [Part()]
    for token in tokens:
        if token[0] == "op":
            if token[1] in SEPARATORS:
                if parts[-1]:
                    parts.append(Part())
            else:
                return None
        elif token[0] == "redir":
            if token[3].odd or not _redirect(parts[-1], token[2], token[3]):
                return None
        elif token[1].odd:
            return None
        else:
            parts[-1].append(token[1].raw)
    return [part for part in parts if part]


def _sleep(part: list[str]) -> float | None:
    if len(part) != 2 or part[0] != "sleep" or getattr(part, "writes", False):
        return None
    try:
        words = shlex.split(part[1])
    except ValueError:
        return None
    if len(words) != 1:
        return None
    match = DURATION.fullmatch(words[0])
    if match is None:
        return None
    return float(match[1]) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[match[2]]


def sleeping_loop(command: str) -> bool:
    tokens, _ = lex(command)
    blocks: list[str | None] = []
    at_command = True
    for token in tokens:
        if token[0] == "op":
            at_command = True
            continue
        if token[0] == "redir":
            continue
        word = token[1]
        keyword = word.raw if at_command and not word.dynamic else None
        if keyword in ("while", "until"):
            blocks.append("pending-loop")
        elif keyword in ("for", "select"):
            blocks.append("pending")
        elif keyword == "do" and blocks and blocks[-1] in ("pending-loop", "pending"):
            blocks[-1] = "loop" if blocks[-1] == "pending-loop" else "body"
        elif keyword == "done" and blocks:
            blocks.pop()
        elif keyword is not None and os.path.basename(keyword) == "sleep" and "loop" in blocks:
            return True
        at_command = keyword in COMMAND_OPENERS
    return False


def _claude_home() -> str:
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


CLAUDE_SHELL = (
    "/bin/zsh -c source @HOME@/shell-snapshots/snapshot-zsh-1797347692380-4bpri8.sh 2>/dev/null || true && "
    "\\builtin setopt NO_EXTENDED_GLOB NO_BARE_GLOB_QUAL NO_BRACE_CCL NO_MAGIC_EQUAL_SUBST NO_RC_QUOTES "
    "NO_EQUALS 2>/dev/null || true && "
    "{ \\builtin unalias -- 'which'; \\builtin unset -f -- 'which'; } >/dev/null 2>&1 || true && "
    "{ \\builtin unalias -- 'unsetenv'; \\builtin unset -f -- 'unsetenv'; } >/dev/null 2>&1 || true && "
    "{ { \\builtin test -x @HOME@/rm-guard/afad9e44ca51f9c02af802b488726b49/rm && "
    "\\builtin test -r @HOME@/rm-guard/afad9e44ca51f9c02af802b488726b49/rm && "
    "\\builtin test -x /bin/sh && "
    "\\builtin export PATH=@HOME@/rm-guard/afad9e44ca51f9c02af802b488726b49\"${PATH:+:$PATH}\" && "
    "\\builtin shopt -s checkhash; } 2>/dev/null || :; } && "
    "eval '@COMMAND@' < /dev/null && pwd -P >| /tmp/claude-4b7b-cwd"
)
CODEX_SHELL = "/bin/zsh -lc @COMMAND@"


def shell_arguments(command: str) -> list[str]:
    quoted = command.replace("'", "'\"'\"'")
    return [CLAUDE_SHELL.replace("@HOME@", _claude_home()).replace("@COMMAND@", quoted),
            CODEX_SHELL.replace("@COMMAND@", command)]


_LIBRARY: list = []


def _regex_library():
    if not _LIBRARY:
        found = None
        try:
            found = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
            found.regcomp.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
            found.regexec.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p,
                                      ctypes.c_int]
            found.regfree.argtypes = [ctypes.c_void_p]
        except (OSError, AttributeError):
            found = None
        _LIBRARY.append(found)
    return _LIBRARY[0]


class _Offset(ctypes.Structure):
    _fields_ = [("start", ctypes.c_int64 if sys.platform == "darwin" else ctypes.c_int),
                ("end", ctypes.c_int64 if sys.platform == "darwin" else ctypes.c_int)]


def regex_matches(pattern: str, subject: str, *, ignore_case: bool, whole: bool) -> bool:
    library = _regex_library()
    if library is None:
        return False
    compiled = ctypes.create_string_buffer(512)
    if library.regcomp(compiled, pattern.encode("utf-8", "surrogateescape"), 1 | (2 if ignore_case else 0)):
        return False
    try:
        data = subject.encode("utf-8", "surrogateescape")
        found = (_Offset * 1)()
        if library.regexec(compiled, data, 1, found, 0):
            return False
        return not whole or (found[0].start == 0 and found[0].end == len(data))
    finally:
        library.regfree(compiled)


def _pattern(words: list[Word]) -> tuple[str, bool, bool] | None:
    full = ignore = whole = False
    positional: list[Word] = []
    i = 1
    while i < len(words):
        text = words[i].value
        if text == "--" and not words[i].dynamic:
            positional.extend(words[i + 1:])
            break
        if SIGNAL.fullmatch(text):
            pass
        elif text.startswith("-") and len(text) > 1 and not words[i].dynamic:
            letters = text[1:]
            for index, letter in enumerate(letters):
                if letter in RESTRICTING_OPTIONS or letter == "v":
                    return None
                if letter == "f":
                    full = True
                elif letter == "i":
                    ignore = True
                elif letter == "x":
                    whole = True
                if letter in VALUE_OPTIONS:
                    if index == len(letters) - 1:
                        i += 1
                    break
        else:
            positional.append(words[i])
        i += 1
    if not full or len(positional) != 1 or positional[0].dynamic:
        return None
    return positional[0].value, ignore, whole


def _condition_hits(words: list[Word], command: str, found: list[str]) -> None:
    index = 0
    while index < len(words) and (words[index].raw in WRAPPERS or ASSIGNMENT.match(words[index].raw)):
        index += 1
    words = words[index:]
    if not words or words[0].dynamic or os.path.basename(words[0].value) not in {"pgrep", "pkill"}:
        return
    given = _pattern(words)
    if given is None:
        return
    pattern, ignore, whole = given
    if any(regex_matches(pattern, each, ignore_case=ignore, whole=whole) for each in shell_arguments(command)):
        found.append(pattern)


def _scan_condition(tokens: list[tuple], command: str, found: list[str]) -> None:
    words: list[Word] = []
    for token in tokens + [("op", ";")]:
        if token[0] == "word":
            words.append(token[1])
            for sub in token[1].subs:
                _scan_condition(lex(sub)[0], command, found)
        elif token[0] == "redir":
            for sub in token[3].subs:
                _scan_condition(lex(sub)[0], command, found)
        else:
            _condition_hits(words, command, found)
            words = []


def self_matching_waits(command: str) -> list[str]:
    tokens, _ = lex(command)
    found: list[str] = []
    conditions: list[list[tuple]] = []
    at_command = True
    for token in tokens:
        if token[0] == "op":
            at_command = True
        elif token[0] == "redir":
            pass
        else:
            word = token[1]
            keyword = word.raw if at_command and not word.dynamic else None
            if keyword in ("while", "until"):
                conditions.append([])
                continue
            if keyword == "do" and conditions:
                _scan_condition(conditions.pop(), command, found)
            at_command = keyword in COMMAND_OPENERS
            if keyword == "do":
                continue
        if conditions:
            conditions[-1].append(token)
    return found


def parent_session() -> dict | None:
    if sys.platform != "darwin":
        return None
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        from harness.supervisor import darwin_process
        argv = darwin_process.arguments(os.getppid())
    except Exception:
        return None
    return session_of(argv)


def session_of(argv: list[str] | None) -> dict | None:
    if not argv:
        return None
    names = [os.path.basename(word).lstrip("-") for word in argv[:2]]
    kind = next((name for name in names if name in ("claude", "codex")), None)
    if kind is None:
        return None
    denied: list[str] = []
    for index, word in enumerate(argv):
        if word in ("--disallowedTools", "--disallowed-tools"):
            for value in argv[index + 1:]:
                if value.startswith("-"):
                    break
                denied.extend(value.replace(",", " ").split())
        elif word.startswith(("--disallowedTools=", "--disallowed-tools=")):
            denied.extend(word.split("=", 1)[1].replace(",", " ").split())
    return {"kind": kind, "monitor": "Monitor" not in denied}


def shapes(session: dict | None, environ: Mapping[str, str]) -> list[str]:
    background = environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS") == "1"
    kind = session["kind"] if session else None
    claude = kind == "claude"
    found = []
    if session is None or (claude and not background):
        found.append(
            "run the job itself with run_in_background=true and act on its completion notice (a session in a "
            "local terminal puts no time limit on a background command, while an unattended one stops it at "
            "its timeout: 30 minutes when none is given, 10 minutes in a -p run whose prompt is given as text, "
            "and a given timeout is capped at 2 hours, a cap BASH_DEFAULT_TIMEOUT_MS or BASH_MAX_TIMEOUT_MS "
            "raises)")
    if session is None or (claude and session["monitor"]):
        found.append(
            "watch the condition with the Monitor tool, whose watch ends at its deadline (5 minutes by "
            "default, 30 at most, 10 in a single-prompt -p run), so a longer wait starts the watch again at "
            "each deadline notice")
    if session is None or (claude and not background):
        found.append("poll the job's own process id with kill -0, in a background command")
    if session is None or kind == "codex" or (claude and background):
        found.append("run the job itself in the foreground, as the command")
    found.append("write a pgrep -f or pkill -f pattern so it matches no shell running the command, such as with "
                 "a bracketed first letter")
    return found


SUBAGENT_LINE = ("in a foreground subagent, a background command stops when the subagent's run ends, so such a "
                 "subagent does not end its turn to wait")


def deny_reason(hit: str, patterns: list[str], session: dict | None, environ: Mapping[str, str],
                payload: dict) -> str:
    lines = []
    if hit == RULE_SELF:
        lines.append(
            f"idle-wait-guard: blocked by {hit}: the pgrep -f or pkill -f pattern {patterns[0]!r} in the "
            "loop's condition matches the argument list of the shell that runs this very command, and of a "
            "second copy of the loop, so the loop finds itself or its copy and cannot end")
    else:
        lines.append(f"idle-wait-guard: blocked by {hit}, so instead")
    for index, shape in enumerate(shapes(session, environ), 1):
        lines.append(f"{index}. {shape}")
    if "agent_id" in payload:
        lines.append(SUBAGENT_LINE)
    return "\n".join(lines)


def find_violation(command: str, run_in_background: bool = False) -> str | None:
    if self_matching_waits(command):
        return RULE_SELF
    parts = _parts(command)
    if not parts:
        return None

    loop = False
    depth = 0
    sleeping = False
    for part in parts:
        body = part
        if part[0] in {"until", "while"}:
            loop = True
        if part[0] == "do":
            depth += 1
            body = Part(part[1:])
            body.writes = part.writes
        elif part == ["done"]:
            depth -= 1
            if depth < 0:
                return None
        if depth > 0 and _sleep(body) is not None:
            sleeping = True
    if loop:
        if depth != 0 or not any(p == ["done"] for p in parts):
            return None
        return "rule-3 foreground-loop" if sleeping and not run_in_background else None

    sleeps = [_sleep(part) for part in parts]
    if any(n is not None for n in sleeps) and all(
        n is not None or (part[0] in TRAILERS and not part.writes) for part, n in zip(parts, sleeps)
    ):
        return "rule-1 idle-sleep"
    if not run_in_background:
        for index, duration in enumerate(sleeps):
            after = parts[index + 1:]
            if duration is not None and duration >= 5 and after and all(
                (p[0] in PEEKS or p[0] in TRAILERS) and not p.writes or _sleep(p) is not None
                for p in after
            ):
                return "rule-2 foreground-peek"
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("payload is not an object")
        if payload.get("tool_name") != "Bash":
            return 0
        tool_input = payload.get("tool_input")
        if not isinstance(tool_input, dict) or not isinstance(tool_input.get("command"), str):
            raise ValueError("no readable Bash command")
    except Exception:
        print(
            "idle-wait-guard: check_failed, as the PreToolUse Bash payload could not "
            "be read, so the call is denied", file=sys.stderr,
        )
        return 2

    command = tool_input["command"]
    try:
        hit = find_violation(command, tool_input.get("run_in_background") is True)
        if hit is None:
            return 0
        print(deny_reason(hit, self_matching_waits(command), parent_session(), os.environ, payload), file=sys.stderr)
    except Exception as error:
        print(f"idle-wait-guard: the command could not be judged ({type(error).__name__}: {error}), so it is "
              "allowed", file=sys.stderr)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())

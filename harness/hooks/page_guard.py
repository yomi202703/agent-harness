#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import sys

sys.path.append(str(Path(__file__).resolve().parent))
from spec_guard import main_checkout, patch_paths

REPO = Path(__file__).resolve().parents[2]
COMMAND_KEYS = frozenset({"command", "cmd", "script"})
URL_KEYS = frozenset({"url", "uri", "urls"})
PATH_KEYS = frozenset({"path", "paths", "file_path", "filepath", "file", "files", "notebook_path", "directory", "dir",
                       "cwd", "source_path", "destination", "root"})
UNJUDGED_KEYS = frozenset({"content", "contents", "text", "body", "message", "new_string", "old_string",
                           "new_source", "new_str", "old_str", "pattern", "query", "regex", "glob", "search",
                           "description", "prompt", "title", "summary", "comment", "markdown"})
NAME = r"[A-Za-z0-9_.-]"
KEY_FILE = re.compile(rf"(?<!{NAME})page/(?:\.?/)*key(?!{NAME}|/)")
MESSAGING = re.compile(r"\$\{?CLAUDE_CODE_MESSAGING_(?:SOCKET|TOKEN)(?![A-Za-z0-9_])")
SOCKS_IN_COMMAND = re.compile(r"/cc-socks|cc-socks/")


def socket_pattern() -> re.Pattern:
    home = os.path.expanduser("~")
    state = os.path.expanduser(os.environ.get("AGENT_SUPERVISOR_STATE_DIR")
                               or "~/.local/state/agent-harness/supervisor")
    written = {os.path.abspath(state), os.path.realpath(state)}
    for path in list(written):
        for base in {home, os.path.realpath(home)}:
            if path.startswith(base.rstrip("/") + "/"):
                rest = path[len(base.rstrip("/")):]
                written.update({"~" + rest, "$HOME" + rest, "${HOME}" + rest})
    either = "|".join(re.escape(path).replace("/", r"/(?:\.?/)*") for path in sorted(written, key=len, reverse=True))
    return re.compile(rf"(?<!{NAME})(?:{either})/(?:\.?/)*control\.sock(?!{NAME})")


def page_port(repo: Path = REPO) -> int | None:
    try:
        record = (main_checkout(repo) or repo) / "outputs/page/page.json"
        port = json.loads(record.read_text(encoding="utf-8"))["port"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return port if isinstance(port, int) else None


def names_port(text: str) -> bool:
    if not re.search(r"(?i)localhost|127\.0\.0\.1|::1", text):
        return False
    port = page_port()
    if port is None:
        return False
    host = r"(?:(?<![\d.])127\.0\.0\.1|(?<![A-Za-z0-9.-])localhost|\[::1\]|(?<![A-Za-z0-9:])::1)"
    return re.search(rf"(?i)(?:{host}(?::|\s+)|/dev/tcp/{host}/){port}(?!\d)", text) is not None


WRAPPERS = frozenset({"command", "env", "exec", "nohup", "time", "nice", "sudo", "builtin", "stdbuf", "timeout",
                      "xargs", "caffeinate"})
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
HERDR_ROUTES = (("agent", "prompt"), ("agent", "send-keys"), ("pane", "run"), ("pane", "send-text"),
                ("pane", "send-keys"))
ROUTE_PREFIX = "a route between agents: "
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def separated(text: str) -> str:
    out, quote, escaped = [], None, False
    for character in text:
        if escaped:
            out.append(character)
            escaped = False
        elif character == "\\" and quote != "'":
            out.append(character)
            escaped = True
        elif quote:
            out.append(character)
            if character == quote:
                quote = None
        elif character in "\"'":
            out.append(character)
            quote = character
        elif character in "\n`":
            out.append(" ; ")
        else:
            out.append(character)
    return "".join(out)


def simple_commands(text: str):
    lexer = shlex.shlex(separated(text), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    current = []
    try:
        for token in lexer:
            if token and set(token) <= set("();<>|&"):
                if current:
                    yield current
                current = []
            else:
                current.append(token)
    except ValueError:
        pass
    if current:
        yield current


def program_of(words: list[str]) -> tuple[str, list[str]] | None:
    words = list(words)
    while words:
        if ASSIGNMENT.match(words[0]):
            words.pop(0)
            continue
        name = os.path.basename(words[0])
        if name not in WRAPPERS:
            return name, words[1:]
        words.pop(0)
        while words and (words[0].startswith("-") or ASSIGNMENT.match(words[0])):
            words.pop(0)
        if name == "timeout" and words:
            words.pop(0)
    return None


def route_between_agents(text: str) -> str | None:
    for words in simple_commands(text):
        found = program_of(words)
        if found is None:
            continue
        program, args = found
        if program in SHELLS:
            for index, word in enumerate(args):
                if word.startswith("-") and "c" in word.lstrip("-") and index + 1 < len(args):
                    inner = route_between_agents(args[index + 1])
                    if inner:
                        return inner
        if program == "eval" and route_between_agents(" ".join(args)):
            return route_between_agents(" ".join(args))
        if program == "codex":
            if "queue" in args or "resume" in args:
                return "`codex queue` or `codex resume`, which put a text into another Codex conversation"
        elif program == "claude":
            if any(word in ("--resume", "-r") or word.startswith("--resume=") for word in args):
                return "`claude --resume`, which opens another Claude conversation"
        elif program == "herdr":
            for verbs in HERDR_ROUTES:
                if any(args[index:index + 2] == list(verbs) for index in range(len(args))):
                    return f"`herdr {' '.join(verbs)}`, which types into another agent's pane"
    return None


def named(kind: str, value: str, claude: bool) -> str | None:
    readings = [value, value.replace('"', "").replace("'", "")] if kind == "command" else [value]
    socket = socket_pattern()
    if kind == "command":
        route = route_between_agents(value)
        if route:
            return f"{ROUTE_PREFIX}{route}"
    for text in readings:
        if KEY_FILE.search(text):
            return "the page's key file"
        if socket.search(text):
            return "the Supervisor's control.sock"
        if names_port(text):
            return "the page's port"
        if not claude:
            continue
        if kind == "command" and MESSAGING.search(text):
            return "the socket or token Claude Code sessions are messaged by"
        if kind == "command" and SOCKS_IN_COMMAND.search(text):
            return "the directory of the sockets Claude Code sessions are messaged by"
        if kind == "path" and any(part.startswith("cc-socks") for part in text.split("/")):
            return "the directory of the sockets Claude Code sessions are messaged by"
    return None


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def other_inputs(value, key: str = ""):
    if isinstance(value, dict):
        for inner, item in value.items():
            if str(inner).lower() not in UNJUDGED_KEYS:
                yield from other_inputs(item, str(inner).lower())
    elif isinstance(value, list):
        for item in value:
            yield from other_inputs(item, key)
    elif isinstance(value, str):
        yield "command" if key in COMMAND_KEYS else "url" if key in URL_KEYS else "path", value


def judged(tool: str, tool_input: dict):
    if tool == "apply_patch":
        patch = tool_input.get("command")
        if isinstance(patch, str):
            for path in patch_paths(patch):
                yield "path", path
        return
    if tool.startswith("mcp__"):
        yield from other_inputs(tool_input)
        return
    for kind, keys in (("command", COMMAND_KEYS), ("url", URL_KEYS), ("path", PATH_KEYS)):
        for key, value in tool_input.items():
            if str(key).lower() in keys:
                for text in strings(value):
                    yield kind, text


def refusal(payload: dict, claude: bool) -> str | None:
    tool = payload.get("tool_name")
    if not isinstance(tool, str):
        return None
    if claude and tool == "ListAgents":
        return "ListAgents, which names the sockets of the other sessions"
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    for kind, text in judged(tool, tool_input):
        found = named(kind, text, claude)
        if found:
            return found
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("page-guard: blocked, as the call could not be read as JSON, so make the call again", file=sys.stderr)
        return 2
    if not isinstance(payload, dict):
        return 0
    found = refusal(payload, claude="--codex" not in sys.argv[1:])
    if found is None:
        return 0
    if found.startswith(ROUTE_PREFIX):
        print(f"page-guard: blocked, as this runs {found[len(ROUTE_PREFIX):]}: agents reach each other with "
              "`scripts/board` alone, so use it", file=sys.stderr)
        return 2
    print(f"page-guard: blocked, as this reaches {found}, and the page and the Supervisor are the owner's to use, "
          "so ask the owner for what you need from them", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""PreToolUse guard on every tool ── keep an agent from reaching the page or the
Supervisor's socket on its own (docs/specs/tool-approval.md item 3). stdlib only.

The page is the owner's way to speak to agents and to answer them, and
`control.sock` is the Supervisor's. An agent that used either could answer its
own questions.

A call is refused when its shell command, a path it reads, searches or writes,
or a URL it fetches names

  - the page's key file `outputs/page/key`, by a path ending `page/key`;
  - the running Supervisor's `control.sock`, by a path into its state directory
    (`~/.local/state/agent-harness/supervisor/` unless
    `AGENT_SUPERVISOR_STATE_DIR` moves it), written absolute or from `~` or
    `$HOME`;
  - the page's port on a loopback address (`127.0.0.1`, `localhost`, `::1`),
    the port read from `page.json` beside the key file; while no record can be
    read, no port is judged.

A call of a Claude Code agent (no `--codex`) is also refused when it is
`ListAgents`, when its shell command expands `CLAUDE_CODE_MESSAGING_SOCKET` or
`CLAUDE_CODE_MESSAGING_TOKEN` or holds `cc-socks` with a `/` right before or
after it, or when a path it reads, searches or writes has a component beginning
`cc-socks`.

The content a write puts, a search's pattern and a name written in no such form
are not judged, so these words can be written about and searched for, and a
`control.sock` in a state directory a test makes stays allowed. This is a
guardrail and not a boundary: a name built by a program, a `SendMessage` to a
session name had from elsewhere and a search of `outputs/` pass.

A payload that is not JSON is refused; a call that names no path, command or
URL passes.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys

sys.path.append(str(Path(__file__).resolve().parent))
from spec_guard import main_checkout, patch_paths  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
# The keys of a tool's input whose value is a shell command, a URL or a path.
COMMAND_KEYS = frozenset({"command", "cmd", "script"})
URL_KEYS = frozenset({"url", "uri", "urls"})
PATH_KEYS = frozenset({"path", "paths", "file_path", "filepath", "file", "files", "notebook_path", "directory", "dir",
                       "cwd", "source_path", "destination", "root"})
# In a call of a tool this knows nothing about (an MCP server's), the keys whose value is content or a pattern.
UNJUDGED_KEYS = frozenset({"content", "contents", "text", "body", "message", "new_string", "old_string",
                           "new_source", "new_str", "old_str", "pattern", "query", "regex", "glob", "search",
                           "description", "prompt", "title", "summary", "comment", "markdown"})
# A character that goes on a file's name.
NAME = r"[A-Za-z0-9_.-]"
KEY_FILE = re.compile(rf"(?<!{NAME})page/(?:\.?/)*key(?!{NAME}|/)")
MESSAGING = re.compile(r"\$\{?CLAUDE_CODE_MESSAGING_(?:SOCKET|TOKEN)(?![A-Za-z0-9_])")
SOCKS_IN_COMMAND = re.compile(r"/cc-socks|cc-socks/")


def socket_pattern() -> re.Pattern:
    """The running Supervisor's `control.sock`, as a path into its state
    directory is written: absolute, or from `~` or `$HOME`."""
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
    """The port the page's record names, or None while no record can be read."""
    try:
        record = (main_checkout(repo) or repo) / "outputs/page/page.json"
        port = json.loads(record.read_text(encoding="utf-8"))["port"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return port if isinstance(port, int) else None


def names_port(text: str) -> bool:
    """Whether `text` puts the page's port on a loopback address."""
    if not re.search(r"(?i)localhost|127\.0\.0\.1|::1", text):
        return False    # no record is read unless an address could be meant
    port = page_port()
    if port is None:
        return False
    host = r"(?:(?<![\d.])127\.0\.0\.1|(?<![A-Za-z0-9.-])localhost|\[::1\]|(?<![A-Za-z0-9:])::1)"
    return re.search(rf"(?i)(?:{host}(?::|\s+)|/dev/tcp/{host}/){port}(?!\d)", text) is not None


def named(kind: str, value: str, claude: bool) -> str | None:
    """What a command, path or URL names that no agent is to reach, else None."""
    # A shell reads a word the same with quotes inside it.
    readings = [value, value.replace('"', "").replace("'", "")] if kind == "command" else [value]
    socket = socket_pattern()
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
    """(kind, string) of every string in the input of a tool of an MCP server but content and patterns."""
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
    """(kind, string) of each command, path and URL the call names."""
    if tool == "apply_patch":
        # The files its headers name; the lines it writes are content.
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
    print(f"page-guard: blocked, as this reaches {found}, and the page and the Supervisor are the owner's to use, "
          "so ask the owner for what you need from them", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

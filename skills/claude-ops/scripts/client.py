#!/usr/bin/env python3
"""The one place a caller in another skill learns how to call claude.

A caller chooses only what the call means: the prompt, an optional JSON
Schema for the answer, and a model other than the CLI's default. The rest is
decided here and cannot be overridden from a call: the flags that keep the
model from reaching anything outside the prompt, the empty working
directory, the subscription login, the output format, how the result is read
and what counts as a failure. No build is refused for its version; the
manual records the build its facts were measured on, and a result that is
not that shape is a `protocol` failure naming the build.

    prompt_only()      a prompt-only call: returns the answer, or raises
    prompt_argv()      the argv prompt_only() runs, for a caller that owns
                       the process (send the prompt on stdin)
    judge()            read a finished call's exit code and stdout
    check_version()    the version string of the binary, or raise

Every refusal and failure is a ClaudeOpsError whose report() is an ERROR line
and a NEXT line. Measured facts and their dates are in
../reference/claude-manual.md.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

BIN = "claude"
TIMEOUT = 600

# The build the manual's facts were measured on (manual §1). A record, not a
# gate: check_version() refuses no build for its version.
MEASURED_VERSION = "2.1.322"

# What every prompt-only call passes (manual §3). Not --bare, which signs in
# only with an API key. --safe-mode drops CLAUDE.md, skills, plugins, hooks,
# MCP servers, custom commands and agents; --tools "" every built-in tool;
# --strict-mcp-config any MCP server not named by --mcp-config (none is).
# With a schema the CLI adds its own StructuredOutput tool, the one tool the
# model then has (measured 2026-11-10 and 2026-11-11).
PROMPT_ONLY_ARGS = ("-p", "--safe-mode", "--tools", "", "--strict-mcp-config",
                    "--no-session-persistence", "--output-format", "json")

# Environment variables that would sign a call in with an API key instead of
# the owner's subscription login (manual §2). Removed from the call's env.
API_KEY_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")

# Error results told apart by their exact `result` text, measured on the
# installed build (manual §5). No spent-allowance message has been measured,
# so `usage-limit` recognition stays off until one is recorded there; an
# unrecorded error result is `exit` with its text.
AUTH_MESSAGES = frozenset({"Not logged in · Please run /login"})
USAGE_LIMIT_MESSAGES = frozenset()

# What each failure kind means for the caller's next move.
NEXT = {
    "argument": "fix the call as the ERROR line says; the client does not guess",
    "binary": "install Claude Code or pass the path of a working claude binary as bin",
    "auth": "ask the owner to sign in to Claude Code once (`claude`, then /login); "
            "nothing here signs in",
    "usage-limit": "the owner's plan allowance is spent; wait for the time the "
                   "message names. Do not switch to an API key",
    "exit": "claude ended in an error the manual does not record; the message "
            "says why. Rerun once, and record it in the manual if it repeats",
    "protocol": "keep stdout and stderr; the result is not what the manual "
                "records for the build it was measured on, so re-measure the "
                "manual against the build the ERROR line names",
    "payload": "the call answered but not with what was asked; keep stdout and "
               "rerun once",
    "timeout": "rerun with a longer timeout",
}


class ClaudeOpsError(RuntimeError):
    """A call this module refused, or one that failed. kind is a key of NEXT."""

    def __init__(self, kind, message):
        self.kind = kind
        self.message = message
        self.next = NEXT[kind]
        super().__init__(f"{kind}: {message}")

    def report(self):
        return f"ERROR: {self}\nNEXT: {self.next}"


_VERSIONS = {}


def _binary_path(bin, env=None):
    environment = os.environ if env is None else env
    path = shutil.which(bin, path=environment.get("PATH", os.defpath))
    if path is None:
        raise ClaudeOpsError("binary", f"cannot find executable {bin!r} on PATH")
    return path


def check_version(bin=BIN, env=None, timeout=30):
    """`claude --version` as x.y.z, or ClaudeOpsError("binary") when it cannot run.

    No build is refused for its version. Cached per resolved file and mtime.
    """
    path = _binary_path(bin, env)
    try:
        key = (os.path.realpath(path), os.stat(path).st_mtime_ns)
    except OSError as exc:
        raise ClaudeOpsError("binary", f"{bin}: {exc}") from exc
    if key in _VERSIONS:
        return _VERSIONS[key]
    try:
        proc = subprocess.run([path, "--version"], capture_output=True, text=True, env=env,
                              timeout=timeout, stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ClaudeOpsError("binary", f"`{path} --version` failed: {exc}") from exc
    match = re.search(r"\d+\.\d+\.\d+", proc.stdout or "")
    if proc.returncode != 0 or not match:
        raise ClaudeOpsError("binary", f"`{path} --version` exit {proc.returncode}: "
                             f"{(proc.stdout or proc.stderr or '').strip()[:200]}")
    _VERSIONS[key] = match.group(0)
    return _VERSIONS[key]


def prompt_argv(schema=None, *, model=None, bin=BIN):
    """argv of a prompt-only call. The prompt goes on stdin, which is then closed:
    `--tools` takes a list, so a prompt after it on argv would be read as a tool."""
    if schema is not None and not isinstance(schema, dict):
        raise ClaudeOpsError("argument", "schema must be a JSON Schema object")
    if model is not None and not str(model).strip():
        raise ClaudeOpsError("argument", "model is an empty name")
    path = _binary_path(bin)
    check_version(path)
    argv = [path, *PROMPT_ONLY_ARGS]
    if schema is not None:
        argv += ["--json-schema", json.dumps(schema)]
    if model is not None:
        argv += ["--model", str(model)]
    return argv


def call_env(env=None):
    """env (default os.environ) without the API_KEY_ENV variables."""
    out = dict(os.environ if env is None else env)
    for key in API_KEY_ENV:
        out.pop(key, None)
    return out


def _subprocess_runner(argv, *, cwd, env, timeout, input):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, input=input,
                          timeout=timeout, check=False)
    return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"))


def prompt_only(prompt, schema=None, *, model=None, timeout=TIMEOUT, bin=BIN, runner=None):
    """A prompt-only call: the model reaches nothing outside `prompt`.

    Returns the parsed answer with a schema (claude enforces it through
    --json-schema; the client does not validate it again), the answer text
    without one; raises ClaudeOpsError otherwise. It runs `claude -p` with
    PROMPT_ONLY_ARGS in an empty working directory of its own, removed when
    the call ends whatever its outcome, on the owner's subscription login.
    model is a Claude Code model name or alias; None keeps the CLI's default.
    runner(argv, cwd=, env=, timeout=, input=) -> (code, stdout, stderr) is
    for tests.
    """
    if not prompt or not str(prompt).strip():
        raise ClaudeOpsError("argument", "the prompt is empty")
    argv = prompt_argv(schema, model=model, bin=bin)
    runner = runner or _subprocess_runner
    work = Path(tempfile.mkdtemp(prefix="claude-ops-prompt-"))
    try:
        try:
            code, out, err = runner(argv, cwd=str(work), env=call_env(), timeout=timeout,
                                    input=str(prompt).encode("utf-8"))
        except subprocess.TimeoutExpired as exc:
            raise ClaudeOpsError("timeout", f"no exit after {timeout}s") from exc
        except OSError as exc:
            raise ClaudeOpsError("binary", f"cannot execute {argv[0]}: {exc}") from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return judge(code, out, err, structured=schema is not None, bin=argv[0])


def judge(code, stdout, stderr="", *, structured, bin=BIN):
    """The answer of a finished prompt-only call, or ClaudeOpsError.

    stdout is the one `--output-format json` result. is_error false is an
    answer: its `structured_output` with a schema (absent is `payload`), its
    `result` without one. is_error true is `auth` or `usage-limit` when the
    result text is a message the manual records, else `exit` with that text.
    Anything else on stdout is `protocol`, naming the build.
    """
    try:
        result = json.loads((stdout or "").strip())
    except ValueError:
        result = None
    if not isinstance(result, dict) or result.get("type") != "result" \
            or not isinstance(result.get("is_error"), bool):
        if code != 0:
            tail = " | ".join((stderr or stdout or "").strip().splitlines()[-3:])[:400]
            raise ClaudeOpsError("exit", f"exit {code} without a result: {tail}")
        raise ClaudeOpsError("protocol", f"stdout is not one result object: "
                             f"{(stdout or '').strip()[:200]} (claude {check_version(bin)}; "
                             f"the manual was measured on {MEASURED_VERSION})")
    text = result.get("result")
    if result["is_error"]:
        message = str(text or result.get("subtype") or "an error result with no text")
        if message in AUTH_MESSAGES:
            raise ClaudeOpsError("auth", message)
        if message in USAGE_LIMIT_MESSAGES:
            raise ClaudeOpsError("usage-limit", message)
        raise ClaudeOpsError("exit", f"exit {code}: {message[:400]}")
    if code != 0:
        raise ClaudeOpsError("exit", f"exit {code} with a result that is not an error")
    if structured:
        answer = result.get("structured_output")
        if answer is None:
            raise ClaudeOpsError("payload", f"no structured_output; result: {str(text)[:200]}")
        return answer
    if not isinstance(text, str) or not text.strip():
        raise ClaudeOpsError("payload", "the result has no answer text")
    return text

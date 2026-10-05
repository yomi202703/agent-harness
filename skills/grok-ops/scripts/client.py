#!/usr/bin/env python3
"""The grok client other skills link to: the client owns the run.

A caller chooses the prompt, the working directory, the tools it grants, the
schema it wants back and whether the job calls no tool at all, the deny rules
and whether to resume a session. Every
grok fact lives here: the model and effort pin, the effort menu the CLI checks
locally, depth 0, the tool filter vocabulary and the void it falls into on one
wrong token, the deny-rule grammar, which structured-output route a job takes,
how the JSON envelope is read, and how a failed run names its own remedy.

    import grok_client as gx            # <skill>/scripts/grok_client.py -> ../../grok-ops/scripts/client.py
    run = gx.run_single(prompt, cwd=repo, tools=("read_file", "grep"), schema=schema)
    run.payload                          # the parsed answer, required keys present

A failure is GrokOpsError(kind, message, run); its report() is an ERROR line
and a NEXT line from NEXT. A caller that owns its process uses single_argv()
and outcome().

Measured on grok 1.0.46 (2026-10-05, local checks only: the owner's account was
at its free-tier usage limit, so the live checks in remeasure.py were not run
that day; the envelope and tool facts below are the manual's, last measured on
1.0.41 and earlier). The ledger is ../reference/grok-manual.md.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

MODEL = "grok-4.7"
EFFORT = "high"
EFFORTS = ("xhigh", "high", "medium", "low")   # the CLI refuses the rest locally, exit 1
TESTED_VERSION = "1.0.46"
DEPTH0_ARGS = ("--disallowed-tools", "Agent")  # the route that binds; --deny Agent is inert
TIMEOUT = 900

# `--tools` takes filter names. One unknown token voids the whole allow-list on
# exit 0 and the worker runs with 22 default tools (manual §4.3): fail-closed
# here, before a run. Display names are the measured way to be wrong.
FILTER_NAMES = frozenset({
    "read_file", "grep", "list_dir", "todo_write", "search_replace",
    "run_terminal_cmd", "web_search", "web_fetch", "image_gen",
})
DISPLAY_NAMES = frozenset({"run_terminal_command", "open_page", "open_page_with_find"})
ALWAYS_RESIDENT = 2   # search_tool and use_tool; bound = len(tools) + 2

# `--deny` takes claude's prefix vocabulary. `Prefix(pattern)` is validated by
# the CLI; a bare unknown prefix exits 0 and is inert, so it is refused here.
DENY_PREFIXES = frozenset({"Bash", "Write", "Edit", "Read", "Grep", "Glob", "WebFetch"})
DENY_REFUSED = frozenset({"NotebookEdit"})    # exit 1 as an unsupported prefix (1.0.41)
DENY_RE = re.compile(r"^([A-Za-z]+)(\(.*\))?$")

CONTRACT = ("\n\nOUTPUT CONTRACT: the LAST thing in your reply must be exactly one JSON "
            "object, no code fence, no prose after it, matching this JSON Schema:\n")

NEXT = {
    "version": "run scripts/remeasure.py --live --admit against that binary; it is admitted "
               "only when every check passes, or pass the tested binary as bin",
    "binary": "install grok or pass the path of the tested binary as bin",
    "argument": "fix the call as the ERROR line says; the client does not guess",
    "tools": "use filter names from client.FILTER_NAMES; a wrong token voids the allow-list "
             "and the worker runs with every default tool",
    "deny": "write the rule as Prefix or Prefix(pattern) with a prefix from client.DENY_PREFIXES; "
            "a bare unknown prefix is silently inert",
    "schema": "the schema must be a JSON object with a non-empty 'required' list of strings",
    "auth": "ask the owner to run `grok login` once; nothing here signs in",
    "usage-limit": "the owner's Grok Build allowance is spent; wait for the reset the message "
                   "names or run the job on another runtime. Do not retry in a loop",
    "timeout": "rerun with a longer timeout, or split the task",
    "exit": "grok exited without an envelope; the stderr tail says why",
    "protocol": "keep stdout and stderr; the envelope is not what the tested grok writes, "
                "so run scripts/remeasure.py --live",
    "structured-output": "the CLI says no schema-constrained output was produced, which is "
                         "the shape of a permission cancel: check the side effect, then rerun once",
    "payload": "the run ended without an answer that fits the schema; read run.envelope['text'] "
               "and check whether the work happened before rerunning",
}


class GrokOpsError(RuntimeError):
    """A dispatch this module refused, or a run that failed. kind is a key of NEXT."""

    def __init__(self, kind, message, run=None):
        super().__init__(f"{kind}: {message}")
        self.kind = kind
        self.message = message
        self.next = NEXT[kind]
        self.run = run

    def report(self):
        return f"ERROR: {self}\nNEXT: {self.next}"


@dataclass
class Run:
    """What one `grok -p` produced."""
    code: int = 0
    stdout: str = ""
    stderr: str = ""
    envelope: dict = field(default_factory=dict)
    session_id: str | None = None
    num_turns: int | None = None
    usage: dict = field(default_factory=dict)
    cost_usd: float | None = None
    payload: object = None


# ---- the tested build -------------------------------------------------------

_VERSIONS = {}


def state_dir():
    env = os.environ.get("GROK_OPS_STATE")
    return Path(env) if env else Path.home() / ".local" / "state" / "grok-ops"


def admitted():
    try:
        data = json.loads((state_dir() / "admitted.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def admit(version, record):
    """Only remeasure.py calls this, after a full live pass."""
    data = admitted()
    data[version] = record
    path = state_dir() / "admitted.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def is_admitted(version):
    return version == TESTED_VERSION or version in admitted()


def probe_version(path, env=None, timeout=30):
    """`grok --version` as x.y.z, ungated. The line is `grok 1.0.46 (hash) [stable]`."""
    try:
        proc = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=timeout,
                              env=env, stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GrokOpsError("binary", f"`{path} --version` failed: {exc}") from exc
    match = re.search(r"\d+\.\d+\.\d+", proc.stdout or "")
    if proc.returncode != 0 or not match:
        raise GrokOpsError("binary", f"`{path} --version` exit {proc.returncode}: "
                           f"{(proc.stdout or proc.stderr or '').strip()[:200]}")
    return match.group(0)


def check_version(bin="grok", env=None, timeout=30):
    """The version of bin, or GrokOpsError unless it is the tested or an admitted build."""
    path = shutil.which(bin) or bin
    try:
        key = (os.path.realpath(path), os.stat(path).st_mtime_ns)
    except OSError as exc:
        raise GrokOpsError("binary", f"{bin}: {exc}") from exc
    if key in _VERSIONS:
        return _VERSIONS[key]
    version = probe_version(path, env=env, timeout=timeout)
    if not is_admitted(version):
        raise GrokOpsError("version", f"found grok {version} at {path}; tested {TESTED_VERSION}, "
                           f"admitted {sorted(admitted()) or 'none'}")
    _VERSIONS[key] = version
    return version


# ---- building the argv -------------------------------------------------------

def check_schema(schema):
    """A plain JSON Schema object with a non-empty required list, or GrokOpsError('schema')."""
    if not isinstance(schema, dict) or schema.get("type", "object") != "object":
        raise GrokOpsError("schema", "schema must be a JSON object schema")
    required = schema.get("required")
    if not isinstance(required, list) or not required or not all(isinstance(r, str) for r in required):
        raise GrokOpsError("schema", "schema['required'] must be a non-empty list of strings")
    try:
        json.dumps(schema)
    except (TypeError, ValueError) as exc:
        raise GrokOpsError("schema", f"schema is not JSON serialisable: {exc}") from exc
    return schema


def check_tools(tools):
    """Filter names only; None or empty means no --tools flag."""
    names = tuple(tools or ())
    bad = [t for t in names if t not in FILTER_NAMES]
    if bad:
        hint = " (a display name, not a filter name)" if any(t in DISPLAY_NAMES for t in bad) else ""
        raise GrokOpsError("tools", f"unknown --tools token(s) {', '.join(map(repr, bad))}{hint}")
    return names


def check_deny(rules):
    for rule in rules or ():
        match = DENY_RE.match(rule or "")
        prefix = match.group(1) if match else None
        if prefix in DENY_REFUSED:
            raise GrokOpsError("deny", f"--deny {rule!r}: grok refuses this prefix")
        if not match or prefix not in DENY_PREFIXES:
            raise GrokOpsError("deny", f"--deny {rule!r} is not Prefix or Prefix(pattern) over a known prefix")
    return tuple(rules or ())


def route_for(tool_free, schema):
    """Which structured-output route a job takes. `contract` (the schema in the
    prompt, --output-format json, the last JSON object in `text`) is the default:
    a run without --tools still has every default tool, and the --json-schema
    flag answers a tooled job before any tool call (manual §4.6). `schema` (the
    flag, structuredOutput read back) only when the caller states the job calls
    no tool. `text` without a schema."""
    if schema is None:
        return "text"
    return "schema" if tool_free else "contract"


def single_argv(prompt, *, cwd=None, tools=None, schema=None, tool_free=False, deny=(), resume=None,
                max_turns=None, bin="grok"):
    """The argv of one `grok -p` run under every pin. check_version() is the caller's
    (run_single does it); this only builds."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise GrokOpsError("argument", "prompt must be a non-empty string")
    tools = check_tools(tools)
    deny = check_deny(deny)
    if schema is not None:
        check_schema(schema)
    route = route_for(tool_free, schema)
    text = prompt + (CONTRACT + json.dumps(schema) + "\n" if route == "contract" else "")
    argv = [bin, "-p", text, "-m", MODEL, "--effort", EFFORT, "--output-format", "json"]
    if route == "schema":
        argv += ["--json-schema", json.dumps(schema)]
    if cwd is not None:
        argv += ["--cwd", str(Path(cwd).expanduser().resolve())]
    if tools:
        argv += ["--tools", ",".join(tools)]
    argv += list(DEPTH0_ARGS)
    for rule in deny:
        argv += ["--deny", rule]
    if resume:
        argv += ["--resume", str(resume)]
    if max_turns is not None:
        if not isinstance(max_turns, int) or max_turns < 1:
            raise GrokOpsError("argument", "max_turns must be a positive int")
        argv += ["--max-turns", str(max_turns)]
    return argv


# ---- running --------------------------------------------------------------------

def _subprocess_runner(argv, *, cwd, env, timeout):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def run_single(prompt, *, cwd, tools=None, schema=None, tool_free=False, deny=(), resume=None,
               max_turns=None, timeout=TIMEOUT, bin="grok", env=None, runner=None):
    """Run one `grok -p` and return its Run, or raise GrokOpsError.

    A Run means the envelope came back and, with a schema, the payload carries
    every required key. It does not mean the work happened: a permission cancel
    still ends in exit 0 with a fluent answer, so the caller checks the side
    effect it asked for.
    """
    check_version(bin, env=env)
    runner = runner or _subprocess_runner
    argv = single_argv(prompt, cwd=cwd, tools=tools, schema=schema, tool_free=tool_free, deny=deny,
                       resume=resume, max_turns=max_turns, bin=bin)
    try:
        code, out, err = runner(argv, cwd=str(Path(cwd).expanduser().resolve()), env=env, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise GrokOpsError("timeout", f"no exit after {timeout}s") from exc
    return outcome(code, out, err, schema=schema, route=route_for(tool_free, schema))


# ---- reading what a run produced ------------------------------------------------

def json_objects(text):
    """Every balanced JSON object in text, in order (the envelope's `text` can
    hold a pending placeholder before the real answer; the last one is real)."""
    decoder = json.JSONDecoder()
    found, i = [], 0
    while True:
        i = text.find("{", i)
        if i < 0:
            return found
        try:
            obj, end = decoder.raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        if isinstance(obj, dict):
            found.append(obj)
        i = end


def last_json_object(text):
    objects = json_objects(text or "")
    return objects[-1] if objects else None


def _error_kind(message):
    low = (message or "").lower()
    if "usage limit" in low:
        return "usage-limit"
    if "not logged in" in low or "sign in" in low or "log in" in low or "login" in low:
        return "auth"
    if any(s in low for s in ("unknown effort", "unexpected argument", "unknown tool prefix",
                              "invalid value", "unsupported tool")):
        return "argument"
    return "exit"


def missing_required(payload, schema):
    if not isinstance(payload, dict):
        return ["(payload is not an object)"]
    return [k for k in schema["required"] if k not in payload or payload[k] is None]


def outcome(code, stdout, stderr, *, schema=None, route="text"):
    """Judge a finished `grok -p`: a Run, or GrokOpsError naming the kind.

    The CLI prints one JSON object on stdout: on failure `{"type": "error",
    "message": ...}` with exit 1 (measured 1.0.46), on success the envelope
    (`text`, `stopReason`, `sessionId`, `num_turns`, `usage`, `total_cost_usd`,
    `structuredOutput`, `structuredOutputError`). Fail closed: no object is a
    protocol failure, `structuredOutputError` is the CLI's own statement that
    nothing constrained was produced, and a payload missing a required key is
    not an answer.
    """
    run = Run(code=code, stdout=stdout or "", stderr=stderr or "")
    envelope = last_json_object(run.stdout)
    err_tail = " | ".join([l for l in run.stderr.splitlines() if l.strip()][-3:])[:400]
    if envelope is None:
        if code != 0:
            raise GrokOpsError(_error_kind(err_tail), f"exit {code}: {err_tail or 'no output'}", run)
        raise GrokOpsError("protocol", "exit 0 and no JSON object on stdout", run)
    run.envelope = envelope
    if envelope.get("type") == "error":
        message = str(envelope.get("message") or err_tail or "error")
        raise GrokOpsError(_error_kind(message), message[:400], run)
    if code != 0:
        raise GrokOpsError(_error_kind(err_tail), f"exit {code}: {err_tail}", run)
    run.session_id = envelope.get("sessionId") if isinstance(envelope.get("sessionId"), str) else None
    run.num_turns = envelope.get("num_turns") if isinstance(envelope.get("num_turns"), int) else None
    run.usage = envelope.get("usage") if isinstance(envelope.get("usage"), dict) else {}
    cost = envelope.get("total_cost_usd")
    run.cost_usd = float(cost) if isinstance(cost, (int, float)) else None
    so_error = envelope.get("structuredOutputError")
    if isinstance(so_error, str) and so_error.strip():
        raise GrokOpsError("structured-output", so_error.strip()[:400], run)
    env_error = envelope.get("error")
    if isinstance(env_error, str) and env_error.strip():
        raise GrokOpsError(_error_kind(env_error), env_error.strip()[:400], run)
    text = envelope.get("text") if isinstance(envelope.get("text"), str) else ""
    if route == "text":
        run.payload = text
        return run
    if route == "schema":
        payload = envelope.get("structuredOutput")
        if payload is None:
            payload = last_json_object(text)   # the 1.0.0 pending-placeholder shape, manual §4.3b
    else:
        payload = last_json_object(text)
    if payload is None:
        stop = envelope.get("stopReason")
        raise GrokOpsError("payload", f"no JSON object in the answer (stopReason={stop!r})", run)
    missing = missing_required(payload, schema)
    if missing:
        raise GrokOpsError("payload", f"missing required keys: {', '.join(missing)}", run)
    run.payload = payload
    return run


# ---- the resolved environment ------------------------------------------------------

def inspect(cwd, *, bin="grok", env=None, timeout=60, runner=None):
    """`grok inspect --json` in cwd: what a run there would load (version, folder
    trust, permission rules). No model call. Returns the parsed object or raises
    GrokOpsError('exit' | 'protocol'). inspect has no --cwd flag, so cwd is the
    process directory."""
    runner = runner or _subprocess_runner
    code, out, err = runner([bin, "inspect", "--json"], cwd=str(Path(cwd).expanduser().resolve()), env=env,
                            timeout=timeout)
    if code != 0:
        raise GrokOpsError("exit", f"grok inspect exit {code}: {err.strip()[:300]}")
    try:
        data = json.loads(out)
    except ValueError as exc:
        raise GrokOpsError("protocol", f"grok inspect --json is not JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise GrokOpsError("protocol", "grok inspect --json is not an object")
    return data

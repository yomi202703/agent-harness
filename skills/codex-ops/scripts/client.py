#!/usr/bin/env python3
"""The one place a caller in another skill learns how to call codex.

seats, exsource, grill (regen) and herdr-ops each used to build their own
codex command line, and the copies drifted: four pins of `gpt-5.6-sol` at two
different efforts, a strict-schema rule known to one of them, and doc claims
about containment and subagents that stopped being true
(d-ah-20260930-041326). They now reach this file through a relative symlink,
`<skill>/scripts/codex_client.py -> ../../codex-ops/scripts/client.py`, and
declare `requires = ["codex-ops"]` in registry.toml, which `skillctl
validate` checks.

Running the process stays with the caller, as in chatgpt-app's client: seats
injects a runner for its tests, exsource kills a process group on timeout,
herdr-ops hands argv to `herdr agent start`. What lives here is what codex
decides: the pins, the tested version, the argv shape, the strict schema, the
depth-0 switches, the auth home, and how the event stream reads. Measured facts and their
dates are in ../reference/codex-manual.md.
"""
import copy
import json
import os
import re
import subprocess
from pathlib import Path

# Pinned at every dispatch, never left to ~/.codex/config.toml: a bare run
# inherits the host's model and effort and the transcript cannot show it
# (d-ah-20260806-007). One pair for every caller (d-ah-20260930-041326).
MODEL = "gpt-6.1-sol"
EFFORT = "medium"

# Post-turn compaction threshold, percent of the context window. 272000 is
# the window of every model in the 2026-09-30 catalogue and the effective
# ceiling is 95% of it, so 90 compacts as late as still leaves headroom.
COMPACT_PERCENT = 90

READ_ONLY = "read-only"
WORKSPACE_WRITE = "workspace-write"
BYPASS = "bypass"
SANDBOXES = (READ_ONLY, WORKSPACE_WRITE, BYPASS)
BYPASS_FLAG = "--dangerously-bypass-approvals-and-sandbox"

# The (major, minor) every fact in ../reference/codex-manual.md was measured
# on. Another codex build shares the machine (0.158.0 on 2026-09-30), so the
# binary a caller resolves is checked, not assumed.
TESTED_VERSION = (0, 159)

EVENT_THREAD = "thread.started"
EVENT_TURN_COMPLETED = "turn.completed"
EVENT_TURN_FAILED = "turn.failed"
EVENT_ERROR = "error"
ITEM_AGENT_MESSAGE = "agent_message"

# The plan-allowance stop, as the CLI prints it on a ChatGPT sign-in.
USAGE_LIMIT_MARK = "hit your usage limit"

# Depth 0 (d-ah-20260930-134221, superseding d-ah-20260930-042117). In rust-v0.159.0
# `Config::multi_agent_version_override` returns V2 when the multi_agent_v2
# feature is on, else Disabled when `agents.enabled` is false, and that
# override wins over the catalogue's per-model `multi_agent_version` and over
# the version a resumed thread recorded. Measured 2026-09-30: an exec with
# these switches ran `multi_agent_version: disabled` with no agent tools.
# `--disable multi_agent` is kept too; it costs nothing.
DEPTH0_ARGS = ("-c", "agents.enabled=false",
               "--disable", "multi_agent_v2",
               "--disable", "multi_agent")

class CodexOpsError(RuntimeError):
    """A dispatch this module refuses to build."""


def codex_home():
    """The real codex home: $CODEX_HOME, else ~/.codex of the real HOME."""
    env = os.environ.get("CODEX_HOME")
    return Path(env) if env else Path.home() / ".codex"


def auth_env(env, home=None):
    """Return env with CODEX_HOME pinned to the real codex home.

    A caller that isolates HOME (exsource does, for grok) hides
    `~/.codex/auth.json` and codex answers "Not logged in". Measured
    2026-09-30: HOME isolated plus CODEX_HOME at the real directory is
    logged in. Note what comes with it: the owner's config.toml, AGENTS.md,
    hooks, rules and MCP servers load too, as on any codex run.
    """
    out = dict(env)
    out["CODEX_HOME"] = str(home or codex_home())
    return out


_VERSIONS = {}


def check_version(bin="codex", env=None, timeout=30):
    """Return `bin --version`'s version string, or raise CodexOpsError.

    Refuses a binary whose (major, minor) is not TESTED_VERSION, one that
    fails, and one that prints no version. Cached per binary for the life of
    the process. Callers run this before building any dispatch.
    """
    if bin in _VERSIONS:
        return _VERSIONS[bin]
    try:
        proc = subprocess.run([bin, "--version"], capture_output=True, text=True,
                              timeout=timeout, env=env, stdin=subprocess.DEVNULL,
                              check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CodexOpsError(f"`{bin} --version` failed: {exc}") from exc
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", proc.stdout or "")
    if proc.returncode != 0 or not match:
        raise CodexOpsError(
            f"`{bin} --version` exit {proc.returncode}: "
            f"{(proc.stdout or proc.stderr or '').strip()[:200]}")
    found = tuple(int(g) for g in match.groups())
    if found[:2] != TESTED_VERSION:
        tested = ".".join(map(str, TESTED_VERSION))
        raise CodexOpsError(
            f"codex {match.group(0)} at {bin} is untested; codex-ops is "
            f"measured on {tested}.x (re-measure before moving TESTED_VERSION)")
    _VERSIONS[bin] = match.group(0)
    return _VERSIONS[bin]


def _pins(model, effort, compact_percent):
    if not model or not effort:
        raise CodexOpsError(
            "codex model and effort are pinned at the dispatch site and "
            "cannot be empty (d-ah-20260806-007)")
    if compact_percent is None or not 0 <= int(compact_percent) <= 100:
        raise CodexOpsError(
            f"compaction threshold must be 0..100, got {compact_percent!r}")
    return ["-m", model,
            "-c", f"model_reasoning_effort={effort}",
            "-c", f"model_post_turn_compact_threshold_percent={int(compact_percent)}"]


def exec_command(prompt, *, sandbox, model=MODEL, effort=EFFORT,
                 cwd=None, schema_path=None, last_message_path=None,
                 resume=None, compact_percent=COMPACT_PERCENT, bin="codex"):
    """argv for `codex exec`, or `codex exec resume <id>` when resume is set.

    Depth 0 is always on: there is no dispatch here without DEPTH0_ARGS.
    Run check_version() first, and close stdin when running it.

    The resume form is not the fresh one plus a flag: `exec resume` takes
    neither `--sandbox` nor `-C` (measured on 0.156.1 and 0.159.0), so the
    sandbox goes through `-c sandbox_mode=` and the working directory is the
    one the session was opened in.
    """
    if sandbox not in SANDBOXES:
        raise CodexOpsError(f"sandbox must be one of {SANDBOXES}, got {sandbox!r}")
    cmd = [bin, "exec"]
    if resume:
        cmd += ["resume", str(resume)]
    if sandbox == BYPASS:
        cmd.append(BYPASS_FLAG)
    elif resume:
        cmd += ["-c", f"sandbox_mode={sandbox}"]
    else:
        cmd += ["--sandbox", sandbox]
    cmd += ["--skip-git-repo-check", "--json"]
    if schema_path:
        cmd += ["--output-schema", str(schema_path)]
    if last_message_path:
        cmd += ["-o", str(last_message_path)]
    cmd += _pins(model, effort, compact_percent)
    cmd += list(DEPTH0_ARGS)
    if cwd and not resume:
        cmd += ["-C", str(cwd)]
    cmd.append(prompt)
    return cmd


def tui_args(model=MODEL, effort=EFFORT, compact_percent=COMPACT_PERCENT):
    """Arguments after `codex` for an interactive worker (herdr's spawn).

    Approvals and sandbox bypassed: nobody sits at the pane
    (d-ah-20260930-034248). Nothing else contains it; codex has no deny
    flags and this repo installs no forbidden rules (d-ah-20260930-041326).
    """
    return _pins(model, effort, compact_percent) + list(DEPTH0_ARGS) + [BYPASS_FLAG]


def strict_schema(schema):
    """A copy of schema in the strict form `--output-schema` accepts.

    Every object needs `additionalProperties: false` and `required` naming
    every property, at every depth; otherwise the run fails with
    `invalid_json_schema`. A property the original left out of `required`
    becomes nullable before it is made required, so the model answers null
    instead of inventing a value; the caller reads null as absent. `$defs`,
    `definitions`, combinators and conditionals are walked too, so an object
    reached through `$ref` is hardened. Never mutates the argument.
    """
    node = copy.deepcopy(schema)

    def harden(obj):
        if not isinstance(obj, dict):
            return
        props = obj.get("properties")
        if isinstance(props, dict):
            had = set(obj.get("required") or ())
            for name in list(props):
                harden(props[name])
                if name not in had:
                    props[name] = _nullable(props[name])
            obj["additionalProperties"] = False
            obj["required"] = list(props)
        for key in ("items", "prefixItems", "anyOf", "oneOf", "allOf",
                    "not", "if", "then", "else"):
            child = obj.get(key)
            for sub in child if isinstance(child, list) else [child]:
                harden(sub)
        for key in ("$defs", "definitions"):
            for sub in (obj.get(key) or {}).values():
                harden(sub)

    harden(node)
    return node


def _nullable(schema):
    """schema widened to also accept null."""
    if not isinstance(schema, dict) or not schema:
        return schema
    for key in ("anyOf", "oneOf"):
        if isinstance(schema.get(key), list):
            if not any(isinstance(s, dict) and s.get("type") == "null" for s in schema[key]):
                schema[key] = schema[key] + [{"type": "null"}]
            return schema
    kind = schema.get("type")
    if isinstance(kind, str) and "$ref" not in schema:
        if kind != "null":
            schema["type"] = [kind, "null"]
        if isinstance(schema.get("enum"), list) and None not in schema["enum"]:
            schema["enum"] = schema["enum"] + [None]
        return schema
    if isinstance(kind, list) and "$ref" not in schema:
        if "null" not in kind:
            schema["type"] = kind + ["null"]
        if isinstance(schema.get("enum"), list) and None not in schema["enum"]:
            schema["enum"] = schema["enum"] + [None]
        return schema
    return {"anyOf": [schema, {"type": "null"}]}


def iter_events(stdout):
    """Yield each JSON object event of a `--json` stream.

    LF only: a U+2028 inside a JSON string must not split an event. A non-JSON
    line is skipped, since the stream is the CLI's and not the worker's.
    """
    for line in (stdout or "").split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except (TypeError, ValueError):
            continue
        if isinstance(event, dict):
            yield event


def parse_events(stdout):
    """(thread_id, failure) from the stream; failure is None on success.

    `turn.failed` is always a failure. An `error` event counts only when no
    `turn.completed` follows it: the CLI also reports retries on that event
    type, and a run that recovered and completed is not a hole.
    """
    thread_id = None
    failure = None
    pending = None
    for event in iter_events(stdout):
        kind = event.get("type")
        if kind == EVENT_THREAD:
            tid = event.get("thread_id")
            if isinstance(tid, str) and tid.strip():
                thread_id = tid
        elif kind == EVENT_TURN_FAILED:
            failure = _error_text(event.get("error")) or kind
        elif kind == EVENT_ERROR:
            pending = _error_text(event.get("message") or event.get("error")) or kind
        elif kind == EVENT_TURN_COMPLETED:
            pending = None
    return thread_id, failure or pending


def _error_text(err):
    if isinstance(err, dict):
        err = err.get("message") or json.dumps(err)
    return str(err) if err else None


def turn_usages(stdout):
    """The `usage` dict of every turn.completed event, in order."""
    return [e["usage"] for e in iter_events(stdout)
            if e.get("type") == EVENT_TURN_COMPLETED and isinstance(e.get("usage"), dict)]


def last_agent_message(stdout):
    """Text of the last completed agent_message item, or None."""
    text = None
    for event in iter_events(stdout):
        item = event.get("item")
        if (event.get("type") == "item.completed" and isinstance(item, dict)
                and item.get("type") == ITEM_AGENT_MESSAGE
                and isinstance(item.get("text"), str)):
            text = item["text"]
    return text


def read_last_message(path):
    """JSON payload from the `-o` file. Raises CodexOpsError with the reason."""
    try:
        raw = Path(path).read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise CodexOpsError(f"no last message written: {exc}") from exc
    if not raw:
        raise CodexOpsError("last message is empty")
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise CodexOpsError(f"last message is not JSON: {raw[:400]}") from exc


def hole(code, stdout="", stderr=""):
    """One-line reason a run failed, or None when it did not."""
    _, failure = parse_events(stdout)
    text = failure or ""
    if not text and code != 0:
        lines = [l for l in (stderr or "").splitlines()
                 if l.strip() and "Reading additional input from stdin" not in l]
        text = " | ".join(lines[-3:])[:400]
    if code == 0 and not failure:
        return None
    if USAGE_LIMIT_MARK in (text + (stderr or "")):
        return f"usage-limit: {text}"
    return f"exit {code}: {text}" if code else f"turn failed: {text}"

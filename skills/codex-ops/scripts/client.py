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
decides: the pins, the argv shape, the strict schema, the depth-0 catalogue,
the auth home, and how the event stream reads. Measured facts and their
dates are in ../reference/codex-manual.md.
"""
import copy
import hashlib
import json
import os
import subprocess
import tempfile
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

MIN_VERSION = (0, 159, 0)

EVENT_THREAD = "thread.started"
EVENT_TURN_COMPLETED = "turn.completed"
EVENT_TURN_FAILED = "turn.failed"
EVENT_ERROR = "error"
ITEM_AGENT_MESSAGE = "agent_message"

# The plan-allowance stop, as the CLI prints it on a ChatGPT sign-in.
USAGE_LIMIT_MARK = "hit your usage limit"

# Depth 0 (d-ah-20260930-042117). The catalogue marks each model with a
# `multi_agent_version`, and that wins over `--disable multi_agent`,
# `--disable multi_agent_v2` and `-c agents.max_depth=0`: all three still
# spawned or listed `spawn_agent` on 2026-09-30. A catalogue copy with these
# keys removed, passed as `model_catalog_json`, is the only route measured to
# take the collaboration tools away. Unsupported by the vendor, so a missing
# key is an error here rather than a silent end of enforcement.
MULTI_AGENT_KEYS = ("multi_agent_version", "multi_agent_reasoning_effort")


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


def load_catalog(bin="codex", env=None, timeout=60):
    """The model catalogue as the running binary sees it: `codex debug models`.

    Not ~/.codex/models_cache.json. That file is shared by every codex on the
    machine, and on 2026-09-30 a 0.158.0 client rewrote it within minutes of
    0.159.0 and dropped `gpt-6.1-sol` from it. `debug models` refreshes for
    this binary's version and prints the whole catalogue as JSON, locally, in
    well under a second.
    """
    try:
        proc = subprocess.run([bin, "debug", "models"], capture_output=True,
                              text=True, timeout=timeout, env=env,
                              stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CodexOpsError(f"`codex debug models` failed: {exc}") from exc
    if proc.returncode != 0:
        raise CodexOpsError(
            f"`codex debug models` exit {proc.returncode}: {proc.stderr.strip()[:300]}")
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise CodexOpsError("`codex debug models` printed no JSON") from exc


def depth0_catalog(model=MODEL, catalog=None, out_dir=None, bin="codex", env=None):
    """Write the depth-0 catalogue and return its path.

    `catalog` is a parsed catalogue; None loads it with load_catalog(). The
    copy is content-addressed under a temp directory, so concurrent callers
    share one file and nobody has to clean it up. Refuses when `model` is not
    in the catalogue, or when no model carries `multi_agent_version` any more
    (the format moved and the route is unverified).
    """
    data = catalog if catalog is not None else load_catalog(bin=bin, env=env)
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list):
        raise CodexOpsError("model catalogue has no models list")
    slugs = {m.get("slug") for m in models if isinstance(m, dict)}
    if model not in slugs:
        raise CodexOpsError(f"model {model!r} is not in the catalogue")
    if not any(isinstance(m, dict) and MULTI_AGENT_KEYS[0] in m for m in models):
        raise CodexOpsError(
            f"no model carries {MULTI_AGENT_KEYS[0]!r}; the depth-0 route is "
            "unverified on this catalogue format")
    stripped = copy.deepcopy(data)
    for entry in stripped["models"]:
        if isinstance(entry, dict):
            for key in MULTI_AGENT_KEYS:
                entry.pop(key, None)
    body = json.dumps(stripped, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    root = Path(out_dir) if out_dir else Path(tempfile.gettempdir()) / "codex-ops"
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"catalog-depth0-{digest}.json"
    if not path.is_file():
        fd, tmp = tempfile.mkstemp(dir=root, prefix=".catalog-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body)
        os.replace(tmp, path)
    return path


def depth0_args(catalog):
    return ["-c", f"model_catalog_json={json.dumps(str(catalog))}",
            "--disable", "multi_agent"]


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


def exec_command(prompt, *, sandbox, catalog, model=MODEL, effort=EFFORT,
                 cwd=None, schema_path=None, last_message_path=None,
                 resume=None, compact_percent=COMPACT_PERCENT, bin="codex"):
    """argv for `codex exec`, or `codex exec resume <id>` when resume is set.

    `catalog` is depth0_catalog()'s path and is required: there is no
    dispatch here without depth 0. Close stdin when running it.

    The resume form is not the fresh one plus a flag: `exec resume` takes
    neither `--sandbox` nor `-C` (measured on 0.156.1 and 0.159.0), so the
    sandbox goes through `-c sandbox_mode=` and the working directory is the
    one the session was opened in.
    """
    if sandbox not in SANDBOXES:
        raise CodexOpsError(f"sandbox must be one of {SANDBOXES}, got {sandbox!r}")
    if not catalog:
        raise CodexOpsError("depth-0 catalogue is required (depth0_catalog())")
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
    cmd += depth0_args(catalog)
    if cwd and not resume:
        cmd += ["-C", str(cwd)]
    cmd.append(prompt)
    return cmd


def tui_args(catalog, model=MODEL, effort=EFFORT,
             compact_percent=COMPACT_PERCENT):
    """Arguments after `codex` for an interactive worker (herdr's spawn).

    Approvals and sandbox bypassed: nobody sits at the pane
    (d-ah-20260930-034248). Nothing else contains it; codex has no deny
    flags and this repo installs no forbidden rules (d-ah-20260930-041326).
    """
    if not catalog:
        raise CodexOpsError("depth-0 catalogue is required (depth0_catalog())")
    return _pins(model, effort, compact_percent) + depth0_args(catalog) + [BYPASS_FLAG]


def strict_schema(schema):
    """A copy of schema in the strict form `--output-schema` accepts.

    Every object needs `additionalProperties: false` and `required` naming
    every property, at every depth; otherwise the run fails with
    `invalid_json_schema`. Never mutates the argument.
    """
    node = copy.deepcopy(schema)

    def harden(obj):
        if not isinstance(obj, dict):
            return
        props = obj.get("properties")
        if isinstance(props, dict):
            obj["additionalProperties"] = False
            obj["required"] = list(props)
            for child in props.values():
                harden(child)
        items = obj.get("items")
        if isinstance(items, dict):
            harden(items)
        elif isinstance(items, list):
            for child in items:
                harden(child)
        for key in ("anyOf", "oneOf", "allOf"):
            for child in obj.get(key) or ():
                harden(child)

    harden(node)
    return node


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

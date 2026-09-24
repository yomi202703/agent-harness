#!/usr/bin/env python3
"""Launch one codex worker and return its schema-constrained payload.

Written on 2026-08-06 during the grok suspension (d-ah-20260805-014, ended by
d-ah-20260810-001), because the catalogue pins fifteen of sixteen seats to a
runtime that was then unreachable. The rule it serves outlives that outage: a
harness asset pinning an unreachable runtime is not edited, the brief is rerun
elsewhere, and the result is marked a fallback run. This module is what makes
that possible without editing every seat's runtime line.

Two honest limits, both of which make a codex seat differ from a seat on the
other runtimes and neither of which is hidden from the caller:

- No per-tool allow list. The other CLIs take a tool list or a permission
  mode; `codex exec` takes neither. The only capability boundary it offers is
  the sandbox, so the catalogue's `tools` line is enforced here only in the one
  dimension the sandbox can express: a seat carrying `edit` runs
  workspace-write, every other seat runs read-only. A read-only codex seat can
  still run shell commands and open files its catalogue line did not name. It
  is over-granted relative to its entry, and `granted` on the returned result
  says so rather than letting the catalogue's word stand.
- No dollar cost. `turn.completed` reports tokens, not money, so `cost_usd` is
  None on every codex result. None means the instrument is absent, not that the
  run was free (worker.WorkerResult says the same); a run mixing codex and opus
  seats therefore has a partial cost total, and that is the true shape of it.

Depth 0 still holds, and holds harder here than on the other runtimes:
`codex exec` has no subagent primitive at all, so there is nothing to withhold.

There is no resume path, for the reason opus.py gives: a resume asks a live
session to re-emit work it already did, and the interruption it recovers from
was measured on grok. A dead codex seat is a hole.

Measured envelope, `codex exec --json` (2026-08-06, codex CLI on darwin):

    {"type": "thread.started", "thread_id": "019fd4fa-..."}
    {"type": "turn.started"}
    {"type": "item.completed", "item": {"id": "item_0",
     "type": "agent_message", "text": "{\\"answer\\":\\"ok\\"}"}}
    {"type": "turn.completed", "usage": {"input_tokens": 19354, ...}}

The schema-constrained object is written to the `-o` file, so the payload is
read from there rather than scraped out of the stream. `thread_id` is the
session id. stdin is closed at launch: without it codex waits on stdin and
prints "Reading additional input from stdin..." before proceeding.
"""

import copy
import inspect
import json
import os
import subprocess
import tempfile

# Same import discipline as opus.py: WorkerResult and the schema gate come from
# worker.py, this skill's shared launcher, and are never re-copied. The lesson
# inside _validate_schema (a schema that demands nothing disables the payload
# floor) must not be able to drift between three launchers.
import runtimes
from worker import WorkerResult, _validate_schema, _usage_from_envelope, _add_tokens

TIMEOUT = 1800
SANDBOX_READONLY = "read-only"
SANDBOX_WRITE = "workspace-write"

# Percentage of the context window at which codex compacts itself after a
# turn. It is pinned for the same reason the model and the effort are: a
# resumed seat carries its own history forward, so the round it runs out of
# room is decided by whatever ~/.codex/config.toml happens to say, and a seat
# that silently compacted is one whose findings were summarised by something
# no run record names. grok pins the same thing through an environment
# variable (runtimes.compact_var); codex has no such variable and takes a
# config key instead, so the pin is on this module's own command line and
# `compact_env("codex", ...)` is correctly None. Key measured 2026-09-24
# against codex-cli 0.156.1: `-c model_post_turn_compact_threshold_percent=90`
# is accepted, and 150 is refused with "must be between 0 and 100".
#
# The value is a percentage of the context window, so what it means depends on
# how wide that window is -- a number carried over from another runtime is a
# different amount of room. Measured 2026-09-24 with `codex debug models`:
# every model in the live catalogue (gpt-6-astra, gpt-6-sol, gpt-6-luna,
# gpt-reserve, gpt-5.6-sol, gpt-5.6-terra, gpt-5.6-luna, gpt-5.5,
# codex-auto-review) reports context_window 272000 and
# supports_experimental_context false, so the 872000 max_context_window beside
# it is not reachable today and 100% is 272000 tokens. effective_context_
# window_percent is 95 for all of them, which puts the real ceiling at about
# 258400 and makes any pin above 95 dead letter. 90 is therefore the latest
# compaction that still leaves headroom, about 244800 tokens.
#
# Pinning it low would defeat the pin: the owner's ~/.codex/config.toml sets
# none of model_post_turn_compact_threshold_percent, model_auto_compact_token_
# limit or model_context_window, and across the 355 rollouts under
# ~/.codex/sessions for 2026-09-22..24 not one carries a compaction record, so
# seat-sized work has never compacted under the stock default. A pin that
# compacted earlier than that would manufacture the very summary-by-something-
# unnamed this constant exists to prevent.
COMPACT_PERCENT = 90

# Pinned, never left to the host, and the pin is the point rather than the
# value. d-ah-20260806-007: a bare `codex exec` inherits ~/.codex/config.toml
# and the resulting transcript reads exactly as though the intended setting
# had been used, so the first fallback panel (2026-08-06, four codex seats)
# went out bare without saying so. Pinning to the same value the host happens
# to carry is still a pin: what it buys is that the day the host's config
# moves, the panel does not. The values live in this plan's row in
# runtimes.py; effort dropped high -> medium there on 2026-09-21 when
# this became the panel's standing runtime rather than its fallback.
MODEL = runtimes.get("codex").model
EFFORT = runtimes.get("codex").effort

# Every event line codex emits is a JSON object with a "type". Only these are
# read; an unknown type is ignored rather than treated as an error, because the
# CLI adds event types and a launcher that failed on one would break on upgrade.
EVENT_THREAD = "thread.started"
EVENT_TURN_FAILED = "turn.failed"
EVENT_TURN_COMPLETED = "turn.completed"


def strict_schema(schema):
    """Return a copy of schema in the strict form codex will accept.

    Measured, not guessed: `codex exec --output-schema` with the schema this
    skill hands every launcher returns

        invalid_json_schema: In context=(), 'additionalProperties' is required
        to be supplied and to be false

    and the same demand applies at every nested object. Strict form also
    requires `required` to name every declared property, so a seat running on
    codex is asked for `looked_at` as well as `findings`.

    That is a stricter ask than the other two runtimes make, and it is
    deliberately confined to the wire. The payload floor still checks the
    caller's own schema, so `looked_at` remains optional in what this launcher
    accepts back: a codex seat that answers without it is a success, not a
    hole. Never mutate the caller's schema in place -- one schema object is
    shared across every seat in a run.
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

    harden(node)
    return node


def sandbox_for(tools):
    """Return the sandbox mode a seat's abstract tool tokens require.

    The only tool distinction codex can enforce. `edit` means the seat changes
    a tree and needs workspace-write; everything else runs read-only. tools of
    None (no binding declared) is read-only, never the permissive default.
    """
    if tools and "edit" in tools:
        return SANDBOX_WRITE
    return SANDBOX_READONLY


def granted_note(tools):
    """One line naming what codex grants beyond the seat's catalogue tools.

    Returned on the result so a reader of a run directory sees the over-grant
    without having to know this module. Empty string when nothing exceeds.
    """
    named = set(tools or ())
    always = {"read", "list", "grep", "shell"}
    extra = sorted(always - named)
    if not extra:
        return ""
    return (
        "codex has no per-tool allow list; this seat could also use "
        + ", ".join(extra)
    )


def build_command(prompt, schema_path, last_message_path, tools=None,
                  model=MODEL, effort=EFFORT, cwd=None, resume=None,
                  compact_percent=COMPACT_PERCENT):
    """Build a `codex exec` command, or a `codex exec resume` one.

    schema_path and last_message_path are files this module owns: the caller
    never supplies them, so no seat can be made to read or write an arbitrary
    path through this function.

    Both `-m` and `-c model_reasoning_effort` are always emitted, and neither
    may be dropped by passing None: an omitted flag is not a neutral default,
    it is the host's config silently answering for the dispatch, which is the
    one failure d-ah-20260806-007 exists to stop. A caller wanting the deeper
    read passes the other sanctioned pair (gpt-5.6-luna, max) explicitly.

    resume is a thread id from an earlier seat result (`session_id`). The
    resumed form is not the plain one with a flag added: `codex exec resume`
    accepts neither `-s/--sandbox` nor `-C/--cd` (measured 2026-09-24 against
    codex-cli 0.156.1, `codex exec resume --help`). The sandbox is therefore
    pinned through `-c sandbox_mode=` instead, for the same reason the model
    and the effort are pinned -- an omitted setting is the host's config
    answering for the dispatch -- and the working directory is not re-sent
    because resume restores the one the session was opened in.
    """
    if not model or not effort:
        raise ValueError(
            "codex model and reasoning effort are pinned at the dispatch site "
            "and cannot be empty (d-ah-20260806-007)"
        )
    # Refused here rather than left to the CLI: an out-of-range percentage
    # comes back as `exit 1: model_post_turn_compact_threshold_percent must be
    # between 0 and 100`, which lands in the run record as a dead seat instead
    # of as the caller bug it is.
    if compact_percent is None or not 0 <= int(compact_percent) <= 100:
        raise ValueError(
            "codex compaction threshold is pinned at the dispatch site and "
            f"must be a percentage between 0 and 100, got {compact_percent!r}"
        )
    compact_pin = f"model_post_turn_compact_threshold_percent={int(compact_percent)}"
    if resume:
        cmd = [
            "codex", "exec", "resume", str(resume),
            "--skip-git-repo-check",
            "--json",
            "--output-schema", str(schema_path),
            "-o", str(last_message_path),
            "-m", model,
            "-c", f"model_reasoning_effort={effort}",
            "-c", f"sandbox_mode={sandbox_for(tools)}",
            "-c", compact_pin,
            prompt,
        ]
        return cmd
    cmd = [
        "codex", "exec",
        "--sandbox", sandbox_for(tools),
        "--skip-git-repo-check",
        "--json",
        "--output-schema", str(schema_path),
        "-o", str(last_message_path),
        "-m", model,
        "-c", f"model_reasoning_effort={effort}",
        "-c", compact_pin,
    ]
    if cwd:
        cmd.extend(["-C", str(cwd)])
    cmd.append(prompt)
    return cmd


def _subprocess_runner(cmd, timeout, cwd=None):
    # stdin closed: codex otherwise blocks reading additional prompt text.
    proc = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd,
        stdin=subprocess.DEVNULL,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _call_runner(runner, cmd, timeout, cwd=None):
    """Invoke runner; pass cwd only when the runner accepts it.

    Same contract and same reason as opus.py: injected test runners are
    (cmd, timeout), the real one also takes cwd. Signature inspection rather
    than try/except, so a TypeError raised inside a runner is not swallowed.
    """
    try:
        sig = inspect.signature(runner)
    except (TypeError, ValueError):
        return runner(cmd, timeout)
    params = sig.parameters
    if "cwd" in params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    ):
        return runner(cmd, timeout, cwd=cwd)
    return runner(cmd, timeout)


def parse_events(stdout):
    """Return (thread_id, failure) from the JSONL event stream.

    A line that is not JSON is skipped: the stream is the CLI's, not the
    worker's, and a stray non-JSON line must not turn a good run into a hole.
    failure is a string when a turn.failed event carried one, else None.
    """
    thread_id = None
    failure = None
    # LF only: a \x85 / U+2028 inside a JSON string must not split one event.
    for line in (stdout or "").split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except (TypeError, ValueError):
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == EVENT_THREAD:
            tid = event.get("thread_id")
            if isinstance(tid, str) and tid.strip():
                thread_id = tid
        elif kind == EVENT_TURN_FAILED:
            err = event.get("error")
            if isinstance(err, dict):
                err = err.get("message") or json.dumps(err)
            failure = str(err) if err else "turn.failed"
    return thread_id, failure


def usage_from_events(stdout):
    """Sum usage across every turn.completed line, or None if none carried it.

    Only a single-turn run has been measured (reference/codex-json.md). That
    probe shows turn.completed.usage reports tokens and nothing else; it does
    not say whether a multi-turn run emits one turn.completed per turn, nor
    whether that usage is per-turn or cumulative. Per-turn versus cumulative is
    therefore unmeasured. Summing is chosen because it cannot understate, and
    understating is the direction that would make the ledger claim a request
    stayed under a threshold it crossed. If usage were cumulative, summing
    would double-count — accepted here as the safer bias until measured.
    """
    total = None
    # LF only: same hazard as parse_events — do not use str.splitlines().
    for line in (stdout or "").split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except (TypeError, ValueError):
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") != EVENT_TURN_COMPLETED:
            continue
        total = _add_tokens(total, _usage_from_envelope(event))
    return total


def _missing_required(payload, schema):
    """Return missing required key names, or a not-an-object marker.

    Presence-and-not-null floor only, the same one opus.py applies: a required
    key whose value is None counts as missing, wrong types still pass. There is
    no JSON Schema validator in the standard library and a partial one would be
    worse than this stated limit.
    """
    if not isinstance(payload, dict):
        return ["(payload is not an object)"]
    return [
        name for name in schema["required"]
        if name not in payload or payload[name] is None
    ]


def run_codex_worker(prompt, schema, label, tools=None, timeout=TIMEOUT,
                     runner=None, cwd=None, model=MODEL, effort=EFFORT,
                     permission="read", resume=None,
                     compact_percent=COMPACT_PERCENT):
    """Run one seat on codex and return a WorkerResult.

    cost_usd is always None: see the module docstring. session_id is the
    thread_id from the event stream when codex emitted one. model and effort
    are pinned by default and always reach the command line.

    permission is accepted and unused. codex has no per-tool allow list and no
    measured deny-rule route here, so the honest record is an absent one: a
    codex result reports no deny_rules rather than an unverified claim.

    resume continues an earlier thread instead of opening a new one; the
    returned session_id is the same thread id, because resume does not fork
    (measured 2026-09-24).
    """
    # Validate before anything is written or launched: a malformed schema is a
    # caller bug (ValueError), not one dead seat.
    _validate_schema(schema)
    runner = runner or _subprocess_runner
    tmpdir = tempfile.mkdtemp(prefix="seats-codex-")
    schema_path = os.path.join(tmpdir, "schema.json")
    last_path = os.path.join(tmpdir, "last-message.json")
    try:
        with open(schema_path, "w", encoding="utf-8") as handle:
            json.dump(strict_schema(schema), handle)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"schema must be JSON serialisable (argument 'schema'): {exc}"
        ) from exc

    cmd = build_command(prompt, schema_path, last_path, tools=tools,
                        model=model, effort=effort, cwd=cwd, resume=resume,
                        compact_percent=compact_percent)
    try:
        code, stdout, stderr = _call_runner(runner, cmd, timeout, cwd=cwd)
    except Exception as exc:
        return WorkerResult(False, None, f"{type(exc).__name__}: {exc}", label)

    thread_id, failure = parse_events(stdout)
    tokens = usage_from_events(stdout)
    if code != 0:
        detail = failure or (stderr or "").strip()[:400]
        return WorkerResult(False, None, f"exit {code}: {detail}", label,
                            invocations=1, session_id=thread_id,
                            tokens=tokens)
    if failure:
        return WorkerResult(False, None, f"turn.failed: {failure}", label,
                            invocations=1, session_id=thread_id,
                            tokens=tokens)
    try:
        with open(last_path, encoding="utf-8") as handle:
            raw = handle.read()
    except OSError as exc:
        return WorkerResult(
            False, None, f"no last message written: {exc}", label,
            invocations=1, session_id=thread_id,
            tokens=tokens,
        )
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError):
        return WorkerResult(
            False, None, f"payload is not JSON: {raw.strip()[:400]}", label,
            invocations=1, session_id=thread_id,
            tokens=tokens,
        )
    missing = _missing_required(payload, schema)
    if missing:
        return WorkerResult(
            False, None, f"missing required keys: {', '.join(missing)}", label,
            invocations=1, session_id=thread_id,
            tokens=tokens,
        )
    return WorkerResult(True, payload, None, label, cost_usd=None,
                        invocations=1, session_id=thread_id,
                        tokens=tokens)

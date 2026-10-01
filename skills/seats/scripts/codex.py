#!/usr/bin/env python3
"""Launch one codex worker and return its schema-constrained payload.

The command line, the model and effort pin, the version check, the strict
schema, depth 0 and the event stream all come from codex-ops' client, reached
through `codex_client.py` (a link to ../../codex-ops/scripts/client.py).
What stays here is what belongs to seats: mapping a seat's tools onto a
sandbox, stating the over-grant, summing token usage, and the WorkerResult.
Measured facts about codex and their dates are in
skills/codex-ops/reference/codex-manual.md, not repeated here.

Two seats choices follow from what the manual records, and neither is hidden
from the caller:

- A seat's `tools` line maps onto a sandbox level: `edit` runs
  workspace-write, every other seat read-only. Whatever that level allows
  beyond the seat's line is an over-grant, and `granted_note` names it rather
  than letting the catalogue's word stand.
- `cost_usd` is None on every result from this launcher: the stream reports
  tokens only. None means the instrument is absent, not that the run was free
  (worker.WorkerResult says the same), so a mixed panel has a partial total.

Depth 0 is on every argv the client builds. When the client refuses the
binary, the seat is a hole and nothing is launched.

`resume=<thread_id>` continues an earlier seat in the same thread, which is
what rounds.py uses from round 2 on.
"""

import inspect
import json
import os
import subprocess
import tempfile

import codex_client as cx

# Same import discipline as opus.py: WorkerResult and the schema gate come from
# worker.py, this skill's shared launcher, and are never re-copied. The lesson
# inside _validate_schema (a schema that demands nothing disables the payload
# floor) must not be able to drift between three launchers.
import runtimes
from worker import WorkerResult, _validate_schema, _usage_from_envelope, _add_tokens

TIMEOUT = 1800
SANDBOX_READONLY = cx.READ_ONLY
SANDBOX_WRITE = cx.WORKSPACE_WRITE
COMPACT_PERCENT = cx.COMPACT_PERCENT

# The runtime row reads these from the client (d-ah-20260930-041326); the
# launcher reads them from the row so the table stays the one place a reader
# asks "which model will this panel run on".
MODEL = runtimes.get("codex").model
EFFORT = runtimes.get("codex").effort


def preflight():
    """codex-ops' check of the codex binary before a dispatch.

    A module-level function so tests replace it instead of running the real
    binary. Raises codex_client.CodexOpsError when the client refuses;
    run_codex_worker turns that into a hole.
    """
    return cx.check_version()


def sandbox_for(tools):
    """Return the sandbox mode a seat's abstract tool tokens require.

    The sandbox level is the one boundary this launcher sets. `edit` means the seat changes
    a tree and needs workspace-write; everything else runs read-only. tools of
    None (no binding declared) is read-only, never the permissive default.
    """
    if tools and "edit" in tools:
        return SANDBOX_WRITE
    return SANDBOX_READONLY


def granted_note(tools):
    """One line naming what the sandbox grants beyond the seat's catalogue tools.

    Returned on the result so a reader of a run directory sees the over-grant
    without having to know this module. Empty string when nothing exceeds.
    """
    named = set(tools or ())
    always = {"read", "list", "grep", "shell"}
    extra = sorted(always - named)
    if not extra:
        return ""
    return (
        "the sandbox level is this seat's only tool boundary; it could also use "
        + ", ".join(extra)
    )


def build_command(prompt, schema_path, last_message_path, *,
                  tools=None, model=MODEL, effort=EFFORT, cwd=None,
                  resume=None, compact_percent=COMPACT_PERCENT):
    """The argv for one seat, fresh or resumed.

    A thin call into codex_client.exec_command: the sandbox comes from
    sandbox_for(tools), everything else is the client's. The client refuses an
    empty model or effort and a compaction threshold outside 0..100 with
    CodexOpsError, before anything is launched.

    schema_path and last_message_path are files this module owns: the caller
    never supplies them, so no seat can be made to read or write an arbitrary
    path through this function.
    """
    return cx.exec_command(
        prompt, sandbox=sandbox_for(tools), model=model,
        effort=effort, cwd=cwd, schema_path=schema_path,
        last_message_path=last_message_path, resume=resume,
        compact_percent=compact_percent,
    )


def _subprocess_runner(cmd, timeout, cwd=None):
    # stdin closed, as codex-ops requires.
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


def usage_from_events(stdout):
    """Sum usage across every turn.completed event, or None if none carried it.

    Per-turn versus cumulative usage on a multi-turn run is unmeasured
    (codex-manual.md section 2). Summing is chosen because it cannot
    understate, and understating is the direction that would make the ledger
    claim a request stayed under a threshold it crossed. If usage were
    cumulative, summing would double-count, accepted as the safer bias.
    """
    total = None
    for event in cx.iter_events(stdout):
        if event.get("type") == cx.EVENT_TURN_COMPLETED:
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

    permission is accepted and unused: this launcher passes no deny rules
    (d-ah-20260930-041326), so the honest record is an absent one and the
    result reports no deny_rules.

    resume continues an earlier thread instead of opening a new one; the
    returned session_id is the same thread id, because resume does not fork.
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
            json.dump(cx.strict_schema(schema), handle)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"schema must be JSON serialisable (argument 'schema'): {exc}"
        ) from exc

    # A refused binary is a hole, not a crash and not a run on an untested CLI.
    try:
        preflight()
    except cx.CodexOpsError as exc:
        return WorkerResult(False, None, f"codex-ops refused: {exc}", label)

    cmd = build_command(prompt, schema_path, last_path,
                        tools=tools, model=model, effort=effort, cwd=cwd,
                        resume=resume, compact_percent=compact_percent)
    try:
        code, stdout, stderr = _call_runner(runner, cmd, timeout, cwd=cwd)
    except Exception as exc:
        return WorkerResult(False, None, f"{type(exc).__name__}: {exc}", label)

    thread_id, _ = cx.parse_events(stdout)
    tokens = usage_from_events(stdout)
    # The over-grant, on every result a launched seat produces, hole included:
    # a seat that died still ran under this containment, and the question
    # "was that seat contained?" is asked of the row afterwards.
    granted = granted_note(tools)
    reason = cx.hole(code, stdout, stderr)
    if reason:
        return WorkerResult(False, None, reason, label, invocations=1,
                            session_id=thread_id, tokens=tokens,
                            granted_beyond=granted)
    try:
        payload = cx.read_last_message(last_path)
    except cx.CodexOpsError as exc:
        return WorkerResult(False, None, str(exc), label, invocations=1,
                            session_id=thread_id, tokens=tokens,
                            granted_beyond=granted)
    missing = _missing_required(payload, schema)
    if missing:
        return WorkerResult(
            False, None, f"missing required keys: {', '.join(missing)}", label,
            invocations=1, session_id=thread_id,
            tokens=tokens, granted_beyond=granted,
        )
    return WorkerResult(True, payload, None, label, cost_usd=None,
                        invocations=1, session_id=thread_id,
                        tokens=tokens, granted_beyond=granted)

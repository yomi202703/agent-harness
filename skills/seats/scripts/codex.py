#!/usr/bin/env python3
"""Launch one codex worker and return its schema-constrained payload.

The run itself is codex-ops' `run_exec`, reached through `codex_client.py`
(a link to ../../codex-ops/scripts/client.py): it owns everything about
calling codex and judging the run.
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

When the client refuses the call, the seat is a hole and nothing is
launched.

`resume=<thread_id>` continues an earlier seat in the same thread, which is
what rounds.py uses from round 2 on.
"""

import inspect
import os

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
# The kinds of refusal that come before anything is launched.
REFUSED_BEFORE_LAUNCH = ("version", "binary", "argument", "schema")

# The runtime row reads these from the client (d-ah-20260930-041326); the
# launcher reads them from the row so the table stays the one place a reader
# asks "which model will this panel run on".
MODEL = runtimes.get("codex").model
EFFORT = runtimes.get("codex").effort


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


def _client_runner(runner):
    """An injected seats runner, (cmd, timeout[, cwd]), in the client's shape."""
    if runner is None:
        return None
    return lambda argv, *, cwd, env, timeout: _call_runner(runner, argv, timeout, cwd=cwd)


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


def usage_total(usages):
    """Sum usage across every turn.completed event, or None if none carried it.

    Per-turn versus cumulative usage on a multi-turn run is unmeasured
    (codex-manual.md section 2). Summing is chosen because it cannot
    understate, and understating is the direction that would make the ledger
    claim a request stayed under a threshold it crossed. If usage were
    cumulative, summing would double-count, accepted as the safer bias.
    """
    total = None
    for usage in usages:
        total = _add_tokens(total, _usage_from_envelope({"usage": usage}))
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
                     runner=None, cwd=None, permission="read", resume=None):
    """Run one seat on codex and return a WorkerResult.

    cost_usd is always None: see the module docstring. session_id is the
    thread id codex emitted, when it emitted one. cwd defaults to this
    process's directory.

    permission is accepted and unused: this launcher passes no deny rules
    (d-ah-20260930-041326), so the honest record is an absent one and the
    result reports no deny_rules.

    resume continues an earlier thread instead of opening a new one; the
    returned session_id is the same thread id, because resume does not fork.
    """
    # Validate before anything is launched: a malformed schema is a caller
    # bug (ValueError), not one dead seat.
    _validate_schema(schema)
    # The over-grant, on every result a launched seat produces, hole included:
    # a seat that died still ran under this containment, and the question
    # "was that seat contained?" is asked of the row afterwards.
    granted = granted_note(tools)
    try:
        run = cx.run_exec(prompt, access=sandbox_for(tools), cwd=cwd or os.getcwd(),
                          schema=schema, resume=resume, timeout=timeout,
                          runner=_client_runner(runner))
    except cx.CodexOpsError as exc:
        if exc.kind in REFUSED_BEFORE_LAUNCH:
            return WorkerResult(False, None, f"codex-ops refused: {exc}", label)
        ran = exc.run
        return WorkerResult(False, None, str(exc), label, invocations=1,
                            session_id=ran and ran.thread_id,
                            tokens=usage_total(ran.usage if ran else []),
                            granted_beyond=granted)
    except Exception as exc:
        return WorkerResult(False, None, f"{type(exc).__name__}: {exc}", label)
    tokens = usage_total(run.usage)
    missing = _missing_required(run.payload, schema)
    if missing:
        return WorkerResult(
            False, None, f"missing required keys: {', '.join(missing)}", label,
            invocations=1, session_id=run.thread_id,
            tokens=tokens, granted_beyond=granted,
        )
    return WorkerResult(True, run.payload, None, label, cost_usd=None,
                        invocations=1, session_id=run.thread_id,
                        tokens=tokens, granted_beyond=granted)

#!/usr/bin/env python3
"""Launch one grok worker and return its schema-constrained payload.

grok was the panel's default, and is not any more: its plan is being
cancelled, so `auto_select=False` on its runtimes.py row and no role reaches
for it -- it runs when a run names it and not otherwise. Measured 2026-10-01
across every seat row under ~/.claude/seats-rounds, n=1273 rows: 413 are grok
and the most recent is 2026-09-25, against codex 710, chatgpt 89 and opus 61
still being written today. This module exists so seats can launch grok without
the --permission-mode flag that worker.py hardcodes. That flag was measured harmful: under --permission-mode auto the
CLI silently cancels shell commands while still exiting 0; under acceptEdits
it silently cancels file creation the same way. grok's own config already
carries permission_mode = "always-approve", and the flag was overriding it.
Passing no permission-mode flag is correct (d-ah-20260731-015, superseded by d-ah-20260802-011).

worker.py's own callers were unaffected: their workers only read. seats is
not: execute, repro and implement run commands or write files.

Resume is opt-in since 2026-09-02 (`resume=<session id>` re-enters a grok
session with `--resume`; measured that day on grok 1.0.13: the resumed
run keeps the session id, recalls earlier turns, and returns the structured
payload). It is a continuation path for a seat that finished a round, never
a recovery path: a dead seat is still a hole. The original two reasons for
having no recovery resume still hold:
1. opus.py has none because resume recovers an interruption measured on grok,
   not on every CLI, and a dead seat is a hole until that interruption is
   measured here as something other than a hole.
2. worker.py's resume injects a fixed finish instruction written in
   search-methods vocabulary (queries, hit counts, capped searches) that
   would fight this skill's findings schema. Separately, all 17 grok workers
   driven during the seats build finished in their opening dispatch with zero
   nudges, so the early-turn behaviour did not reproduce at these turn counts.
A dead seat is a hole, never a resume and never an empty findings list.

Schema shape is validated before any command is built or any runner is
called. A schema without a non-empty required list of strings raises
ValueError (caller programming error), not a WorkerResult.

The payload floor is presence-and-not-null only: every name in
schema["required"] must be a key of a dict payload whose value is not None.
Wrong types still pass. There is no JSON Schema validator in the standard
library.

Envelope parsing reuses worker.py's measured extract_payload and the
structuredOutputError gate: a cancelled run can leave structuredOutput null
while a schema-shaped placeholder sits in text and would otherwise read as a
worker that searched and found nothing (reference/grok-json.md). Since
2026-08-24 the schema is delivered as a prompt-level OUTPUT CONTRACT with
--output-format json rather than --json-schema (measured on 1.0.5: the flag
suppresses tool use, grok-manual.md 4.6), so the success path parses the
payload from the envelope's text field via extract_payload's existing
fallback, the structuredOutputError gate stays for envelopes that still
carry it, and a single-turn reply from a tooled seat is refused as a hole.
"""

import inspect
import os
import json
import subprocess

# Import WorkerResult, schema gate, and measured envelope parsing from
# worker.py, this skill's shared launcher. _validate_schema and
# _structured_output_error_message are private names; importing them is still
# right. Those encode failures already paid for elsewhere (a schema that
# demands nothing; a cancelled run with a text placeholder). Do not "clean up"
# these imports by re-copying the functions into this module.
import runtimes
from worker import (
    WorkerResult,
    _validate_schema,
    extract_payload,
    _structured_output_error_message,
    _parse_envelope,
    _session_id_from_envelope,
    _cost_from_envelope,
    _usage_from_envelope,
    _model_from_envelope,
    clip_stderr,
)

# Declared once, in the table beside the rest of this plan's row, so
# the file that says which runtime a seat gets also says what it runs
# at. Read at import and pinned on every command built below.
MODEL = runtimes.get("grok").model
EFFORT = runtimes.get("grok").effort
TIMEOUT = 1800

# Abstract catalogue tokens -> grok --tools filter names. This is an allow
# list, never a deny list: spawn_subagent is a real grok tool and never
# appears here.
#
# The values are filter names, which are not the names the tools report as at
# runtime. The shell binds as run_terminal_cmd and reports as
# run_terminal_command; web_fetch reports as open_page. Handing --tools a
# display name does not bind that tool and does not narrow the worker: one
# unrecognised token silently voids the entire allow-list, on exit 0 with
# empty stderr, and the worker runs with 22 default tools including write and
# the shell. It fails toward more permission, not less.
#
# So the omission of spawn_subagent here enforces depth 0 only while the list
# actually binds. The route that holds unconditionally is
# --disallowed-tools Agent. Canary a binding by count, never by asking the
# worker what it has: bound is len(tokens) + 2 (search_tool and use_tool are
# always resident), 22 is voided, 32 means no --tools reached the CLI.
# Measured in skills/grok-ops/reference/grok-manual.md §4.3.
_GROK_TOOL_MAP = {
    "read": ("read_file",),
    "grep": ("grep",),
    "list": ("list_dir",),
    "shell": ("run_terminal_cmd",),
    "edit": ("search_replace",),
    "web": ("web_search", "web_fetch"),
}


def map_tools(tools):
    """Map abstract catalogue tools to grok CLI names.

    tools is an iterable of abstract tokens, or None (no binding). An unknown
    token raises ValueError naming it -- never a silent omission that would
    grant nothing because a name was misspelled.
    """
    if tools is None:
        return None
    mapped = []
    for token in tools:
        names = _GROK_TOOL_MAP.get(token)
        if names is None:
            raise ValueError(
                f"unmapped tool token {token!r} "
                f"(known: {', '.join(_GROK_TOOL_MAP)})"
            )
        mapped.extend(names)
    return mapped


# Deny rules, by seat permission. These are the containment, not `--tools`.
#
# Deny binds, and it survives `--always-approve` -- which this machine puts
# every grok into from `~/.grok/config.toml` whether a dispatch says so or not
# (grok-manual.md §4.3d). So a rule here is enforced where a mode flag is not.
# Measured by side effect on 2026-08-14, control alongside: a bare worker told
# to create a file created it; the same worker under `--deny Write --deny Edit`
# did not, and the file was absent from disk. Disk, not the worker's own
# account of itself -- §4.4/§8, and see the correction below.
#
# THREE LIMITS, all measured the same day, all of them the kind that read as
# containment while granting it:
#
# 1. Only the `Prefix(pattern)` form is validated. `--deny 'Nope(rm *)'` exits 1
#    with `unknown tool prefix: Nope` before any model call. A BARE prefix is
#    not checked at all: `--deny NotARealToolPrefix` and `--deny Wrrite` both
#    exit 0 and are silently inert. Proven by side effect -- a worker under
#    `--deny Wrrite --deny Eddit` created the file exactly as the control did.
#    So `Agent`, `Write` and `Edit` below are spelled correctly on the evidence
#    of behaviour, never of exit code, and a typo in one of them would not show
#    up anywhere. An earlier version of this comment claimed unknown prefixes
#    exit 1 in general. That was wrong, and wrong in the permissive direction.
#
# 2. The vocabulary is claude's, not grok's. `Bash`, `Write`, `Edit`, `Agent`
#    are prefixes; grok's own tool names are not. `--deny 'run_terminal_cmd'`
#    exits 0 and does nothing, and `--deny 'run_terminal_cmd(rm *)'` exits 1 as
#    an unknown prefix. Do not write grok tool names here.
#
# 3. A pattern-scoped rule blocks the literal shape and the model routes around
#    it. Under `--deny 'Bash(rm *)'` the worker said "`rm` is blocked by a deny
#    rule" and deleted the file with `unlink`. The rule bound; the coverage did
#    not. Read the four `Bash(...)` rules as blocking the naive path only. The
#    rule that actually removes the shell is bare `Bash` (measured: file
#    survived), and it is not used here because execute and repro seats need a
#    shell to do their job. Containment for those seats is the cwd, not this.
_DENY_ALWAYS = (
    # Irreversible or outward-facing, denied for every seat including write
    # seats. A seat's job is to report, never to publish. Naive path only --
    # limit 3 above. Kept because the naive path is the one a seat takes by
    # accident, and losing it costs nothing.
    "Bash(rm *)",
    "Bash(git push *)",
    "Bash(git commit *)",
    "Bash(mv *)",
)

# A readonly seat additionally loses the file-mutation tools. Kept separate
# from _DENY_ALWAYS so the write seats keep them.
_DENY_READONLY = ("Write", "Edit")

# Depth 0, and it is NOT a deny rule. `Agent` is a tool-filter name, not a
# permission-rule prefix, and the two vocabularies are different systems
# (grok-manual.md §4.3d). Measured 2026-08-14 by free probe -- the
# `Prefix(pattern)` form is validated, so `--deny 'X(z)'` reports an unknown
# prefix without a model call -- the rule grammar knows Bash, Write, Edit,
# Read, Grep, Glob, WebFetch and NotebookEdit, and has NO subagent prefix at
# all: Agent, Task, Subagent, SpawnSubagent and spawn_subagent are every one
# of them unknown. A bare unknown rule exits 0 and does nothing, so the
# `--deny Agent` this file shipped on 2026-08-13 was inert from the start.
# Confirmed behaviourally the same day: under it a worker spawned a subagent
# and got a task id back.
#
# Three routes measured against one prompt, session history read for the call:
#
#     --disallowed-tools spawn_subagent   spawn_subagent called   (no-op, §4.3c)
#     --disallowed-tools Agent            not called              <- this one
#     --tools read_file,grep              not called              (omission)
#
# Both working routes are used. The tool filter is the one that binds here,
# and the flag is not repeatable, so it carries exactly this one name. It is
# passed even when a seat names no tools, which is the case the omission route
# cannot cover. Measured that day: `--tools` still binds with this alongside
# it -- a seat given read_file,grep and this flag was still refused the shell.
_NO_SUBAGENT = "Agent"


def deny_rules_for(permission):
    """Return the deny rules a seat of this permission launches under.

    Unknown permission is treated as readonly rather than raising. The
    catalogue already validates the field (catalog.PERMISSIONS), so a value
    arriving here that is neither is a programming error, and the safe
    reading of a programming error in a containment path is the tighter one.
    """
    if permission == "write":
        return tuple(_DENY_ALWAYS)
    return tuple(_DENY_ALWAYS) + _DENY_READONLY


def build_command(prompt, schema, tools=None, model=MODEL, effort=EFFORT,
                  permission="read", resume=None):
    """Build a grok -p command with no --permission-mode flag.

    tools, when given, is an iterable of abstract catalogue tokens mapped to
    grok CLI names and emitted as --tools <comma-separated>. When tools is
    None or empty the flag is omitted entirely (grok --help: "Built-in tools
    to allow (comma-separated)").
    """
    _validate_schema(schema)
    try:
        schema_json = json.dumps(schema)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "schema must be JSON serialisable "
            f"(argument 'schema'): {exc}"
        ) from exc
    # The schema rides in the prompt, not in --json-schema. Measured
    # 2026-08-24 on grok 1.0.5 (grok-manual.md 4.6): --json-schema forces the
    # structured reply on the FIRST turn, before any tool call, so a seat
    # that must read files returns a schema-shaped blank instead -- payload
    # valid, looked_at empty, ~60 output tokens. Nine of ten schema-flag
    # dispatches that day were that shape (three seats blind across two
    # waves, six scouts, one canary that wrote "I need to search first"
    # INTO the schema); the tenth returned findings and is the reason the
    # single-turn guard in run_grok_worker exists rather than a version
    # check. Under the prompt contract + --output-format json, nine of nine
    # dispatches ran real multi-turn tool use the same day. Re-derive after
    # a CLI upgrade; if --json-schema is fixed, the flag route is better
    # (the CLI then owns the parse).
    contract = (
        "\n\nOUTPUT CONTRACT: the LAST thing in your reply must be exactly"
        " one JSON object, no code fence, no prose after it, matching this"
        " JSON Schema:\n" + schema_json + "\n"
    )
    cmd = [
        "grok", "-p", prompt + contract,
        "-m", model,
        "--effort", effort,
        "--output-format", "json",
    ]
    if resume:
        cmd.extend(["--resume", str(resume)])
    mapped = map_tools(tools)
    if mapped:
        cmd.extend(["--tools", ",".join(mapped)])
    cmd.extend(["--disallowed-tools", _NO_SUBAGENT])
    for rule in deny_rules_for(permission):
        cmd.extend(["--deny", rule])
    return cmd


def _subprocess_runner(cmd, timeout, cwd=None, env=None):
    # env is an overlay on the inherited environment, never a replacement:
    # a bare env would strip PATH and the OAuth session grok reads from HOME.
    full_env = dict(os.environ, **env) if env else None
    proc = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd,
        env=full_env,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _call_runner(runner, cmd, timeout, cwd=None, env=None):
    """Invoke runner; pass cwd only when the runner accepts it.

    Contract: injected runners are (cmd, timeout) -> (code, stdout, stderr).
    The default runner also takes cwd=None and forwards it to subprocess.run.
    Signature inspection keeps the two-arg contract working without a
    try/except that would swallow TypeError raised inside a runner.
    """
    try:
        sig = inspect.signature(runner)
    except (TypeError, ValueError):
        return runner(cmd, timeout)
    params = sig.parameters
    var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    kwargs = {}
    if "cwd" in params or var_kw:
        kwargs["cwd"] = cwd
    if env and ("env" in params or var_kw):
        kwargs["env"] = env
    return runner(cmd, timeout, **kwargs)


def _missing_required(payload, schema):
    """Return missing required key names, or a not-an-object marker.

    Presence-and-not-null floor only: a required key whose value is None
    counts as missing. Wrong types still pass (no full JSON Schema check).
    Arena's _missing_required_keys does not treat null as missing; this
    module matches opus.py's floor because the seats failure discipline
    names a null required key as a failure.
    """
    if not isinstance(payload, dict):
        return ["(payload is not an object)"]
    return [
        name for name in schema["required"]
        if name not in payload or payload[name] is None
    ]


def run_grok_worker(prompt, schema, label, tools=None, timeout=TIMEOUT,
                    runner=None, cwd=None, permission="read", resume=None,
                    env=None):
    # Validate schema before building or running: malformed schema is a
    # programming error (ValueError), not a dead-seat WorkerResult.
    runner = runner or _subprocess_runner
    cmd = build_command(prompt, schema, tools=tools, permission=permission,
                        resume=resume)
    denied = deny_rules_for(permission)
    try:
        code, stdout, stderr = _call_runner(runner, cmd, timeout, cwd=cwd,
                                            env=env)
    except Exception as exc:
        return WorkerResult(False, None, f"{type(exc).__name__}: {exc}", label,
                            deny_rules=denied)
    if code != 0:
        return WorkerResult(
            False, None, f"exit {code}: {clip_stderr(stderr)}", label,
            deny_rules=denied,
        )
    envelope = _parse_envelope(stdout)
    session_id = _session_id_from_envelope(envelope)
    cost = _cost_from_envelope(envelope)
    tokens = _usage_from_envelope(envelope)
    ran = _model_from_envelope(envelope)
    if envelope is None:
        snippet = (stdout or "").strip()[:400]
        return WorkerResult(
            False, None, f"unparseable envelope: {snippet}", label,
            cost_usd=cost, invocations=1, session_id=session_id,
            tokens=tokens, resolved_model=ran, deny_rules=denied,
        )
    # structuredOutputError is the CLI's statement that no schema-constrained
    # output was produced. Looking in text would go behind the CLI's back
    # (a cancelled run can leave a schema-shaped placeholder there). Gate
    # before extract_payload and the required-keys floor.
    so_error_msg = _structured_output_error_message(envelope)
    if so_error_msg is not None:
        return WorkerResult(
            False, None, so_error_msg, label,
            cost_usd=cost, invocations=1, session_id=session_id,
            tokens=tokens, resolved_model=ran, deny_rules=denied,
        )
    env_error = envelope.get("error")
    if isinstance(env_error, str) and env_error.strip():
        return WorkerResult(
            False, None, env_error, label,
            cost_usd=cost, invocations=1, session_id=session_id,
            tokens=tokens, resolved_model=ran, deny_rules=denied,
        )
    payload = extract_payload(stdout)
    if payload is None:
        snippet = (stdout or "").strip()[:400]
        stop = envelope.get("stopReason")
        if stop:
            err = f"unparseable payload (stopReason={stop}): {snippet}"
        else:
            err = f"unparseable payload: {snippet}"
        return WorkerResult(
            False, None, err, label,
            cost_usd=cost, invocations=1, session_id=session_id,
            tokens=tokens, resolved_model=ran, deny_rules=denied,
        )
    missing = _missing_required(payload, schema)
    if missing:
        return WorkerResult(
            False, None, f"missing required keys: {', '.join(missing)}", label,
            cost_usd=cost, invocations=1, session_id=session_id,
            tokens=tokens, resolved_model=ran, deny_rules=denied,
        )
    # Blind-return guard. A seat granted tools cannot answer without using
    # them: reading the material is at least one turn before the reply, so a
    # single-turn structured reply from a tooled seat is a worker that never
    # looked (the 2026-08-24 schema-suppression shape, and any future cause
    # with the same signature). That is a hole, never a clean empty --
    # "findings: []" stays a real answer, but only from a worker that ran.
    # num_turns absent or non-int is treated as unknown and passes: synthetic
    # envelopes in tests and degraded CLI shapes carry no turn count, and the
    # guard exists to catch a measured pathology, not to invent one.
    num_turns = envelope.get("num_turns")
    if tools and isinstance(num_turns, int) and num_turns <= 1:
        return WorkerResult(
            False, None,
            f"single-turn reply from a tooled seat (num_turns={num_turns}): "
            "worker answered without looking - hole, not an empty finding "
            "(grok-manual.md 4.6)", label,
            cost_usd=cost, invocations=1, session_id=session_id,
            tokens=tokens, resolved_model=ran, deny_rules=denied,
        )
    return WorkerResult(
        True, payload, None, label,
        cost_usd=cost, invocations=1, session_id=session_id,
        tokens=tokens, resolved_model=ran, deny_rules=denied,
    )


# The resolved side of containment. `deny_rules` on a WorkerResult records what
# the dispatch site asked for; this records the environment the ask landed in,
# which is not the same thing and can beat it. `grok inspect --json` prints it
# without a model call, so capturing it costs a subprocess and nothing else.
#
# What it answers, and why each field is here (measured 2026-08-13 on 1.0.0):
#   project_trusted   -- a deny rule committed to a repo is inert until the
#                        folder is trusted, and 1.0.0 has no flag for it. False
#                        here would mean repo-side rules did not apply. Kept
#                        as the flag rather than an interpretation: no false
#                        has been observed here, and a fresh directory with no
#                        project root at all still reports true.
#   permissions_*     -- how many rules loaded, and which files inspect names
#                        for them. This is where claude's rules arrive: they
#                        load on every grok run from any directory, and the
#                        compat cell that claims to disable them does not
#                        (grok-manual.md §4.3d). The count is per directory and
#                        the difference is large: 86 rules resolved in this
#                        repo against 40 under ~/.claude on the same machine,
#                        same minute. Recording only the run root would hand
#                        every seat the wrong one.
#
#                        `sources` is NOT full provenance, and the count is the
#                        field to trust. Measured 2026-08-13: in this repo
#                        inspect named one file (the repo's own
#                        .claude/settings.local.json, 46 rules) while reporting
#                        86 loaded; the missing 40 are ~/.claude/settings.json
#                        (17) and ~/.claude/settings.local.json (23), neither
#                        named. 46+40=86 and 17+23=40 both reconcile exactly,
#                        so the count is sound and the list is partial. Read
#                        `sources` as "files inspect named", never as "where
#                        the rules came from".
#
#                        Counts and paths, never bodies -- the bodies are in
#                        those files and a ledger is not the place to copy a
#                        config into.
#   compat_cells      -- which vendor surfaces were live. Read it against
#                        permissions_loaded rather than instead of it: the
#                        rules cell is measured to display OFF while the rules
#                        still load.
#
# Deliberately not captured: the skills, hooks, agents and mcpServers lists
# (105 entries on this machine alone; the run does not turn on them) and
# projectInstructions (paths into the operator's home, and one of them is this
# file's own policy source).
INSPECT_TIMEOUT = 30


def _str_list(raw):
    """None stays None; a list becomes a list. Absent is not empty."""
    if not isinstance(raw, list):
        return None
    return [item if isinstance(item, str) else repr(item) for item in raw]


def _compat_cells(raw):
    """Flatten externalCompat.cells to {"vendor.surface": enabled}.

    Absent stays None for the same reason _str_list keeps it: an empty dict
    would read as "every surface was off", which is the opposite of unknown.
    """
    if not isinstance(raw, list):
        return None
    cells = {}
    for cell in raw:
        if not isinstance(cell, dict):
            continue
        vendor = cell.get("vendor")
        surface = cell.get("surface")
        if not isinstance(vendor, str) or not isinstance(surface, str):
            continue
        cells[f"{vendor}.{surface}"] = bool(cell.get("enabled"))
    return cells


def inspect_environment(cwd=None, timeout=INSPECT_TIMEOUT, runner=None):
    """Return the resolved grok config for cwd, or a record saying why not.

    The return is always a dict with the same keys, and ``error`` is the one
    that says which kind of dict it is. ``error`` None means observed; a string
    means the capture was attempted and failed, and every observation field is
    then None. A caller that never attempts the capture should store None for
    the whole record instead -- unattempted and failed are different facts and
    collapsing them makes an unobserved run read like a clean one.

    The environment is inherited rather than fixed. seats sets no GROK_* cell
    and no permission env var, so the ambient environment is exactly what the
    workers launched under; handing this a scrubbed env would report a
    configuration no seat ran in.
    """
    runner = runner or _subprocess_runner
    record = {
        "cwd": cwd,
        "error": None,
        "runtime": "grok",
        "version": None,
        "channel": None,
        "project_root": None,
        "project_trusted": None,
        "permissions_loaded": None,
        "permissions_sources": None,
        "permissions_skipped": None,
        "managed_settings_active": None,
        "compat_cells": None,
    }
    cmd = ["grok", "inspect", "--json"]
    try:
        code, stdout, stderr = _call_runner(runner, cmd, timeout, cwd=cwd)
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record
    if code != 0:
        record["error"] = f"exit {code}: {clip_stderr(stderr, 200)}"
        return record
    try:
        data = json.loads(stdout)
    except (TypeError, ValueError) as exc:
        record["error"] = f"unparseable inspect output: {exc}"
        return record
    if not isinstance(data, dict):
        record["error"] = (
            f"inspect output is {type(data).__name__}, not an object")
        return record
    perms = data.get("permissions")
    perms = perms if isinstance(perms, dict) else {}
    record.update({
        "version": data.get("grokVersion"),
        "channel": data.get("channel"),
        "project_root": data.get("projectRoot"),
        "project_trusted": data.get("projectTrusted"),
        "permissions_loaded": perms.get("loaded"),
        "permissions_sources": _str_list(perms.get("sources")),
        "permissions_skipped": _str_list(perms.get("skipped")),
        "managed_settings_active": perms.get("managedSettingsActive"),
        "compat_cells": _compat_cells(
            (data.get("externalCompat") or {}).get("cells")
            if isinstance(data.get("externalCompat"), dict) else None),
    })
    return record

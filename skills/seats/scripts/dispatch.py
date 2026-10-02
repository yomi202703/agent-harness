#!/usr/bin/env python3
"""Run the chosen seats in parallel and persist one file per seat.

This module holds no rules about which seats may run: limits and permissions
are plan.py's; which seat exists is catalog.py's. Here the judgments are that
a seat is routed to the launcher its runtime names, that a success must carry
a findings payload whose items have the shape FINDINGS_SCHEMA describes, and
that a dead seat is written down as dead.

A dead seat is a hole, never a retry and never an empty findings list. Both
substitutions make a seat that never ran look like a seat that looked and
found nothing, which is the exact reading the owner is trying to avoid.
An empty findings list is a first-class answer (looked and found nothing);
null or malformed findings are holes.

main exits non-zero when any seat is a hole: a hole is a defect in the run
that the operator must look at, and the whole skill exists to stop a hole
reading as a clean result.
"""

import argparse
import concurrent.futures as cf
import dataclasses
import json
import inspect
import os
import sys

import catalog
import ledger
import plan
# No vendor module is imported here any more. Which CLI a seat opens on is
# runtimes.py's table, resolved on first dispatch, so this dispatcher does
# not have to be edited when a plan is added or a plan is cancelled.
import runtimes
import verify

# Default concurrency. SEATS_PARALLEL is resolved at run time (not import
# time) so a bad value cannot make the module unimportable.
DEFAULT_PARALLEL = 6
PARALLEL_CAP = 64

# Every assertion field, flat. Not a five-way union: the strict schema form
# codex-ops sends makes every declared property required, so a heterogeneous
# union does not reach the wire intact (scripts/probe_v2.py probe a). Flattening moves the
# per-type field requirements to the verifier, where a wrong field costs one
# malformed row instead of taking the seat's other twenty-four findings down
# with it.
ASSERTION_FIELDS = (
    "type", "path", "line", "line_end", "text", "scope", "symbol", "pattern",
    "match", "relation", "value", "unit", "argv",
    "expect_exit", "expect_stream", "expect_contains",
    "url", "expect_status",
)

_ASSERTION = {
    "type": ["object", "null"],
    "properties": {
        "type": {"type": "string"},
        "path": {"type": ["string", "null"]},
        "line": {"type": ["integer", "null"]},
        "line_end": {"type": ["integer", "null"]},
        "text": {"type": ["string", "null"]},
        "scope": {"type": ["string", "null"]},
        "symbol": {"type": ["string", "null"]},
        "pattern": {"type": ["string", "null"]},
        "match": {"type": ["string", "null"]},
        "relation": {"type": ["string", "null"]},
        "value": {"type": ["integer", "null"]},
        "unit": {"type": ["string", "null"]},
        "argv": {"type": ["array", "null"], "items": {"type": "string"}},
        "expect_exit": {"type": ["integer", "null"]},
        "url": {"type": ["string", "null"]},
        "expect_status": {"type": ["integer", "null"]},
        "expect_stream": {"type": ["string", "null"]},
        "expect_contains": {"type": ["string", "null"]},
    },
}

# v2. `assertion` is required and nullable: omission is not allowed, so a seat
# decides every time whether it is stating a decidable fact or an
# interpretation. `claim` and `evidence` are gone -- asking whether evidence
# supports a claim is the undecidable question v2 exists to stop asking.
# `findings: []` is still a first-class answer and must stay cheap to give.
FINDINGS_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "assertion": _ASSERTION,
                    "significance": {"type": "string"},
                    "kind": {"type": "string"},
                },
                "required": ["assertion", "significance", "kind"],
            },
        },
        "looked_at": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["findings"],
}




def default_runner_for(seat):
    """Return the launcher for seat.runtime; unknown runtimes raise.

    A table lookup, not a chain of name tests: a plan is added or dropped in
    runtimes.py alone. The seat id stays in the message, because a
    catalogue typo is easier to find by seat than by runtime.
    """
    try:
        return runtimes.launcher_for(seat.runtime)
    except ValueError as exc:
        raise ValueError(f"seat {seat.id}: {exc}") from None


def resolve_roles(seats):
    """Replace each seat's role with the runtime it names for this run.

    Returns (seats, resolved) where resolved is [(seat id, role, runtime)]
    for the caller to print. The seat's own runtime field is rewritten, the
    same way apply_substitutions rewrites it, for the same reason: the
    per-seat file has to record the runtime that actually ran. A role in a
    stored row would say only that somebody decided later.

    Resolution happens before substitution, so --substitute-runtime keeps
    naming concrete runtimes and a run that moved a seat still says so.
    """
    out, resolved = [], []
    for seat in seats:
        if seat.runtime in runtimes.REGISTRY:
            out.append(seat)
            continue
        try:
            name = runtimes.resolve(
                seat.runtime, seat.tools, seat.permission)
        except ValueError as exc:
            raise ValueError(f"seat {seat.id}: {exc}") from None
        resolved.append((seat.id, seat.runtime, name))
        out.append(dataclasses.replace(seat, runtime=name))
    return out, resolved


def parse_substitutions(pairs):
    """Parse ["FROM=TO", ...] into {"FROM": "TO"}.

    Both sides must be known runtimes, and a runtime may be substituted only
    once: a chain (a=b, b=c) would depend on iteration order, which is not a
    thing a run should silently pick.
    """
    out = {}
    for raw in pairs or ():
        if raw.count("=") != 1:
            raise ValueError(f"substitution must be FROM=TO, got {raw!r}")
        src, dst = (part.strip() for part in raw.split("="))
        for side in (src, dst):
            if side not in catalog.RUNTIMES:
                raise ValueError(
                    f"substitution {raw!r}: unknown runtime {side!r} "
                    f"(one of {', '.join(catalog.RUNTIMES)})"
                )
        if src == dst:
            raise ValueError(f"substitution {raw!r} does nothing")
        if src in out:
            raise ValueError(f"runtime {src!r} substituted more than once")
        if src in out.values() or dst in out:
            raise ValueError(
                f"substitution {raw!r} chains onto another; "
                f"chained substitutions depend on order"
            )
        out[src] = dst
    return out


def apply_substitutions(seats, subs):
    """Return (seats, moved) with each seat's runtime replaced where mapped.

    The seat's own runtime field is rewritten rather than the routing being
    changed underneath it, so the per-seat file records the runtime that
    actually ran. A row naming the runtime that was asked for rather than the
    one that answered is worse than no record: the whole reason the refuter is pinned off-vendor
    is that the panel's independence is read off these rows.

    moved is [(seat id, from, to), ...] for the caller to print. A silent
    substitution is the same failure as a silent retry.
    """
    if not subs:
        return list(seats), []
    out, moved = [], []
    for seat in seats:
        dst = subs.get(seat.runtime)
        if dst is None:
            out.append(seat)
            continue
        moved.append((seat.id, seat.runtime, dst))
        out.append(dataclasses.replace(seat, runtime=dst))
    return out, moved


def _resolve_max_parallel():
    """Read SEATS_PARALLEL; bad values raise naming the variable and the value."""
    raw = os.environ.get("SEATS_PARALLEL", str(DEFAULT_PARALLEL))
    try:
        n = int(raw)
    except (TypeError, ValueError):
        raise ValueError(
            f"SEATS_PARALLEL must be an integer from 1 to {PARALLEL_CAP}, "
            f"got {raw!r}"
        ) from None
    if n < 1 or n > PARALLEL_CAP:
        raise ValueError(
            f"SEATS_PARALLEL must be an integer from 1 to {PARALLEL_CAP}, "
            f"got {raw!r}"
        )
    return n


def _dest(dest_dir, seat_id, ordinal):
    name = f"{ordinal:02d}-{seat_id}.json"
    return os.path.join(dest_dir, name)


def _atomic_write(path, text):
    """Write text to path via a temp file + replace.

    encoding=utf-8 with errors=backslashreplace: a seat finding may carry a
    lone surrogate through json.loads (JSON permits \\udcff) and json.dumps
    with ensure_ascii=False will re-emit it as a raw code unit. Strict utf-8
    then raises UnicodeEncodeError at write time -- after every seat has run
    and been paid for. backslashreplace turns the lone surrogate into a
    ``\\udcff`` escape sequence in the file bytes so the result is valid
    UTF-8 that any strict reader can open, and json.loads round-trips the
    original code unit. ensure_ascii=False is kept so Japanese (and other
    non-ASCII) findings stay as raw characters, not ``\\uXXXX`` escapes. A
    bare try that drops the ledger would lose the whole run's record
    silently, which is the failure this closes.
    """
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8", errors="backslashreplace") as handle:
        handle.write(text)
    os.replace(tmp, path)


def _audit_fields(res=None):
    """Copy cost_usd, session_id, invocations, resolved_model from a result.

    getattr with defaults so a launcher that does not set them never becomes a
    hole. Present on holes as well as successes so a finished run directory
    can answer what a seat cost and which session it used.

    resolved_model is a receipt, not a request. The catalogue says which
    runtime a seat is on, and until this field existed nothing in a finished
    run said which model that runtime actually reached -- so a panel that
    spanned a vendor default change could not be told from one that did not.
    A launcher that reports none leaves it None, which reads as an absent
    instrument rather than as a claim.
    """
    return {
        "cost_usd": getattr(res, "cost_usd", None),
        "session_id": getattr(res, "session_id", None),
        "invocations": getattr(res, "invocations", None),
        "tokens": getattr(res, "tokens", None),
        "resolved_model": getattr(res, "resolved_model", None),
        "deny_rules": list(getattr(res, "deny_rules", None) or ())
        if getattr(res, "deny_rules", None) is not None else None,
        "granted_beyond": getattr(res, "granted_beyond", None),
    }


def _dead_row(seat, path, error, written=False, res=None, *, instance_id):
    row = {
        "seat": instance_id,
        "runtime": seat.runtime,
        "permission": seat.permission,
        "ok": False,
        "error": error,
        "payload": None,
        "path": path,
        "written": written,
    }
    row.update(_audit_fields(res))
    return row


def _write_row(path, row):
    _atomic_write(path, json.dumps(row, ensure_ascii=False, indent=1))


def _payload_findings_error(payload):
    """Return an error string if payload is not a v2 findings object, else None.

    Deliberately narrow, and narrower than it looks. This checks that the
    payload is READABLE: findings is a list of objects, significance and kind
    are non-empty strings, and assertion is present and is either null or an
    object with no keys outside ASSERTION_FIELDS.

    It does not check that an assertion is well formed for its own type. A
    wrong `type` value or a text_at with no `path` is a malformed verdict --
    one row in the ledger, charged to the seat, kill withheld -- and not a
    hole. A schema violation kills the seat and loses every finding it made;
    charging that to one mistyped field would be the wrong grain entirely.

    The unknown-key check is not pedantry: additionalProperties is false on
    the wire, so a key outside the vocabulary means the payload did not come
    through the schema this module handed out.
    """
    if payload is None:
        return "success payload is None (required key 'findings' missing)"
    if not isinstance(payload, dict):
        return (
            f"success payload is {type(payload).__name__}, "
            f"not an object carrying 'findings'"
        )
    if "findings" not in payload:
        return "success payload lacks required key 'findings'"
    findings = payload["findings"]
    if not isinstance(findings, list):
        return f"findings is {type(findings).__name__}, not a list"
    for index, item in enumerate(findings):
        if not isinstance(item, dict):
            return (
                f"findings[{index}]: expected object, "
                f"got {type(item).__name__}"
            )
        for field in ("significance", "kind"):
            if field not in item:
                return f"findings[{index}]: missing field {field!r}"
            value = item[field]
            if not isinstance(value, str) or value == "":
                return (
                    f"findings[{index}]: field {field!r} must be a "
                    f"non-empty string, got {type(value).__name__}"
                )
        if "assertion" not in item:
            return f"findings[{index}]: missing field 'assertion'"
        assertion = item["assertion"]
        if assertion is None:
            continue
        if not isinstance(assertion, dict):
            return (
                f"findings[{index}]: field 'assertion' must be an object "
                f"or null, got {type(assertion).__name__}"
            )
        unknown = sorted(set(assertion) - set(ASSERTION_FIELDS))
        if unknown:
            return (
                f"findings[{index}]: assertion has unknown key(s) "
                f"{', '.join(repr(k) for k in unknown)}"
            )
    return None



def _try_persist(path, row):
    """Write row to path. On failure keep the row's answer and mark not written.

    Representation of "answered but not persisted": ok and payload stay as
    built (so a live answer is never destroyed by a write failure), written
    is False, and error names the write failure so a reader cannot miss it.
    """
    to_write = dict(row)
    to_write["written"] = True
    try:
        _write_row(path, to_write)
    except Exception as exc:
        row["written"] = False
        write_msg = f"write failed: {type(exc).__name__}: {exc}"
        if row.get("error"):
            row["error"] = f"{row['error']}; {write_msg}"
        else:
            row["error"] = write_msg
        return row
    row["written"] = True
    return row


def _ensure_dest_dir(dest_dir):
    try:
        os.makedirs(dest_dir, exist_ok=True)
    except OSError as exc:
        raise ValueError(
            f"unusable destination {dest_dir!r}: {exc}"
        ) from exc
    if not os.path.isdir(dest_dir):
        raise ValueError(
            f"unusable destination {dest_dir!r}: not a directory"
        )


def _unpack_seat_brief(item):
    """Accept (seat, brief), (seat, brief, cwd) or (seat, brief, cwd, opts);
    return the four-tuple. opts is a dict of continuation cells (resume, env)
    or None."""
    if len(item) == 2:
        seat, brief = item
        return seat, brief, None, None
    if len(item) == 3:
        seat, brief, cwd = item
        return seat, brief, cwd, None
    if len(item) == 4:
        seat, brief, cwd, opts = item
        return seat, brief, cwd, (opts or None)
    raise ValueError(
        f"seat_briefs item must be (seat, brief), (seat, brief, cwd) or "
        f"(seat, brief, cwd, opts), got length {len(item)}"
    )


def _continuation_kwargs(launcher, opts):
    """The subset of opts (resume, env) this launcher's signature accepts.
    Only grok takes env today, so a resumed panel passes a launcher nothing
    it cannot name rather than crashing the seat."""
    if not opts:
        return {}
    try:
        params = inspect.signature(launcher).parameters
    except (TypeError, ValueError):
        return {}
    return {k: opts[k] for k in ("resume", "env") if opts.get(k) and k in params}


# The assertion types a worker actually writes, per capability name. The
# ledger's `_CAPABILITY_COUNTS` maps the same names onto its tally, where
# symbol_present and symbol_absent are already collapsed into `symbol`; a
# brief has to name what the worker types, so the two maps differ on purpose
# and test_dispatch holds them to the same key set.
_CAPABILITY_TYPES = {
    "symbol": ("symbol_present", "symbol_absent", "count_relation"),
    "command_result": ("command_result",),
    "url_resolves": ("url_resolves",),
}

_CAPABILITY_CLAUSE = """
-- what you can assert (the dispatcher's line, not the brief's) --
Your tools admit more than a quoted line. Beyond `text_at` you may assert:
{types}.
A capability you were handed and never asserted from is named in this run's
ledger under `unused capability`. That is a cost the panel paid and did not
use, not a failure, and {{"findings": []}} is still a complete answer. Do not
manufacture an assertion to clear the line: every assertion is checked
against the tree, and a false one is recorded as `refuted` under your seat.
Reach for what you carry where the question is one it answers.
"""


def capability_clause(seat):
    """What the dispatcher appends to a tooled seat's brief, or "".

    Composed from the catalogue row alone. It names the assertion types this
    seat's tools admit beyond a quoted line and says the ledger will name a
    capability left unused. It carries no hunch for the same reason the
    catalogue carries none: it never reads the question, the paths or the
    tree, so it is identical for two runs that disagree about everything.

    Empty for a seat that can only assert `text_at`, because a clause listing
    nothing is weight in every brief and a line its reader cannot act on.

    The "do not manufacture one" sentence is load-bearing, not politeness.
    Measured 2026-10-01 over every ledger under ~/.claude/seats-rounds: the
    four seats carrying `grep` produced n=1198 findings between them and not
    one search assertion, so this is the first brief that asks for one, and
    asking for a tool's use while leaving no standing to decline is asking
    for invented evidence. verify.py checks every assertion against the tree,
    so an invention lands as `refuted` under the seat's own name and the next
    run can measure whether that is what this clause bought.
    """
    extra = sorted(ledger.evidence_kinds(seat) - {"text_at"})
    if not extra:
        return ""
    types = []
    for kind in extra:
        types.extend(_CAPABILITY_TYPES[kind])
    return "\n" + _CAPABILITY_CLAUSE.format(types=", ".join(types))


def run(seat_briefs, dest_dir, runner_for=None):
    """Dispatch every (seat, brief[, cwd]) triple and return one row per seat.

    seat_briefs items are (seat, brief) or (seat, brief, cwd). A two-element
    item keeps working and passes no cwd. Each launcher receives the seat's
    catalogue tools and its cwd.

    Unexpected exceptions stay inside the seat that raised them: a hole is
    recorded for that seat and the other seats keep their rows. Using
    submit/as_completed (not map) is what keeps one dead seat from taking the
    panel with it.

    Isolation covers every stage a job passes through: runner_for, the
    launcher, row construction (including the findings floor), the write, and
    the progress print. SystemExit from inside a seat becomes that seat's
    hole. KeyboardInterrupt is different and must keep propagating: a person
    pressing Ctrl-C means stop everything, and swallowing it into one seat's
    row would make the panel unstoppable.

    A write failure after a successful launcher does not destroy the payload:
    the row keeps ok true and its payload, sets written to False, and records
    the write error.
    """
    runner_for = runner_for or default_runner_for
    max_workers = _resolve_max_parallel()
    _ensure_dest_dir(dest_dir)

    def job(index, seat, brief, cwd, opts=None):
        def go():
            # Instance id is unique even when the catalogue id repeats in a
            # panel or bake-off. Same ordinal _dest uses for the filename, so
            # refuter#1 and 01-refuter.json name the same seat instance.
            instance_id = f"{seat.id}#{index}"
            path = _dest(dest_dir, seat.id, index)
            try:
                launcher = runner_for(seat)
                extra = _continuation_kwargs(launcher, opts)
                res = launcher(
                    brief + capability_clause(seat),
                    FINDINGS_SCHEMA, f"seats:{seat.id}",
                    tools=list(seat.tools), cwd=cwd,
                    permission=seat.permission, **extra,
                )
                if res.ok:
                    floor = _payload_findings_error(res.payload)
                    if floor is not None:
                        row = _dead_row(
                            seat, path, floor, res=res,
                            instance_id=instance_id,
                        )
                    else:
                        row = {
                            "seat": instance_id,
                            "runtime": seat.runtime,
                            "permission": seat.permission,
                            "ok": True,
                            "error": res.error,
                            "payload": res.payload,
                            "path": path,
                            "written": False,
                        }
                        row.update(_audit_fields(res))
                else:
                    row = {
                        "seat": instance_id,
                        "runtime": seat.runtime,
                        "permission": seat.permission,
                        "ok": False,
                        "error": res.error,
                        "payload": None,
                        "path": path,
                        "written": False,
                    }
                    row.update(_audit_fields(res))
                # Receipt: which session this seat continued, or None. A
                # resumed seat that landed as a hole still records it.
                row["resumed_from"] = extra.get("resume")
                _try_persist(path, row)
            except Exception as exc:
                row = _dead_row(
                    seat, path, f"{type(exc).__name__}: {exc}",
                    instance_id=instance_id,
                )
                _try_persist(path, row)
            except SystemExit as exc:
                # A nested sys.exit is a bug in one worker, not a reason to
                # lose every other seat. KeyboardInterrupt is not caught here
                # on purpose: a person pressing Ctrl-C means stop everything.
                # Do not "clean" this into a single except BaseException.
                row = _dead_row(
                    seat, path, f"SystemExit: {exc.code!r}",
                    instance_id=instance_id,
                )
                _try_persist(path, row)
            try:
                mark = "ok  " if row["ok"] else "FAIL"
                tail = "" if row["ok"] else f" :: {str(row['error'])[:140]}"
                print(f"[seats] {mark} {seat.id}{tail}", flush=True)
            except Exception:
                # Progress print is best-effort; a closed pipe must not take
                # the panel with it (and must not destroy a finished row).
                pass
            return index, row
        return go

    jobs = [
        job(i, *_unpack_seat_brief(item))
        for i, item in enumerate(seat_briefs)
    ]
    rows = {}
    with cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = [ex.submit(j) for j in jobs]
        for fut in cf.as_completed(futures):
            try:
                index, row = fut.result()
            except Exception as exc:
                # Job wrapper should have caught this; keep the panel intact.
                # Without an index we cannot place a hole, so re-raise: this
                # path is only reachable if the job failed to return at all.
                raise RuntimeError(
                    f"dispatch job escaped its hole wrapper: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
            rows[index] = row
    return [rows[i] for i in range(len(jobs))]


def _load_briefs(path):
    """Load and validate the briefs JSON file. Raises ValueError on bad shape.

    Optional per-entry 'cwd' must be a string when present.
    """
    with open(path, encoding="utf-8") as handle:
        spec = json.load(handle)
    if not isinstance(spec, list):
        kind = type(spec).__name__
        raise ValueError(
            f"briefs must be a JSON list of objects, got {kind}"
        )
    for i, row in enumerate(spec):
        if not isinstance(row, dict):
            raise ValueError(
                f"briefs[{i}]: expected an object, got {type(row).__name__}"
            )
        if "seat" not in row:
            raise ValueError(f"briefs[{i}]: missing key 'seat'")
        if "brief" not in row:
            raise ValueError(f"briefs[{i}]: missing key 'brief'")
        if not isinstance(row["seat"], str):
            raise ValueError(
                f"briefs[{i}]: 'seat' must be a string, "
                f"got {type(row['seat']).__name__}"
            )
        if not isinstance(row["brief"], str):
            raise ValueError(
                f"briefs[{i}]: 'brief' must be a string, "
                f"got {type(row['brief']).__name__}"
            )
        if "cwd" in row and not isinstance(row["cwd"], str):
            raise ValueError(
                f"briefs[{i}]: 'cwd' must be a string, "
                f"got {type(row['cwd']).__name__}"
            )
        # Optional continuation cells (rounds.py --resume). A launcher that
        # does not accept them is passed neither; see job().
        if "resume" in row and not isinstance(row["resume"], str):
            raise ValueError(f"briefs[{i}]: 'resume' must be a session id string")
        if "env" in row and not (
            isinstance(row["env"], dict)
            and all(isinstance(k, str) and isinstance(v, str) for k, v in row["env"].items())
        ):
            raise ValueError(f"briefs[{i}]: 'env' must be an object of string values")
    return spec


def mode_for(answer_key):
    """verifiable iff an answer key was named. Mechanical, by design.

    Not "is this a task with a right answer" -- that is a judgment, and a
    judgment made after the results are in is not a mode, it is a preference.
    """
    return "verifiable" if answer_key else "judgment"


def make_root_for(run_root, cwd_by_seat):
    """Return seat_id -> the tree that seat's assertions are about.

    A writing seat works in its own worktree and plan.py already enforces
    that. Verifying its claims against the main tree would check a tree it
    never touched. cwd_by_seat is keyed by instance id (Task 8 wire format:
    ``implement#0``), so a bake-off of two implement seats resolves each to
    its own worktree rather than collapsing on the catalogue id.
    """
    def root_for(seat_id):
        return cwd_by_seat.get(seat_id) or run_root
    return root_for


def inspect_roots(seat_briefs, run_root=None, baseline_runtime=None):
    """The distinct directories a runtime that can report its own resolved
    configuration will launch in.

    Such a command answers for a directory, not for the machine: the
    permission count and the trusted flag are both per-project. A run whose
    seats sit in separate worktrees therefore has more than one resolved
    environment, and recording only the run root would attribute the wrong
    one to a seat.

    Which runtimes have such a command is the `inspector` field in
    runtimes.py, not a name test here. Exactly one row sets it today (checked
    2026-08-13: the other CLIs' `doctor` commands are health checks, not
    resolved-config dumps), so a run without such a seat has nothing to
    capture and stores None rather than an empty map.
    """
    roots = set()
    for item in seat_briefs:
        seat, _brief, cwd, _opts = _unpack_seat_brief(item)
        if cwd is not None and _inspects(seat.runtime):
            roots.add(os.path.abspath(cwd))
    if run_root is not None and _inspects(baseline_runtime):
        roots.add(os.path.abspath(run_root))
    return sorted(roots)


def _inspects(runtime):
    """True when the runtime exists and reports its own configuration.

    An unknown runtime answers False rather than raising: this is the
    environment-capture path, and a bad runtime name is the dispatcher's
    error to report, not this function's to raise first.
    """
    return runtime in runtimes.REGISTRY and runtimes.inspects(runtime)


def capture_environments(roots, inspect=None):
    """Map each root to its resolved environment, or None if no roots.

    None for the whole map means no seat on an inspectable runtime ran, so
    nothing was attempted. A per-root record with ``error`` set means the
    capture was attempted and failed. Those are different facts and the
    ledger keeps them apart.

    One inspector for the whole map: a root is a directory, and the caller
    collected only roots whose runtime declares one. The day a second row
    declares an inspector, a root has to start carrying which runtime asked
    for it, and `runtimes.sole_inspector` refuses rather than guessing which
    CLI's view to store.
    """
    if not roots:
        return None
    inspect = inspect or runtimes.sole_inspector()
    if inspect is None:
        raise ValueError(
            "no single runtime reports its own configuration; the"
            " environment map is keyed by directory and cannot say which"
            " CLI's view it holds"
        )
    return {root: inspect(cwd=root) for root in roots}


def baseline_entry(brief, runtime=None):
    """A one-off pseudo-seat for the --baseline comparison.

    Not in the catalogue, and it cannot be: it has no withhold, and
    catalog.py refuses an empty withhold precisely so a title with no scope
    cannot become a seat. That refusal is right and stays; the baseline
    instead gets its own construction here, is excluded from plan.py's caps,
    and reports on its own line so nobody reads it as the panel's sixth seat.

    ``brief`` is accepted so the call site reads as baseline_entry(text), but
    it is not stored on the Seat: run() receives the same text as the second
    element of the (seat, brief) pair. Type-checked here so a non-string is
    refused at construction rather than later inside the launcher.
    """
    if not isinstance(brief, str):
        raise TypeError(
            f"baseline brief must be a string, got {type(brief).__name__}"
        )
    return catalog.Seat(
        id="baseline", group="breadth",
        runtime=runtime or runtimes.default(), permission="read",
        tools=("read", "grep", "list"), withhold=(), material=(),
    )


def split_baseline(rows):
    """Return (seat rows, baseline row or None).

    Rows carry instance ids (``baseline#0``), so the match is on the catalogue
    id behind the instance id via verify.base_seat_id -- not a literal
    equality with the bare string ``baseline``, which would leave the baseline
    inside seat_rows and invent a panel seat that was never chosen.
    """
    seat_rows = [
        r for r in rows
        if verify.base_seat_id(r.get("seat") or "") != "baseline"
    ]
    baseline = next(
        (r for r in rows
         if verify.base_seat_id(r.get("seat") or "") == "baseline"),
        None,
    )
    return seat_rows, baseline


def _panel_verdicts(verdicts, seat_rows):
    """Verdicts belonging to the panel only -- not the baseline.

    The baseline is verified (an unwithheld worker's hit rate is the
    comparison it exists for) but its verdicts must not enter the screen
    header counts, seat metrics, or accuracy. Those are built from seat_rows;
    a header that counts rows the body does not show is a lie.
    """
    seat_ids = {r.get("seat") for r in seat_rows}
    return {k: v for k, v in verdicts.items() if k[0] in seat_ids}


def build_ledger(run_id, mode, seat_rows, verdicts, seats, holes,
                 answer_key, baseline_row, pairs=None, metrics=None,
                 key_loci=None, answer_key_sha256=None,
                 baseline_metrics=None, environments=None):
    """Assemble the full ledger record. Every value here is arithmetic.

    The answer key's digest is recorded because a key that can be edited after
    the results are read is not a key. On a real run the digest is taken at
    dispatch time -- before any worker returns -- and handed in via
    ``key_loci`` and ``answer_key_sha256``. Passing ``answer_key`` alone
    still loads the file here so unit tests of this function stay simple;
    ``main`` must not use that path.
    """
    metrics = metrics if metrics is not None else ledger.seat_metrics(
        seat_rows, verdicts, seats)
    pairs = pairs if pairs is not None else ledger.pair_metrics(
        seat_rows, verdicts, metrics)
    if key_loci is not None or answer_key_sha256 is not None:
        loci = set() if key_loci is None else key_loci
        digest = answer_key_sha256
    elif answer_key:
        loci, digest = ledger.load_answer_key(answer_key)
    else:
        loci, digest = set(), None
    acc = (ledger.accuracy(seat_rows, verdicts, loci)
           if mode == "verifiable" else None)
    def _ser_metrics(data):
        return {k: (sorted(v) if isinstance(v, set) else v)
                for k, v in data.items()}

    record = {
        "run": run_id,
        "mode": mode,
        "answer_key_sha256": digest,
        "holes": list(holes),
        "seats": {sid: _ser_metrics(data) for sid, data in metrics.items()},
        "pairs": {f"{a}|{b}": v for (a, b), v in pairs.items()},
        "accuracy": acc,
        "verdicts": {f"{sid}|{i}": {"verdict": v.verdict, "root": v.root,
                                    "rev": v.checked_at_rev,
                                    "detail": v.detail, "ms": v.ms}
                     for (sid, i), v in verdicts.items()},
        "baseline": baseline_row.get("seat") if baseline_row else None,
        # The resolved half of containment, keyed by launcher directory. Each
        # seat row already carries deny_rules -- what the dispatch site asked
        # for. This is what the ask landed in, and it can beat the ask: rules
        # the dispatch never wrote load from the operator's own settings on
        # every run, and repo-side rules are inert in an untrusted folder.
        # Without both halves the run cannot answer, afterwards, which seats
        # were actually contained.
        "runtime_environment": environments,
        # What the run cost, including the holes. seat_metrics skips a hole
        # because there is nothing to summarise; a cost record that skipped it
        # would report the run as cheaper than it was.
        "cost": ledger.cost_record(seat_rows),
    }
    # Spec §3.10: baseline goes in its own section, separate from seat rows.
    # Additive only -- existing keys stay. A dead baseline leaves this null.
    if baseline_metrics is not None:
        record["baseline_metrics"] = {
            sid: _ser_metrics(data) for sid, data in baseline_metrics.items()
        }
    else:
        record["baseline_metrics"] = None
    return record


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(
            "Run chosen seats in parallel; exit non-zero if any seat is a hole."
        ),
    )
    ap.add_argument("--briefs", required=True,
                    help="JSON file: [{\"seat\": id, \"brief\": text}, ...]")
    ap.add_argument("--dest", required=True, help="directory for per-seat JSON")
    ap.add_argument(
        "--cwd", default=".",
        help=(
            "verification root: the tree every assertion is judged against "
            "(and the launcher cwd for seats with no explicit cwd). Also the "
            "path plan.py tests for a git worktree when writing seats run."
        ),
    )
    ap.add_argument(
        "--runtime", metavar="NAME",
        help=(
            "the runtime every `default` seat and the baseline worker run "
            "on, for this run. Overrides SEATS_DEFAULT_RUNTIME. One of these "
            "must say which: there is no fallback, because a fallback is a "
            "choice nobody makes again."
        ),
    )
    ap.add_argument(
        "--substitute-runtime", action="append", metavar="FROM=TO",
        help=(
            "run every seat pinned to FROM on TO instead, when FROM is "
            "unreachable. Repeatable. Each moved seat is printed "
            "and its file records the runtime that actually ran."
        ),
    )
    ap.add_argument(
        "--without-external", metavar="REASON",
        help=(
            "dispatch a first-wave panel carrying no `external` seat, for "
            "this reason. Without it such a panel is refused: `external` is "
            "the only readonly seat that reads the world rather than the same "
            "bytes as everyone else, and it appeared in none of the 20 loops "
            "this machine has run."
        ),
    )
    ap.add_argument(
        "--allow-outside-root", metavar="REASON",
        help=(
            "dispatch although the briefs name paths the workers' --cwd "
            "cannot open, for this reason. Without it such a run is refused: "
            "a seat launched where its subject does not resolve answers from "
            "its brief, and 11 of one past loop's 15 rounds went out that "
            "way."
        ),
    )
    ap.add_argument(
        "--without-evidence-mix", metavar="REASON",
        help=(
            "dispatch a first-wave panel of two or more seats that can only "
            "assert `text_at`, for this reason. Without it such a panel is "
            "refused: `text_at` is 97 percent of the 3228 findings this "
            "machine has recorded, and 751 of 915 seat instances reached no "
            "subject another seat on their panel did not also reach."
        ),
    )
    ap.add_argument(
        "--answer-key", metavar="PATH",
        help=(
            "JSON list of assertions the panel should find. Its presence is "
            "what selects verifiable mode; absence selects judgment mode. Its "
            "sha256 is written into the ledger so it cannot be edited after "
            "the results are read. Recall is scored by locus, so every "
            "text_at needs an integer line, and line_end states a defect's "
            "span where it covers more than one."
        ),
    )
    ap.add_argument(
        "--baseline", metavar="PATH",
        help=(
            "file holding the run's common part alone. Runs one extra worker "
            "with no withhold and no seat-specific brief, outside the "
            "catalogue and outside plan.py's caps, reported on its own line."
        ),
    )
    ap.add_argument(
        "--baseline-runtime", default=None,
        help=(
            "runtime for the --baseline worker. Default: the runtime table's"
            f" default, which {runtimes.DEFAULT_ENV} moves off a plan that is"
            " going away without a seat or a call site being edited."
        ),
    )
    ap.add_argument(
        "--no-sandbox", action="store_true",
        help=(
            "acknowledge that command_result cannot be sandboxed on this "
            "host. Every command_result then verifies as "
            "unverifiable:no_sandbox rather than running unsandboxed."
        ),
    )
    args = ap.parse_args(argv)
    # First, because every other failure is cheaper to read than sixteen dead
    # seats on a runtime nobody chose. --runtime is written into the
    # environment rather than threaded through, so the one answer reaches
    # resolve_roles, contrast() and the baseline worker alike.
    if args.runtime:
        if args.runtime not in runtimes.REGISTRY:
            print(f"runtime error: --runtime {args.runtime!r} is not a runtime"
                  f" (one of {', '.join(runtimes.REGISTRY)})", file=sys.stderr)
            return 1
        os.environ[runtimes.DEFAULT_ENV] = args.runtime
    try:
        chosen_runtime = runtimes.default()
    except ValueError as exc:
        print(f"runtime error: {exc}", file=sys.stderr)
        for row in runtimes.REGISTRY.values():
            pin = " ".join(x for x in (row.model, row.effort) if x)
            print(f"  {row.name:<8} {row.vendor:<10} {pin or '-'}",
                  file=sys.stderr)
        print(f"  --runtime <name>, or export {runtimes.DEFAULT_ENV}=<name>",
              file=sys.stderr)
        return 1
    print(f"[seats] runtime {chosen_runtime}"
          f" ({runtimes.get(chosen_runtime).vendor})", flush=True)
    try:
        subs = parse_substitutions(args.substitute_runtime)
    except ValueError as exc:
        print(f"substitution error: {exc}", file=sys.stderr)
        return 1
    try:
        spec = _load_briefs(args.briefs)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"briefs error: {exc}", file=sys.stderr)
        return 1
    picks = [row["seat"] for row in spec]
    cwds = [row.get("cwd") for row in spec]
    try:
        seats = catalog.load()
    except (OSError, ValueError) as exc:
        print(f"catalogue error: {exc}", file=sys.stderr)
        return 1
    try:
        seats, resolved = resolve_roles(seats)
    except ValueError as exc:
        print(f"runtime error: {exc}", file=sys.stderr)
        return 1
    seats, moved = apply_substitutions(seats, subs)
    run_root = os.path.abspath(args.cwd)
    in_git = plan.is_git_repo(args.cwd)
    if in_git is None:
        print(
            f"plan error: git failed while checking cwd {args.cwd!r}; refusing",
            file=sys.stderr,
        )
        return 1
    try:
        chosen = plan.validate(
            picks, seats, in_git, cwds=cwds, run_root=run_root,
        )
        plan.check_external(chosen, args.without_external)
        plan.check_evidence_kinds(chosen, args.without_evidence_mix)
        # Before any worker starts, and not from plan.validate: this one reads
        # brief text, which plan.py's own command line never sees.
        plan.check_run_root(
            [(row["seat"], row["brief"]) for row in spec],
            run_root, args.allow_outside_root,
        )
    except plan.PlanError as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    # Spec §3.9: warn on heavy prompts before any worker starts. Never refuse.
    plan.warn_prompt_budget(
        row["brief"] + capability_clause(seat)
        for seat, row in zip(chosen, spec)
    )
    # Reported after the picks are known, and only for seats that will run:
    # the substitution is applied to the whole catalogue, so announcing every
    # moved entry would bury the handful this run actually uses.
    running = {seat.id for seat in chosen}
    for seat_id, role, dst in resolved:
        if seat_id in running:
            print(f"[seats] {role} {seat_id}: {dst}"
                  f" ({runtimes.get(dst).vendor})", flush=True)
    for seat_id, src, dst in moved:
        if seat_id in running:
            print(f"[seats] substituted {seat_id}: {src} -> {dst}", flush=True)
    # Instance-id keys: a bake-off of two implement seats must not collapse
    # onto one worktree (context §4). Absolute paths so root_for and the
    # dispatch_revs map meet on the same key.
    cwd_by_seat = {
        f"{seat.id}#{index}": os.path.abspath(cwd)
        for index, (seat, cwd) in enumerate(zip(chosen, cwds))
        if cwd is not None
    }
    root_for = make_root_for(run_root, cwd_by_seat)

    # Launcher cwd: a seat with no explicit cwd inherits the verification
    # root, not the dispatch process's directory. Otherwise a seat that
    # correctly quotes the tree it was shown gets out_of_scope or refuted
    # for the operator's invocation site (default --cwd . hides this).
    seat_briefs = []
    for seat, row, cwd in zip(chosen, spec, cwds):
        opts = {k: row[k] for k in ("resume", "env") if k in row} or None
        at = cwd if cwd is not None else run_root
        # Three-tuple unless a continuation cell is present: the (seat, brief,
        # cwd) contract stays what every existing caller and test expects.
        seat_briefs.append((seat, row["brief"], at, opts) if opts else (seat, row["brief"], at))

    # Digest the answer key before any worker returns. A key that can be
    # edited once results are visible attests to nothing for the whole run.
    if args.answer_key:
        try:
            key_loci, answer_key_digest = ledger.load_answer_key(
                args.answer_key)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"answer-key error: {exc}", file=sys.stderr)
            return 1
    else:
        key_loci, answer_key_digest = set(), None

    # Capture revs by what each root is for -- two windows, opposite reasons.
    # Do not collapse these back into one pre-run loop.
    #
    # The run root must not change during a run. Capture it BEFORE the seats
    # run so a mid-run edit is environment fault (tree_moved), not a seat kill.
    # Clear the cache first so a second main() in one process cannot read the
    # previous pass's value.
    verify.git_rev.cache_clear()
    dispatch_revs = {run_root: verify.git_rev(run_root)}

    # Same window and the same reason as the run root's rev: capture the
    # resolved permission environment BEFORE any worker launches, so a config
    # edited mid-run cannot be reported as the one the seats ran under.
    # Costs one subprocess per distinct launcher root and no model call.
    environments = capture_environments(
        inspect_roots(seat_briefs, run_root=run_root,
                      baseline_runtime=args.baseline_runtime if args.baseline
                   else None))

    rows = run(seat_briefs, args.dest)

    if args.baseline:
        try:
            baseline_brief = open(args.baseline, encoding="utf-8").read()
        except OSError as exc:
            print(f"baseline error: {exc}", file=sys.stderr)
            return 1
        # Baseline shares the run root (no seat-specific worktree).
        rows += run([(baseline_entry(baseline_brief, args.baseline_runtime),
                      baseline_brief, run_root)], args.dest)

    # A writing seat's worktree is expected to change during the run -- that
    # is its job. The interference window that matters is from when that seat
    # finished to verification time. Capture each worktree rev AFTER run()
    # returns. plan.py guarantees one worktree per writing seat and refuses
    # two seats sharing one, so when run() returns the only writer has
    # finished. Pre-run capture of a worktree discards every kill it earned.
    verify.git_rev.cache_clear()
    for root in cwd_by_seat.values():
        if root == run_root:
            # Already captured pre-run; refreshing would hide mid-run edits.
            continue
        dispatch_revs[root] = verify.git_rev(root)

    seat_rows, baseline_row = split_baseline(rows)
    # Holes cover every dead row including a dead baseline (it is a hole in
    # the comparison). seats N/M is built from seat_rows alone, so a dead
    # baseline is named in holes without being counted as a panel seat.
    dead = [r["seat"] for r in rows if not r["ok"]]

    # Verify every row, including the baseline: its hit rate is the comparison
    # the baseline exists for. Panel-only verdicts then feed metrics/render so
    # the header cannot count findings the body does not show (context §6).
    all_verdicts = verify.run_verification(
        rows, root_for, dispatch_revs,
        sandboxed=not args.no_sandbox,
    )
    panel_verdicts = _panel_verdicts(all_verdicts, seat_rows)

    seats_by_id = {seat.id: seat for seat in chosen}
    mode = mode_for(args.answer_key)
    metrics = ledger.seat_metrics(seat_rows, panel_verdicts, seats_by_id)
    pairs = ledger.pair_metrics(seat_rows, panel_verdicts, metrics)

    # Baseline metrics through the same path as a seat, for the table row.
    # A dead baseline is a hole (spec §3.10): comparison is n/a, no metrics
    # row of zeroes that would read as "looked and found nothing".
    baseline_metrics = None
    baseline_comparison = None
    baseline_resolves_at = None
    if baseline_row is not None:
        baseline_id = baseline_row.get("seat")
        baseline_verdict_map = {
            k: v for k, v in all_verdicts.items() if k[0] == baseline_id
        }
        if not baseline_row.get("ok"):
            if mode == "verifiable":
                baseline_comparison = "n/a"
        else:
            # Catalogue id behind baseline#N is "baseline"; assertion_capable
            # follows the pseudo-seat's tools (read/grep/list -- tree-reaching).
            baseline_seat = baseline_entry(
                "", runtime=baseline_row.get("runtime") or args.baseline_runtime)
            # Uniqueness against the full panel subject union (capable or
            # not). Spec §3.11: one measurement for every row in the seats
            # table; panel seats already use the full union via seat_metrics.
            panel_subjects = ledger.panel_subjects(metrics)
            baseline_metrics = ledger.seat_metrics(
                [baseline_row], baseline_verdict_map,
                {"baseline": baseline_seat},
                others_subjects=panel_subjects)
            if mode == "verifiable":
                # Wilson on recall (carried / key_total). Spec §3.10: beat is
                # the CI overlap verdict; judgment mode reports neither.
                panel_acc = ledger.accuracy(
                    seat_rows, panel_verdicts, key_loci)
                base_acc = ledger.accuracy(
                    [baseline_row], baseline_verdict_map, key_loci)
                panel_ci = ledger.wilson_interval(
                    panel_acc["carried"], panel_acc["key_total"])
                base_ci = ledger.wilson_interval(
                    base_acc["carried"], base_acc["key_total"])
                baseline_comparison = ledger.wilson_verdict(panel_ci, base_ci)
                if baseline_comparison == "pending":
                    # A pending verdict is where the operator stops. The key
                    # length that would decide it is arithmetic, so say it.
                    baseline_resolves_at = ledger.key_size_for_separation(
                        panel_acc["recall"], base_acc["recall"])

    # Pass the pre-run digest; do not hand answer_key so build_ledger cannot
    # reload a file that may have been rewritten after workers returned.
    record = build_ledger(
        run_id=os.path.basename(os.path.normpath(args.dest)), mode=mode,
        seat_rows=seat_rows, verdicts=panel_verdicts, seats=seats_by_id,
        holes=dead, answer_key=None, baseline_row=baseline_row,
        pairs=pairs, metrics=metrics,
        key_loci=key_loci, answer_key_sha256=answer_key_digest,
        baseline_metrics=baseline_metrics, environments=environments,
    )
    # Keep the baseline's verdicts in the ledger under a separate key so the
    # comparison is auditable without polluting the panel's verdict map.
    if baseline_row is not None:
        baseline_id = baseline_row.get("seat")
        record["baseline_verdicts"] = {
            f"{sid}|{i}": {"verdict": v.verdict, "root": v.root,
                           "rev": v.checked_at_rev,
                           "detail": v.detail, "ms": v.ms}
            for (sid, i), v in all_verdicts.items()
            if sid == baseline_id
        }
        if baseline_comparison is not None:
            record["baseline_comparison"] = baseline_comparison
        if baseline_resolves_at is not None:
            record["baseline_resolves_at"] = baseline_resolves_at
    # run() creates dest; a test that stubs run does not. Ensure it before the
    # ledger write so a hole still leaves a ledger behind.
    _ensure_dest_dir(args.dest)
    _atomic_write(os.path.join(args.dest, "ledger.json"),
                  json.dumps(record, ensure_ascii=False, indent=1,
                             default=str))
    print()
    print(ledger.render(
        record["run"], mode, seat_rows, panel_verdicts, metrics, pairs, dead,
        baseline=baseline_row, baseline_metrics=baseline_metrics,
        accuracy=record["accuracy"],
        baseline_comparison=baseline_comparison,
        environment=environments,
        baseline_resolves_at=baseline_resolves_at,
    ))

    if dead:
        print(f"[seats] holes: {', '.join(dead)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

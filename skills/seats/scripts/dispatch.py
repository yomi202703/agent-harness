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
import os
import sys

import catalog
import codex
import grok
import opus
import plan

# Default concurrency. SEATS_PARALLEL is resolved at run time (not import
# time) so a bad value cannot make the module unimportable.
DEFAULT_PARALLEL = 6
PARALLEL_CAP = 64

# Every assertion field, flat. Not a five-way union: codex's strict_schema
# walks only `properties` and `items`, never oneOf/anyOf, and strict form makes
# every declared property required -- so a heterogeneous union does not reach
# the wire at all (measured, scripts/probe_v2.py probe a). Flattening moves the
# per-type field requirements to the verifier, where a wrong field costs one
# malformed row instead of taking the seat's other twenty-four findings down
# with it.
ASSERTION_FIELDS = (
    "type", "path", "line", "line_end", "text", "scope", "symbol", "pattern",
    "match", "relation", "value", "unit", "argv",
    "expect_exit", "expect_stream", "expect_contains",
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
                    "confidence": {"type": "integer"},
                    "kind": {"type": "string"},
                },
                "required": ["assertion", "significance", "confidence", "kind"],
            },
        },
        "looked_at": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["findings"],
}

CONFIDENCE_MIN = 1
CONFIDENCE_MAX = 5



def default_runner_for(seat):
    """Return the launcher for seat.runtime; unknown runtimes raise."""
    if seat.runtime == "opus":
        return opus.run_opus_worker
    if seat.runtime == "grok":
        return grok.run_grok_worker
    if seat.runtime == "codex":
        return codex.run_codex_worker
    raise ValueError(
        f"seat {seat.id}: unknown runtime {seat.runtime!r} "
        f"(one of grok, opus, codex)"
    )


def parse_substitutions(pairs):
    """Parse ["grok=codex", ...] into {"grok": "codex"}.

    Both sides must be known runtimes, and a runtime may be substituted only
    once: a chain (grok=codex, codex=opus) would depend on iteration order,
    which is not a thing a run should silently pick.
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
    actually ran. A row saying `runtime: grok` for work a different vendor did
    is worse than no record: the whole reason the refuter is pinned off-vendor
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


def base_seat_id(instance_id):
    """The catalogue id behind an instance id: 'refuter#1' -> 'refuter'."""
    return instance_id.split("#", 1)[0]


def _atomic_write(path, text):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def _audit_fields(res=None):
    """Copy cost_usd, session_id, invocations from a launcher result.

    getattr with defaults so a launcher that does not set them never becomes a
    hole. Present on holes as well as successes so a finished run directory
    can answer what a seat cost and which session it used.
    """
    return {
        "cost_usd": getattr(res, "cost_usd", None),
        "session_id": getattr(res, "session_id", None),
        "invocations": getattr(res, "invocations", None),
        "tokens": getattr(res, "tokens", None),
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
    are non-empty strings, confidence is an integer in 1..5, and assertion is
    present and is either null or an object with no keys outside
    ASSERTION_FIELDS.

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
        if "confidence" not in item:
            return f"findings[{index}]: missing field 'confidence'"
        conf = item["confidence"]
        # bool is a subclass of int; reject it so True is not confidence 1.
        if isinstance(conf, bool) or not isinstance(conf, int):
            return (
                f"findings[{index}]: field 'confidence' must be an "
                f"integer, got {type(conf).__name__}"
            )
        if not CONFIDENCE_MIN <= conf <= CONFIDENCE_MAX:
            return (
                f"findings[{index}]: field 'confidence' must be "
                f"{CONFIDENCE_MIN}..{CONFIDENCE_MAX}, got {conf}"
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
    """Accept (seat, brief) or (seat, brief, cwd); return the three-tuple."""
    if len(item) == 2:
        seat, brief = item
        return seat, brief, None
    if len(item) == 3:
        seat, brief, cwd = item
        return seat, brief, cwd
    raise ValueError(
        f"seat_briefs item must be (seat, brief) or (seat, brief, cwd), "
        f"got length {len(item)}"
    )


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

    def job(index, seat, brief, cwd):
        def go():
            # Instance id is unique even when the catalogue id repeats in a
            # panel or bake-off. Same ordinal _dest uses for the filename, so
            # refuter#1 and 01-refuter.json name the same seat instance.
            instance_id = f"{seat.id}#{index}"
            path = _dest(dest_dir, seat.id, index)
            try:
                launcher = runner_for(seat)
                res = launcher(
                    brief, FINDINGS_SCHEMA, f"seats:{seat.id}",
                    tools=list(seat.tools), cwd=cwd,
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
    return spec


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(
            "Run chosen seats in parallel; exit non-zero if any seat is a hole."
        ),
    )
    ap.add_argument("--briefs", required=True,
                    help="JSON file: [{\"seat\": id, \"brief\": text}, ...]")
    ap.add_argument("--dest", required=True, help="directory for per-seat JSON")
    ap.add_argument("--cwd", default=".", help="path tested for a git worktree")
    ap.add_argument(
        "--substitute-runtime", action="append", metavar="FROM=TO",
        help=(
            "run every seat pinned to FROM on TO instead (e.g. grok=codex "
            "while grok is suspended). Repeatable. Each moved seat is printed "
            "and its file records the runtime that actually ran."
        ),
    )
    args = ap.parse_args(argv)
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
    seats, moved = apply_substitutions(seats, subs)
    try:
        chosen = plan.validate(
            picks, seats, plan.is_git_repo(args.cwd), cwds=cwds,
        )
    except plan.PlanError as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    # Reported after the picks are known, and only for seats that will run:
    # the substitution is applied to the whole catalogue, so announcing every
    # moved entry would bury the handful this run actually uses.
    running = {seat.id for seat in chosen}
    for seat_id, src, dst in moved:
        if seat_id in running:
            print(f"[seats] substituted {seat_id}: {src} -> {dst}", flush=True)
    seat_briefs = []
    for seat, row, cwd in zip(chosen, spec, cwds):
        if cwd is not None:
            seat_briefs.append((seat, row["brief"], cwd))
        else:
            seat_briefs.append((seat, row["brief"]))
    rows = run(seat_briefs, args.dest)
    dead = [r["seat"] for r in rows if not r["ok"]]
    if dead:
        print(f"[seats] holes: {', '.join(dead)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

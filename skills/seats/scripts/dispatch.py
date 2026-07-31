#!/usr/bin/env python3
"""Run the chosen seats in parallel and persist one file per seat.

This module holds no rules about which seats may run: limits and permissions
are plan.py's; which seat exists is catalog.py's. Here the judgments are that
a seat is routed to the launcher its runtime names, that a success must carry
a findings payload, and that a dead seat is written down as dead.

A dead seat is a hole, never a retry and never an empty findings list. Both
substitutions make a seat that never ran look like a seat that looked and
found nothing, which is the exact reading the owner is trying to avoid.

main exits non-zero when any seat is a hole: a hole is a defect in the run
that the operator must look at, and the whole skill exists to stop a hole
reading as a clean result.
"""

import argparse
import concurrent.futures as cf
import json
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))),
    "arena", "scripts",
))

import catalog  # noqa: E402
import opus  # noqa: E402
import plan  # noqa: E402
from worker import run_worker  # noqa: E402

# Default concurrency. SEATS_PARALLEL is resolved at run time (not import
# time) so a bad value cannot make the module unimportable.
DEFAULT_PARALLEL = 6
PARALLEL_CAP = 64
MAX_PARALLEL = DEFAULT_PARALLEL

# Every seat returns this shape. `findings: []` is a first-class answer and
# must stay cheap to give: a seat that cannot say "nothing here" invents
# something instead. Only top-level required keys are enforced here; there is
# no JSON Schema validator in the standard library.
FINDINGS_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "claim": {"type": "string"},
                    "evidence": {"type": "string"},
                    "confidence": {"type": "integer"},
                    "kind": {"type": "string"},
                },
                "required": ["claim", "evidence", "confidence", "kind"],
            },
        },
        "looked_at": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["findings"],
}


def default_runner_for(seat):
    """Return the launcher for seat.runtime; unknown runtimes raise."""
    if seat.runtime == "opus":
        return opus.run_opus_worker
    if seat.runtime == "grok":
        return run_worker
    raise ValueError(
        f"seat {seat.id}: unknown runtime {seat.runtime!r} "
        f"(one of grok, opus)"
    )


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
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def _dead_row(seat, path, error, written=False):
    return {
        "seat": seat.id,
        "runtime": seat.runtime,
        "permission": seat.permission,
        "ok": False,
        "error": error,
        "payload": None,
        "path": path,
        "written": written,
    }


def _write_row(path, row):
    _atomic_write(path, json.dumps(row, ensure_ascii=False, indent=1))


def _payload_findings_error(payload):
    """Return an error string if payload is not a findings object, else None."""
    if payload is None:
        return "success payload is None (required key 'findings' missing)"
    if not isinstance(payload, dict):
        return (
            f"success payload is {type(payload).__name__}, "
            f"not an object carrying 'findings'"
        )
    if "findings" not in payload:
        return "success payload lacks required key 'findings'"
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


def run(seat_briefs, dest_dir, runner_for=None):
    """Dispatch every (seat, brief) pair and return one row per seat.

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

    def job(index, seat, brief):
        def go():
            path = _dest(dest_dir, seat.id, index)
            try:
                launcher = runner_for(seat)
                res = launcher(brief, FINDINGS_SCHEMA, f"seats:{seat.id}")
                if res.ok:
                    floor = _payload_findings_error(res.payload)
                    if floor is not None:
                        row = _dead_row(seat, path, floor)
                    else:
                        row = {
                            "seat": seat.id,
                            "runtime": seat.runtime,
                            "permission": seat.permission,
                            "ok": True,
                            "error": res.error,
                            "payload": res.payload,
                            "path": path,
                            "written": False,
                        }
                else:
                    row = {
                        "seat": seat.id,
                        "runtime": seat.runtime,
                        "permission": seat.permission,
                        "ok": False,
                        "error": res.error,
                        "payload": None,
                        "path": path,
                        "written": False,
                    }
                _try_persist(path, row)
            except Exception as exc:
                row = _dead_row(seat, path, f"{type(exc).__name__}: {exc}")
                _try_persist(path, row)
            except SystemExit as exc:
                # A nested sys.exit is a bug in one worker, not a reason to
                # lose every other seat. KeyboardInterrupt is not caught here
                # on purpose: a person pressing Ctrl-C means stop everything.
                # Do not "clean" this into a single except BaseException.
                row = _dead_row(
                    seat, path, f"SystemExit: {exc.code!r}",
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

    jobs = [job(i, seat, brief)
            for i, (seat, brief) in enumerate(seat_briefs)]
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
    """Load and validate the briefs JSON file. Raises ValueError on bad shape."""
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
    args = ap.parse_args(argv)
    try:
        spec = _load_briefs(args.briefs)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"briefs error: {exc}", file=sys.stderr)
        return 1
    picks = [row["seat"] for row in spec]
    try:
        seats = catalog.load()
    except (OSError, ValueError) as exc:
        print(f"catalogue error: {exc}", file=sys.stderr)
        return 1
    try:
        chosen = plan.validate(picks, seats, plan.is_git_repo(args.cwd))
    except plan.PlanError as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    rows = run(list(zip(chosen, [row["brief"] for row in spec])), args.dest)
    dead = [r["seat"] for r in rows if not r["ok"]]
    if dead:
        print(f"[seats] holes: {', '.join(dead)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run the chosen seats in parallel and persist one file per seat.

This module holds no rules. Limits and permissions are plan.py's; which seat
exists is catalog.py's. Here the only judgments are that a seat is routed to
the launcher its runtime names, and that a dead seat is written down as dead.

A dead seat is a hole, never a retry and never an empty findings list. Both
substitutions make a seat that never ran look like a seat that looked and
found nothing, which is the exact reading the owner is trying to avoid.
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

MAX_PARALLEL = int(os.environ.get("SEATS_PARALLEL", "6"))

# Every seat returns this shape. `findings: []` is a first-class answer and
# must stay cheap to give: a seat that cannot say "nothing here" invents
# something instead.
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
    return opus.run_opus_worker if seat.runtime == "opus" else run_worker


def _dest(dest_dir, seat_id, ordinal):
    name = f"{ordinal:02d}-{seat_id}.json"
    return os.path.join(dest_dir, name)


def _atomic_write(path, text):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def _dead_row(seat, path, error):
    return {
        "seat": seat.id,
        "runtime": seat.runtime,
        "permission": seat.permission,
        "ok": False,
        "error": error,
        "payload": None,
        "path": path,
    }


def _write_row(path, row):
    _atomic_write(path, json.dumps(row, ensure_ascii=False, indent=1))


def run(seat_briefs, dest_dir, runner_for=None):
    """Dispatch every (seat, brief) pair and return one row per seat.

    Unexpected exceptions stay inside the seat that raised them: a hole is
    recorded for that seat and the other seats keep their rows. Using
    submit/as_completed (not map) is what keeps one dead seat from taking the
    panel with it.
    """
    runner_for = runner_for or default_runner_for
    os.makedirs(dest_dir, exist_ok=True)

    def job(index, seat, brief):
        def go():
            path = _dest(dest_dir, seat.id, index)
            try:
                launcher = runner_for(seat)
                res = launcher(brief, FINDINGS_SCHEMA, f"seats:{seat.id}")
                row = {
                    "seat": seat.id,
                    "runtime": seat.runtime,
                    "permission": seat.permission,
                    "ok": bool(res.ok),
                    "error": res.error,
                    "payload": res.payload if res.ok else None,
                    "path": path,
                }
                _write_row(path, row)
            except Exception as exc:
                row = _dead_row(seat, path, f"{type(exc).__name__}: {exc}")
                try:
                    _write_row(path, row)
                except Exception:
                    pass
            mark = "ok  " if row["ok"] else "FAIL"
            tail = "" if row["ok"] else f" :: {str(row['error'])[:140]}"
            print(f"[seats] {mark} {seat.id}{tail}", flush=True)
            return index, row
        return go

    jobs = [job(i, seat, brief)
            for i, (seat, brief) in enumerate(seat_briefs)]
    rows = {}
    with cf.ThreadPoolExecutor(max_workers=MAX_PARALLEL) as ex:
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--briefs", required=True,
                    help="JSON file: [{\"seat\": id, \"brief\": text}, ...]")
    ap.add_argument("--dest", required=True, help="directory for per-seat JSON")
    ap.add_argument("--cwd", default=".", help="path tested for a git worktree")
    args = ap.parse_args(argv)
    with open(args.briefs, encoding="utf-8") as handle:
        spec = json.load(handle)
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

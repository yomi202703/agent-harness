"""Walk one window end to end: acquire, merge, close, audit.

The main loop issues windows and decides admission; this script is what it uses
to execute one. Keeping the sequence here rather than in a transcript is what
makes a run resumable: everything it needs is on disk when it stops.

Retries live here rather than in worker.py, and they are visible rather than
silent. worker.py refuses to retry on purpose, so that a failed worker can never
read as a worker that found nothing. A flaky CLI is a different problem from a
worker that failed, so this script may re-launch a surface, but every attempt is
recorded in the window's own surface record and a surface that never succeeded
still makes the window partial.

Usage:
    python3 run_window.py --ledger <dir> --generation 1 --window 2026-07 \\
        [--date-complete] [--attempts 3] [--surfaces git,x,paper] [--dry-run]
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from acquire import acquire  # noqa: E402
from audit import audit  # noqa: E402
from ledger import Ledger  # noqa: E402
from merge import merge_sightings  # noqa: E402
from window import close_window, open_window  # noqa: E402

SURFACES_DOC = HERE.parent / "reference" / "surfaces.md"


def surface_instructions(surface):
    """Return one surface's section body from reference/surfaces.md."""
    text = SURFACES_DOC.read_text(encoding="utf-8")
    marker = f"\n## {surface}\n"
    if marker not in text:
        raise ValueError(f"surface {surface!r} has no section in {SURFACES_DOC}")
    body = text.split(marker, 1)[1]
    return body.split("\n## ", 1)[0].strip()


def acquire_surface(led, generation, window, surface, attempts):
    """Acquire one surface, re-launching a failed worker up to `attempts` times.

    Returns (result, attempt_log). The log goes into the window record so a
    reader can tell a surface that worked first time from one that took three
    goes, and from one that never worked at all.
    """
    if attempts < 1:
        raise ValueError(f"attempts must be at least 1, got {attempts}")
    log = []
    result = None
    instructions = surface_instructions(surface)
    for attempt in range(1, attempts + 1):
        result = acquire(led, generation, window, surface, instructions)
        log.append({"attempt": attempt, "state": result["state"],
                    "error": result["error"], "accepted": len(result["accepted"]),
                    "rejected": len(result["rejected"])})
        if result["state"] == "complete":
            return result, log
    if result is None:
        raise RuntimeError("attempts loop did not run, which cannot happen")
    return result, log


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--generation", type=int, default=1)
    parser.add_argument("--window", required=True)
    parser.add_argument("--date-complete", action="store_true",
                        help="set when the window's calendar month has ended")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--surfaces", default="git,x,paper")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the plan and exit without launching a worker")
    args = parser.parse_args(argv)

    if not re.fullmatch(r"\d{4}-\d{2}", args.window):
        parser.error(f"window must be YYYY-MM, got {args.window!r}")
    surfaces = [s.strip() for s in args.surfaces.split(",") if s.strip()]

    if args.dry_run:
        print(json.dumps({"ledger": args.ledger, "generation": args.generation,
                          "window": args.window, "surfaces": surfaces,
                          "date_complete": args.date_complete,
                          "attempts": args.attempts}, indent=2))
        return 0

    led = Ledger(args.ledger)
    open_window(led, args.generation, args.window, args.date_complete)

    surface_records = {}
    accepted = []
    failed = []
    for surface in surfaces:
        result, log = acquire_surface(led, args.generation, args.window, surface,
                                      args.attempts)
        surface_records[surface] = {
            "queries": result["queries"], "hits": result["hits"],
            "capped": result["capped"], "attempts": log,
        }
        print(f"[{surface}] {result['state']} "
              f"accepted={len(result['accepted'])} "
              f"rejected={len(result['rejected'])} "
              f"attempts={len(log)}", flush=True)
        if result["state"] != "complete":
            failed.append(surface)
            continue
        accepted.extend(result["accepted"])

    if failed:
        close_window(led, args.generation, args.window, "partial", surface_records,
                     None, None,
                     note=f"surfaces that never completed: {', '.join(failed)}")
        print(f"WINDOW {args.window}: partial ({', '.join(failed)} failed)")
        return 1

    merged = merge_sightings(led, args.generation, args.window, accepted)
    new_mechanisms = len(merged["new_mechanisms"])
    new_contradictions = len(merged["new_contradictions"])
    close_window(led, args.generation, args.window, "complete", surface_records,
                 new_mechanisms, new_contradictions)
    print(f"WINDOW {args.window}: complete "
          f"sightings={len(accepted)} new_mechanisms={new_mechanisms} "
          f"attached={len(merged['attached'])} "
          f"new_contradictions={new_contradictions}")

    verdict, findings = audit(led)
    for finding in findings:
        print(f"  audit: {finding}")
    print(f"AUDIT: {verdict}")
    return 0 if verdict == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

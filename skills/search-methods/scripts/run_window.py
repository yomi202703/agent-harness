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

A re-walk of a partial window resumes rather than restarts: a surface whose last
attempt in the folded prior window record is complete is not re-acquired. Its
query counts are carried forward and its already-stored sightings are recovered
from the ledger by generation, window and surface. Surfaces whose last attempt
was anything else are acquired again. --restart forces a full re-acquire and
will duplicate sightings for surfaces that already completed.

Usage:
    python3 run_window.py --ledger <dir> --generation 1 --window 2026-07 \\
        [--date-complete] [--attempts 3] [--surfaces git,x,paper] \\
        [--restart] [--dry-run]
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
from window import close_window, open_window, window_id  # noqa: E402

SURFACES_DOC = HERE.parent / "reference" / "surfaces.md"


def surface_instructions(surface):
    """Return one surface's section body from reference/surfaces.md."""
    text = SURFACES_DOC.read_text(encoding="utf-8")
    marker = f"\n## {surface}\n"
    if marker not in text:
        raise ValueError(f"surface {surface!r} has no section in {SURFACES_DOC}")
    body = text.split(marker, 1)[1]
    return body.split("\n## ", 1)[0].strip()


def _log_entry_empty(entry):
    """True when a per-attempt log entry is a complete empty observation.

    Log stores accepted/rejected as counts, not lists. Missing hits (records
    written before commit 6598e1c) is treated as not-a-positive-count: the
    conservative reading so such a surface is re-acquired rather than reused.
    """
    if entry.get("state") != "complete":
        return False
    if _positive_hits(entry.get("hits")):
        return False
    return entry.get("accepted", 0) == 0 and entry.get("rejected", 0) == 0


def last_attempt_complete(surface_entry):
    """True only when the surface's last attempt is a reusable complete.

    Earlier attempts do not count: a later failure means the surface is not done.
    Missing or empty attempts means not complete.

    An uncorroborated empty observation must not be reused. Demotion to failed
    still leaves the attempt log's state as complete (what the worker said), so
    state alone would launder a partial empty into a complete window on re-walk.
    A surface is complete only when the last attempt is complete and either it
    was not an empty observation, or the surface entry carries
    empty_corroborated True.

    accepted and rejected must both be non-bool ints (production always stores
    counts). Any other type is malformed: re-acquire rather than reuse. That
    check lives here, not in _log_entry_empty, so emptiness stays "is this an
    empty observation" and this function stays "may this be reused".
    """
    if not isinstance(surface_entry, dict):
        return False
    attempts = surface_entry.get("attempts")
    if not isinstance(attempts, list) or not attempts:
        return False
    last = attempts[-1]
    if not isinstance(last, dict):
        return False
    if last.get("state") != "complete":
        return False
    accepted = last.get("accepted")
    rejected = last.get("rejected")
    # bool is a subclass of int; True must not count as accepted=1.
    if not (isinstance(accepted, int) and not isinstance(accepted, bool)
            and isinstance(rejected, int) and not isinstance(rejected, bool)):
        return False
    if _log_entry_empty(last):
        return surface_entry.get("empty_corroborated") is True
    return True


def recover_sightings(led, generation, window, surface):
    """Sightings already stored for this generation, window and surface."""
    out = []
    for rec in led.latest("sighting"):
        if (rec.get("generation") == generation
                and rec.get("window") == window
                and rec.get("surface") == surface):
            out.append(rec)
    return out


def prior_window_record(led, generation, window):
    """Folded prior closed window for this generation and window, or None.

    Must be read before open_window, which appends an open revision with empty
    surfaces and would hide the prior record from latest(). Surfaces and
    date_complete both come from this record for the same reason.
    """
    wid = window_id(generation, window)
    prior = next((r for r in led.latest("window") if r["id"] == wid), None)
    if prior is None:
        return None
    if prior.get("state") not in ("complete", "partial", "failed"):
        return None
    return prior


def prior_window_surfaces(led, generation, window):
    """Folded prior closed window surfaces for this generation and window.

    Must be read before open_window (see prior_window_record).
    """
    prior = prior_window_record(led, generation, window)
    if prior is None:
        return {}
    surfaces = prior.get("surfaces")
    if not isinstance(surfaces, dict):
        return {}
    return surfaces


def _positive_hits(hits):
    """True only for a real positive int hit count.

    bool is a subclass of int in Python; True must not count as hits=1.
    """
    return isinstance(hits, int) and not isinstance(hits, bool) and hits > 0


def _sum_spend(entries):
    """Total the spend across attempt or surface records.

    None and 0.0 stay different all the way up. `cost_usd` is None when nothing
    in the set reported a cost, so a run whose CLI never printed one reads as
    unmeasured rather than free; it is a number as soon as any one entry carried
    one, and the entries that did not are then simply not added. `invocations`
    counts what was actually launched, so a window with a cost of None and a
    positive invocation count is the signal that the figures are missing rather
    than that nothing ran.
    """
    cost = None
    invocations = 0
    for entry in entries or ():
        spend = (entry or {}).get("spend") or {}
        one = spend.get("cost_usd")
        if isinstance(one, bool):
            one = None
        if isinstance(one, (int, float)):
            cost = float(one) if cost is None else cost + float(one)
        count = spend.get("invocations")
        if isinstance(count, int) and not isinstance(count, bool):
            invocations += count
    return {"cost_usd": cost, "invocations": invocations}


def _contradicts_empty(hits):
    """True when prior hits evidence must block claiming the surface empty.

    Asymmetry is intentional. Claiming a CURRENT attempt saw something
    (corroboration / _positive_hits) stays strict: only a non-bool int greater
    than zero counts, so a window is not closed on a float or string claim.
    Refusing to call a surface empty is permissive: anything that plausibly
    reads as a positive count (non-bool int or float > 0, or a str that parses
    as a number > 0) blocks. Under-reporting missed work is worse than
    over-reporting incomplete work.
    """
    if isinstance(hits, bool):
        return False
    if isinstance(hits, (int, float)):
        return hits > 0
    if isinstance(hits, str):
        try:
            return float(hits) > 0
        except ValueError:
            return False
    return False


def _is_empty_observation(result):
    """Complete attempt that observed nothing at all.

    Queries were reported (the lower gate already failed empty-query workers),
    but hits is not a positive int and both accepted and rejected are empty.
    If the worker returned rows, those rows are substance: hits may be wrong,
    but re-running would duplicate sightings already written to the ledger.
    """
    if result.get("state") != "complete":
        return False
    if _positive_hits(result.get("hits")):
        return False
    accepted = result.get("accepted") or []
    rejected = result.get("rejected") or []
    return len(accepted) == 0 and len(rejected) == 0


def acquire_surface(led, generation, window, surface, attempts, acquire_fn=None,
                    prior_surface_entry=None):
    """Acquire one surface, re-launching a failed worker up to `attempts` times.

    Returns (result, attempt_log). The log goes into the window record so a
    reader can tell a surface that worked first time from one that took three
    goes, and from one that never worked at all.

    Emptiness is corroborated, not asserted once. A single complete attempt with
    zero hits and no rows is indistinguishable from a worker that observed
    nothing (measured: 2026-07 x surface closed complete on 0 hits after 4
    broad queries while a second walk of the same month found 157 hits). The
    burden of proof is on "this surface-month is empty".

    One failed attempt is a dissent: the panel did not reach the unanimity that
    empty requires, so the surface is not closed. A genuinely empty
    surface-month still completes after `attempts` agreeing empty reports, and
    therefore still feeds the saturation dry streak - the strongest objection
    to a blanket ban on zero-hit completion. With --attempts 1 an empty surface
    can never be corroborated and always leaves the window partial; that is
    intended.

    prior_surface_entry is the folded prior closed surface record for this
    surface, or None. main must compute it from prior_window_surfaces before
    open_window: open appends an open revision with empty surfaces that would
    hide the prior record from latest(). Default None keeps callers and tests
    that do not pass it working.
    """
    if attempts < 1:
        raise ValueError(f"attempts must be at least 1, got {attempts}")
    acquire_fn = acquire_fn or acquire
    log = []
    result = None
    instructions = surface_instructions(surface)
    for attempt in range(1, attempts + 1):
        result = acquire_fn(led, generation, window, surface, instructions)
        # resumes defaults to 0 for acquire mocks and pre-change records that
        # omit the key; a missing key must not raise.
        log.append({"attempt": attempt, "state": result["state"],
                    "error": result["error"], "accepted": len(result["accepted"]),
                    "rejected": len(result["rejected"]),
                    "hits": result["hits"],
                    "resumes": result.get("resumes", 0),
                    "spend": result.get("spend")})
        if result["state"] == "complete" and not _is_empty_observation(result):
            return result, log
        # Empty observation or failed: record and continue. Re-running an empty
        # attempt is safe - it wrote no rows, so it cannot duplicate sightings.
    if result is None:
        raise RuntimeError("attempts loop did not run, which cannot happen")

    all_empty = all(_log_entry_empty(e) for e in log)
    empty_n = sum(1 for e in log if _log_entry_empty(e))
    if all_empty and empty_n >= 2:
        # Corroboration among re-runs of the same worker cannot see a tool that
        # is systematically empty. When the ledger already contradicts emptiness
        # for this generation/window/surface, prefer partial over a wrong close.
        if recover_sightings(led, generation, window, surface):
            out = dict(result)
            out["state"] = "failed"
            out["error"] = "empty contradicted by prior walk"
            return out, log
        # prior_surface_entry is passed in because main must read it before
        # open_window; open appends an empty open revision that would hide the
        # prior closed record from latest(). acquire_surface cannot re-read it.
        # Permissive read: float/string positive counts still contradict empty.
        if prior_surface_entry is not None and _contradicts_empty(
                prior_surface_entry.get("hits")):
            out = dict(result)
            out["state"] = "failed"
            out["error"] = "empty contradicted by prior walk"
            return out, log
        out = dict(result)
        out["empty_corroborated"] = True
        return out, log
    # Uncorroborated empty must not close the surface. Returning the last
    # complete-empty payload as-is would reintroduce the defect (window
    # complete on a single zero-hit reading). Mark failed so main closes
    # partial; the attempt log still shows each worker's reported state.
    if _is_empty_observation(result):
        out = dict(result)
        out["state"] = "failed"
        if not out.get("error"):
            out["error"] = "empty observation not corroborated"
        return out, log
    return result, log


def main(argv=None, acquire_fn=None, merge_fn=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--generation", type=int, default=1)
    parser.add_argument("--window", required=True)
    parser.add_argument("--date-complete", action="store_true",
                        help="set when the window's calendar month has ended")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--surfaces", default="git,x,paper")
    parser.add_argument(
        "--restart", action="store_true",
        help="re-acquire every surface even if a prior complete attempt exists; "
             "will duplicate sightings for surfaces that already completed",
    )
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
                          "attempts": args.attempts,
                          "restart": args.restart}, indent=2))
        return 0

    acquire_fn = acquire_fn or acquire
    merge_fn = merge_fn or merge_sightings

    led = Ledger(args.ledger)
    # Capture prior closed surfaces and date_complete before open rewrites the
    # folded record. Reuse is only sound when the period the window covers has
    # not changed; a date_complete flip (partial month -> full month, or the
    # reverse) voids every surface reuse.
    prior_surfaces = {}
    if not args.restart:
        prior = prior_window_record(led, args.generation, args.window)
        if prior is not None:
            prior_map = prior.get("surfaces")
            prior_surfaces = prior_map if isinstance(prior_map, dict) else {}
            prior_dc = prior.get("date_complete")
            if isinstance(prior_dc, bool) and prior_dc != args.date_complete:
                print(
                    f"date_complete changed ({prior_dc!r} -> "
                    f"{args.date_complete!r}): re-acquire every surface",
                    flush=True,
                )
                prior_surfaces = {}

    open_window(led, args.generation, args.window, args.date_complete)

    surface_records = {}
    accepted = []
    failed = []
    # Any exception between open and the final close must leave a partial window
    # with the surface records gathered so far. An open window is the resume
    # authority with no record of what happened (measured: trailing open
    # revisions in a pilot window.jsonl after a raise in the surface loop).
    # Re-raise so the operator still sees the traceback and the exit code stays
    # non-zero. Merge/close behaviour is unchanged: same partial note shape.
    try:
        for surface in surfaces:
            prior_entry = prior_surfaces.get(surface)
            if prior_entry is not None and last_attempt_complete(prior_entry):
                recovered = recover_sightings(
                    led, args.generation, args.window, surface)
                # Corroborated empty must not carry forward when the ledger now
                # holds sightings for this generation/window/surface. Normal
                # complete reuse recovering rows is unchanged (that is resume).
                if (prior_entry.get("empty_corroborated") is True
                        and recovered):
                    print(
                        f"[{surface}] re-acquire: empty_corroborated "
                        f"contradicted by sightings={len(recovered)}",
                        flush=True,
                    )
                else:
                    surface_records[surface] = {
                        "queries": prior_entry.get("queries", []),
                        "hits": prior_entry.get("hits", 0),
                        "capped": prior_entry.get("capped", False),
                        "attempts": prior_entry.get("attempts", []),
                        "reused": True,
                        # Reuse costs nothing this walk. The prior walk's spend
                        # stays on the prior window record; copying it forward
                        # would double-count it across a re-walk.
                        "spend": {"cost_usd": 0.0, "invocations": 0,
                                  "session_id": None},
                    }
                    if prior_entry.get("empty_corroborated"):
                        surface_records[surface]["empty_corroborated"] = True
                    print(f"[{surface}] reused sightings={len(recovered)}",
                          flush=True)
                    accepted.extend(recovered)
                    continue

            result, log = acquire_surface(
                led, args.generation, args.window, surface, args.attempts,
                acquire_fn=acquire_fn, prior_surface_entry=prior_entry)
            surface_records[surface] = {
                "queries": result["queries"], "hits": result["hits"],
                "capped": result["capped"], "attempts": log,
                # Every attempt is billed, not only the one that succeeded, so
                # the surface's spend is summed over the whole log.
                "spend": _sum_spend(log),
            }
            if result.get("empty_corroborated"):
                surface_records[surface]["empty_corroborated"] = True
            print(f"[{surface}] {result['state']} "
                  f"accepted={len(result['accepted'])} "
                  f"rejected={len(result['rejected'])} "
                  f"attempts={len(log)}", flush=True)
            if result["state"] != "complete":
                failed.append(surface)
                continue
            accepted.extend(result["accepted"])

        if failed:
            close_window(led, args.generation, args.window, "partial",
                         surface_records, None, None,
                         note=f"surfaces that never completed: "
                              f"{', '.join(failed)}")
            print(f"WINDOW {args.window}: partial "
                  f"({', '.join(failed)} failed)")
            return 1

        merged = merge_fn(led, args.generation, args.window, accepted)
        new_mechanisms = len(merged["new_mechanisms"])
        new_contradictions = len(merged["new_contradictions"])
        close_window(led, args.generation, args.window, "complete",
                     surface_records, new_mechanisms, new_contradictions)
    except Exception as exc:
        close_window(led, args.generation, args.window, "partial",
                     surface_records, None, None,
                     note=f"{type(exc).__name__}: {exc}")
        raise

    print(f"WINDOW {args.window}: complete "
          f"sightings={len(accepted)} new_mechanisms={new_mechanisms} "
          f"attached={len(merged['attached'])} "
          f"new_contradictions={new_contradictions}")
    spend = _sum_spend(surface_records.values())
    cost = spend["cost_usd"]
    # "unmeasured" is printed, not silently rendered as 0.00, so an operator
    # reading the line can tell a free window from one whose CLI reported no
    # cost at all.
    shown = "unmeasured" if cost is None else f"${cost:.4f}"
    print(f"WINDOW {args.window}: spend {shown} over "
          f"{spend['invocations']} invocation(s)")

    verdict, findings = audit(led)
    for finding in findings:
        print(f"  audit: {finding}")
    print(f"AUDIT: {verdict}")
    return 0 if verdict == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

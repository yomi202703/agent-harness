#!/usr/bin/env python3
"""Measure skill context and delegation traces without contacting herdr.

Times are milliseconds. Percentiles use linear interpolation between sorted
observations (rank (n - 1) * p). Output is one JSON object, at most 1024 bytes
including its newline; removed entries are signalled by truncated=true.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import _common as C

CAP = 1024


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = (len(ordered) - 1) * p / 100
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (rank - lo)


def stats(values: list[float]) -> dict:
    return {"n": len(values), "total": round(sum(values), 3),
            "p50": round(percentile(values, 50), 3),
            "p95": round(percentile(values, 95), 3),
            "max": round(max(values, default=0), 3)}


def skill() -> dict:
    root = Path(__file__).resolve().parent.parent
    files = [root / "SKILL.md", *sorted((root / "reference").glob("*.md"))]
    sizes = {str(p.relative_to(root)): {"bytes": p.stat().st_size, "est": p.stat().st_size / 4}
             for p in files}
    return {"files": sizes, "invocation": sizes["SKILL.md"], "token_count": "est=bytes/4"}


def read_trace(directory: Path) -> list[dict]:
    try:
        with (directory / "trace.jsonl").open(encoding="utf-8") as fh:
            records = []
            for line in fh:
                try:
                    item = json.loads(line)
                except ValueError:
                    continue  # A partial last line is possible during append.
                if isinstance(item, dict):
                    records.append(item)
            return records
    except OSError:
        return []


def aggregate(runs: list[list[dict]], distributions: bool = False) -> dict:
    stdout, verbs, stages = {}, {}, {}
    retries = {}
    reprompts = missing = 0
    for records in runs:
        run_stdout = {}
        for row in records:
            event = row.get("event")
            script = row.get("script", "unknown")
            if event in {"emit_result", "emit_error"}:
                run_stdout[script] = run_stdout.get(script, 0) + row.get("stdout_bytes", 0)
            elif event == "herdr":
                verb = row.get("verb", "unknown")
                values = verbs.setdefault(verb, {"count": 0, "total_ms": 0})
                values["count"] += 1
                values["total_ms"] += row.get("duration_ms", 0)
                missing += row.get("error_code") == "agent_name_not_found"
            elif event == "retry":
                code = row.get("error_code", "unknown")
                retries[code] = retries.get(code, 0) + 1
            if event == "reprompt":
                reprompts += 1
            if "duration_ms" in row and event not in {"herdr", "sleep"}:
                stages.setdefault(f"{script}.{event}", []).append(row["duration_ms"])
        for script, size in run_stdout.items():
            stdout.setdefault(script, []).append(size)
    for value in verbs.values():
        value["total_ms"] = round(value["total_ms"], 3)
    return {"n": len(runs), "stdout_bytes": {k: stats(v) if distributions else sum(v) for k, v in stdout.items()},
            "herdr": verbs,
            "stages_ms": {k: stats(v) if distributions else {"n": len(v), "total": round(sum(v), 3)}
                          for k, v in stages.items()},
            "retries": retries, "reprompts": reprompts, "agent_name_not_found": missing}


def bounded_json(obj: dict) -> bytes:
    """Drop entries from the largest collection until the whole line fits."""
    obj = json.loads(json.dumps(obj))

    def encode():
        return (json.dumps(obj, separators=(",", ":"), ensure_ascii=True) + "\n").encode("utf-8")

    while len(encode()) > CAP:
        obj["truncated"] = True
        candidates = []

        def visit(value):
            if isinstance(value, (dict, list)) and value:
                # Keep top-level metric names and counters while pruning details.
                if value is not obj:
                    candidates.append(value)
                for child in value.values() if isinstance(value, dict) else value:
                    visit(child)

        visit(obj)
        if not candidates:
            # Also handles arbitrarily long scalar values at the top level.
            key = max((k for k in obj if k != "truncated"), key=lambda k: len(json.dumps(obj[k])))
            del obj[key]
            continue
        largest = max(candidates, key=lambda v: len(json.dumps(v)))
        drop = max(1, len(largest) // 2)
        if isinstance(largest, list):
            del largest[-drop:]
        else:
            for _ in range(drop):
                largest.pop(next(reversed(largest)))
    return encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("skill")
    one = subs.add_parser("run")
    one.add_argument("--run", required=True, type=Path)
    many = subs.add_parser("runs")
    many.add_argument("--root", type=Path, default=Path(C.runs_root()))
    many.add_argument("--since", type=dt.datetime.fromisoformat)
    args = parser.parse_args()
    if args.command == "skill":
        result = skill()
    elif args.command == "run":
        result = aggregate([read_trace(args.run)])
    else:
        runs = []
        for path in sorted(args.root.glob("*/trace.jsonl")):
            rows = read_trace(path.parent)
            if not rows:
                continue
            if args.since:
                since = args.since.replace(tzinfo=dt.timezone.utc) if args.since.tzinfo is None else args.since
                times = []
                for row in rows:
                    try:
                        stamp = dt.datetime.fromisoformat(row["t"])
                        times.append(stamp.replace(tzinfo=dt.timezone.utc) if stamp.tzinfo is None else stamp)
                    except (KeyError, ValueError, TypeError):
                        pass
                if not times or min(times) < since:
                    continue
            runs.append(rows)
        result = aggregate(runs, distributions=True)
    import sys
    sys.stdout.buffer.write(bounded_json(result))


if __name__ == "__main__":
    main()

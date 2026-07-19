#!/usr/bin/env python3
"""Session-start lag sensor ── surfaces stale radar traces. stdlib only.

The sense half of the deposit/sense/decay convention (docs/traces.md) for the
stocktake sweep marker (~/.claude/stocktake-lib/last-sweep.json, deposited by
`inventory.py mark`). A deposit older than its threshold earns one reminder
line on stdout, which the session-start hook surfaces as context; fresh
deposits print nothing. Always exits 0: a broken sensor must never block a
session.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

THRESHOLD_DAYS = 7


def age_days(datestr: str) -> int | None:
    try:
        then = datetime.strptime(datestr, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - then).days


def stocktake_status() -> str | None:
    path = os.path.expanduser("~/.claude/stocktake-lib/last-sweep.json")
    if not os.path.exists(path):
        return "stocktake has never run; run /stocktake for the first inventory sweep."
    try:
        with open(path) as f:
            trace = json.load(f)
    except (OSError, ValueError):
        return None
    days = age_days(str(trace.get("date", "")))
    threshold = trace.get("ttl_days", THRESHOLD_DAYS)
    if days is not None and days > threshold:
        return (
            f"stocktake sweep is {days} days stale "
            f"(threshold {threshold}d); run /stocktake."
        )
    return None


def main() -> int:
    for check in (stocktake_status,):
        try:
            message = check()
        except Exception:
            continue
        if message:
            print(f"lag-sense: {message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

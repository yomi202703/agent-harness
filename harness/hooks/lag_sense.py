#!/usr/bin/env python3
"""Session-start lag sensor ── surfaces stale radar traces. stdlib only.

The sense half of the deposit/sense/decay convention (docs/traces.md) for two
deposits: the graft radar log (~/.claude/graft-lib/radar/log.jsonl, deposited
by graft runs) and the stocktake sweep marker
(~/.claude/stocktake-lib/last-sweep.json, deposited by `inventory.py mark`).
A deposit older than its threshold earns one reminder line on stdout, which
the session-start hook surfaces as context; fresh deposits print nothing.
Always exits 0: a broken sensor must never block a session.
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


def graft_status() -> str | None:
    path = os.path.expanduser("~/.claude/graft-lib/radar/log.jsonl")
    if not os.path.exists(path):
        return "graft radar has no log yet; run /graft to start the radar."
    newest = ""
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            dates = [entry.get("logged", "")] + list(entry.get("reobserved", []))
            newest = max([newest] + dates)
    days = age_days(newest) if newest else None
    if days is not None and days > THRESHOLD_DAYS:
        return (
            f"graft radar is {days} days stale "
            f"(threshold {THRESHOLD_DAYS}d); run /graft."
        )
    return None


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
    for check in (graft_status, stocktake_status):
        try:
            message = check()
        except Exception:
            continue
        if message:
            print(f"lag-sense: {message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

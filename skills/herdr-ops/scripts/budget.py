#!/usr/bin/env python3
"""Refuse another worker when the run ledger says the budget is spent.

Reads the ledger spawn.py writes. Exit 0 while `len(created) < --max-panes`
and `now - started_at < --max-wall-s`. A missing ledger counts as an empty run.
This script never stops a worker; herdr has no `agent.stop`.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402

VERB = "budget"
DEFAULT_MAX_PANES = 6
DEFAULT_MAX_WALL_S = 900


def evaluate(created_file: str, max_panes: int, max_wall_s: float, now: _dt.datetime | None = None) -> tuple[bool, dict]:
    """Return (within_budget, result_dict). Shared with spawn.py."""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    ledger = C.load_ledger(created_file)
    if ledger is None:
        return True, {"created": 0, "elapsed_s": 0.0, "ledger": "absent"}
    created = len(ledger.get("created", []))
    try:
        elapsed = (now - C.parse_iso(ledger["started_at"])).total_seconds()
    except (KeyError, ValueError):
        elapsed = 0.0
    result = {"created": created, "elapsed_s": round(elapsed, 3), "ledger": "present"}
    return created < max_panes and elapsed < max_wall_s, result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="budget.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--created-file", required=True)
    parser.add_argument("--max-panes", type=int, default=DEFAULT_MAX_PANES)
    parser.add_argument("--max-wall-s", type=float, default=DEFAULT_MAX_WALL_S)
    args = parser.parse_args(argv)
    C.require_herdr_env()
    ok, result = evaluate(args.created_file, args.max_panes, args.max_wall_s)
    if not ok:
        C.emit_error(
            VERB,
            "budget_exceeded",
            f"created={result['created']} (max {args.max_panes}), elapsed_s={result['elapsed_s']} (max {args.max_wall_s})",
        )
    C.emit_result(VERB, result)


if __name__ == "__main__":
    main()

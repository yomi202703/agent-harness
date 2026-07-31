#!/usr/bin/env python3
"""veins roster campaign runner (Phase 0 scaffold and later phases).

Phase 0: `init` creates a campaign run directory under
~/.claude/veins-lib/campaign/<run_id>/ with fixed constants, a read-only
status snapshot from veins.db, and initial state.json.

Later tasks grow this CLI: phase1-prep, apply-wave, inject, expand, run, report.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import campaign_lib  # local: skills/veins/campaign_lib.py
import db  # local: skills/veins/db.py


def cmd_init(args) -> int:
    """Create campaign run dir: constants.json, snapshot.json, state.json.

    Snapshot is read-only against the live db (no status mutations).
    """
    run_id = args.run_id or time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    root = campaign_lib.init_run_dir(run_id)
    conn = db.connect()
    db.init_db(conn)
    try:
        snap = campaign_lib.snapshot_status_ids(conn)
    finally:
        conn.close()
    campaign_lib.write_json(
        os.path.join(root, "snapshot.json"),
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "counts": {k: len(v) for k, v in snap.items()},
            "ids": snap,
        },
    )
    campaign_lib.write_json(
        os.path.join(root, "state.json"),
        {
            "run_id": run_id,
            "phase": "phase1",
            "wave": 0,
            "auditions_p2": 0,
            "stop_reason": None,
            "dry_flags": [],
            "phase1_done": False,
            "inject_done": False,
        },
    )
    print(root)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="veins roster campaign runner")
    sub = ap.add_subparsers(dest="command", required=True)

    init_ap = sub.add_parser(
        "init",
        help="Phase 0 scaffold: campaign dir, constants, status snapshot, state",
    )
    init_ap.add_argument(
        "--run-id",
        default=None,
        help="campaign run id (default: UTC timestamp YYYYMMDDTHHMMSSZ)",
    )

    args = ap.parse_args()

    if args.command == "init":
        return cmd_init(args)
    ap.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())

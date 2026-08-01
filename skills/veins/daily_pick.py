#!/usr/bin/env python3
"""daily_pick.py -- deterministic N-video daily pick from channel_quality.core.

Reads core-tier channels, ranks uningested / unshown videos, writes:
  <lib>/daily/YYYY-MM-DD.json
  <lib>/daily/YYYY-MM-DD.md
  <lib>/daily/watermark.json  (video_id -> shown_at ISO)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db
from quality_lib import (
    DAILY_N_DEFAULT,
    format_pick_why,
    load_watermark,
    rank_daily_candidates,
    render_daily_md,
    save_watermark,
)

DEFAULT_LIB = os.path.expanduser("~/.claude/veins-lib")


def _ingested_video_ids(conn) -> set[str]:
    return {
        row["video_id"]
        for row in conn.execute("SELECT video_id FROM ingests")
        if row["video_id"]
    }


def _core_candidates(conn) -> tuple[list[dict], int]:
    """Build candidate rows from core-tier channels. Returns (rows, pool_size)."""
    core_ids = db.channel_ids_with_tier(conn, "core")
    rows: list[dict] = []
    for cid in core_ids:
        ch = db.get_channel(conn, cid)
        if ch is None:
            continue
        d = dict(ch)
        latest = d.get("latest_video_id") or None
        rep = d.get("representative_video_id") or None
        if latest:
            video_id, source = latest, "latest"
        elif rep:
            video_id, source = rep, "representative"
        else:
            continue
        rows.append(
            {
                "channel_id": cid,
                "name": d.get("name"),
                "handle": d.get("handle"),
                "video_id": video_id,
                "source": source,
                "latest_upload_date": d.get("latest_upload_date"),
                "title": d.get("representative_title") if source == "representative" else None,
            }
        )
    return rows, len(core_ids)


def run_daily_pick(
    *,
    n: int = DAILY_N_DEFAULT,
    pick_date: str | None = None,
    lib_dir: str | Path = DEFAULT_LIB,
    db_path: str | None = None,
) -> Path:
    """Rank core candidates and write daily artifacts. Returns path to .md."""
    lib = Path(lib_dir)
    daily_dir = lib / "daily"
    daily_dir.mkdir(parents=True, exist_ok=True)

    day = pick_date or date.today().isoformat()
    conn = db.connect(db_path) if db_path else db.connect(str(lib / "veins.db"))
    db.init_db(conn)
    try:
        candidates, core_pool_size = _core_candidates(conn)
        ingested = _ingested_video_ids(conn)
    finally:
        conn.close()

    wm_path = daily_dir / "watermark.json"
    watermark = load_watermark(wm_path)
    wm_ids = set(watermark.keys())

    picks = rank_daily_candidates(
        candidates, n=n, watermark=wm_ids, ingested=ingested,
    )
    now = datetime.now(timezone.utc).isoformat()
    for i, p in enumerate(picks, 1):
        p["pick_rank"] = i
        p["pick_why"] = format_pick_why(p)
        watermark[p["video_id"]] = now

    payload = {
        "date": day,
        "n": n,
        "core_pool_size": core_pool_size,
        "picks": picks,
    }
    json_path = daily_dir / f"{day}.json"
    md_path = daily_dir / f"{day}.md"
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(
        render_daily_md(day, picks, core_pool_size=core_pool_size),
        encoding="utf-8",
    )
    save_watermark(wm_path, watermark)
    return md_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pick ≤N uningested videos from core-tier channels for today"
    )
    ap.add_argument(
        "--n",
        type=int,
        default=DAILY_N_DEFAULT,
        help=f"max videos to pick (default {DAILY_N_DEFAULT})",
    )
    ap.add_argument(
        "--date",
        dest="pick_date",
        default=None,
        help="artifact date YYYY-MM-DD (default: today local)",
    )
    ap.add_argument(
        "--lib",
        dest="lib_dir",
        default=DEFAULT_LIB,
        help=f"veins-lib directory (default: {DEFAULT_LIB})",
    )
    ap.add_argument(
        "--db",
        dest="db_path",
        default=None,
        help="optional path to veins.db (default: <lib>/veins.db)",
    )
    args = ap.parse_args(argv)
    md_path = run_daily_pick(
        n=args.n,
        pick_date=args.pick_date,
        lib_dir=args.lib_dir,
        db_path=args.db_path,
    )
    print(md_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

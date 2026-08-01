# skills/veins/quality_apply.py
"""Single writer: judge verdicts JSON -> channel_quality (never channels.status)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import db
from quality_lib import map_tier


def normalize_verdict(item: dict) -> dict:
    """Fill defaults and compute tier from origin/density/has_transcript.

    origin and mechanism_density are strip()+lower() so SQLite CHECK never
    fails on capitalized judge output (e.g. "Primary").
    """
    has_tx = bool(item.get("has_transcript", True))
    origin = str(item.get("origin") or "unclear").strip().lower() or "unclear"
    dens = str(item.get("mechanism_density") or "low").strip().lower() or "low"
    tier = map_tier(origin, dens, has_transcript=has_tx)
    return {
        **item,
        "origin": origin,
        "mechanism_density": dens,
        "tier": tier,
        "has_transcript": has_tx,
    }


def apply_quality_verdicts(
    path: str | Path,
    *,
    judge_model: str = "unknown",
    db_path: str | None = None,
) -> dict:
    """Read verdicts JSON array, upsert channel_quality rows. Does not touch status.

    Returns counts {core, watch, noise, errors}.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("verdicts must be a JSON array")
    conn = db.connect(db_path) if db_path else db.connect()
    db.init_db(conn)
    counts = {"core": 0, "watch": 0, "noise": 0, "errors": 0}
    now = datetime.now(timezone.utc).isoformat()
    try:
        for raw in data:
            try:
                v = normalize_verdict(raw)
                cid = v["channel_id"]
                db.upsert_channel_quality(
                    conn,
                    cid,
                    tier=v["tier"],
                    origin=v["origin"],
                    origin_why=v.get("origin_why") or "",
                    mechanism_density=v["mechanism_density"],
                    evidence_video_id=v.get("evidence_video_id"),
                    judged_at=now,
                    judge_model=judge_model,
                    raw_json=json.dumps(raw, ensure_ascii=False),
                )
                counts[v["tier"]] += 1
            except Exception:
                counts["errors"] += 1
        conn.commit()
    finally:
        conn.close()
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Apply quality judge verdicts into channel_quality (single writer)"
    )
    ap.add_argument("path", help="path to verdicts JSON array")
    ap.add_argument(
        "--judge-model",
        default="unknown",
        help="judge model name stored on each row",
    )
    ap.add_argument(
        "--db",
        dest="db_path",
        default=None,
        help="optional path to veins.db (default: db.DB_PATH)",
    )
    args = ap.parse_args(argv)
    stats = apply_quality_verdicts(
        args.path, judge_model=args.judge_model, db_path=args.db_path
    )
    print(json.dumps(stats, ensure_ascii=False))
    return 0 if stats["errors"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

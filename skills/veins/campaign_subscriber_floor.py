#!/usr/bin/env python3
"""Campaign prefilter: drop candidates below a YouTube subscriber floor.

This is NOT the transcript rubric and does NOT feed popularity into judges.
It is a campaign inventory cut (same role as x-pulse's followers>=5000 on X):
small / noise channels from S3 enumerate should not burn transcript cost.

  python3 campaign_subscriber_floor.py --min-subscribers 5000 --workers 10

Below floor  → status=rejected, why=subscribers_below_floor:<n>
Unknown subs → left as candidate (or --reject-unknown)
Already has popularity_display → reuse, no network
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db
from fetch_channel_meta import (  # type: ignore
    extract_popularity,
    fetch_channel_about,
)

# Soft politeness between about-page fetches per worker.
ABOUT_DELAY_SEC = 0.5


def parse_subscriber_count(text: str | None) -> int | None:
    """Parse YouTube subscriberCountText into an int.

    Handles: "1,234 subscribers", "12.5K subscribers", "1.2M subscribers",
    "登録者 1.23万人", plain digits. Returns None if unparseable.
    """
    if not text:
        return None
    s = str(text).strip()
    if not s:
        return None

    # Japanese 万 / 億
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*億", s)
    if m:
        return int(float(m.group(1)) * 100_000_000)
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*万", s)
    if m:
        return int(float(m.group(1)) * 10_000)

    # Latin K/M/B
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([KkMmBb])\b", s)
    if m:
        n = float(m.group(1))
        suf = m.group(2).upper()
        mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[suf]
        return int(n * mult)

    # Digits with commas
    m = re.search(r"([0-9][0-9,]*)", s)
    if m:
        try:
            return int(m.group(1).replace(",", ""))
        except ValueError:
            return None
    return None


def subs_from_popularity_display(raw: str | None) -> int | None:
    if not raw:
        return None
    try:
        obj = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, TypeError):
        return parse_subscriber_count(str(raw))
    if isinstance(obj, dict):
        return parse_subscriber_count(obj.get("subscribers"))
    return parse_subscriber_count(str(obj))


def fetch_subs(channel_id: str) -> tuple[int | None, str | None]:
    """Return (subs_int_or_None, raw_text_or_None)."""
    about = fetch_channel_about(channel_id)
    time.sleep(ABOUT_DELAY_SEC)
    if about is None:
        return None, None
    pop = extract_popularity(about)
    if not pop or not pop.get("subscribers"):
        return None, None
    raw = pop["subscribers"]
    return parse_subscriber_count(raw), str(raw)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Reject campaign candidates below a subscriber floor",
    )
    ap.add_argument(
        "--min-subscribers", type=int, default=5000,
        help="floor (default 5000; mirrors x-pulse followers floor on X)",
    )
    ap.add_argument(
        "--status", default="candidate",
        help="status to filter (default candidate)",
    )
    ap.add_argument(
        "--workers", type=int, default=8,
        help="parallel about-page fetches (default 8)",
    )
    ap.add_argument(
        "--limit", type=int, default=None,
        help="process at most N channels (smoke)",
    )
    ap.add_argument(
        "--reject-unknown", action="store_true",
        help="reject when subscriber count cannot be read (default: leave)",
    )
    ap.add_argument(
        "--dry-run", action="store_true",
        help="report only; do not write status changes",
    )
    args = ap.parse_args(argv)

    floor = int(args.min_subscribers)
    workers = max(1, int(args.workers))

    conn = db.connect()
    db.init_db(conn)
    rows = db.channels_with_status(conn, args.status)
    items = []
    for cid, row in rows.items():
        r = dict(row)
        items.append((cid, r.get("name") or cid, r.get("popularity_display")))
    if args.limit is not None:
        items = items[: int(args.limit)]
    print(
        f"floor={floor} status={args.status} channels={len(items)} "
        f"workers={workers} dry_run={args.dry_run}",
        flush=True,
    )

    # Phase A: reuse existing popularity_display
    need_fetch: list[tuple[str, str]] = []
    known: list[tuple[str, str, int | None, str | None]] = []
    for cid, name, pop in items:
        subs = subs_from_popularity_display(pop)
        if subs is not None or (pop and subs is None and not args.reject_unknown):
            # have display but unparseable counts as unknown unless we re-fetch
            if subs is not None:
                known.append((cid, name, subs, None))
            else:
                need_fetch.append((cid, name))
        else:
            need_fetch.append((cid, name))

    print(
        f"reuse popularity_display: {len(known)}  need_fetch: {len(need_fetch)}",
        flush=True,
    )

    fetched: list[tuple[str, str, int | None, str | None]] = []

    def _one(pair: tuple[str, str]) -> tuple[str, str, int | None, str | None]:
        cid, name = pair
        try:
            subs, raw = fetch_subs(cid)
            return cid, name, subs, raw
        except Exception as e:
            print(f"WARN: {cid} fetch failed: {e}", flush=True)
            return cid, name, None, None

    if need_fetch:
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_one, p) for p in need_fetch]
            for fut in as_completed(futs):
                cid, name, subs, raw = fut.result()
                fetched.append((cid, name, subs, raw))
                done += 1
                if done % 25 == 0 or done == len(need_fetch):
                    print(f"fetched {done}/{len(need_fetch)}", flush=True)

    # Write popularity_display for newly fetched (even dry-run skip writes except we need it for resume)
    today = date.today().isoformat()
    n_below = n_keep = n_unknown = n_meta = 0
    reject_ids: list[tuple[str, int]] = []

    all_rows = known + fetched
    for cid, name, subs, raw in all_rows:
        if raw and not args.dry_run:
            try:
                pop_obj = {"subscribers": raw, "as_of": today}
                # merge if existing
                row = db.get_channel(conn, cid)
                prev = dict(row).get("popularity_display") if row else None
                if prev:
                    try:
                        prev_o = json.loads(prev)
                        if isinstance(prev_o, dict):
                            prev_o.update(pop_obj)
                            pop_obj = prev_o
                    except (json.JSONDecodeError, TypeError):
                        pass
                db.update_channel_metadata(
                    conn, cid,
                    popularity_display=json.dumps(pop_obj, ensure_ascii=False),
                )
                n_meta += 1
            except Exception as e:
                print(f"WARN: meta write {cid}: {e}", flush=True)

        if subs is None:
            n_unknown += 1
            if args.reject_unknown:
                reject_ids.append((cid, -1))
            continue
        if subs < floor:
            n_below += 1
            reject_ids.append((cid, subs))
        else:
            n_keep += 1

    if not args.dry_run:
        conn.commit()

    # Apply rejects via set_status (preserves name/handle/rep video; do not
    # upsert_channel which full-replaces and would NULL those columns).
    n_rejected = 0
    if not args.dry_run:
        from datetime import date as _date
        today = _date.today().isoformat()
        for cid, subs in reject_ids:
            st = db.get_status(conn, cid)
            if st != args.status:
                continue
            if subs < 0:
                why = "subscribers_unknown_floor"
            else:
                why = f"subscribers_below_floor:{subs}<{floor}"
            db.set_status(conn, cid, "rejected", decided_date=today, why=why)
            n_rejected += 1
        conn.commit()

    conn.close()
    print(
        f"\nresult: keep>={floor}: {n_keep}  below: {n_below}  "
        f"unknown: {n_unknown}  rejected_written: {n_rejected}  "
        f"meta_updated: {n_meta}  dry_run={args.dry_run}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

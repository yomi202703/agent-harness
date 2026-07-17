#!/usr/bin/env python3
"""
migrate_to_db.py -- one-shot, idempotent migration from the JSON ledgers
(roster.json / rejected.json / hold.json / candidates.json / visited.json)
and the wiki summary headers into ~/.claude/veins-lib/veins.db.

JSON stays the source of truth and is never modified by this script -- it
only reads. Every run DROPs and recreates the three tables, so re-running
after a JSON edit reproduces a db that matches the JSON exactly (idempotent
by construction, not by INSERT OR REPLACE alone).

Usage: python3 migrate_to_db.py

stdlib sqlite3 only. Does not import from skills/graft, does not touch
veins.py / audition.py / digest.py / the wiki / the JSON ledgers.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local: skills/veins/db.py

VEINS_DIR = os.path.expanduser("~/.claude/veins-lib")
WIKI_DIR = os.path.expanduser("~/.claude/veins-lib/wiki")
SUMMARIES_DIR = os.path.join(WIKI_DIR, "wiki", "summaries")
SOURCES_DIR = os.path.join(WIKI_DIR, "sources")

# A YouTube channel id is "UC" + 22 base64url-ish chars. Summary headers
# sometimes trail the id with a human-readable name in parens, e.g.
# "UC_x5XG1OV2P6uZZ5FSM9Ttw (Google for Developers)" -- this pulls out just
# the id.
CHANNEL_ID_RE = re.compile(r"UC[A-Za-z0-9_-]{22}")

HEADER_VIDEO_ID_RE = re.compile(r"^-\s*video id:\s*(.+)$")
HEADER_CHANNEL_RE = re.compile(r"^-\s*channel:\s*(.+)$")
HEADER_DATE_RE = re.compile(r"^-\s*date ingested:\s*(.+)$")


def warn(msg: str) -> None:
    print(f"WARN: {msg}", file=sys.stderr)


def load_json(name: str):
    path = os.path.join(VEINS_DIR, name)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def reset_schema(conn) -> None:
    """DROP + CREATE so a re-run reproduces the db from JSON exactly."""
    conn.executescript(
        "DROP TABLE IF EXISTS channels;\n"
        "DROP TABLE IF EXISTS ingests;\n"
        "DROP TABLE IF EXISTS visited;\n"
    )
    conn.commit()
    db.init_db(conn)


def migrate_channels(conn) -> tuple[int, int, int, int]:
    roster = load_json("roster.json")
    rejected = load_json("rejected.json")
    hold = load_json("hold.json")
    candidates = load_json("candidates.json")

    for channel_id, entry in roster.items():
        db.upsert_channel(
            conn, channel_id,
            status="roster",
            name=entry.get("name"),
            handle=entry.get("handle"),
            first_seen=entry.get("first_seen"),
            why=entry.get("why"),
            re_observed=entry.get("re_observed"),
            representative_video_id=entry.get("representative_video_id"),
        )

    for channel_id, entry in rejected.items():
        db.upsert_channel(
            conn, channel_id,
            status="rejected",
            name=entry.get("name"),
            handle=entry.get("handle"),
            first_seen=entry.get("first_seen"),
            why=entry.get("reason"),  # rejected.json's "reason" -> channels.why
            re_observed=entry.get("re_observed"),
        )

    for channel_id, entry in hold.items():
        db.upsert_channel(
            conn, channel_id,
            status="hold",
            name=entry.get("name"),
            handle=entry.get("handle"),
            first_seen=entry.get("first_seen"),
            why=entry.get("why"),
            re_observed=entry.get("re_observed"),
            representative_video_id=entry.get("representative_video_id"),
        )

    for entry in candidates:
        channel_id = entry.get("channel_id")
        if not channel_id:
            warn(f"candidates.json entry missing channel_id, skipping: {entry!r}")
            continue
        db.upsert_channel(
            conn, channel_id,
            status="candidate",
            name=entry.get("name"),
            handle=entry.get("handle"),
            representative_video_id=entry.get("representative_video_id"),
            representative_title=entry.get("representative_title"),
            discovered_via_seed=entry.get("discovered_via_seed"),
        )

    conn.commit()
    return len(roster), len(rejected), len(hold), len(candidates)


def migrate_visited(conn) -> int:
    visited = load_json("visited.json")
    for video_id in visited:
        db.add_visited(conn, video_id)
    conn.commit()
    return len(visited)


def parse_summary(path: str):
    """Parse title (first '# ' heading), video id, channel id, ingested date
    out of a wiki/summaries/<slug>.md file. Returns a 4-tuple, any field
    None if it couldn't be found."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()

    title = None
    for line in lines:
        if line.startswith("# "):
            title = line[2:].strip()
            break

    video_id = None
    channel_id = None
    ingested_date = None
    for line in lines:
        m = HEADER_VIDEO_ID_RE.match(line)
        if m:
            video_id = m.group(1).strip()
            continue
        m = HEADER_CHANNEL_RE.match(line)
        if m:
            raw = m.group(1).strip()
            cm = CHANNEL_ID_RE.search(raw)
            channel_id = cm.group(0) if cm else (raw.split()[0] if raw else None)
            continue
        m = HEADER_DATE_RE.match(line)
        if m:
            ingested_date = m.group(1).strip()
            continue

    return title, video_id, channel_id, ingested_date


def migrate_ingests(conn) -> int:
    if not os.path.isdir(SUMMARIES_DIR):
        warn(f"summaries dir not found, skipping ingests backfill: {SUMMARIES_DIR}")
        return 0

    count = 0
    for fname in sorted(os.listdir(SUMMARIES_DIR)):
        if not fname.endswith(".md"):
            continue
        slug = fname[: -len(".md")]
        path = os.path.join(SUMMARIES_DIR, fname)

        title, video_id, channel_id, ingested_date = parse_summary(path)

        if not video_id:
            warn(f"{fname}: no 'video id:' header found, dropping (cannot key ingests row)")
            continue
        if not channel_id:
            warn(f"{fname}: no 'channel:' header found, channel_id left NULL")
        if not ingested_date:
            warn(f"{fname}: no 'date ingested:' header found, ingested_date left NULL")
        if not title:
            warn(f"{fname}: no '# ' heading found, title left NULL")

        source_path = os.path.join(SOURCES_DIR, f"{video_id}.md")
        transcript_chars = None
        if os.path.isfile(source_path):
            with open(source_path, encoding="utf-8") as f:
                transcript_chars = len(f.read())
        else:
            warn(f"{fname}: no matching sources/{video_id}.md, transcript_chars left NULL")

        db.add_ingest(
            conn, video_id,
            channel_id=channel_id,
            title=title,
            ingested_date=ingested_date,
            summary_slug=slug,
            transcript_chars=transcript_chars,
        )
        count += 1

    conn.commit()
    return count


def existing_channel_count(conn) -> int:
    """Number of rows already in the channels table, or 0 if the table does
    not exist yet (fresh db). Never raises."""
    try:
        return conn.execute("SELECT COUNT(*) FROM channels").fetchone()[0]
    except sqlite3.OperationalError:
        return 0


def main() -> None:
    ap = argparse.ArgumentParser(
        description="one-shot migration of the JSON ledgers + wiki into veins.db"
    )
    ap.add_argument(
        "--force", action="store_true",
        help="re-run against an already-populated db, DROPping and rebuilding "
             "channels/ingests/visited from JSON (reverts any live db-only state)",
    )
    args = ap.parse_args()

    conn = db.connect()
    try:
        # --- guard: refuse to clobber a live db after Phase 2 cutover -------
        # Post-cutover the db is the source of truth and the JSON is a stale
        # backup; a blind re-run would DROP the live channels table and
        # rebuild it from stale JSON, reverting audition/crawl state. Require
        # --force to proceed against a populated db.
        n_existing = existing_channel_count(conn)
        if n_existing and not args.force:
            print(
                f"ERROR: db already populated ({n_existing} channel rows) -- refusing to "
                f"overwrite it from the (stale) JSON ledgers. The db is the source of "
                f"truth after Phase 2; JSON is backup. Re-run with --force only if you "
                f"deliberately want to rebuild the db from JSON.",
                file=sys.stderr,
            )
            sys.exit(1)

        reset_schema(conn)

        n_roster, n_rejected, n_hold, n_candidates = migrate_channels(conn)
        n_visited = migrate_visited(conn)
        n_ingests = migrate_ingests(conn)

        print(f"channels: roster={n_roster} rejected={n_rejected} hold={n_hold} candidates={n_candidates}")
        print(f"visited: {n_visited}")
        print(f"ingests: {n_ingests}")
        print(f"db: {db.DB_PATH}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
sync_ingests.py -- SM-P4 follow-loop helper: keep the ingests table current
against the wiki summary pages.

Deep opus ingests write markdown directly into
~/.claude/veins-lib/wiki/wiki/summaries/<slug>.md but do not touch
veins.db. This script scans those summary headers and upserts one `ingests`
row per summary (via db.add_ingest), so the follow-loop query in digest.py
(roster channels whose latest upload is not yet in `ingests`) stays accurate
after a new ingest lands. Idempotent: db.add_ingest's ON CONFLICT upsert
means re-running never creates duplicates.

Parsing mirrors migrate_to_db.py's parse_summary (same header format:
`- video id: ...` / `- channel: ...` / `- date ingested: ...`, first `# `
line as title) -- re-implemented here rather than imported so this script
has no dependency on migrate_to_db.py and migrate_to_db.py is never
modified, per the SM-P4-follow-loop task constraints.

Read/write to veins.db only. Never writes the wiki, never calls opus/video.py.
stdlib only.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local: skills/veins/db.py

WIKI_DIR = os.path.expanduser("~/.claude/veins-lib/wiki")
SUMMARIES_DIR = os.path.join(WIKI_DIR, "wiki", "summaries")
SOURCES_DIR = os.path.join(WIKI_DIR, "sources")

# Same shape as migrate_to_db.py's header parsing.
CHANNEL_ID_RE = re.compile(r"UC[A-Za-z0-9_-]{22}")
HEADER_VIDEO_ID_RE = re.compile(r"^-\s*video id:\s*(.+)$")
HEADER_CHANNEL_RE = re.compile(r"^-\s*channel:\s*(.+)$")
HEADER_DATE_RE = re.compile(r"^-\s*date ingested:\s*(.+)$")
HEADER_DEPTH_RE = re.compile(r"^-\s*depth:\s*(.+)$")

# Pyramid tiers a summary page may declare. A page without the header is a
# legacy deep ingest (every summary predating the pyramid was opus-deep).
VALID_DEPTHS = ("report", "deep")
DEFAULT_DEPTH = "deep"


def warn(msg: str) -> None:
    print(f"WARN: {msg}", file=sys.stderr)


def parse_summary(path: str):
    """Parse title (first '# ' heading), video id, channel id, ingested date
    and depth out of a wiki/summaries/<slug>.md file. Returns a 5-tuple;
    title/id/channel/date are None if not found, depth falls back to
    DEFAULT_DEPTH (legacy pages predate the header and were all opus-deep)."""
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
    depth = None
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
        m = HEADER_DEPTH_RE.match(line)
        if m:
            depth = m.group(1).strip().lower()
            continue

    if depth is None:
        depth = DEFAULT_DEPTH

    return title, video_id, channel_id, ingested_date, depth


def sync(conn) -> tuple[int, int]:
    """Upsert one ingests row per summary page. Returns (scanned, synced)."""
    if not os.path.isdir(SUMMARIES_DIR):
        warn(f"summaries dir not found, nothing to sync: {SUMMARIES_DIR}")
        return 0, 0

    scanned = 0
    synced = 0
    for fname in sorted(os.listdir(SUMMARIES_DIR)):
        if not fname.endswith(".md") or fname.startswith("."):
            continue
        slug = fname[: -len(".md")]
        path = os.path.join(SUMMARIES_DIR, fname)
        scanned += 1

        title, video_id, channel_id, ingested_date, depth = parse_summary(path)

        if not video_id:
            warn(f"{fname}: no 'video id:' header found, skipping (cannot key ingests row)")
            continue
        if depth not in VALID_DEPTHS:
            warn(f"{fname}: unknown depth {depth!r}, recording as-is")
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
            depth=depth,
        )
        synced += 1

    conn.commit()
    return scanned, synced


def main() -> None:
    conn = db.connect()
    db.init_db(conn)
    try:
        before = conn.execute("SELECT COUNT(*) FROM ingests").fetchone()[0]
        scanned, synced = sync(conn)
        after = conn.execute("SELECT COUNT(*) FROM ingests").fetchone()[0]
        added = after - before
        print(f"summaries scanned: {scanned}")
        print(f"ingests synced (upserted): {synced}")
        print(f"ingests rows added (new): {added}")
        print(f"ingests table total: {after}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

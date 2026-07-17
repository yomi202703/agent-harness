#!/usr/bin/env python3
"""
db.py -- shared SQLite access layer for veins channel/ingest/visited state.

Owns the schema (channels / ingests / visited), a connect/init helper, and
the small write helpers the one-shot migration (migrate_to_db.py) needs.
From Phase 2 onward this is also where veins.py / audition.py / digest.py
read and write state instead of the JSON ledgers.

stdlib sqlite3 only. Does not import from skills/graft.
"""
from __future__ import annotations

import json
import os
import sqlite3

DB_PATH = os.path.expanduser("~/.claude/veins-lib/veins.db")

VALID_STATUSES = ("candidate", "roster", "rejected", "hold")

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    channel_id               TEXT PRIMARY KEY,
    name                      TEXT,
    handle                    TEXT,
    status                    TEXT NOT NULL CHECK (status IN ('candidate','roster','rejected','hold')),
    first_seen                TEXT,
    decided_date               TEXT,
    why                        TEXT,
    re_observed                 TEXT,   -- JSON string (list), NULL if absent
    representative_video_id      TEXT,
    representative_title          TEXT,
    discovered_via_seed            TEXT,
    -- metadata columns: created now, populated in Phase 3. Popularity
    -- numbers (subscribers/views) belong ONLY in popularity_display and
    -- must never be read into an audition judge prompt.
    description                     TEXT,
    created_at                       TEXT,
    upload_cadence                    TEXT,
    latest_upload_date                 TEXT,
    latest_video_id                     TEXT,
    popularity_display                   TEXT
);

CREATE INDEX IF NOT EXISTS idx_channels_status ON channels(status);

CREATE TABLE IF NOT EXISTS ingests (
    video_id          TEXT PRIMARY KEY,
    channel_id        TEXT,
    title             TEXT,
    ingested_date     TEXT,
    summary_slug      TEXT,
    transcript_chars  INTEGER
);

CREATE INDEX IF NOT EXISTS idx_ingests_channel_id ON ingests(channel_id);

CREATE TABLE IF NOT EXISTS visited (
    video_id TEXT PRIMARY KEY
);
"""


def connect(db_path: str = DB_PATH) -> sqlite3.Connection:
    """Open a connection to veins.db in WAL mode. Does not create schema."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables/indices if they don't already exist. Idempotent."""
    conn.executescript(SCHEMA)
    conn.commit()


def _check_status(channel_id: str, status: str) -> None:
    if status not in VALID_STATUSES:
        raise ValueError(
            f"invalid status {status!r} for channel {channel_id!r}; "
            f"must be one of {VALID_STATUSES}"
        )


def upsert_channel(
    conn: sqlite3.Connection,
    channel_id: str,
    *,
    status: str,
    name=None,
    handle=None,
    first_seen=None,
    decided_date=None,
    why=None,
    re_observed=None,
    representative_video_id=None,
    representative_title=None,
    discovered_via_seed=None,
) -> None:
    """Insert or fully replace a channel row (identified by channel_id).

    re_observed is passed as a Python list/None and serialized to a JSON
    string here. Metadata columns (description, created_at, ...) are not
    settable through this helper -- they are Phase 3's concern and are left
    untouched (NULL on insert, preserved on update since they are omitted
    from the UPDATE SET clause below).
    """
    _check_status(channel_id, status)
    re_observed_json = (
        json.dumps(re_observed, ensure_ascii=False) if re_observed is not None else None
    )
    conn.execute(
        """
        INSERT INTO channels (
            channel_id, name, handle, status, first_seen, decided_date, why,
            re_observed, representative_video_id, representative_title,
            discovered_via_seed
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(channel_id) DO UPDATE SET
            name=excluded.name,
            handle=excluded.handle,
            status=excluded.status,
            first_seen=excluded.first_seen,
            decided_date=excluded.decided_date,
            why=excluded.why,
            re_observed=excluded.re_observed,
            representative_video_id=excluded.representative_video_id,
            representative_title=excluded.representative_title,
            discovered_via_seed=excluded.discovered_via_seed
        """,
        (
            channel_id, name, handle, status, first_seen, decided_date, why,
            re_observed_json, representative_video_id, representative_title,
            discovered_via_seed,
        ),
    )


def set_status(conn: sqlite3.Connection, channel_id: str, status: str, decided_date=None) -> None:
    """Update just the status (and optionally decided_date) of an existing channel."""
    _check_status(channel_id, status)
    conn.execute(
        "UPDATE channels SET status = ?, decided_date = COALESCE(?, decided_date) "
        "WHERE channel_id = ?",
        (status, decided_date, channel_id),
    )


def add_visited(conn: sqlite3.Connection, video_id: str) -> None:
    conn.execute("INSERT OR IGNORE INTO visited (video_id) VALUES (?)", (video_id,))


def add_ingest(
    conn: sqlite3.Connection,
    video_id: str,
    *,
    channel_id=None,
    title=None,
    ingested_date=None,
    summary_slug=None,
    transcript_chars=None,
) -> None:
    conn.execute(
        """
        INSERT INTO ingests (
            video_id, channel_id, title, ingested_date, summary_slug, transcript_chars
        ) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            channel_id=excluded.channel_id,
            title=excluded.title,
            ingested_date=excluded.ingested_date,
            summary_slug=excluded.summary_slug,
            transcript_chars=excluded.transcript_chars
        """,
        (video_id, channel_id, title, ingested_date, summary_slug, transcript_chars),
    )


# ---------------------------------------------------------------------------
# Phase 2 read/update accessors -- veins.py / audition.py / digest.py go
# through these instead of reading/writing the JSON ledgers. All SQL lives
# here so the three scripts stay free of inline queries.
# ---------------------------------------------------------------------------

def get_channel(conn: sqlite3.Connection, channel_id: str):
    """Return the full channels row (sqlite3.Row) for channel_id, or None."""
    return conn.execute(
        "SELECT * FROM channels WHERE channel_id = ?", (channel_id,)
    ).fetchone()


def get_status(conn: sqlite3.Connection, channel_id: str):
    """Return the status string for channel_id, or None if not present."""
    row = conn.execute(
        "SELECT status FROM channels WHERE channel_id = ?", (channel_id,)
    ).fetchone()
    return row["status"] if row else None


def channels_with_status(conn: sqlite3.Connection, status: str) -> dict:
    """Return {channel_id: sqlite3.Row} for every channel in `status`.

    Ordered by name then channel_id for stable, human-readable iteration
    (used by veins.py's roster hub set and digest's hold list)."""
    if status not in VALID_STATUSES:
        raise ValueError(f"invalid status {status!r}; must be one of {VALID_STATUSES}")
    rows = conn.execute(
        "SELECT * FROM channels WHERE status = ? ORDER BY name IS NULL, name, channel_id",
        (status,),
    ).fetchall()
    return {row["channel_id"]: row for row in rows}


def channel_ids_with_status(conn: sqlite3.Connection, status: str) -> set:
    """Return the set of channel_ids in `status` (fast membership tests)."""
    if status not in VALID_STATUSES:
        raise ValueError(f"invalid status {status!r}; must be one of {VALID_STATUSES}")
    return {
        row["channel_id"]
        for row in conn.execute(
            "SELECT channel_id FROM channels WHERE status = ?", (status,)
        )
    }


def status_counts(conn: sqlite3.Connection) -> dict:
    """Return {status: count} for all four statuses (0 for any absent)."""
    counts = {s: 0 for s in VALID_STATUSES}
    for row in conn.execute(
        "SELECT status, COUNT(*) AS n FROM channels GROUP BY status"
    ):
        counts[row["status"]] = row["n"]
    return counts


def visited_video_ids(conn: sqlite3.Connection) -> set:
    """Return the set of all visited video_ids (replaces visited.json)."""
    return {row["video_id"] for row in conn.execute("SELECT video_id FROM visited")}


def recent_ingests(conn: sqlite3.Connection, limit=None) -> list:
    """Return ingests rows newest-first (by ingested_date, then video_id for a
    stable tiebreak). `limit` caps the count; None returns all."""
    q = "SELECT * FROM ingests ORDER BY ingested_date DESC, video_id ASC"
    if limit is not None:
        q += " LIMIT ?"
        return conn.execute(q, (int(limit),)).fetchall()
    return conn.execute(q).fetchall()


_METADATA_COLUMNS = frozenset({
    "description", "created_at", "upload_cadence",
    "latest_upload_date", "latest_video_id", "popularity_display",
})


def update_channel_metadata(conn: sqlite3.Connection, channel_id: str, **cols) -> None:
    """Update a subset of the Phase 3 metadata-only columns on an existing
    channel row (description, created_at, upload_cadence,
    latest_upload_date, latest_video_id, popularity_display).

    Only those six columns are settable through this helper -- an unknown
    keyword raises ValueError immediately rather than silently doing
    nothing, so a typo (or an attempt to smuggle a non-metadata column, e.g.
    status, through here) never disappears silently. Popularity numbers
    (subscribers/views) belong ONLY in popularity_display; callers must not
    pass them into any other column -- this helper only enforces the column
    allowlist, not the semantic split, so callers still own that discipline.

    Columns not passed as keyword args are left untouched (no
    overwrite-with-NULL) -- this is an UPDATE ... SET of just the given
    columns, not a full-row replace like upsert_channel. No-op if `cols` is
    empty. Raises KeyError if channel_id is not already present, so a
    caller expecting to update an existing candidate/roster/hold/rejected
    row finds out immediately rather than silently no-op'ing."""
    unknown = set(cols) - _METADATA_COLUMNS
    if unknown:
        raise ValueError(
            f"update_channel_metadata: unknown column(s) {sorted(unknown)} for "
            f"channel {channel_id!r}; only {sorted(_METADATA_COLUMNS)} are "
            f"settable through this helper"
        )
    if not cols:
        return
    row = conn.execute(
        "SELECT 1 FROM channels WHERE channel_id = ?", (channel_id,)
    ).fetchone()
    if row is None:
        raise KeyError(f"update_channel_metadata: channel {channel_id!r} not present")
    set_clause = ", ".join(f"{col} = ?" for col in cols)
    values = list(cols.values()) + [channel_id]
    conn.execute(f"UPDATE channels SET {set_clause} WHERE channel_id = ?", values)


def roster_uningested_latest(conn: sqlite3.Connection) -> list:
    """Return roster channels whose latest_video_id is populated (Phase 3's
    uploads-feed check) but not yet present in ingests -- i.e. a trusted
    channel with a newest upload we have not deep-ingested. This is the
    follow-loop candidate set (SM-P4): surfacing only, main still selects
    which of these get deep-ingested at the select gate. Ordered by
    latest_upload_date descending (newest first), NULLs last."""
    return conn.execute(
        """
        SELECT * FROM channels
        WHERE status = 'roster'
          AND latest_video_id IS NOT NULL
          AND latest_video_id NOT IN (SELECT video_id FROM ingests)
        ORDER BY latest_upload_date IS NULL, latest_upload_date DESC, name
        """
    ).fetchall()


def append_re_observed(
    conn: sqlite3.Connection, channel_id: str, date_str: str, why, decided_date=None
) -> None:
    """Append {date, why} to a channel's re_observed JSON list, preserving
    first_seen and every other field. Mirrors audition.py's JSON dedup_merge
    re-observation branch. Updates decided_date when provided. Raises KeyError
    if the channel is not present (callers guarantee presence)."""
    row = conn.execute(
        "SELECT re_observed FROM channels WHERE channel_id = ?", (channel_id,)
    ).fetchone()
    if row is None:
        raise KeyError(f"append_re_observed: channel {channel_id!r} not present")
    existing = json.loads(row["re_observed"]) if row["re_observed"] else []
    if not isinstance(existing, list):
        existing = []
    existing.append({"date": date_str, "why": why})
    conn.execute(
        "UPDATE channels SET re_observed = ?, decided_date = COALESCE(?, decided_date) "
        "WHERE channel_id = ?",
        (json.dumps(existing, ensure_ascii=False), decided_date, channel_id),
    )

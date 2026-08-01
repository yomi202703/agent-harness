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

# screened-out: dropped by the cheap metadata screen (gate 1 judged from the
# description alone, before any transcript was fetched). Deliberately NOT
# 'rejected': a description is the author's marketing copy, which is far weaker
# evidence than a transcript, and reject is permanent. screened-out is the
# terminal-but-reopenable resting place for "not worth a transcript fetch",
# and `audition.py unreject` reopens it like any other decided status.
VALID_STATUSES = ("candidate", "roster", "rejected", "hold", "parked", "screened-out")

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    channel_id               TEXT PRIMARY KEY,
    name                      TEXT,
    handle                    TEXT,
    status                    TEXT NOT NULL CHECK (status IN ('candidate','roster','rejected','hold','parked','screened-out')),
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
    popularity_display                   TEXT,
    -- audition record columns: what the judge observed when it decided.
    -- These are the RECORD of a verdict, not material for one -- they are
    -- written by audition.py (upsert_channel), never by fetch_channel_meta.
    observed_format                       TEXT,
    novelty_note                           TEXT
);

CREATE INDEX IF NOT EXISTS idx_channels_status ON channels(status);

CREATE TABLE IF NOT EXISTS ingests (
    video_id          TEXT PRIMARY KEY,
    channel_id        TEXT,
    title             TEXT,
    ingested_date     TEXT,
    summary_slug      TEXT,
    transcript_chars  INTEGER,
    -- pyramid tier of the summary page: 'report' (sonnet retelling only,
    -- no entity/concept writes) or 'deep' (opus ingest that also compiled
    -- entity/concept pages). Legacy rows/pages without the header are 'deep'.
    depth             TEXT
);

CREATE INDEX IF NOT EXISTS idx_ingests_channel_id ON ingests(channel_id);

CREATE TABLE IF NOT EXISTS visited (
    video_id TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS channel_quality (
    channel_id          TEXT PRIMARY KEY,
    tier                TEXT NOT NULL CHECK (tier IN ('core','watch','noise')),
    origin              TEXT NOT NULL CHECK (origin IN ('primary','derivative','curation','unclear')),
    origin_why          TEXT,
    mechanism_density   TEXT NOT NULL CHECK (mechanism_density IN ('high','mid','low')),
    evidence_video_id   TEXT,
    judged_at           TEXT,
    judge_model         TEXT,
    raw_json            TEXT
);
CREATE INDEX IF NOT EXISTS idx_channel_quality_tier ON channel_quality(tier);
"""


def connect(db_path: str = DB_PATH) -> sqlite3.Connection:
    """Open a connection to veins.db in WAL mode. Does not create schema."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.row_factory = sqlite3.Row
    return conn


# Columns added to `channels` after the table first shipped. SCHEMA above
# already carries them for a fresh db; this list is what an EXISTING db gets
# ALTER'd up to, because CREATE TABLE IF NOT EXISTS is a no-op on a db whose
# channels table already exists and would otherwise leave it a column short.
# Append-only: {column_name: column_type}.
_ADDED_COLUMNS = {
    "channels": {
        "observed_format": "TEXT",
        "novelty_note": "TEXT",
    },
    "ingests": {
        "depth": "TEXT",
    },
}


def migrate_channels(conn: sqlite3.Connection) -> list:
    """Add any missing columns to existing tables. Idempotent.

    Reads each table's live column set via PRAGMA table_info and ALTER
    TABLE ... ADD COLUMN only for those absent, so a second run is a no-op
    rather than an error. Adding a column is non-destructive: existing rows
    get NULL. Returns the list of column names actually added (empty when up
    to date). (Name kept from when only `channels` grew columns; it now
    covers every table in _ADDED_COLUMNS.)
    """
    added = []
    for table, cols in _ADDED_COLUMNS.items():
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if not existing:
            continue  # table not created yet; SCHEMA will make it complete
        for col, col_type in cols.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
                added.append(col)
    return added


def migrate_status_constraint(conn: sqlite3.Connection) -> bool:
    """Rebuild `channels` when its CHECK constraint predates a status value
    (e.g. a db created before 'parked' existed). Idempotent: compares the
    live table DDL against VALID_STATUSES and does nothing when every value
    is already allowed.

    A CHECK constraint is baked into the table DDL, so unlike a missing
    column it cannot be ALTER'd in; the standard SQLite recipe is rename ->
    recreate -> copy -> drop. The index is dropped first because it would
    otherwise follow the renamed table and, holding the global index name,
    block SCHEMA from creating it on the new table (IF NOT EXISTS matches by
    name, not by owning table). Returns True when a rebuild happened."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='channels'"
    ).fetchone()
    if row is None or all(f"'{s}'" in row["sql"] for s in VALID_STATUSES):
        return False
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(channels)")]
    col_list = ", ".join(cols)
    conn.execute("DROP INDEX IF EXISTS idx_channels_status")
    conn.execute("ALTER TABLE channels RENAME TO channels_old")
    conn.executescript(SCHEMA)
    conn.execute(f"INSERT INTO channels ({col_list}) SELECT {col_list} FROM channels_old")
    conn.execute("DROP TABLE channels_old")
    return True


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables/indices if they don't already exist, then bring an
    existing `channels` table up to the current column set and status
    constraint. Idempotent.

    The migrate steps are not redundant with SCHEMA: CREATE TABLE IF NOT
    EXISTS does nothing when the table already exists, so a db created before
    a column (or status value) was added would never gain it. Running them
    here means every caller that opens the db gets a complete schema, no
    separate migration command to remember."""
    conn.executescript(SCHEMA)
    migrate_channels(conn)
    migrate_status_constraint(conn)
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
    observed_format=None,
    novelty_note=None,
) -> None:
    """Insert or replace a channel row (identified by channel_id). Every
    listed column is full-replace -- passing nothing for one NULLs it --
    EXCEPT re_observed; see below.

    re_observed is passed as a Python list/None and serialized to a JSON
    string here. It is the one exception to full-replace: on update it is
    written as COALESCE(excluded, existing), so passing None preserves the
    stored history rather than erasing it. It is an append-only record of
    what has happened to this channel, and a status transition is not a
    reason to forget that history -- a channel promoted hold->roster, or a
    rejection reopened by `audition.py unreject` and then re-judged, must
    keep the observations that led there. Full-replace was simply the wrong
    semantics for a history column: it made the very next verdict after an
    unreject erase the rejection that unreject had just filed.

    To ADD to the history, prefer append_re_observed (read-modify-write of
    the JSON list). Passing a non-None re_observed here still replaces the
    list outright, which is what the migration's full rebuild wants.

    Metadata columns (description, created_at, ...) are not settable through
    this helper -- they are Phase 3's concern and are left untouched (NULL on
    insert, preserved on update since they are omitted from the UPDATE SET
    clause below). re_observed's COALESCE gives it the same preserve-on-
    update property while keeping it writable for the migration.

    observed_format / novelty_note ARE settable here (unlike the metadata
    columns) because their writer is the audition judge, which reaches the db
    through this helper -- they record what the judge saw when it decided
    (the observed video format; any named prior art), not material fetched
    about the channel. They are full-replace like the rest: they describe the
    current verdict's observation, not an accumulating history.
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
            discovered_via_seed, observed_format, novelty_note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(channel_id) DO UPDATE SET
            name=excluded.name,
            handle=excluded.handle,
            status=excluded.status,
            first_seen=excluded.first_seen,
            decided_date=excluded.decided_date,
            why=excluded.why,
            -- re_observed is the ONE exception to the full-replace rule
            -- below: COALESCE keeps the stored history when the caller
            -- passes nothing, instead of NULLing it. See the docstring.
            re_observed=COALESCE(excluded.re_observed, channels.re_observed),
            representative_video_id=excluded.representative_video_id,
            representative_title=excluded.representative_title,
            -- discovered_via_seed is the SECOND exception to full-replace.
            -- Provenance is written once by the crawl and is unknown to every
            -- later caller (audition apply passes nothing), so a full replace
            -- NULLs it exactly when the verdict makes it useful -- which is
            -- what makes per-hub yield computable. COALESCE keeps it.
            discovered_via_seed=COALESCE(excluded.discovered_via_seed,
                                         channels.discovered_via_seed),
            observed_format=excluded.observed_format,
            novelty_note=excluded.novelty_note
        """,
        (
            channel_id, name, handle, status, first_seen, decided_date, why,
            re_observed_json, representative_video_id, representative_title,
            discovered_via_seed, observed_format, novelty_note,
        ),
    )


def set_status(
    conn: sqlite3.Connection, channel_id: str, status: str, decided_date=None, why=None
) -> None:
    """Update just the status (and optionally decided_date / why) of an
    existing channel. `why` left as None keeps the stored value."""
    _check_status(channel_id, status)
    conn.execute(
        "UPDATE channels SET status = ?, decided_date = COALESCE(?, decided_date), "
        "why = COALESCE(?, why) WHERE channel_id = ?",
        (status, decided_date, why, channel_id),
    )


def reset_to_candidate(conn: sqlite3.Connection, channel_id: str) -> None:
    """Put a channel back in the undecided queue: status='candidate' with the
    verdict fields (why, decided_date) cleared.

    Distinct from set_status(..., 'candidate'), which would leave the old
    verdict's why/decided_date attached to a row that now claims to be
    undecided -- a row asserting two contradictory things at once. Clearing
    them is not a loss of evidence provided the caller has already filed the
    old verdict into re_observed (audition.unreject does); this only drops
    the row's claim to a CURRENT verdict it no longer has.

    The observation columns (representative_video_id, observed_format,
    novelty_note) are deliberately left in place: they record what was
    looked at, which stays true regardless of what was concluded from it.
    """
    conn.execute(
        "UPDATE channels SET status = 'candidate', why = NULL, decided_date = NULL "
        "WHERE channel_id = ?",
        (channel_id,),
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
    depth=None,
) -> None:
    conn.execute(
        """
        INSERT INTO ingests (
            video_id, channel_id, title, ingested_date, summary_slug,
            transcript_chars, depth
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            channel_id=excluded.channel_id,
            title=excluded.title,
            ingested_date=excluded.ingested_date,
            summary_slug=excluded.summary_slug,
            transcript_chars=excluded.transcript_chars,
            depth=excluded.depth
        """,
        (video_id, channel_id, title, ingested_date, summary_slug,
         transcript_chars, depth),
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


def upsert_channel_quality(
    conn: sqlite3.Connection,
    channel_id: str,
    *,
    tier,
    origin,
    origin_why,
    mechanism_density,
    evidence_video_id,
    judged_at,
    judge_model,
    raw_json=None,
) -> None:
    """Insert or full-replace a channel_quality row. Does not touch channels.status."""
    conn.execute(
        """INSERT INTO channel_quality(
             channel_id, tier, origin, origin_why, mechanism_density,
             evidence_video_id, judged_at, judge_model, raw_json)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(channel_id) DO UPDATE SET
             tier=excluded.tier,
             origin=excluded.origin,
             origin_why=excluded.origin_why,
             mechanism_density=excluded.mechanism_density,
             evidence_video_id=excluded.evidence_video_id,
             judged_at=excluded.judged_at,
             judge_model=excluded.judge_model,
             raw_json=excluded.raw_json
        """,
        (channel_id, tier, origin, origin_why, mechanism_density,
         evidence_video_id, judged_at, judge_model, raw_json),
    )


def get_channel_quality(conn: sqlite3.Connection, channel_id: str):
    """Return the channel_quality row for channel_id, or None."""
    return conn.execute(
        "SELECT * FROM channel_quality WHERE channel_id=?", (channel_id,)
    ).fetchone()


def channel_ids_with_tier(conn: sqlite3.Connection, tier: str) -> list[str]:
    """Return channel_ids with the given quality tier, ordered by channel_id."""
    return [
        r["channel_id"]
        for r in conn.execute(
            "SELECT channel_id FROM channel_quality WHERE tier=? ORDER BY channel_id",
            (tier,),
        )
    ]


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

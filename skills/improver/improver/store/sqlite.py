from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import aiosqlite

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def _default_db_path() -> Path:
    return Path(
        os.environ.get(
            "IMPROVER_DB_PATH",
            str(Path.home() / ".codex" / "skills" / "improver" / "state.db"),
        )
    )


DEFAULT_DB_PATH = _default_db_path()


class Store:
    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else _default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as db:
            # 1) Make sure backlog table exists in some shape (base CREATE).
            await db.execute("""
                CREATE TABLE IF NOT EXISTS backlog (
                  id          INTEGER PRIMARY KEY AUTOINCREMENT,
                  source      TEXT NOT NULL,
                  kind        TEXT NOT NULL,
                  evidence    TEXT NOT NULL,
                  score       REAL NOT NULL DEFAULT 0.0,
                  status      TEXT NOT NULL DEFAULT 'open',
                  dedup_key   TEXT NOT NULL UNIQUE,
                  created_at  REAL NOT NULL,
                  updated_at  REAL NOT NULL
                )
            """)
            # 2) Migrate: add new columns to pre-existing DBs *before* any
            #    index that references them is created.
            for ddl in (
                "ALTER TABLE backlog ADD COLUMN why_surfaced TEXT",
                "ALTER TABLE backlog ADD COLUMN next_surface_at REAL",
                "ALTER TABLE backlog ADD COLUMN surface_count INTEGER NOT NULL DEFAULT 0",
            ):
                try:
                    await db.execute(ddl)
                except aiosqlite.OperationalError:
                    pass  # column already exists
            # 3) Now safe to run the full schema (indexes etc.)
            await db.executescript(SCHEMA_PATH.read_text())
            await db.commit()

    async def upsert_backlog(
        self,
        *,
        source: str,
        kind: str,
        evidence: dict[str, Any],
        score: float,
        dedup_key: str,
        why_surfaced: str | None = None,
    ) -> int | None:
        """Insert a backlog row. Returns row id, or None if dedup_key already exists."""
        now = time.time()
        async with aiosqlite.connect(self.path) as db:
            try:
                cur = await db.execute(
                    """
                    INSERT INTO backlog
                      (source, kind, evidence, score, status, dedup_key,
                       why_surfaced, next_surface_at, surface_count, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'open', ?, ?, NULL, 0, ?, ?)
                    """,
                    (
                        source, kind, json.dumps(evidence, ensure_ascii=False),
                        score, dedup_key, why_surfaced, now, now,
                    ),
                )
                await db.commit()
                return cur.lastrowid
            except aiosqlite.IntegrityError:
                return None

    async def top_open(self, limit: int = 10, *, now: float | None = None) -> list[dict[str, Any]]:
        """Top eligible open items (FSRS-style: skip those whose next_surface_at is in the future)."""
        cutoff = now if now is not None else time.time()
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT id, source, kind, evidence, score, status, dedup_key,
                       why_surfaced, next_surface_at, surface_count, created_at
                FROM backlog
                WHERE status = 'open'
                  AND (next_surface_at IS NULL OR next_surface_at <= ?)
                ORDER BY score DESC, created_at ASC
                LIMIT ?
                """,
                (cutoff, limit),
            )
            rows = await cur.fetchall()
            return [self._row_to_dict(r) for r in rows]

    async def get(self, item_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM backlog WHERE id = ?", (item_id,))
            r = await cur.fetchone()
            return self._row_to_dict(r) if r else None

    async def set_status(self, item_id: int, status: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE backlog SET status = ?, updated_at = ? WHERE id = ?",
                (status, time.time(), item_id),
            )
            await db.commit()

    async def defer_surface(self, item_id: int, *, delay_seconds: float) -> None:
        """FSRS-style: push next_surface_at into the future and bump surface_count."""
        when = time.time() + delay_seconds
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                UPDATE backlog
                SET next_surface_at = ?, surface_count = surface_count + 1, updated_at = ?
                WHERE id = ?
                """,
                (when, time.time(), item_id),
            )
            await db.commit()

    async def clear_open(self) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("DELETE FROM backlog WHERE status = 'open'")
            await db.commit()
            return cur.rowcount or 0

    async def known_dedup_keys(self) -> set[str]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT dedup_key FROM backlog")
            rows = await cur.fetchall()
            return {r[0] for r in rows}

    def _row_to_dict(self, r: aiosqlite.Row) -> dict[str, Any]:
        keys = r.keys() if hasattr(r, "keys") else []
        d = {
            "id": r["id"],
            "source": r["source"],
            "kind": r["kind"],
            "evidence": json.loads(r["evidence"]),
            "score": r["score"],
            "status": r["status"],
            "dedup_key": r["dedup_key"],
        }
        for opt in ("why_surfaced", "next_surface_at", "surface_count"):
            if opt in keys:
                d[opt] = r[opt]
        return d

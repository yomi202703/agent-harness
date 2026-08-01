# skills/veins/_dev/tests/test_channel_quality_db.py
import os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import db

def _conn(tmp):
    path = os.path.join(tmp, "t.db")
    c = db.connect(path)
    db.init_db(c)
    return c

def test_channel_quality_roundtrip(tmp_path):
    conn = _conn(str(tmp_path))
    conn.execute(
        "INSERT INTO channels(channel_id, status) VALUES (?, ?)",
        ("UC_test", "roster"),
    )
    conn.commit()
    db.upsert_channel_quality(
        conn,
        "UC_test",
        tier="core",
        origin="primary",
        origin_why="own procedure",
        mechanism_density="high",
        evidence_video_id="vid1",
        judged_at="2026-08-02T00:00:00+00:00",
        judge_model="test",
        raw_json='{"ok":true}',
    )
    row = db.get_channel_quality(conn, "UC_test")
    assert row["tier"] == "core"
    assert row["origin"] == "primary"
    assert "UC_test" in db.channel_ids_with_tier(conn, "core")
    conn.close()

def test_upsert_channel_quality_does_not_change_status(tmp_path):
    conn = _conn(str(tmp_path))
    conn.execute(
        "INSERT INTO channels(channel_id, status) VALUES (?, ?)",
        ("UC_x", "roster"),
    )
    conn.commit()
    db.upsert_channel_quality(
        conn, "UC_x", tier="noise", origin="curation", origin_why="news",
        mechanism_density="low", evidence_video_id=None,
        judged_at="2026-08-02T00:00:00+00:00", judge_model="test",
    )
    st = conn.execute(
        "SELECT status FROM channels WHERE channel_id=?", ("UC_x",)
    ).fetchone()[0]
    assert st == "roster"
    conn.close()

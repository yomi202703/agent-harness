# skills/veins/_dev/tests/test_quality_apply.py
import json, os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import db
import quality_apply as qa

def test_normalize_sets_tier():
    out = qa.normalize_verdict({
        "channel_id": "UC1",
        "origin": "primary",
        "mechanism_density": "high",
        "has_transcript": True,
    })
    assert out["tier"] == "core"

def test_apply_writes_quality_not_status(tmp_path):
    db_path = tmp_path / "v.db"
    # point db module at temp by monkeypatching DB_PATH if needed:
    # tests should pass db_path into apply if supported
    conn = db.connect(str(db_path))
    db.init_db(conn)
    conn.execute(
        "INSERT INTO channels(channel_id,status) VALUES ('UC1','roster')"
    )
    conn.commit()
    conn.close()
    payload = [{
        "channel_id": "UC1",
        "origin": "curation",
        "origin_why": "news roundup",
        "mechanism_density": "low",
        "has_transcript": True,
        "evidence_video_id": "v1",
    }]
    p = tmp_path / "v.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    stats = qa.apply_quality_verdicts(p, judge_model="test", db_path=str(db_path))
    assert stats["noise"] == 1
    conn = db.connect(str(db_path))
    assert conn.execute(
        "SELECT status FROM channels WHERE channel_id='UC1'"
    ).fetchone()[0] == "roster"
    assert conn.execute(
        "SELECT tier FROM channel_quality WHERE channel_id='UC1'"
    ).fetchone()[0] == "noise"
    conn.close()

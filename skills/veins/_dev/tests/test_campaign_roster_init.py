# skills/veins/_dev/tests/test_campaign_roster_init.py
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import campaign_lib as cl
import campaign_roster
import db


def test_cmd_init_writes_scaffold(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))
    db_path = str(tmp_path / "veins.db")
    # connect()'s default db_path is bound at import time, so patch the
    # function rather than DB_PATH alone.
    _orig_connect = db.connect
    monkeypatch.setattr(db, "connect", lambda db_path=db_path: _orig_connect(db_path))

    conn = _orig_connect(db_path)
    db.init_db(conn)
    db.upsert_channel(
        conn,
        channel_id="UCtest-roster",
        name="Roster Chan",
        status="roster",
    )
    db.upsert_channel(
        conn,
        channel_id="UCtest-cand",
        name="Cand Chan",
        status="candidate",
    )
    conn.commit()
    conn.close()

    class Args:
        run_id = "unit-init"

    rc = campaign_roster.cmd_init(Args())
    assert rc == 0

    root = tmp_path / "campaign" / "unit-init"
    assert (root / "constants.json").is_file()
    assert (root / "snapshot.json").is_file()
    assert (root / "state.json").is_file()

    constants = json.loads((root / "constants.json").read_text(encoding="utf-8"))
    assert constants["BATCH_SIZE"] == 12
    assert constants["DRY_WAVES"] == 3

    snap = json.loads((root / "snapshot.json").read_text(encoding="utf-8"))
    assert snap["counts"]["roster"] == 1
    assert snap["counts"]["candidate"] == 1
    assert "UCtest-roster" in snap["ids"]["roster"]
    assert "UCtest-cand" in snap["ids"]["candidate"]
    assert "generated_at" in snap

    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    assert state["run_id"] == "unit-init"
    assert state["phase"] == "phase1"
    assert state["wave"] == 0
    assert state["auditions_p2"] == 0
    assert state["stop_reason"] is None
    assert state["dry_flags"] == []
    assert state["phase1_done"] is False
    assert state["inject_done"] is False

    # init is read-only on channel statuses
    conn = db.connect(db_path)
    try:
        counts = db.status_counts(conn)
    finally:
        conn.close()
    assert counts["roster"] == 1
    assert counts["candidate"] == 1

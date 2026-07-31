# skills/veins/_dev/tests/test_campaign_roster_apply_wave.py
"""apply-wave: merge, stats, single apply on tmp db, regression guard.

Never touches production veins.db — always monkeypatches db.connect.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import campaign_lib as cl
import campaign_roster as cr
import db


def _patch_db(tmp_path, monkeypatch) -> str:
    db_path = str(tmp_path / "veins.db")
    _orig = db.connect
    monkeypatch.setattr(db, "connect", lambda db_path=db_path: _orig(db_path))
    return db_path


def _init_campaign(tmp_path, monkeypatch, run_id: str = "unit-apply") -> Path:
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))
    db_path = _patch_db(tmp_path, monkeypatch)
    conn = db.connect(db_path)
    db.init_db(conn)
    db.upsert_channel(
        conn,
        channel_id="UCstart-roster",
        name="Start Roster",
        status="roster",
    )
    db.upsert_channel(
        conn,
        channel_id="UCcand-pass",
        name="Cand Pass",
        status="candidate",
        representative_video_id="vp",
    )
    db.upsert_channel(
        conn,
        channel_id="UCcand-rej",
        name="Cand Rej",
        status="candidate",
        representative_video_id="vr",
    )
    db.upsert_channel(
        conn,
        channel_id="UCcand-hold",
        name="Cand Hold",
        status="candidate",
        representative_video_id="vh",
    )
    conn.commit()
    conn.close()

    assert cr.cmd_init(type("InitArgs", (), {"run_id": run_id})()) == 0
    return tmp_path / "campaign" / run_id


def _write_verdicts(wdir: Path, batches: list[list[dict]]) -> None:
    vdir = wdir / "verdicts"
    vdir.mkdir(parents=True, exist_ok=True)
    for i, batch in enumerate(batches, start=1):
        (vdir / f"batch-{i:02d}.json").write_text(
            json.dumps(batch, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def test_collect_verdict_paths_sorted(tmp_path):
    wdir = tmp_path / "wave-001"
    vdir = wdir / "verdicts"
    vdir.mkdir(parents=True)
    (vdir / "batch-02.json").write_text("[]", encoding="utf-8")
    (vdir / "batch-01.json").write_text("[]", encoding="utf-8")
    (vdir / "notes.txt").write_text("x", encoding="utf-8")
    paths = cr.collect_verdict_paths(str(wdir))
    assert [Path(p).name for p in paths] == ["batch-01.json", "batch-02.json"]


def test_net_new_enqueued_from_wave(tmp_path):
    wdir = tmp_path / "wave-001"
    wdir.mkdir()
    assert cr.net_new_enqueued_from_wave(str(wdir)) == 0
    (wdir / "enqueued.json").write_text(
        json.dumps({"net_new_enqueued": 7, "channel_ids": ["a", "b"]}),
        encoding="utf-8",
    )
    assert cr.net_new_enqueued_from_wave(str(wdir)) == 7


def test_cmd_apply_wave_merge_apply_stats(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-apply")
    wdir = root / "wave-001"
    _write_verdicts(
        wdir,
        [
            [
                {"channel_id": "UCcand-pass", "verdict": "pass", "why": "domain+mech"},
                {"channel_id": "UCcand-rej", "verdict": "reject", "why": "off-topic"},
            ],
            [
                {"channel_id": "UCcand-hold", "verdict": "hold", "why": "borderline"},
                # duplicate channel_id should be first-wins
                {"channel_id": "UCcand-pass", "verdict": "reject", "why": "dup"},
            ],
        ],
    )

    class Args:
        run_id = "unit-apply"
        wave = 1
        phase = "phase1"

    rc = cr.cmd_apply_wave(Args())
    assert rc == 0

    merged_path = wdir / "merged-verdicts.json"
    assert merged_path.is_file()
    merged = json.loads(merged_path.read_text(encoding="utf-8"))
    # first-wins: UCcand-pass stays pass; three unique ids
    assert len(merged) == 3
    by_id = {m["channel_id"]: m["verdict"] for m in merged}
    assert by_id["UCcand-pass"] == "pass"
    assert by_id["UCcand-rej"] == "reject"
    assert by_id["UCcand-hold"] == "hold"

    stats = json.loads((wdir / "stats.json").read_text(encoding="utf-8"))
    assert stats["judged_count"] == 3
    assert stats["new_roster_count"] == 1
    assert stats["new_roster_ids"] == ["UCcand-pass"]
    assert stats["pass"] == 1
    assert stats["reject"] == 1
    assert stats["hold"] == 1
    assert stats["reject_count"] == 1
    assert stats["hold_count"] == 1
    assert stats["net_new_enqueued"] == 0
    assert stats["phase"] == "phase1"
    assert stats["wave"] == 1
    assert "dry" in stats

    # live statuses on tmp db only
    conn = db.connect()
    try:
        assert db.get_status(conn, "UCcand-pass") == "roster"
        assert db.get_status(conn, "UCcand-rej") == "rejected"
        assert db.get_status(conn, "UCcand-hold") == "hold"
        assert db.get_status(conn, "UCstart-roster") == "roster"
    finally:
        conn.close()

    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    assert state["wave"] == 1
    assert state["phase"] == "phase1"
    assert state["roster_count"] == 2  # start + new pass
    # phase1 does not bump auditions_p2 / dry_flags
    assert state["auditions_p2"] == 0
    assert state["dry_flags"] == []

    events = (root / "events.jsonl").read_text(encoding="utf-8")
    assert '"type": "apply_wave"' in events
    assert not (root / "REGRESSION.json").exists()


def test_cmd_apply_wave_phase2_updates_dry_and_auditions(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-p2")
    wdir = root / "wave-002"
    _write_verdicts(
        wdir,
        [
            [
                {"channel_id": "UCcand-pass", "verdict": "pass", "why": "ok"},
                {"channel_id": "UCcand-rej", "verdict": "reject", "why": "no"},
            ],
        ],
    )
    (wdir / "enqueued.json").write_text(
        json.dumps({"net_new_enqueued": 3}),
        encoding="utf-8",
    )

    class Args:
        run_id = "unit-p2"
        wave = 2
        phase = "phase2"

    rc = cr.cmd_apply_wave(Args())
    assert rc == 0

    stats = json.loads((wdir / "stats.json").read_text(encoding="utf-8"))
    assert stats["net_new_enqueued"] == 3
    assert stats["judged_count"] == 2
    assert stats["phase"] == "phase2"

    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    assert state["phase"] == "phase2"
    assert state["wave"] == 2
    assert state["auditions_p2"] == 2
    assert state["waves"] == 1
    assert len(state["dry_flags"]) == 1
    # yield = 1/2 = 0.5 >= 0.05 and enq=3 < 10 → not both dry conditions
    # enq_low True, yield_low False → not dry
    assert state["dry_flags"][0] is False


def test_cmd_apply_wave_regression_exits_nonzero(tmp_path, monkeypatch):
    """Start-snapshot roster id now rejected → REGRESSION.json + exit 1."""
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-reg")
    # force start roster channel into rejected (simulates bad apply / drift)
    conn = db.connect()
    db.upsert_channel(
        conn,
        channel_id="UCstart-roster",
        name="Start Roster",
        status="rejected",
        why="bad",
    )
    conn.commit()
    conn.close()

    wdir = root / "wave-001"
    _write_verdicts(
        wdir,
        [[{"channel_id": "UCcand-pass", "verdict": "hold", "why": "x"}]],
    )

    class Args:
        run_id = "unit-reg"
        wave = 1
        phase = "phase1"

    rc = cr.cmd_apply_wave(Args())
    assert rc == 1

    reg_root = root / "REGRESSION.json"
    reg_wave = wdir / "REGRESSION.json"
    assert reg_root.is_file()
    assert reg_wave.is_file()
    payload = json.loads(reg_root.read_text(encoding="utf-8"))
    assert payload["channel_ids"] == ["UCstart-roster"]
    assert payload["count"] == 1
    # stats still written before regression exit
    assert (wdir / "stats.json").is_file()
    assert (wdir / "merged-verdicts.json").is_file()


def test_cmd_apply_wave_empty_verdicts_ok(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-empty")
    wdir = root / "wave-001"
    (wdir / "verdicts").mkdir(parents=True)

    class Args:
        run_id = "unit-empty"
        wave = 1
        phase = "phase1"

    rc = cr.cmd_apply_wave(Args())
    assert rc == 0
    merged = json.loads((wdir / "merged-verdicts.json").read_text(encoding="utf-8"))
    assert merged == []
    stats = json.loads((wdir / "stats.json").read_text(encoding="utf-8"))
    assert stats["judged_count"] == 0
    assert stats["new_roster_count"] == 0
    assert stats["dry"] is True


def test_cmd_apply_wave_missing_run(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))

    class Args:
        run_id = "no-such-run"
        wave = 1
        phase = "phase1"

    rc = cr.cmd_apply_wave(Args())
    assert rc == 2

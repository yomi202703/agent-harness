# skills/veins/_dev/tests/test_quality_prep.py
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import db
import quality_prep as qp


def test_find_transcript_prefers_channel_file(tmp_path):
    camp = tmp_path / "campaign" / "run1" / "wave-001" / "transcripts"
    camp.mkdir(parents=True)
    f = camp / "tx-UC1.txt"
    f.write_text("hello", encoding="utf-8")
    p = qp.find_transcript(
        "UC1",
        "vid",
        campaign_roots=[tmp_path / "campaign" / "run1"],
    )
    assert p is not None and p.read_text() == "hello"


def test_find_transcript_falls_back_to_video_id_glob(tmp_path):
    camp = tmp_path / "campaign" / "run1" / "wave-002" / "transcripts"
    camp.mkdir(parents=True)
    f = camp / "tx-something-vidXYZ.txt"
    f.write_text("from-vid", encoding="utf-8")
    p = qp.find_transcript(
        "UC_missing",
        "vidXYZ",
        campaign_root=tmp_path / "campaign" / "run1",
    )
    assert p is not None and p.read_text() == "from-vid"


def test_find_transcript_skips_empty_channel_file(tmp_path):
    camp = tmp_path / "campaign" / "run1" / "wave-001" / "transcripts"
    camp.mkdir(parents=True)
    (camp / "tx-UC1.txt").write_text("", encoding="utf-8")
    p = qp.find_transcript(
        "UC1",
        "vid",
        campaign_root=tmp_path / "campaign" / "run1",
    )
    assert p is None


def test_find_transcript_via_lib_root_and_run(tmp_path):
    lib = tmp_path / "veins-lib"
    camp = lib / "campaign" / "roster-1" / "wave-001" / "transcripts"
    camp.mkdir(parents=True)
    (camp / "tx-UC9.txt").write_text("lib", encoding="utf-8")
    p = qp.find_transcript(
        "UC9",
        "v9",
        lib_root=lib,
        run_id="roster-1",
    )
    assert p is not None and p.read_text() == "lib"


def test_resolve_campaign_roots_lib_root_only_scans_runs(tmp_path):
    """lib_root without run_id / campaign_root still yields campaign run dirs."""
    lib = tmp_path / "veins-lib"
    run1 = lib / "campaign" / "run1"
    run2 = lib / "campaign" / "run2"
    (run1 / "wave-001" / "transcripts").mkdir(parents=True)
    (run2 / "wave-001" / "transcripts").mkdir(parents=True)
    (run1 / "wave-001" / "transcripts" / "tx-UCx.txt").write_text(
        "x", encoding="utf-8"
    )
    roots = qp._resolve_campaign_roots(lib_root=lib)
    assert run1 in roots
    assert run2 in roots
    p = qp.find_transcript("UCx", "v", lib_root=lib)
    assert p is not None and p.read_text() == "x"


def test_prepare_without_run_id_scans_lib_campaigns(tmp_path, monkeypatch):
    """prepare/CLI without run-id still finds transcripts under lib/campaign/*."""
    db_path = tmp_path / "v.db"
    conn = db.connect(str(db_path))
    db.init_db(conn)
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC1','One','@one','roster','vid1')"
    )
    conn.commit()
    conn.close()

    lib = tmp_path / "veins-lib"
    camp = lib / "campaign" / "run1" / "wave-001" / "transcripts"
    camp.mkdir(parents=True)
    (camp / "tx-UC1.txt").write_text("from-scan", encoding="utf-8")
    # Neither run-id nor campaign-root nor lib-root: default lib_root kicks in.
    monkeypatch.setattr(qp, "DEFAULT_LIB_ROOT", lib)

    out = tmp_path / "out"
    stats = qp.prepare_quality_run(
        out,
        db_path=str(db_path),
        # no lib_root, no run_id, no campaign_root
    )
    assert stats["with_transcript"] == 1
    assert stats["no_transcript"] == 0
    payload = json.loads(
        (out / "batches" / "batch-01.json").read_text(encoding="utf-8")
    )
    assert payload[0]["channel_id"] == "UC1"
    assert Path(payload[0]["transcript_path"]).read_text() == "from-scan"


def test_list_roster_targets(tmp_path):
    db_path = tmp_path / "v.db"
    conn = db.connect(str(db_path))
    db.init_db(conn)
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC1','One','@one','roster','v1')"
    )
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC2','Two',NULL,'candidate','v2')"
    )
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC3','Three',NULL,'roster',NULL)"
    )
    conn.commit()
    targets = qp.list_roster_targets(conn)
    no_rep = qp.list_roster_no_rep_video(conn)
    conn.close()
    assert targets == [
        {"channel_id": "UC1", "name": "One", "handle": "@one", "video_id": "v1"}
    ]
    assert no_rep == [
        {"channel_id": "UC3", "name": "Three", "handle": None, "video_id": None}
    ]


def test_build_batches_default_size():
    targets = [{"channel_id": f"UC{i}", "video_id": f"v{i}"} for i in range(25)]
    batches = qp.build_batches(targets, batch_size=12)
    assert len(batches) == 3
    assert len(batches[0]) == 12
    assert len(batches[1]) == 12
    assert len(batches[2]) == 1
    assert batches[0][0]["channel_id"] == "UC0"


def test_build_batches_empty():
    assert qp.build_batches([]) == []


def test_cli_writes_batches_and_auto_no_tx(tmp_path):
    db_path = tmp_path / "v.db"
    conn = db.connect(str(db_path))
    db.init_db(conn)
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC1','One','@one','roster','vid1')"
    )
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC2','Two',NULL,'roster','vid2')"
    )
    conn.commit()
    conn.close()

    lib = tmp_path / "veins-lib"
    camp = lib / "campaign" / "runA" / "wave-001" / "transcripts"
    camp.mkdir(parents=True)
    (camp / "tx-UC1.txt").write_text("transcript one", encoding="utf-8")

    out = tmp_path / "out"
    rc = qp.main(
        [
            "--out-dir",
            str(out),
            "--db",
            str(db_path),
            "--lib-root",
            str(lib),
            "--run-id",
            "runA",
            "--batch-size",
            "12",
        ]
    )
    assert rc == 0

    batch_json = out / "batches" / "batch-01.json"
    batch_prompt = out / "batches" / "batch-01.prompt.md"
    assert batch_json.is_file()
    assert batch_prompt.is_file()

    payload = json.loads(batch_json.read_text(encoding="utf-8"))
    assert isinstance(payload, list)
    assert len(payload) == 1
    assert payload[0]["channel_id"] == "UC1"
    assert payload[0]["has_transcript"] is True
    assert Path(payload[0]["transcript_path"]).is_file()

    prompt = batch_prompt.read_text(encoding="utf-8")
    assert "Do not use subscriber counts or popularity" in prompt
    assert "Do not emit reject status" in prompt
    assert "Output JSON array only" in prompt
    assert "quality-rubric.md" in prompt

    auto = out / "auto-no-tx.json"
    assert auto.is_file()
    stubs = json.loads(auto.read_text(encoding="utf-8"))
    assert len(stubs) == 1
    assert stubs[0]["channel_id"] == "UC2"
    assert stubs[0]["origin"] == "unclear"
    assert stubs[0]["mechanism_density"] == "low"
    assert stubs[0]["has_transcript"] is False
    assert stubs[0]["evidence_video_id"] == "vid2"


def test_prepare_writes_skipped_no_rep_video_stubs(tmp_path):
    """Roster rows without representative_video_id get apply-ready stubs."""
    db_path = tmp_path / "v.db"
    conn = db.connect(str(db_path))
    db.init_db(conn)
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC1','One','@one','roster','vid1')"
    )
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC_norep','NoRep',NULL,'roster',NULL)"
    )
    conn.execute(
        "INSERT INTO channels(channel_id,name,handle,status,representative_video_id) "
        "VALUES ('UC_cand','Cand',NULL,'candidate',NULL)"
    )
    conn.commit()
    conn.close()

    lib = tmp_path / "veins-lib"
    camp = lib / "campaign" / "runA" / "wave-001" / "transcripts"
    camp.mkdir(parents=True)
    (camp / "tx-UC1.txt").write_text("ok", encoding="utf-8")

    out = tmp_path / "out"
    stats = qp.prepare_quality_run(
        out,
        db_path=str(db_path),
        lib_root=lib,
        run_id="runA",
    )
    assert stats["no_rep_video"] == 1
    assert stats["with_transcript"] == 1
    assert stats["targets"] == 1

    skipped = out / "skipped-no-rep-video.json"
    assert skipped.is_file()
    stubs = json.loads(skipped.read_text(encoding="utf-8"))
    assert len(stubs) == 1
    assert stubs[0]["channel_id"] == "UC_norep"
    assert stubs[0]["origin"] == "unclear"
    assert stubs[0]["mechanism_density"] == "low"
    assert stubs[0]["has_transcript"] is False
    assert stubs[0]["evidence_video_id"] is None

    # apply-ready: normalize + apply should land as watch without error
    stats_apply = __import__("quality_apply").apply_quality_verdicts(
        skipped, judge_model="prep-stub", db_path=str(db_path)
    )
    assert stats_apply["watch"] == 1
    assert stats_apply["errors"] == 0

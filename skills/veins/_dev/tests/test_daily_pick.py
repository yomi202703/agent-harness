# skills/veins/_dev/tests/test_daily_pick.py
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import db
import quality_lib as ql
import daily_pick as dp


def test_rank_skips_ingested_and_watermark():
    rows = [
        {"channel_id": "A", "video_id": "v1", "source": "latest",
         "latest_upload_date": "2026-08-01", "name": "A"},
        {"channel_id": "B", "video_id": "v2", "source": "latest",
         "latest_upload_date": "2026-08-02", "name": "B"},
    ]
    picks = ql.rank_daily_candidates(
        rows, n=3, watermark={"v2"}, ingested={"v1"},
    )
    assert picks == []


def test_rank_prefers_newer_latest():
    rows = [
        {"channel_id": "A", "video_id": "v1", "source": "latest",
         "latest_upload_date": "2026-07-01", "name": "A"},
        {"channel_id": "B", "video_id": "v2", "source": "latest",
         "latest_upload_date": "2026-08-01", "name": "B"},
    ]
    picks = ql.rank_daily_candidates(rows, n=1, watermark=set(), ingested=set())
    assert picks[0]["video_id"] == "v2"


def test_rank_prefers_latest_source_over_representative():
    rows = [
        {"channel_id": "A", "video_id": "v-rep", "source": "representative",
         "latest_upload_date": "2026-08-10", "name": "A"},
        {"channel_id": "B", "video_id": "v-lat", "source": "latest",
         "latest_upload_date": "2026-01-01", "name": "B"},
    ]
    picks = ql.rank_daily_candidates(rows, n=1, watermark=set(), ingested=set())
    assert picks[0]["video_id"] == "v-lat"


def test_rank_empty_upload_date_last():
    rows = [
        {"channel_id": "A", "video_id": "v1", "source": "latest",
         "latest_upload_date": None, "name": "A"},
        {"channel_id": "B", "video_id": "v2", "source": "latest",
         "latest_upload_date": "2026-06-01", "name": "B"},
    ]
    picks = ql.rank_daily_candidates(rows, n=2, watermark=set(), ingested=set())
    assert [p["video_id"] for p in picks] == ["v2", "v1"]


def test_rank_takes_n_and_channel_id_tiebreak():
    rows = [
        {"channel_id": "C", "video_id": "vc", "source": "latest",
         "latest_upload_date": "2026-08-01", "name": "C"},
        {"channel_id": "A", "video_id": "va", "source": "latest",
         "latest_upload_date": "2026-08-01", "name": "A"},
        {"channel_id": "B", "video_id": "vb", "source": "latest",
         "latest_upload_date": "2026-08-01", "name": "B"},
    ]
    picks = ql.rank_daily_candidates(rows, n=2, watermark=set(), ingested=set())
    assert [p["video_id"] for p in picks] == ["va", "vb"]


def test_render_daily_md():
    picks = [
        {
            "video_id": "vid1",
            "title": "Hello Title",
            "name": "Chan Name",
            "channel_id": "UC1",
            "pick_why": "core · 未ingest · latest · 2026-08-01",
        },
        {
            "video_id": "vid2",
            "title": None,
            "name": None,
            "channel_id": "UC2",
            "pick_why": "core · 未ingest · representative · 日付不明",
        },
    ]
    md = ql.render_daily_md("2026-08-02", picks, core_pool_size=42)
    assert md.startswith("# veins daily pick 2026-08-02\n")
    assert "2 本 / core pool size 42" in md
    assert "1. Hello Title" in md
    assert "   Chan Name · core · 未ingest · latest · 2026-08-01" in md
    assert "   video: vid1" in md
    assert "2. vid2" in md
    assert "   UC2 · core · 未ingest · representative · 日付不明" in md
    assert md.rstrip().endswith("運用: 見るだけでも可。deep は対話 /veins の select gate。")
    assert md.endswith("\n")


def test_format_pick_why():
    assert ql.format_pick_why({
        "source": "latest",
        "latest_upload_date": "2026-08-01",
    }) == "core · 未ingest · latest · 2026-08-01"
    assert ql.format_pick_why({
        "source": "representative",
        "latest_upload_date": None,
    }) == "core · 未ingest · representative · 日付不明"


def test_watermark_load_save_roundtrip(tmp_path):
    path = tmp_path / "watermark.json"
    assert ql.load_watermark(path) == {}
    data = {"v1": "2026-08-01T12:00:00+00:00"}
    ql.save_watermark(path, data)
    assert ql.load_watermark(path) == data


def test_daily_pick_cli_writes_artifacts(tmp_path):
    lib = tmp_path / "veins-lib"
    db_path = lib / "veins.db"
    conn = db.connect(str(db_path))
    db.init_db(conn)
    conn.execute(
        "INSERT INTO channels(channel_id, name, status, latest_video_id, "
        "latest_upload_date, representative_video_id) "
        "VALUES ('UC_A', 'Alpha', 'roster', 'vid_new', '2026-08-01', 'vid_rep')"
    )
    conn.execute(
        "INSERT INTO channels(channel_id, name, status, latest_video_id, "
        "latest_upload_date) "
        "VALUES ('UC_B', 'Beta', 'roster', 'vid_old', '2026-07-01')"
    )
    conn.execute(
        "INSERT INTO channels(channel_id, name, status, representative_video_id) "
        "VALUES ('UC_C', 'Gamma', 'roster', 'vid_rep_only')"
    )
    # noise tier must not enter pool
    conn.execute(
        "INSERT INTO channels(channel_id, name, status, latest_video_id, "
        "latest_upload_date) "
        "VALUES ('UC_N', 'Noise', 'roster', 'vid_noise', '2026-08-10')"
    )
    for cid, tier, origin, dens in [
        ("UC_A", "core", "primary", "high"),
        ("UC_B", "core", "primary", "high"),
        ("UC_C", "core", "primary", "high"),
        ("UC_N", "noise", "curation", "low"),
    ]:
        db.upsert_channel_quality(
            conn, cid, tier=tier, origin=origin, origin_why="t",
            mechanism_density=dens, evidence_video_id="e",
            judged_at="2026-08-01T00:00:00+00:00", judge_model="test",
        )
    # ingest one core video so it is skipped
    conn.execute(
        "INSERT INTO ingests(video_id, channel_id, title, ingested_date) "
        "VALUES ('vid_old', 'UC_B', 'Old', '2026-07-02')"
    )
    conn.commit()
    conn.close()

    rc = dp.main([
        "--n", "3",
        "--date", "2026-08-02",
        "--lib", str(lib),
        "--db", str(db_path),
    ])
    assert rc == 0

    daily = lib / "daily"
    js_path = daily / "2026-08-02.json"
    md_path = daily / "2026-08-02.md"
    wm_path = daily / "watermark.json"
    assert js_path.is_file()
    assert md_path.is_file()
    assert wm_path.is_file()

    payload = json.loads(js_path.read_text(encoding="utf-8"))
    assert payload["date"] == "2026-08-02"
    assert payload["core_pool_size"] == 3
    # vid_old ingested; noise excluded; expect vid_new then vid_rep_only
    ids = [p["video_id"] for p in payload["picks"]]
    assert ids == ["vid_new", "vid_rep_only"]
    assert payload["picks"][0]["pick_rank"] == 1
    assert payload["picks"][0]["pick_why"].startswith("core · 未ingest · latest ·")
    assert "representative" in payload["picks"][1]["pick_why"]

    md = md_path.read_text(encoding="utf-8")
    assert "# veins daily pick 2026-08-02" in md
    assert "2 本 / core pool size 3" in md

    wm = ql.load_watermark(wm_path)
    assert set(wm.keys()) == {"vid_new", "vid_rep_only"}

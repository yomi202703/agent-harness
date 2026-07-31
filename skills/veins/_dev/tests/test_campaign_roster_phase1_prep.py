# skills/veins/_dev/tests/test_campaign_roster_phase1_prep.py
"""Unit tests for phase1-prep pure helpers and wiring (no live fetch/park)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import campaign_lib as cl
import campaign_roster as cr
import db


# ---------------------------------------------------------------------------
# pure helpers
# ---------------------------------------------------------------------------


def test_transcript_path_for():
    p = cr.transcript_path_for("/tmp/tx", "UCabc")
    assert p == "/tmp/tx/tx-UCabc.txt"


def test_build_batches_schema_and_size():
    items = [
        {
            "channel_id": f"UC{i:03d}",
            "name": f"N{i}",
            "handle": f"/@h{i}",
            "video_id": f"v{i}",
            "transcript_path": f"/t/tx-UC{i:03d}.txt",
        }
        for i in range(5)
    ]
    batches = cr.build_batches(items, batch_size=2)
    assert len(batches) == 3
    assert batches[0]["batch_id"] == "B01"
    assert batches[1]["batch_id"] == "B02"
    assert batches[2]["batch_id"] == "B03"
    assert len(batches[0]["items"]) == 2
    assert len(batches[2]["items"]) == 1
    item = batches[0]["items"][0]
    assert set(item.keys()) == {
        "channel_id",
        "name",
        "handle",
        "video_id",
        "transcript_path",
    }
    assert item["channel_id"] == "UC000"
    assert item["video_id"] == "v0"


def test_build_batches_rejects_bad_size():
    with pytest.raises(ValueError):
        cr.build_batches([], 0)


def test_partition_by_transcript(tmp_path):
    good = tmp_path / "tx-UCgood.txt"
    good.write_text("hello captions", encoding="utf-8")
    empty = tmp_path / "tx-UCempty.txt"
    empty.write_text("", encoding="utf-8")
    # missing: no file for UCmiss

    targets = [
        {
            "channel_id": "UCgood",
            "video_id": "vg",
            "transcript_path": str(good),
        },
        {
            "channel_id": "UCempty",
            "video_id": "ve",
            "transcript_path": str(empty),
        },
        {
            "channel_id": "UCmiss",
            "video_id": "vm",
            "transcript_path": str(tmp_path / "tx-UCmiss.txt"),
        },
    ]
    with_tx, nosub = cr.partition_by_transcript(targets)
    assert [t["channel_id"] for t in with_tx] == ["UCgood"]
    assert {t["channel_id"] for t in nosub} == {"UCempty", "UCmiss"}


def test_render_prompt_substitutes_placeholders():
    tpl = "Batch at BATCH_JSON goes to OUTPUT_PATH. Keep BATCH_JSON once."
    out = cr.render_prompt(tpl, "/w/batches/batch-01.json", "/w/verdicts/batch-01.json")
    assert "BATCH_JSON" not in out
    assert "/w/batches/batch-01.json" in out
    assert "/w/verdicts/batch-01.json" in out
    # both occurrences of BATCH_JSON replaced
    assert out.count("/w/batches/batch-01.json") == 2


def test_write_batch_files_writes_json_and_prompt(tmp_path):
    template = tmp_path / "tpl.md"
    template.write_text(
        "Read BATCH_JSON write OUTPUT_PATH\n",
        encoding="utf-8",
    )
    wave = tmp_path / "wave-001"
    items = [
        {
            "channel_id": f"UC{i}",
            "name": f"n{i}",
            "handle": None,
            "video_id": f"vid{i}",
            "transcript_path": f"/t/tx-UC{i}.txt",
        }
        for i in range(3)
    ]
    written = cr.write_batch_files(
        str(wave), items, batch_size=2, template_path=str(template)
    )
    assert len(written) == 2
    b01 = wave / "batches" / "batch-01.json"
    b02 = wave / "batches" / "batch-02.json"
    assert b01.is_file() and b02.is_file()
    payload = json.loads(b01.read_text(encoding="utf-8"))
    assert payload["batch_id"] == "B01"
    assert len(payload["items"]) == 2
    assert payload["items"][0]["channel_id"] == "UC0"

    prompt = (wave / "batches" / "batch-01.prompt.md").read_text(encoding="utf-8")
    assert str(b01) in prompt
    assert str(wave / "verdicts" / "batch-01.json") in prompt
    assert (wave / "verdicts").is_dir()


def test_list_status_with_video(tmp_path, monkeypatch):
    db_path = str(tmp_path / "veins.db")
    _orig = db.connect
    monkeypatch.setattr(db, "connect", lambda db_path=db_path: _orig(db_path))
    conn = _orig(db_path)
    db.init_db(conn)
    db.upsert_channel(
        conn,
        channel_id="UCwith",
        name="With",
        handle="/@with",
        status="hold",
        representative_video_id="vid1",
    )
    db.upsert_channel(
        conn,
        channel_id="UCnovid",
        name="NoVid",
        status="hold",
        representative_video_id=None,
    )
    db.upsert_channel(
        conn,
        channel_id="UCcand",
        name="Cand",
        status="candidate",
        representative_video_id="vid2",
    )
    conn.commit()

    holds = cr.list_status_with_video(conn, "hold")
    cands = cr.list_status_with_video(conn, "candidate")
    conn.close()

    assert [h["channel_id"] for h in holds] == ["UCwith"]
    assert holds[0]["video_id"] == "vid1"
    assert holds[0]["handle"] == "/@with"
    assert [c["channel_id"] for c in cands] == ["UCcand"]


# ---------------------------------------------------------------------------
# cmd_phase1_prep wiring (tmp campaign + fake db + mocked side effects)
# ---------------------------------------------------------------------------


def _seed_db(db_path: str) -> None:
    conn = db.connect(db_path)
    db.init_db(conn)
    db.upsert_channel(
        conn,
        channel_id="UChold1",
        name="Hold One",
        handle="/@hold1",
        status="hold",
        representative_video_id="vh1",
        why="borderline",
    )
    db.upsert_channel(
        conn,
        channel_id="UCcand1",
        name="Cand One",
        handle="/@cand1",
        status="candidate",
        representative_video_id="vc1",
    )
    db.upsert_channel(
        conn,
        channel_id="UCcand2",
        name="Cand Two",
        status="candidate",
        representative_video_id="vc2",
    )
    db.upsert_channel(
        conn,
        channel_id="UCcand_novid",
        name="Cand NoVid",
        status="candidate",
        representative_video_id=None,
    )
    conn.commit()
    conn.close()


def test_cmd_phase1_prep_wiring(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))
    db_path = str(tmp_path / "veins.db")
    _orig_connect = db.connect
    monkeypatch.setattr(
        db, "connect", lambda db_path=db_path: _orig_connect(db_path)
    )
    _seed_db(db_path)

    # init scaffold
    class InitArgs:
        run_id = "unit-p1"

    assert cr.cmd_init(InitArgs()) == 0

    requeue_calls: list[list[str]] = []
    park_calls: list[tuple[list[str], str]] = []
    fetch_calls: list[tuple[str, str]] = []

    def fake_requeue(ids):
        requeue_calls.append(list(ids))
        # simulate requeue: hold → candidate in tmp db
        conn = db.connect()
        for cid in ids:
            db.reset_to_candidate(conn, cid)
        conn.commit()
        conn.close()
        return 0

    def fake_park(ids, reason="no_captions_campaign"):
        park_calls.append((list(ids), reason))
        return 0

    def fake_fetch(transcripts_dir, status="candidate"):
        fetch_calls.append((transcripts_dir, status))
        # write only one transcript so the other becomes nosub
        Path(transcripts_dir).mkdir(parents=True, exist_ok=True)
        # after requeue we have UChold1, UCcand1, UCcand2 as candidates with video
        (Path(transcripts_dir) / "tx-UCcand1.txt").write_text(
            "transcript body", encoding="utf-8"
        )
        (Path(transcripts_dir) / "tx-UChold1.txt").write_text(
            "hold transcript", encoding="utf-8"
        )
        # UCcand2 deliberately missing → nosub
        return 0

    monkeypatch.setattr(cr, "call_requeue", fake_requeue)
    monkeypatch.setattr(cr, "call_park", fake_park)
    monkeypatch.setattr(cr, "call_fetch_transcripts", fake_fetch)

    class PrepArgs:
        run_id = "unit-p1"
        wave = None
        skip_fetch = False
        skip_requeue = False
        park_nosub = False  # default: write nosub.json, do not park
        template = None

    rc = cr.cmd_phase1_prep(PrepArgs())
    assert rc == 0

    # requeue called with the hold that has video
    assert requeue_calls
    assert requeue_calls[0] == ["UChold1"]

    assert fetch_calls
    assert fetch_calls[0][1] == "candidate"

    wdir = tmp_path / "campaign" / "unit-p1" / "wave-001"
    targets = json.loads((wdir / "targets.json").read_text(encoding="utf-8"))
    # 3 candidates with video after requeue (hold + 2 cands); novid excluded
    assert targets["count"] == 3
    ids = {t["channel_id"] for t in targets["items"]}
    assert ids == {"UChold1", "UCcand1", "UCcand2"}
    for t in targets["items"]:
        assert t["transcript_path"].endswith(f"tx-{t['channel_id']}.txt")

    nosub = json.loads((wdir / "nosub.json").read_text(encoding="utf-8"))
    assert nosub["channel_ids"] == ["UCcand2"]
    assert nosub["reason"] == "no_captions_campaign"
    # default does not park (opt-in via --park-nosub only)
    assert park_calls == []

    # batches only for channels with transcript (hold1, cand1) → BATCH_SIZE 12 → 1 batch
    batch_files = sorted((wdir / "batches").glob("batch-*.json"))
    assert len(batch_files) == 1
    batch = json.loads(batch_files[0].read_text(encoding="utf-8"))
    assert batch["batch_id"] == "B01"
    assert {i["channel_id"] for i in batch["items"]} == {"UChold1", "UCcand1"}
    assert (wdir / "batches" / "batch-01.prompt.md").is_file()

    state = json.loads(
        (tmp_path / "campaign" / "unit-p1" / "state.json").read_text(encoding="utf-8")
    )
    assert state["wave"] == 1
    assert state["phase1_done"] is False

    events = (
        (tmp_path / "campaign" / "unit-p1" / "events.jsonl")
        .read_text(encoding="utf-8")
        .strip()
        .splitlines()
    )
    assert any('"type": "phase1_prep"' in line for line in events)
    prep_ev = json.loads(next(l for l in events if '"type": "phase1_prep"' in l))
    assert prep_ev.get("park_nosub") is False


def test_cmd_phase1_prep_park_nosub_opt_in(tmp_path, monkeypatch):
    """--park-nosub parks missing-transcript channels after writing nosub.json."""
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))
    db_path = str(tmp_path / "veins.db")
    _orig_connect = db.connect
    monkeypatch.setattr(
        db, "connect", lambda db_path=db_path: _orig_connect(db_path)
    )
    _seed_db(db_path)
    assert cr.cmd_init(type("A", (), {"run_id": "unit-p1-park"})()) == 0

    park_calls: list[tuple[list[str], str]] = []

    def fake_park(ids, reason="no_captions_campaign"):
        park_calls.append((list(ids), reason))
        return 0

    def fake_fetch(transcripts_dir, status="candidate"):
        Path(transcripts_dir).mkdir(parents=True, exist_ok=True)
        (Path(transcripts_dir) / "tx-UCcand1.txt").write_text(
            "transcript body", encoding="utf-8"
        )
        return 0

    monkeypatch.setattr(cr, "call_requeue", lambda ids: 0)
    monkeypatch.setattr(cr, "call_park", fake_park)
    monkeypatch.setattr(cr, "call_fetch_transcripts", fake_fetch)

    class PrepArgs:
        run_id = "unit-p1-park"
        wave = None
        skip_fetch = False
        skip_requeue = True
        park_nosub = True
        template = None

    assert cr.cmd_phase1_prep(PrepArgs()) == 0
    nosub = json.loads(
        (tmp_path / "campaign" / "unit-p1-park" / "wave-001" / "nosub.json").read_text(
            encoding="utf-8"
        )
    )
    assert set(nosub["channel_ids"]) == {"UCcand2"}
    assert park_calls == [(["UCcand2"], "no_captions_campaign")]


def test_cmd_phase1_prep_skip_fetch_default_no_park(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))
    db_path = str(tmp_path / "veins.db")
    _orig_connect = db.connect
    monkeypatch.setattr(
        db, "connect", lambda db_path=db_path: _orig_connect(db_path)
    )
    _seed_db(db_path)
    assert cr.cmd_init(type("A", (), {"run_id": "unit-p1b"})()) == 0

    park_calls: list = []
    fetch_calls: list = []
    monkeypatch.setattr(cr, "call_requeue", lambda ids: 0)
    monkeypatch.setattr(
        cr, "call_park", lambda ids, reason="x": park_calls.append(ids) or 0
    )
    monkeypatch.setattr(
        cr,
        "call_fetch_transcripts",
        lambda *a, **k: fetch_calls.append(1) or 0,
    )

    class PrepArgs:
        run_id = "unit-p1b"
        wave = 2
        skip_fetch = True
        skip_requeue = True
        park_nosub = False  # default: nosub.json only
        template = None

    assert cr.cmd_phase1_prep(PrepArgs()) == 0
    assert fetch_calls == []
    assert park_calls == []

    wdir = tmp_path / "campaign" / "unit-p1b" / "wave-002"
    nosub = json.loads((wdir / "nosub.json").read_text(encoding="utf-8"))
    # no transcripts written → all candidates with video are nosub
    assert nosub["count"] == 2  # UCcand1, UCcand2 (skip requeue → hold not included)
    assert not list((wdir / "batches").glob("batch-*.json"))
    state = json.loads(
        (tmp_path / "campaign" / "unit-p1b" / "state.json").read_text(encoding="utf-8")
    )
    assert state["wave"] == 2
    # skip-fetch leaves candidates with video still pending re-fetch → not done
    assert state["phase1_done"] is False


def test_write_batches_from_targets(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))
    root = cl.init_run_dir("unit-wb")
    cl.write_json(
        str(Path(root) / "state.json"),
        {
            "run_id": "unit-wb",
            "phase": "phase1",
            "wave": 1,
            "auditions_p2": 0,
            "stop_reason": None,
            "dry_flags": [],
            "phase1_done": False,
            "inject_done": False,
        },
    )
    wdir = Path(cl.wave_dir("unit-wb", 1))
    tx_dir = wdir / "transcripts"
    tx_dir.mkdir(parents=True)
    (tx_dir / "tx-UCa.txt").write_text("a", encoding="utf-8")
    (tx_dir / "tx-UCb.txt").write_text("b", encoding="utf-8")
    cl.write_json(
        str(wdir / "targets.json"),
        {
            "count": 3,
            "items": [
                {
                    "channel_id": "UCa",
                    "name": "A",
                    "handle": None,
                    "video_id": "va",
                    "transcript_path": str(tx_dir / "tx-UCa.txt"),
                },
                {
                    "channel_id": "UCb",
                    "name": "B",
                    "handle": None,
                    "video_id": "vb",
                    "transcript_path": str(tx_dir / "tx-UCb.txt"),
                },
                {
                    "channel_id": "UCc",
                    "name": "C",
                    "handle": None,
                    "video_id": "vc",
                    "transcript_path": str(tx_dir / "tx-UCc.txt"),
                },
            ],
        },
    )

    class Args:
        run_id = "unit-wb"
        wave = 1
        batch_size = 1
        template = None

    assert cr.cmd_write_batches(Args()) == 0
    batch_files = sorted((wdir / "batches").glob("batch-*.json"))
    assert len(batch_files) == 2  # UCa, UCb only
    nosub = json.loads((wdir / "nosub.json").read_text(encoding="utf-8"))
    assert nosub["channel_ids"] == ["UCc"]


def test_requeue_in_chunks_respects_chunk_size(monkeypatch):
    seen: list[list[str]] = []

    def fake(ids):
        seen.append(list(ids))
        return 0

    monkeypatch.setattr(cr, "call_requeue", fake)
    ids = [f"UC{i}" for i in range(105)]
    assert cr.requeue_in_chunks(ids, chunk_size=50) == 0
    assert len(seen) == 3
    assert len(seen[0]) == 50
    assert len(seen[1]) == 50
    assert len(seen[2]) == 5

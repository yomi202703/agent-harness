# skills/veins/_dev/tests/test_campaign_roster_inject_expand_run.py
"""Tasks 7–10: inject, expand, run resume, report (mocked subprocess, tmp db).

Never touches production veins.db or live network discovery.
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


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


def _patch_db(tmp_path, monkeypatch) -> str:
    db_path = str(tmp_path / "veins.db")
    _orig = db.connect
    monkeypatch.setattr(db, "connect", lambda db_path=db_path: _orig(db_path))
    return db_path


def _init_campaign(tmp_path, monkeypatch, run_id: str = "unit-run") -> Path:
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))
    db_path = _patch_db(tmp_path, monkeypatch)
    conn = db.connect(db_path)
    db.init_db(conn)
    db.upsert_channel(
        conn,
        channel_id="UCroster1",
        name="Roster One",
        status="roster",
        representative_video_id="rep1",
    )
    db.update_channel_metadata(conn, "UCroster1", latest_video_id="lat1")
    db.upsert_channel(
        conn,
        channel_id="UCcand1",
        name="Cand One",
        status="candidate",
        representative_video_id="vc1",
    )
    conn.commit()
    conn.close()
    assert cr.cmd_init(type("A", (), {"run_id": run_id})()) == 0
    return tmp_path / "campaign" / run_id


def _mark_phase1_done(root: Path, wave: int = 1) -> None:
    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    state["phase1_done"] = True
    state["wave"] = wave
    state["phase"] = "phase1"
    (root / "state.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    # pretend wave was applied (stats present) so run does not AUDITION_NEEDED
    wdir = root / f"wave-{wave:03d}"
    wdir.mkdir(parents=True, exist_ok=True)
    (wdir / "stats.json").write_text(
        json.dumps(
            {
                "wave": wave,
                "phase": "phase1",
                "judged_count": 1,
                "new_roster_count": 0,
                "new_roster_ids": [],
                "pass": 0,
                "reject": 1,
                "hold": 0,
                "net_new_enqueued": 0,
                "dry": True,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# pure helpers
# ---------------------------------------------------------------------------


def test_resolve_seed_video_ids_prefers_latest(tmp_path, monkeypatch):
    db_path = _patch_db(tmp_path, monkeypatch)
    conn = db.connect(db_path)
    db.init_db(conn)
    db.upsert_channel(
        conn,
        channel_id="UCa",
        name="A",
        status="roster",
        representative_video_id="repA",
    )
    db.update_channel_metadata(conn, "UCa", latest_video_id="latA")
    db.upsert_channel(
        conn,
        channel_id="UCb",
        name="B",
        status="roster",
        representative_video_id="repB",
    )
    # no latest for UCb
    db.upsert_channel(
        conn,
        channel_id="UCc",
        name="C",
        status="roster",
        representative_video_id=None,
    )
    conn.commit()
    seeds = cr.resolve_seed_video_ids(conn, ["UCa", "UCb", "UCc", "UCmissing"])
    conn.close()
    assert seeds == ["latA", "repB"]


def test_load_new_roster_ids_from_file_and_prior_stats(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path / "campaign"))
    root = cl.init_run_dir("ids-run")
    cl.write_json(
        str(Path(root) / "state.json"),
        {
            "run_id": "ids-run",
            "phase": "phase2",
            "wave": 2,
            "auditions_p2": 0,
            "stop_reason": None,
            "dry_flags": [],
            "phase1_done": True,
            "inject_done": True,
        },
    )
    w1 = Path(cl.wave_dir("ids-run", 1))
    w1.mkdir(parents=True)
    (w1 / "stats.json").write_text(
        json.dumps({"new_roster_ids": ["UCx", "UCy"]}),
        encoding="utf-8",
    )
    assert cr.load_new_roster_ids("ids-run", 2) == ["UCx", "UCy"]

    f = tmp_path / "ids.json"
    f.write_text(json.dumps(["UCz"]), encoding="utf-8")
    assert cr.load_new_roster_ids("ids-run", 9, ids_file=str(f)) == ["UCz"]

    f2 = tmp_path / "ids2.json"
    f2.write_text(json.dumps({"new_roster_ids": ["UCq"]}), encoding="utf-8")
    assert cr.load_new_roster_ids("ids-run", 9, ids_file=str(f2)) == ["UCq"]


def test_build_report_markdown_sections():
    state = {
        "run_id": "r1",
        "stop_reason": "dry",
        "phase1_done": True,
        "inject_done": True,
    }
    snapshot = {
        "counts": {"roster": 10, "candidate": 5, "rejected": 2, "hold": 1},
        "ids": {"roster": ["UCold"]},
    }
    end = {"roster": 12, "candidate": 0, "rejected": 4, "hold": 0, "parked": 1}
    waves = [
        {
            "wave": 1,
            "phase": "phase1",
            "judged_count": 5,
            "pass": 2,
            "reject": 2,
            "hold": 1,
            "new_roster_count": 2,
            "net_new_enqueued": 0,
            "dry": False,
        },
        {
            "wave": 2,
            "phase": "phase2",
            "judged_count": 10,
            "pass": 1,
            "reject": 9,
            "hold": 0,
            "new_roster_count": 1,
            "net_new_enqueued": 3,
            "dry": True,
        },
    ]
    inject = {"s3": {"unresolved_count": 4}, "s3_unresolved_count": 4}
    md = cr.build_report_markdown(
        "r1", state, snapshot, end, waves, inject, regressed=[]
    )
    assert "停止理由" in md
    assert "`dry`" in md
    assert "roster 純増" in md
    assert "純増: 2" in md
    assert "Phase1" in md
    assert "judged: 5" in md
    assert "Phase2 yield" in md
    assert "| 2 | 10 | 1 | 3 | True |" in md
    assert "退行" in md
    assert "なし (0)" in md
    assert "unresolved handle 数: 4" in md
    assert "report / deep / curation" in md
    assert "未実行" in md


# ---------------------------------------------------------------------------
# Task 7: inject
# ---------------------------------------------------------------------------


def test_cmd_inject_mocked_scripts_writes_stats(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-inj")
    _mark_phase1_done(root)

    calls: list[list[str]] = []

    def fake_run(argv, *, cwd=None, dry_run=False):
        calls.append(list(argv))
        # Simulate S3 writing unresolved.json next to --out
        if "resolve_xpulse_yt.py" in " ".join(argv) or any(
            "resolve_xpulse_yt" in a for a in argv
        ):
            out_idx = argv.index("--out") + 1
            out_path = Path(argv[out_idx])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text("[]\n", encoding="utf-8")
            (out_path.parent / "unresolved.json").write_text(
                json.dumps(["ghost_handle"]),
                encoding="utf-8",
            )
            # pretend one net-new candidate
            conn = db.connect()
            db.upsert_channel(
                conn,
                channel_id="UCfrom-xpulse",
                name="From X",
                status="candidate",
                representative_video_id="vx",
            )
            conn.commit()
            conn.close()
        return {"returncode": 0, "cmd": list(argv), "stdout": "ok", "stderr": ""}

    monkeypatch.setattr(cr, "run_script", fake_run)

    class Args:
        run_id = "unit-inj"
        dry_run = False
        max_fetches = 80
        handles = str(tmp_path / "handles.txt")
        xpulse_limit = 3

    (tmp_path / "handles.txt").write_text("karpathy\n", encoding="utf-8")

    rc = cr.cmd_inject(Args())
    assert rc == 0
    assert len(calls) == 3

    # S1
    assert any("--from-roster" in c for c in calls)
    s1 = next(c for c in calls if "--from-roster" in c)
    assert "--max-hop" in s1 and s1[s1.index("--max-hop") + 1] == "1"
    assert "--repeat" in s1
    assert "--max-fetches" in s1 and s1[s1.index("--max-fetches") + 1] == "80"

    # S2
    s2 = next(c for c in calls if "search.py" in " ".join(c) or any(
        Path(a).name == "search.py" for a in c
    ))
    assert "--from-concepts" in s2
    assert "--window" in s2

    # S3 must pass --out and --apply
    s3 = next(
        c
        for c in calls
        if any("resolve_xpulse_yt" in a for a in c)
    )
    assert "--out" in s3
    assert "--apply" in s3
    out_path = s3[s3.index("--out") + 1]
    assert out_path.endswith("inject/xpulse-candidates.json")
    assert "--limit" in s3 and s3[s3.index("--limit") + 1] == "3"

    stats = json.loads((root / "inject" / "stats.json").read_text(encoding="utf-8"))
    assert stats["net_new_enqueued"] == 1
    assert stats["s3"]["unresolved_count"] == 1
    assert stats["s3_unresolved_count"] == 1
    assert stats["s1"]["max_fetches"] == 80
    assert stats["candidate_before"] == 1  # UCcand1
    assert stats["candidate_after"] == 2

    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    assert state["inject_done"] is True
    assert state["phase"] == "phase2"

    # second inject is no-op
    calls.clear()
    assert cr.cmd_inject(Args()) == 0
    assert calls == []


def test_cmd_inject_dry_run_no_subprocess(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-inj-dry")
    _mark_phase1_done(root)

    def boom(*a, **k):
        raise AssertionError("subprocess should not run when dry_run short-circuits")

    # dry_run path inside run_script should not call subprocess; still monkeypatch
    # run_script via default implementation with dry_run=True
    real = cr.run_script

    def tracking(argv, *, cwd=None, dry_run=False):
        assert dry_run is True
        return real(argv, cwd=cwd, dry_run=True)

    monkeypatch.setattr(cr, "run_script", tracking)

    class Args:
        run_id = "unit-inj-dry"
        dry_run = True
        max_fetches = None
        handles = str(tmp_path / "h.txt")
        xpulse_limit = None

    (tmp_path / "h.txt").write_text("# empty\n", encoding="utf-8")
    assert cr.cmd_inject(Args()) == 0
    stats = json.loads((root / "inject" / "stats.json").read_text(encoding="utf-8"))
    assert stats["dry_run"] is True
    assert stats["net_new_enqueued"] == 0


# ---------------------------------------------------------------------------
# Task 8: expand
# ---------------------------------------------------------------------------


def test_cmd_expand_empty_ids_noop(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-exp0")
    _mark_phase1_done(root)

    class Args:
        run_id = "unit-exp0"
        wave = 2
        new_roster_ids_file = None
        dry_run = True

    # no prior stats new_roster_ids
    assert cr.cmd_expand(Args()) == 0
    enq = json.loads(
        (root / "wave-002" / "enqueued.json").read_text(encoding="utf-8")
    )
    assert enq["net_new_enqueued"] == 0
    assert enq["new_roster_ids"] == []


def test_cmd_expand_seeds_and_net_new(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-exp")
    _mark_phase1_done(root)

    # prior wave stats with new roster
    (root / "wave-001" / "stats.json").write_text(
        json.dumps(
            {
                "wave": 1,
                "phase": "phase2",
                "new_roster_ids": ["UCroster1"],
                "judged_count": 1,
                "new_roster_count": 1,
                "net_new_enqueued": 0,
            }
        ),
        encoding="utf-8",
    )

    calls: list[list[str]] = []

    def fake_run(argv, *, cwd=None, dry_run=False):
        calls.append(list(argv))
        conn = db.connect()
        db.upsert_channel(
            conn,
            channel_id="UCnew-from-expand",
            name="Expanded",
            status="candidate",
            representative_video_id="vnew",
        )
        conn.commit()
        conn.close()
        return {"returncode": 0, "cmd": list(argv), "stdout": "", "stderr": ""}

    monkeypatch.setattr(cr, "run_script", fake_run)

    class Args:
        run_id = "unit-exp"
        wave = 2
        new_roster_ids_file = None
        dry_run = False

    assert cr.cmd_expand(Args()) == 0
    assert len(calls) == 1
    cmd = calls[0]
    assert "--seed" in cmd
    assert "lat1" in cmd  # prefers latest_video_id of UCroster1
    assert "--max-hop" in cmd and cmd[cmd.index("--max-hop") + 1] == "1"
    assert "--repeat" in cmd

    enq = json.loads(
        (root / "wave-002" / "enqueued.json").read_text(encoding="utf-8")
    )
    assert enq["net_new_enqueued"] == 1
    assert enq["seed_video_ids"] == ["lat1"]
    assert enq["new_roster_ids"] == ["UCroster1"]


def test_cmd_expand_from_ids_file(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-exp-f")
    ids_file = tmp_path / "new.json"
    ids_file.write_text(json.dumps(["UCroster1"]), encoding="utf-8")

    monkeypatch.setattr(
        cr,
        "run_script",
        lambda argv, **k: {
            "returncode": 0,
            "cmd": list(argv),
            "stdout": "",
            "stderr": "",
        },
    )

    class Args:
        run_id = "unit-exp-f"
        wave = 3
        new_roster_ids_file = str(ids_file)
        dry_run = False

    assert cr.cmd_expand(Args()) == 0
    enq = json.loads(
        (root / "wave-003" / "enqueued.json").read_text(encoding="utf-8")
    )
    assert enq["new_roster_ids"] == ["UCroster1"]
    assert "lat1" in enq["seed_video_ids"]


# ---------------------------------------------------------------------------
# Task 9: run loop
# ---------------------------------------------------------------------------


def test_cmd_run_phase1_audition_needed(tmp_path, monkeypatch, capsys):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-run-p1")

    # prep will find candidate with transcript
    def fake_fetch(transcripts_dir, status="candidate"):
        Path(transcripts_dir).mkdir(parents=True, exist_ok=True)
        (Path(transcripts_dir) / "tx-UCcand1.txt").write_text(
            "captions here", encoding="utf-8"
        )
        return 0

    monkeypatch.setattr(cr, "call_fetch_transcripts", fake_fetch)
    monkeypatch.setattr(cr, "call_requeue", lambda ids: 0)
    monkeypatch.setattr(cr, "call_park", lambda ids, reason="x": 0)

    class Args:
        run_id = "unit-run-p1"
        max_phase1_waves = 50
        skip_fetch = False
        skip_requeue = True
        park_nosub = True
        dry_scripts = True
        template = None
        handles = None
        xpulse_limit = None
        max_fetches = None

    rc = cr.cmd_run(Args())
    assert rc == cr.EXIT_AUDITION_NEEDED
    out = capsys.readouterr().out
    assert "AUDITION_NEEDED" in out
    assert "run_id=unit-run-p1" in out
    assert "wave=1" in out
    assert (root / "wave-001" / "batches" / "batch-01.json").is_file()

    # re-invoke without apply still AUDITION_NEEDED
    rc2 = cr.cmd_run(Args())
    assert rc2 == cr.EXIT_AUDITION_NEEDED


def test_cmd_run_resume_after_apply_to_inject_and_stop(
    tmp_path, monkeypatch, capsys
):
    """init → run AUDITION → fake verdicts → apply → run → inject dry → empty p2 → report."""
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-run-e2e")

    def fake_fetch(transcripts_dir, status="candidate"):
        Path(transcripts_dir).mkdir(parents=True, exist_ok=True)
        (Path(transcripts_dir) / "tx-UCcand1.txt").write_text(
            "captions", encoding="utf-8"
        )
        return 0

    monkeypatch.setattr(cr, "call_fetch_transcripts", fake_fetch)
    monkeypatch.setattr(cr, "call_requeue", lambda ids: 0)
    monkeypatch.setattr(cr, "call_park", lambda ids, reason="x": 0)

    # inject/expand scripts: dry via run_script dry_run, but also ensure no network
    monkeypatch.setattr(
        cr,
        "run_script",
        lambda argv, **k: {
            "returncode": 0,
            "cmd": list(argv),
            "stdout": "",
            "stderr": "",
        },
    )

    class RunArgs:
        run_id = "unit-run-e2e"
        max_phase1_waves = 50
        skip_fetch = False
        skip_requeue = True
        park_nosub = True
        dry_scripts = True
        template = None
        handles = str(tmp_path / "h.txt")
        xpulse_limit = 0
        max_fetches = None

    (tmp_path / "h.txt").write_text("", encoding="utf-8")

    assert cr.cmd_run(RunArgs()) == cr.EXIT_AUDITION_NEEDED

    # write fake verdict + apply
    vdir = root / "wave-001" / "verdicts"
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "batch-01.json").write_text(
        json.dumps(
            [
                {
                    "channel_id": "UCcand1",
                    "verdict": "reject",
                    "why": "unit-test reject",
                }
            ]
        ),
        encoding="utf-8",
    )

    class ApplyArgs:
        run_id = "unit-run-e2e"
        wave = 1
        phase = "phase1"

    assert cr.cmd_apply_wave(ApplyArgs()) == 0

    # After apply, no remaining candidates with transcripts → phase1 done on
    # next prep, then inject, then phase2 empty waves until dry stop + report.
    # Lower DRY_WAVES for speed in constants.
    constants = json.loads((root / "constants.json").read_text(encoding="utf-8"))
    constants["DRY_WAVES"] = 2
    constants["MAX_WAVES"] = 3
    (root / "constants.json").write_text(
        json.dumps(constants, indent=2) + "\n", encoding="utf-8"
    )

    # second run: may AUDITION again if prep finds nothing? candidates gone
    # (rejected). phase1 prep → 0 batches → phase1_done → inject → phase2 empty
    # waves → dry stop → report
    rc = cr.cmd_run(RunArgs())
    assert rc == 0

    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    assert state["phase1_done"] is True
    assert state["inject_done"] is True
    assert state["stop_reason"] in ("dry", "max_waves")
    assert (root / "REPORT.md").is_file()
    report = (root / "REPORT.md").read_text(encoding="utf-8")
    assert "停止理由" in report
    assert (root / "inject" / "stats.json").is_file()


def test_cmd_run_already_stopped_writes_report(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-stopped")
    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    state["stop_reason"] = "max_roster"
    state["phase1_done"] = True
    state["inject_done"] = True
    (root / "state.json").write_text(
        json.dumps(state, indent=2) + "\n", encoding="utf-8"
    )

    class Args:
        run_id = "unit-stopped"
        max_phase1_waves = 50
        skip_fetch = True
        skip_requeue = True
        park_nosub = False
        dry_scripts = True
        template = None
        handles = None
        xpulse_limit = None
        max_fetches = None

    assert cr.cmd_run(Args()) == 0
    assert (root / "REPORT.md").is_file()
    assert "max_roster" in (root / "REPORT.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Task 10: report
# ---------------------------------------------------------------------------


def test_cmd_report_from_synthetic_stats(tmp_path, monkeypatch):
    root = _init_campaign(tmp_path, monkeypatch, run_id="unit-rep")
    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    state["stop_reason"] = "max_auditions_p2"
    state["phase1_done"] = True
    state["inject_done"] = True
    (root / "state.json").write_text(
        json.dumps(state, indent=2) + "\n", encoding="utf-8"
    )

    w1 = root / "wave-001"
    w1.mkdir(parents=True)
    (w1 / "stats.json").write_text(
        json.dumps(
            {
                "wave": 1,
                "phase": "phase1",
                "judged_count": 3,
                "pass": 1,
                "reject": 1,
                "hold": 1,
                "new_roster_count": 1,
                "net_new_enqueued": 0,
                "dry": False,
            }
        ),
        encoding="utf-8",
    )
    w2 = root / "wave-002"
    w2.mkdir(parents=True)
    (w2 / "stats.json").write_text(
        json.dumps(
            {
                "wave": 2,
                "phase": "phase2",
                "judged_count": 8,
                "pass": 0,
                "reject": 8,
                "hold": 0,
                "new_roster_count": 0,
                "net_new_enqueued": 2,
                "dry": True,
            }
        ),
        encoding="utf-8",
    )
    inj = root / "inject"
    inj.mkdir()
    (inj / "stats.json").write_text(
        json.dumps({"s3_unresolved_count": 7, "s3": {"unresolved_count": 7}}),
        encoding="utf-8",
    )

    class Args:
        run_id = "unit-rep"

    assert cr.cmd_report(Args()) == 0
    md = (root / "REPORT.md").read_text(encoding="utf-8")
    assert "unit-rep" in md
    assert "max_auditions_p2" in md
    assert "Phase2 yield" in md
    assert "| 2 | 8 | 0 | 2 | True |" in md
    assert "unresolved handle 数: 7" in md
    assert "report / deep / curation" in md

# skills/veins/_dev/tests/test_campaign_lib.py
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from campaign_lib import (
    DEFAULTS,
    chunked,
    compute_apply_stats,
    is_dry_stop,
    is_wave_dry,
    merge_verdict_files,
    safety_stop,
)


def test_defaults_match_spec():
    assert DEFAULTS["DRY_WAVES"] == 3
    assert DEFAULTS["YIELD_TAU"] == 0.05
    assert DEFAULTS["ENQUEUE_EPS"] == 10
    assert DEFAULTS["MAX_WAVES"] == 12
    assert DEFAULTS["MAX_AUDITIONS_P2"] == 800
    assert DEFAULTS["MAX_ROSTER"] == 400
    assert DEFAULTS["BATCH_SIZE"] == 12
    assert DEFAULTS["REPEAT_RESAMPLE"] == 4


def test_is_wave_dry_both_conditions():
    c = DEFAULTS
    dry = {
        "new_roster_count": 0,
        "judged_count": 100,
        "net_new_enqueued": 5,
    }
    assert is_wave_dry(dry, c) is True
    wet = {
        "new_roster_count": 10,
        "judged_count": 100,
        "net_new_enqueued": 50,
    }
    assert is_wave_dry(wet, c) is False


def test_is_wave_dry_zero_judged_is_dry():
    assert is_wave_dry(
        {"new_roster_count": 0, "judged_count": 0, "net_new_enqueued": 0},
        DEFAULTS,
    )


def test_is_dry_stop_needs_consecutive_waves():
    assert is_dry_stop([True, True, True], DEFAULTS) is True
    assert is_dry_stop([True, True, False], DEFAULTS) is False
    assert is_dry_stop([True, True], DEFAULTS) is False


def test_safety_stop_reasons():
    c = DEFAULTS
    assert safety_stop({"waves": 12, "auditions_p2": 0, "roster_count": 0}, c) == "max_waves"
    assert safety_stop({"waves": 1, "auditions_p2": 800, "roster_count": 0}, c) == "max_auditions_p2"
    assert safety_stop({"waves": 1, "auditions_p2": 0, "roster_count": 400}, c) == "max_roster"
    assert safety_stop({"waves": 1, "auditions_p2": 0, "roster_count": 100}, c) is None


def test_chunked_and_merge(tmp_path):
    assert chunked([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
    p1 = tmp_path / "a.json"
    p2 = tmp_path / "b.json"
    p1.write_text('[{"channel_id":"UCa","verdict":"pass","why":"x"}]', encoding="utf-8")
    p2.write_text('[{"channel_id":"UCb","verdict":"reject","why":"y"}]', encoding="utf-8")
    merged = merge_verdict_files([str(p1), str(p2)])
    assert len(merged) == 2
    assert {m["channel_id"] for m in merged} == {"UCa", "UCb"}


def test_init_run_dir_and_constants(tmp_path, monkeypatch):
    import campaign_lib as cl
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path))
    root = cl.init_run_dir("run-test")
    assert (tmp_path / "run-test" / "constants.json").is_file()
    c = cl.load_constants("run-test")
    assert c["BATCH_SIZE"] == 12
    path = cl.write_wave_stats("run-test", 1, {"judged_count": 3, "new_roster_count": 1, "net_new_enqueued": 0})
    assert path.endswith("wave-001/stats.json")
    cl.append_run_event("run-test", {"type": "wave_done", "wave": 1})
    assert (tmp_path / "run-test" / "events.jsonl").read_text(encoding="utf-8").strip()


def test_compute_apply_stats_fake_before_after():
    pre = {"UCold1", "UCold2"}
    post = {"UCold1", "UCold2", "UCnew1", "UCnew2"}
    merged = [
        {"channel_id": "UCnew1", "verdict": "pass", "why": "a"},
        {"channel_id": "UCnew2", "verdict": "pass", "why": "b"},
        {"channel_id": "UCrej", "verdict": "reject", "why": "c"},
        {"channel_id": "UChold", "verdict": "hold", "why": "d"},
        {"channel_id": "UCskip", "verdict": "unknown", "why": "e"},
    ]
    stats = compute_apply_stats(pre, post, merged)
    assert stats["judged_count"] == 5
    assert stats["new_roster_count"] == 2
    assert stats["new_roster_ids"] == ["UCnew1", "UCnew2"]
    assert stats["pass"] == 2
    assert stats["reject"] == 1
    assert stats["hold"] == 1


def test_compute_apply_stats_no_growth():
    pre = {"UCa"}
    post = {"UCa"}
    merged = [
        {"channel_id": "UCb", "verdict": "reject", "why": "x"},
        {"channel_id": "UCc", "verdict": "hold", "why": "y"},
    ]
    stats = compute_apply_stats(pre, post, merged)
    assert stats["judged_count"] == 2
    assert stats["new_roster_count"] == 0
    assert stats["new_roster_ids"] == []
    assert stats["pass"] == 0
    assert stats["reject"] == 1
    assert stats["hold"] == 1


def test_compute_apply_stats_empty_merged():
    stats = compute_apply_stats(set(), {"UCx"}, [])
    assert stats["judged_count"] == 0
    assert stats["new_roster_count"] == 1
    assert stats["new_roster_ids"] == ["UCx"]
    assert stats["pass"] == stats["reject"] == stats["hold"] == 0

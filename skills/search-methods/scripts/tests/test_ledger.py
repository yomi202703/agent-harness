import json

import pytest

from ledger import Ledger


def test_append_allocates_sequential_ids(tmp_path):
    led = Ledger(tmp_path)
    a = led.append("mechanism", {"what": "ladder", "prevents": "truncation"})
    b = led.append("mechanism", {"what": "union", "prevents": "double read"})
    assert a["id"] == "m-000001"
    assert b["id"] == "m-000002"
    assert a["rev"] == 1 and b["rev"] == 1


def test_revision_supersedes_without_rewriting(tmp_path):
    led = Ledger(tmp_path)
    first = led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                                     "status": "candidate"})
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "status": "admitted"}, record_id=first["id"])
    raw = (tmp_path / "mechanism.jsonl").read_text().splitlines()
    assert len(raw) == 2, "an update must append, never rewrite"
    assert json.loads(raw[0])["status"] == "candidate"
    latest = led.latest("mechanism")
    assert len(latest) == 1
    assert latest[0]["rev"] == 2
    assert latest[0]["status"] == "admitted"


def test_sighting_missing_span_becomes_a_reject(tmp_path):
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "claim": "walk windows",
        "collector": {"worker": "acq-paper", "model": "grok-4.5", "effort": "high"},
    })
    assert rec is None
    assert rej["reason"] == "missing_field:span"
    assert led.read("sighting") == []
    assert len(led.read("reject")) == 1
    assert rej["payload"]["claim"] == "walk windows"


def test_complete_sighting_is_accepted(tmp_path):
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "we walk the window",
        "claim": "walk windows",
        "collector": {"worker": "acq-paper", "model": "grok-4.5", "effort": "high"},
    })
    assert rej is None
    assert rec["id"] == "s-000001"
    assert rec["span_check"] == "unchecked"


def test_read_survives_a_blank_trailing_line(tmp_path):
    led = Ledger(tmp_path)
    led.append("window", {"window": "2026-06", "state": "open"})
    path = tmp_path / "window.jsonl"
    path.write_text(path.read_text() + "\n\n")
    assert len(led.read("window")) == 1

from audit import audit
from ledger import Ledger
from window import close_window, open_window


def _complete_window(led, month="2026-06"):
    # date_complete is required since Task 2; True for a fully closed past month.
    open_window(led, 1, month, True)
    close_window(led, 1, month, "complete",
                 surfaces={"paper": {"queries": ["q"], "hits": 1, "capped": False}},
                 new_mechanisms=1, new_contradictions=0)


def test_empty_ledger_is_unevaluated_not_pass(tmp_path):
    verdict, findings = audit(Ledger(tmp_path))
    assert verdict == "unevaluated"
    assert any("nothing to check" in f for f in findings)


def test_dangling_sighting_reference_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": ["s-000099"], "status": "candidate"})
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("s-000099" in f for f in findings)


def test_orphan_sighting_from_a_complete_window_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    })
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("orphan" in f for f in findings)


def test_orphan_sighting_from_an_open_window_is_not_a_finding(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    })
    verdict, findings = audit(led)
    assert verdict == "pass", findings


def test_admitted_mechanism_without_prevents_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    })
    led.append("mechanism", {"what": "ladder", "prevents": "",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("prevents" in f for f in findings)


def test_resolved_contradiction_without_a_cause_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    })
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "candidate"})
    led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000001"],
                                 "cause": "undecided", "resolution": "split",
                                 "dug_at": 1})
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("cause" in f for f in findings)


def test_consistent_ledger_passes(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    })
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert verdict == "pass", findings

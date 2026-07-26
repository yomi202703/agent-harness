from ledger import Ledger
from merge import merge_sightings
from worker import WorkerResult


def _sighting(led, claim, span):
    rec, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/x", "source_kind": "paper",
        "source_date": "2026-06-04", "primary": True, "span": span, "claim": claim,
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    })
    return rec


def _decision(payload):
    return lambda prompt, schema, label, **kw: WorkerResult(True, payload, None, label)


def _panel(same):
    return lambda subject, lenses=None, runner=None, max_workers=6: [
        {"lens": lens, "ok": True, "same": same, "grounds": "g"}
        for lens in ("attest", "refute", "primacy", "scope")]


def test_a_new_claim_opens_a_mechanism(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect an over-budget window", "we bisect the window")
    out = merge_sightings(led, 1, "2026-06", [sight],
                          runner=_decision({"decisions": [
                              {"sighting_id": sight["id"], "verdict": "new",
                               "mechanism_id": None,
                               "what": "bisect an over-budget window",
                               "prevents": "silent truncation at a cap",
                               "applies_to": {"surfaces": ["paper"], "period": "any",
                                              "premises": "the index reports a cap"}}]}),
                          panel_runner=_panel(True))
    assert len(out["new_mechanisms"]) == 1
    stored = led.latest("mechanism")[0]
    assert stored["status"] == "candidate"
    assert stored["sightings"] == [sight["id"]]
    assert stored["prevents"]


def test_attaching_to_an_existing_mechanism_needs_a_unanimous_panel(tmp_path):
    led = Ledger(tmp_path)
    first = _sighting(led, "bisect", "we bisect the window")
    mech = led.append("mechanism", {"what": "bisect", "prevents": "truncation",
                                    "applies_to": {"surfaces": ["paper"]},
                                    "sightings": [first["id"]], "status": "candidate",
                                    "verdicts": []})
    second = _sighting(led, "halve the window", "halve the window on overflow")
    out = merge_sightings(led, 1, "2026-06", [second],
                          runner=_decision({"decisions": [
                              {"sighting_id": second["id"], "verdict": "same",
                               "mechanism_id": mech["id"], "what": "bisect",
                               "prevents": "truncation",
                               "applies_to": {"surfaces": ["paper"]}}]}),
                          panel_runner=_panel(True))
    assert out["attached"] == [second["id"]]
    folded = {m["id"]: m for m in led.latest("mechanism")}[mech["id"]]
    assert sorted(folded["sightings"]) == sorted([first["id"], second["id"]])


def test_one_dissent_splits_instead_of_merging(tmp_path):
    led = Ledger(tmp_path)
    first = _sighting(led, "bisect", "we bisect the window")
    mech = led.append("mechanism", {"what": "bisect", "prevents": "truncation",
                                    "applies_to": {"surfaces": ["paper"]},
                                    "sightings": [first["id"]], "status": "candidate",
                                    "verdicts": []})
    second = _sighting(led, "halve the window", "halve the window on overflow")
    out = merge_sightings(led, 1, "2026-06", [second],
                          runner=_decision({"decisions": [
                              {"sighting_id": second["id"], "verdict": "same",
                               "mechanism_id": mech["id"], "what": "halve",
                               "prevents": "truncation",
                               "applies_to": {"surfaces": ["paper"]}}]}),
                          panel_runner=_panel(False))
    assert out["attached"] == []
    assert len(out["new_mechanisms"]) == 1, "a dissent keeps them apart"
    assert len(led.latest("mechanism")) == 2


def test_merge_worker_failure_raises_so_the_window_is_not_recorded_complete(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect", "we bisect the window")
    failed = lambda prompt, schema, label, **kw: WorkerResult(False, None, "boom", label)
    try:
        merge_sightings(led, 1, "2026-06", [sight], runner=failed,
                        panel_runner=_panel(True))
    except RuntimeError as exc:
        assert "boom" in str(exc)
    else:
        raise AssertionError("a failed merge must not return a quiet empty result")


def test_b4_empty_decisions_for_nonempty_batch_raises_naming_missing(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect", "we bisect the window")
    try:
        merge_sightings(led, 1, "2026-06", [sight],
                        runner=_decision({"decisions": []}),
                        panel_runner=_panel(True))
    except RuntimeError as exc:
        assert sight["id"] in str(exc)
        assert "missing" in str(exc).lower()
    else:
        raise AssertionError("empty decisions on a non-empty batch must raise")


def test_b5_duplicate_decision_for_one_sighting_raises(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect", "we bisect the window")
    body = {
        "sighting_id": sight["id"], "verdict": "new", "mechanism_id": None,
        "what": "bisect", "prevents": "truncation",
        "applies_to": {"surfaces": ["paper"]},
    }
    try:
        merge_sightings(led, 1, "2026-06", [sight],
                        runner=_decision({"decisions": [body, dict(body)]}),
                        panel_runner=_panel(True))
    except RuntimeError as exc:
        assert sight["id"] in str(exc)
        assert "duplicate" in str(exc).lower()
    else:
        raise AssertionError("duplicate decisions for one sighting must raise")


def test_b6_decision_naming_unknown_sighting_id_raises(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect", "we bisect the window")
    unknown = "s-999999"
    try:
        merge_sightings(led, 1, "2026-06", [sight],
                        runner=_decision({"decisions": [
                            {"sighting_id": unknown, "verdict": "new",
                             "mechanism_id": None, "what": "ghost",
                             "prevents": "nothing",
                             "applies_to": {"surfaces": ["paper"]}}]}),
                        panel_runner=_panel(True))
    except RuntimeError as exc:
        assert unknown in str(exc)
        assert "unknown" in str(exc).lower()
    else:
        raise AssertionError("a decision for an unknown sighting id must raise")

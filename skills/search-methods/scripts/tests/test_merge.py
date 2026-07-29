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


def _new_decision(sighting_id, what="claim", prevents="miss"):
    return {
        "sighting_id": sighting_id, "verdict": "new", "mechanism_id": None,
        "what": what, "prevents": prevents,
        "applies_to": {"surfaces": ["paper"]},
    }


def test_j1_chunk_size_20_on_45_sightings_makes_three_worker_calls(tmp_path):
    led = Ledger(tmp_path)
    sights = [
        _sighting(led, f"claim-{i}", f"span claim {i}") for i in range(45)
    ]
    calls = []

    def runner(prompt, schema, label, **kw):
        # Capture which sighting ids this call's prompt lists under New sightings.
        incoming = prompt.split("New sightings:\n", 1)[1].split("\n\nRules:", 1)[0]
        ids = []
        for line in incoming.splitlines():
            if "id=" not in line:
                continue
            # lines look like: - id='s-...' | claim=... | ...
            part = line.split("id=", 1)[1]
            raw = part.split(" | ", 1)[0].strip()
            if raw.startswith("'") and raw.endswith("'"):
                raw = raw[1:-1]
            elif raw.startswith('"') and raw.endswith('"'):
                raw = raw[1:-1]
            ids.append(raw)
        calls.append(ids)
        return WorkerResult(
            True,
            {"decisions": [_new_decision(sid, what=f"w-{i}")
                           for i, sid in enumerate(ids)]},
            None,
            label,
        )

    merge_sightings(led, 1, "2026-06", sights, runner=runner,
                    panel_runner=_panel(True), chunk_size=20)
    assert len(calls) == 3
    assert calls[0] == [s["id"] for s in sights[0:20]]
    assert calls[1] == [s["id"] for s in sights[20:40]]
    assert calls[2] == [s["id"] for s in sights[40:45]]


def test_j2_mechanism_from_chunk_one_visible_in_chunk_two_prompt(tmp_path):
    led = Ledger(tmp_path)
    s1 = _sighting(led, "first method", "first span")
    s2 = _sighting(led, "second method", "second span")
    prompts = []

    def runner(prompt, schema, label, **kw):
        prompts.append(prompt)
        # Decide new for every sighting listed in this prompt.
        incoming = prompt.split("New sightings:\n", 1)[1].split("\n\nRules:", 1)[0]
        decisions = []
        for line in incoming.splitlines():
            if "id=" not in line:
                continue
            part = line.split("id=", 1)[1]
            raw = part.split(" | ", 1)[0].strip()
            if raw.startswith("'") and raw.endswith("'"):
                raw = raw[1:-1]
            decisions.append(_new_decision(raw, what=f"opened-for-{raw}"))
        return WorkerResult(True, {"decisions": decisions}, None, label)

    merge_sightings(led, 1, "2026-06", [s1, s2], runner=runner,
                    panel_runner=_panel(True), chunk_size=1)
    assert len(prompts) == 2
    mechs = led.latest("mechanism")
    assert len(mechs) >= 1
    first_mech = mechs[0]
    # Chunk two's prompt must list the mechanism created by chunk one.
    assert first_mech["id"] in prompts[1]
    assert first_mech["what"] in prompts[1]


def test_j3_chunk_two_attaches_to_mechanism_created_in_chunk_one(tmp_path):
    led = Ledger(tmp_path)
    s1 = _sighting(led, "bisect over budget", "we bisect the window")
    s2 = _sighting(led, "halve the window", "halve the window on overflow")
    call_n = {"n": 0}
    mech_id_holder = {"id": None}

    def runner(prompt, schema, label, **kw):
        call_n["n"] += 1
        if call_n["n"] == 1:
            return WorkerResult(True, {"decisions": [
                _new_decision(s1["id"], what="bisect", prevents="truncation"),
            ]}, None, label)
        # Chunk two: attach to the mechanism opened by chunk one.
        mechs = led.latest("mechanism")
        assert mechs, "chunk one must have opened a mechanism before chunk two"
        mech_id_holder["id"] = mechs[0]["id"]
        return WorkerResult(True, {"decisions": [{
            "sighting_id": s2["id"], "verdict": "same",
            "mechanism_id": mechs[0]["id"],
            "what": "bisect", "prevents": "truncation",
            "applies_to": {"surfaces": ["paper"]},
        }]}, None, label)

    out = merge_sightings(led, 1, "2026-06", [s1, s2], runner=runner,
                          panel_runner=_panel(True), chunk_size=1)
    assert out["attached"] == [s2["id"]]
    assert len(out["new_mechanisms"]) == 1
    folded = {m["id"]: m for m in led.latest("mechanism")}[mech_id_holder["id"]]
    assert sorted(folded["sightings"]) == sorted([s1["id"], s2["id"]])


def test_j4_missing_decision_in_chunk_two_names_only_that_chunk(tmp_path):
    led = Ledger(tmp_path)
    s1 = _sighting(led, "one", "span one")
    s2 = _sighting(led, "two", "span two")
    call_n = {"n": 0}

    def runner(prompt, schema, label, **kw):
        call_n["n"] += 1
        if call_n["n"] == 1:
            return WorkerResult(True, {"decisions": [
                _new_decision(s1["id"], what="one"),
            ]}, None, label)
        # Chunk two: empty decisions - only s2 is missing.
        return WorkerResult(True, {"decisions": []}, None, label)

    try:
        merge_sightings(led, 1, "2026-06", [s1, s2], runner=runner,
                        panel_runner=_panel(True), chunk_size=1)
    except RuntimeError as exc:
        msg = str(exc)
        assert s2["id"] in msg
        assert s1["id"] not in msg
        assert "missing" in msg.lower()
    else:
        raise AssertionError("missing decision in chunk two must raise")


def test_j5_chunk_size_zero_or_negative_raises_value_error(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect", "we bisect the window")
    for bad in (0, -1, -20):
        try:
            merge_sightings(led, 1, "2026-06", [sight],
                            runner=_decision({"decisions": []}),
                            panel_runner=_panel(True), chunk_size=bad)
        except ValueError as exc:
            assert "chunk_size" in str(exc)
        else:
            raise AssertionError(f"chunk_size={bad!r} must raise ValueError")


def test_l1_decision_missing_verdict_raises_naming_index(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect", "we bisect the window")
    body = {
        "sighting_id": sight["id"], "mechanism_id": None,
        "what": "bisect", "prevents": "truncation",
        "applies_to": {"surfaces": ["paper"]},
    }
    try:
        merge_sightings(led, 1, "2026-06", [sight],
                        runner=_decision({"decisions": [body]}),
                        panel_runner=_panel(True))
    except RuntimeError as exc:
        msg = str(exc)
        assert "index 0" in msg
        assert "verdict" in msg
    else:
        raise AssertionError("decision missing verdict must raise RuntimeError")


def test_l2_decision_not_a_dict_raises_naming_index(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect", "we bisect the window")
    try:
        merge_sightings(led, 1, "2026-06", [sight],
                        runner=_decision({"decisions": ["not-an-object"]}),
                        panel_runner=_panel(True))
    except RuntimeError as exc:
        msg = str(exc)
        assert "index 0" in msg
        assert "object" in msg.lower() or "dict" in msg.lower() or "str" in msg
    else:
        raise AssertionError("non-dict decision must raise RuntimeError")

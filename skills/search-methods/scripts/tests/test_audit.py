from audit import audit
from ledger import Ledger
from window import close_window, open_window


def _complete_window(led, month="2026-06"):
    # date_complete is required since Task 2; True for a fully closed past month.
    open_window(led, 1, month, True)
    close_window(led, 1, month, "complete",
                 surfaces={"paper": {"queries": ["q"], "hits": 1, "capped": False}},
                 new_mechanisms=1, new_contradictions=0)


def _sighting_fields(generation=1, window="2026-06"):
    return {
        "generation": generation, "window": window, "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    }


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
    led.record_sighting(_sighting_fields())
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("orphan" in f for f in findings)


def test_orphan_sighting_from_an_open_window_is_not_a_finding(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    led.record_sighting(_sighting_fields())
    verdict, findings = audit(led)
    assert verdict == "pass", findings


def test_admitted_mechanism_without_prevents_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting(_sighting_fields())
    led.append("mechanism", {"what": "ladder", "prevents": "",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("prevents" in f for f in findings)


def test_resolved_contradiction_without_a_cause_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting(_sighting_fields())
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
    sight, _ = led.record_sighting(_sighting_fields())
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert verdict == "pass", findings


# --- Fix-round pins (Q1-Q6) ----------------------------------------------

def test_q1_string_generation_on_closed_window_fails(tmp_path):
    """Q1: closed window with string generation is a finding, not a silent pass."""
    led = Ledger(tmp_path)
    # Poison: write a closed window whose generation is the string "1".
    led.append("window", {
        "generation": "1",
        "window": "2026-06",
        "state": "complete",
        "date_complete": True,
        "surfaces": {},
        "new_mechanisms": 0,
        "new_contradictions": 0,
        "note": "",
    }, record_id="w-g1-2026-06")
    # Unreferenced sighting with int generation 1: previously missed as orphan
    # because ("1", window) != (1, window).
    led.append("sighting", {
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    }, record_id="s-000001")
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "w-g1-2026-06" in f and "generation" in f for f in findings
    ), findings


def test_q2_orphan_in_partial_not_finding_complete_is(tmp_path):
    """Q2: orphan in partial is normal; same sighting in complete is a finding."""
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "partial",
                 surfaces={"paper": {"queries": ["q"], "hits": 0, "capped": False}},
                 new_mechanisms=0, new_contradictions=0)
    sight, _ = led.record_sighting(_sighting_fields())
    verdict, findings = audit(led)
    assert verdict == "pass", findings
    assert not any("orphan" in f for f in findings)

    # Same sighting becomes an orphan once the window is complete.
    close_window(led, 1, "2026-06", "complete",
                 surfaces={"paper": {"queries": ["q"], "hits": 1, "capped": False}},
                 new_mechanisms=0, new_contradictions=0)
    verdict2, findings2 = audit(led)
    assert verdict2 == "fail"
    assert any("orphan" in f and sight["id"] in f for f in findings2), findings2


def test_q3_orphan_in_failed_window_is_not_a_finding(tmp_path):
    """Q3: orphan sighting in a failed window is not a finding."""
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "failed",
                 surfaces={"paper": {"queries": ["q"], "hits": 0, "capped": False}},
                 new_mechanisms=0, new_contradictions=0)
    led.record_sighting(_sighting_fields())
    verdict, findings = audit(led)
    assert verdict == "pass", findings
    assert not any("orphan" in f for f in findings)


def test_q4_sighting_with_no_window_record_fails(tmp_path):
    """Q4: sighting whose window has no window record is a real inconsistency."""
    led = Ledger(tmp_path)
    # Sighting only: no open/close, no window record at all.
    sight, _ = led.record_sighting(_sighting_fields())
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(sight["id"] in f for f in findings), findings
    assert any("window" in f for f in findings), findings


def test_q5_directory_where_sighting_jsonl_is_unevaluated(tmp_path):
    """Q5: directory where sighting.jsonl should be is unevaluated, not a crash."""
    led = Ledger(tmp_path)
    # Put a directory where the sighting ledger file should be.
    (tmp_path / "sighting.jsonl").mkdir()
    verdict, findings = audit(led)
    assert verdict == "unevaluated"
    assert any("sighting.jsonl" in f for f in findings), findings


def test_q6_contradictions_only_ledger_is_checked(tmp_path):
    """Q6: ledger holding only contradictions is checked, not unevaluated."""
    led = Ledger(tmp_path)
    led.append("contradiction", {
        "generation": 1, "between": ["m-000001", "m-000002"],
        "cause": "undecided", "resolution": "split", "dug_at": 1,
    })
    verdict, findings = audit(led)
    assert verdict == "fail", findings
    assert any("cause" in f for f in findings), findings


# --- Fix-round 2 pins (S1-S7) --------------------------------------------

def _write_jsonl(path, records):
    import json
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records),
        encoding="utf-8",
    )


def test_s1_mechanism_sightings_null_fails_without_raise(tmp_path):
    """S1: mechanism whose sightings is null is fail with a finding, not a raise."""
    led = Ledger(tmp_path)
    _complete_window(led)
    _write_jsonl(tmp_path / "mechanism.jsonl", [{
        "type": "mechanism", "id": "m-000001", "rev": 1,
        "ts": "2026-06-01T00:00:00+00:00",
        "what": "ladder", "prevents": "truncation",
        "applies_to": {"surfaces": ["paper"]},
        "sightings": None, "status": "candidate",
    }])
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "m-000001" in f and "sightings" in f for f in findings
    ), findings


def test_s2_mechanism_sightings_non_string_element_fails(tmp_path):
    """S2: mechanism whose sightings list contains a non-string is fail."""
    led = Ledger(tmp_path)
    _complete_window(led)
    _write_jsonl(tmp_path / "mechanism.jsonl", [{
        "type": "mechanism", "id": "m-000001", "rev": 1,
        "ts": "2026-06-01T00:00:00+00:00",
        "what": "ladder", "prevents": "truncation",
        "applies_to": {"surfaces": ["paper"]},
        "sightings": [1, "s-000001"], "status": "candidate",
    }])
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "m-000001" in f and "sightings" in f for f in findings
    ), findings


def test_s3_window_missing_state_fails_naming_field(tmp_path):
    """S3: window record with no state field is fail naming the field, not silence."""
    led = Ledger(tmp_path)
    _write_jsonl(tmp_path / "window.jsonl", [{
        "type": "window", "id": "w-g1-2026-06", "rev": 1,
        "ts": "2026-06-01T00:00:00+00:00",
        "generation": 1, "window": "2026-06",
        # deliberately no "state"
        "date_complete": True, "surfaces": {},
        "new_mechanisms": 0, "new_contradictions": 0, "note": "",
    }])
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "w-g1-2026-06" in f and "state" in f for f in findings
    ), findings


def test_s4_sighting_missing_generation_fails(tmp_path):
    """S4: sighting record with no generation field is fail."""
    led = Ledger(tmp_path)
    _complete_window(led)
    _write_jsonl(tmp_path / "sighting.jsonl", [{
        "type": "sighting", "id": "s-000001", "rev": 1,
        "ts": "2026-06-01T00:00:00+00:00",
        # deliberately no "generation"
        "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    }])
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "s-000001" in f and "generation" in f for f in findings
    ), findings


def test_s5_broken_symlink_sighting_jsonl_is_unevaluated(tmp_path):
    """S5: broken symlink where sighting.jsonl should be is unevaluated naming the file."""
    led = Ledger(tmp_path)
    target = tmp_path / "missing-target-does-not-exist"
    (tmp_path / "sighting.jsonl").symlink_to(target)
    verdict, findings = audit(led)
    assert verdict == "unevaluated"
    assert any("sighting.jsonl" in f for f in findings), findings


def test_s6_contradiction_missing_between_fails(tmp_path):
    """S6: contradiction whose between field is missing is fail."""
    led = Ledger(tmp_path)
    _write_jsonl(tmp_path / "contradiction.jsonl", [{
        "type": "contradiction", "id": "k-000001", "rev": 1,
        "ts": "2026-06-01T00:00:00+00:00",
        "generation": 1,
        # deliberately no "between"
        "cause": "undecided", "resolution": "undecided", "dug_at": 1,
    }])
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "k-000001" in f and "between" in f for f in findings
    ), findings


def test_s7_well_formed_ledger_still_passes(tmp_path):
    """S7: fully well-formed ledger still returns pass (schema has not made pass unreachable)."""
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting(_sighting_fields())
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert verdict == "pass", findings


# --- Fix-round 3 pins (U3-U6) --------------------------------------------

def test_u3_sighting_json_array_line_fails_or_unevaluated(tmp_path):
    """U3: sighting file with a JSON array line returns fail or unevaluated, no crash."""
    led = Ledger(tmp_path)
    (tmp_path / "sighting.jsonl").write_text("[1, 2]\n", encoding="utf-8")
    verdict, findings = audit(led)
    assert verdict in ("fail", "unevaluated"), findings
    assert findings


def test_u4_numeric_id_fails_naming_field(tmp_path):
    """U4: a record whose id is a number returns fail with a finding naming the field."""
    led = Ledger(tmp_path)
    _complete_window(led)
    _write_jsonl(tmp_path / "mechanism.jsonl", [{
        "type": "mechanism", "id": 42, "rev": 1,
        "ts": "2026-06-01T00:00:00+00:00",
        "what": "ladder", "prevents": "truncation",
        "applies_to": {"surfaces": ["paper"]},
        "sightings": [], "status": "candidate",
    }])
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "id" in f and ("42" in f or "int" in f) for f in findings
    ), findings


def test_u5_window_new_mechanisms_list_fails(tmp_path):
    """U5: a window whose new_mechanisms is a list returns fail."""
    led = Ledger(tmp_path)
    _write_jsonl(tmp_path / "window.jsonl", [{
        "type": "window", "id": "w-g1-2026-06", "rev": 1,
        "ts": "2026-06-01T00:00:00+00:00",
        "generation": 1, "window": "2026-06", "state": "complete",
        "date_complete": True, "surfaces": {},
        "new_mechanisms": [1], "new_contradictions": 0, "note": "",
    }])
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "w-g1-2026-06" in f and "new_mechanisms" in f for f in findings
    ), findings


def test_u6_well_formed_ledger_still_passes(tmp_path):
    """U6: a fully well formed ledger still returns pass."""
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting(_sighting_fields())
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert verdict == "pass", findings


# --- Empty-observation corroboration pins (E17-E19) ----------------------

def test_e17_complete_window_with_uncorroborated_empty_surface_is_a_finding(
        tmp_path):
    """Complete window with empty surface and no empty_corroborated is fail."""
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "complete",
                 surfaces={
                     "x": {
                         "queries": ["broad"],
                         "hits": 0,
                         "capped": False,
                         "attempts": [
                             {"attempt": 1, "state": "complete",
                              "accepted": 0, "rejected": 0, "hits": 0},
                         ],
                     },
                 },
                 new_mechanisms=0, new_contradictions=0)
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "empty" in f and "empty_corroborated" in f for f in findings
    ), findings


def test_e18_corroborated_empty_surface_is_not_a_finding(tmp_path):
    """empty_corroborated True on an empty complete surface is not a finding."""
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "complete",
                 surfaces={
                     "x": {
                         "queries": ["q1", "q2"],
                         "hits": 0,
                         "capped": False,
                         "empty_corroborated": True,
                         "attempts": [
                             {"attempt": 1, "state": "complete",
                              "accepted": 0, "rejected": 0, "hits": 0},
                             {"attempt": 2, "state": "complete",
                              "accepted": 0, "rejected": 0, "hits": 0},
                         ],
                     },
                 },
                 new_mechanisms=0, new_contradictions=0)
    verdict, findings = audit(led)
    assert verdict == "pass", findings
    assert not any("empty_corroborated" in f for f in findings)


def test_e19_empty_surface_with_sightings_present_is_not_a_finding(tmp_path):
    """Empty surface on complete window is fine when sightings exist for it."""
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "complete",
                 surfaces={
                     "x": {
                         "queries": ["q"],
                         "hits": 0,
                         "capped": False,
                         "attempts": [
                             {"attempt": 1, "state": "complete",
                              "accepted": 1, "rejected": 0, "hits": 0},
                         ],
                     },
                 },
                 new_mechanisms=0, new_contradictions=0)
    fields = _sighting_fields(window="2026-06")
    fields["surface"] = "x"
    sight, _ = led.record_sighting(fields)
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["x"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert not any(
        "empty" in f and "empty_corroborated" in f for f in findings
    ), findings
    assert verdict == "pass", findings


def test_e26_reject_only_complete_surface_is_not_a_finding(tmp_path):
    """Complete surface with only rejected rows is legitimate; not a finding."""
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "complete",
                 surfaces={
                     "x": {
                         "queries": ["q"],
                         "hits": 0,
                         "capped": False,
                         "attempts": [
                             {"attempt": 1, "state": "complete",
                              "accepted": 0, "rejected": 3, "hits": 0},
                         ],
                     },
                 },
                 new_mechanisms=0, new_contradictions=0)
    verdict, findings = audit(led)
    assert not any(
        "empty" in f and "empty_corroborated" in f for f in findings
    ), findings
    assert verdict == "pass", findings


def test_e27_malformed_attempts_does_not_suppress_the_finding(tmp_path):
    """Malformed attempts must not raise and must not hide the finding."""
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "complete",
                 surfaces={
                     "x": {
                         "queries": ["broad"],
                         "hits": 0,
                         "capped": False,
                         # Not a list of attempt dicts: defensive read only.
                         "attempts": "not-a-list",
                     },
                 },
                 new_mechanisms=0, new_contradictions=0)
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any(
        "empty" in f and "empty_corroborated" in f for f in findings
    ), findings


# --- reject ledger ---------------------------------------------------------
# Until 2026-07-30 the audit never loaded reject.jsonl: the rows were written
# faithfully and read by nothing.

def test_reject_with_no_reason_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    led.append("sighting", _sighting_fields())
    led.append("reject", {"reason": "", "window": "2026-06",
                          "surface": "paper", "payload": {}})

    verdict, findings = audit(led)

    assert verdict == "fail"
    assert any("has no reason" in f for f in findings)


def test_an_unhandled_reject_fails_the_audit(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    led.append("sighting", _sighting_fields())
    led.append("reject", {"reason": "unhandled:TypeError:not subscriptable",
                          "window": "2026-06", "surface": "paper",
                          "payload": {}})

    verdict, findings = audit(led)

    assert verdict == "fail"
    assert any("unhandled failure at the worker-data boundary" in f
               for f in findings)


def test_an_ordinary_field_reject_is_not_a_finding(tmp_path):
    """A row dropped on its own field rules is the reject ledger working.

    Asserted on the record id rather than the word "reject", because an
    unrelated rule's message ("... and it is not a reject") also carries it.
    """
    led = Ledger(tmp_path)
    _complete_window(led)
    led.append("sighting", _sighting_fields())
    rec = led.append("reject", {"reason": "missing_field:span",
                                "window": "2026-06", "surface": "paper",
                                "payload": {}})

    _, findings = audit(led)

    assert not [f for f in findings if rec["id"] in f]


def test_a_ledger_of_only_rejects_is_not_checked_content(tmp_path):
    led = Ledger(tmp_path)
    led.append("reject", {"reason": "missing_field:span", "window": "2026-06",
                          "surface": "paper", "payload": {}})

    verdict, findings = audit(led)

    assert verdict == "unevaluated"
    assert any("empty" in f for f in findings)

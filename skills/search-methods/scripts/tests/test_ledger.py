import json

import pytest

from ledger import Ledger


def _complete_sighting(**overrides):
    base = {
        "generation": 1,
        "window": "2026-06",
        "surface": "paper",
        "source_url": "https://example.org/p",
        "source_kind": "paper",
        "source_date": "2026-06-14",
        "primary": True,
        "span": "we walk the window",
        "claim": "walk windows",
        "collector": {
            "worker": "acq-paper",
            "model": "grok-4.5",
            "effort": "high",
        },
    }
    base.update(overrides)
    return base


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
    rec, rej = led.record_sighting(_complete_sighting())
    assert rej is None
    assert rec["id"] == "s-000001"
    assert rec["span_check"] == "unchecked"


def test_read_survives_a_blank_trailing_line(tmp_path):
    led = Ledger(tmp_path)
    led.append("window", {"window": "2026-06", "state": "open"})
    path = tmp_path / "window.jsonl"
    path.write_text(path.read_text() + "\n\n")
    assert len(led.read("window")) == 1


# --- F1 / T1, T2: span_check allowlist ---

def test_t1_span_check_ok_is_rejected(tmp_path):
    """A row whose span_check is 'ok' is rejected; no sighting is written."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(span_check="ok"))
    assert rec is None
    assert rej["reason"] == "bad_span_check:'ok'"
    assert led.read("sighting") == []
    assert len(led.read("reject")) == 1


def test_t2_missing_span_check_defaults_to_unchecked(tmp_path):
    """A row with no span_check is accepted and stored as 'unchecked'."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting())
    assert rej is None
    assert rec["span_check"] == "unchecked"


# --- F2 / T3, T4: require_existing ---

def test_t3_require_existing_unknown_id_raises(tmp_path):
    """append with require_existing True and an unknown id raises ValueError."""
    led = Ledger(tmp_path)
    with pytest.raises(ValueError, match="m-999999") as exc_info:
        led.append(
            "mechanism",
            {"what": "x"},
            record_id="m-999999",
            require_existing=True,
        )
    assert "m-999999" in str(exc_info.value)


def test_t4_require_existing_known_id_appends_rev2(tmp_path):
    """append with require_existing True and a known id appends revision 2."""
    led = Ledger(tmp_path)
    first = led.append("mechanism", {"what": "ladder", "status": "candidate"})
    second = led.append(
        "mechanism",
        {"what": "ladder", "status": "admitted"},
        record_id=first["id"],
        require_existing=True,
    )
    assert second["id"] == first["id"]
    assert second["id"] == "m-000001"
    assert second["rev"] == 2
    assert first["rev"] == 1
    assert second["status"] == "admitted"
    assert len(led.read("mechanism")) == 2


# --- F3 / T5, T6: latest last-line-wins on equal rev ---

def test_t5_equal_rev_last_line_wins(tmp_path):
    """Two lines sharing an id and the same rev fold to the LAST line."""
    led = Ledger(tmp_path)
    path = tmp_path / "mechanism.jsonl"
    first = {
        "type": "mechanism", "id": "m-000001", "rev": 1,
        "ts": "2026-01-01T00:00:00+00:00", "status": "first",
    }
    second = {
        "type": "mechanism", "id": "m-000001", "rev": 1,
        "ts": "2026-01-02T00:00:00+00:00", "status": "second",
    }
    path.write_text(
        json.dumps(first) + "\n" + json.dumps(second) + "\n",
        encoding="utf-8",
    )
    latest = led.latest("mechanism")
    assert len(latest) == 1
    assert latest[0]["status"] == "second"


def test_t6_folding_across_two_ids(tmp_path):
    """Folding works across two different ids each with two revisions."""
    led = Ledger(tmp_path)
    a1 = led.append("mechanism", {"what": "a", "n": 1})
    b1 = led.append("mechanism", {"what": "b", "n": 1})
    led.append("mechanism", {"what": "a", "n": 2}, record_id=a1["id"])
    led.append("mechanism", {"what": "b", "n": 2}, record_id=b1["id"])
    latest = led.latest("mechanism")
    assert len(latest) == 2
    by_id = {r["id"]: r for r in latest}
    assert set(by_id.keys()) == {a1["id"], b1["id"]}
    assert by_id[a1["id"]]["rev"] == 2
    assert by_id[a1["id"]]["n"] == 2
    assert by_id[b1["id"]]["rev"] == 2
    assert by_id[b1["id"]]["n"] == 2


def test_higher_rev_beats_later_lower_rev(tmp_path):
    """A higher rev wins even when a later line carries a lower rev."""
    led = Ledger(tmp_path)
    path = tmp_path / "mechanism.jsonl"
    higher_first = {
        "type": "mechanism", "id": "m-000001", "rev": 2,
        "ts": "2026-01-01T00:00:00+00:00", "status": "higher",
    }
    lower_later = {
        "type": "mechanism", "id": "m-000001", "rev": 1,
        "ts": "2026-01-02T00:00:00+00:00", "status": "lower-later",
    }
    path.write_text(
        json.dumps(higher_first) + "\n" + json.dumps(lower_later) + "\n",
        encoding="utf-8",
    )
    latest = led.latest("mechanism")
    assert len(latest) == 1
    assert latest[0]["id"] == "m-000001"
    assert latest[0]["rev"] == 2
    assert latest[0]["status"] == "higher"


# --- T7: accepted sighting on disk ---

def test_t7_accepted_sighting_on_disk_reject_empty(tmp_path):
    """An accepted sighting is on disk in sighting.jsonl; reject.jsonl empty."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting())
    assert rej is None
    assert rec is not None
    sighting_path = tmp_path / "sighting.jsonl"
    reject_path = tmp_path / "reject.jsonl"
    assert sighting_path.exists()
    lines = [ln for ln in sighting_path.read_text().splitlines() if ln.strip()]
    assert len(lines) == 1
    on_disk = json.loads(lines[0])
    assert on_disk["id"] == rec["id"]
    assert on_disk["claim"] == "walk windows"
    if reject_path.exists():
        assert reject_path.read_text().strip() == ""
    else:
        assert led.read("reject") == []


# --- T8, T9: append contract ---

def test_t8_unknown_kind_raises(tmp_path):
    """append with an unknown kind raises ValueError."""
    led = Ledger(tmp_path)
    with pytest.raises(ValueError, match="unknown record kind"):
        led.append("not-a-kind", {"x": 1})


def test_t9_appended_record_carries_type_id_rev_ts(tmp_path):
    """Every appended record carries type, id, rev, and ts."""
    led = Ledger(tmp_path)
    rec = led.append("window", {"window": "2026-06", "state": "open"})
    assert rec["type"] == "window"
    assert rec["id"]
    assert rec["rev"] == 1
    assert rec["ts"]


# --- F4 / T10, T11: field presence typing ---

def test_t10_span_empty_dict_is_rejected(tmp_path):
    """A row whose span is {} is rejected with reason bad_field:span."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(span={}))
    assert rec is None
    assert rej["reason"] == "bad_field:span"
    assert led.read("sighting") == []


def test_t11_primary_false_is_accepted(tmp_path):
    """primary False is still accepted."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(primary=False))
    assert rej is None
    assert rec is not None
    assert rec["primary"] is False


# --- F5 / T12: malformed line message ---

def test_t12_malformed_line_raises_valueerror_with_file_and_line(tmp_path):
    """A malformed line makes read raise ValueError naming file and line number."""
    led = Ledger(tmp_path)
    path = tmp_path / "mechanism.jsonl"
    good = {
        "type": "mechanism", "id": "m-000001", "rev": 1,
        "ts": "2026-01-01T00:00:00+00:00", "what": "ok",
    }
    path.write_text(
        json.dumps(good) + "\n" + "{not valid json\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc_info:
        led.read("mechanism")
    msg = str(exc_info.value)
    assert "line 2" in msg
    assert "mechanism.jsonl" in msg
    assert exc_info.value.__cause__ is not None


# --- Round 2: G1-G4 / U1-U14 ---

def test_u1_span_check_list_is_rejected_without_raise(tmp_path):
    """U1: span_check of [] is rejected with bad_span_check; no raise."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(span_check=[]))
    assert rec is None
    assert rej is not None
    assert rej["reason"] == "bad_span_check:[]"
    assert led.read("sighting") == []
    assert len(led.read("reject")) == 1


def test_u2_span_check_dict_is_rejected_without_raise(tmp_path):
    """U2: span_check of {} is rejected with bad_span_check; no raise."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(span_check={}))
    assert rec is None
    assert rej is not None
    assert rej["reason"] == "bad_span_check:{}"
    assert led.read("sighting") == []
    assert len(led.read("reject")) == 1


def test_u3_span_check_none_is_rejected_without_raise(tmp_path):
    """U3: span_check of None is rejected with bad_span_check; no raise."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(span_check=None))
    assert rec is None
    assert rej is not None
    assert rej["reason"] == "bad_span_check:None"
    assert led.read("sighting") == []
    assert len(led.read("reject")) == 1


def test_u4_legal_span_check_values_stored_unchanged(tmp_path):
    """U4: verified, mismatch, unfetchable are accepted and stored unchanged."""
    for value in ("verified", "mismatch", "unfetchable"):
        led = Ledger(tmp_path / value)
        rec, rej = led.record_sighting(_complete_sighting(span_check=value))
        assert rej is None, value
        assert rec is not None, value
        assert rec["span_check"] == value


def test_u5_latest_string_rev_raises_naming_id(tmp_path):
    """U5: a record whose rev is a string makes latest raise ValueError naming id."""
    led = Ledger(tmp_path)
    path = tmp_path / "mechanism.jsonl"
    path.write_text(
        json.dumps({
            "type": "mechanism", "id": "m-000007", "rev": "2",
            "ts": "2026-01-01T00:00:00+00:00", "what": "bad",
        }) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc_info:
        led.latest("mechanism")
    msg = str(exc_info.value)
    assert "m-000007" in msg
    assert "mechanism" in msg


def test_u6_latest_missing_rev_raises(tmp_path):
    """U6: a record whose rev is missing makes latest raise ValueError."""
    led = Ledger(tmp_path)
    path = tmp_path / "mechanism.jsonl"
    path.write_text(
        json.dumps({
            "type": "mechanism", "id": "m-000008",
            "ts": "2026-01-01T00:00:00+00:00", "what": "no-rev",
        }) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc_info:
        led.latest("mechanism")
    msg = str(exc_info.value)
    assert "m-000008" in msg
    assert "mechanism" in msg


def test_latest_bool_rev_true_raises(tmp_path):
    """rev True (bool) makes latest raise; bool is not accepted as int."""
    led = Ledger(tmp_path)
    path = tmp_path / "mechanism.jsonl"
    path.write_text(
        json.dumps({
            "type": "mechanism", "id": "m-000009", "rev": True,
            "ts": "2026-01-01T00:00:00+00:00", "what": "bool-rev",
        }) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc_info:
        led.latest("mechanism")
    msg = str(exc_info.value)
    assert "m-000009" in msg
    assert "mechanism" in msg
    assert "True" in msg


def test_u7_blank_window_is_rejected(tmp_path):
    """U7: a blank window is rejected with bad_field:window."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(window="   "))
    assert rec is None
    assert rej["reason"] == "bad_field:window"
    assert led.read("sighting") == []


def test_u8_non_string_surface_is_rejected(tmp_path):
    """U8: a non-string surface is rejected with bad_field:surface."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(surface=1))
    assert rec is None
    assert rej["reason"] == "bad_field:surface"
    assert led.read("sighting") == []


def test_u9_generation_bool_rejected_int_accepted(tmp_path):
    """U9: generation True is rejected; generation 1 is still accepted."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(generation=True))
    assert rec is None
    assert rej["reason"] == "bad_field:generation"
    assert led.read("sighting") == []

    rec2, rej2 = led.record_sighting(_complete_sighting(generation=1))
    assert rej2 is None
    assert rec2 is not None
    assert rec2["generation"] == 1


def test_u10_whitespace_only_span_is_rejected(tmp_path):
    """U10: a whitespace-only span is rejected with bad_field:span."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(span="   "))
    assert rec is None
    assert rej["reason"] == "bad_field:span"
    assert led.read("sighting") == []


def test_u11_collector_list_is_rejected(tmp_path):
    """U11: collector of [] is rejected with bad_field:collector."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(collector=[]))
    assert rec is None
    assert rej["reason"] == "bad_field:collector"
    assert led.read("sighting") == []


def test_u12_primary_int_is_rejected(tmp_path):
    """U12: primary of 1 is rejected with bad_field:primary."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(primary=1))
    assert rec is None
    assert rej["reason"] == "bad_field:primary"
    assert led.read("sighting") == []


def test_u13_append_unknown_id_default_creates_rev1(tmp_path):
    """U13: require_existing default and unknown id still creates revision 1."""
    led = Ledger(tmp_path)
    rec = led.append(
        "mechanism",
        {"what": "fresh"},
        record_id="m-000042",
    )
    assert rec["id"] == "m-000042"
    assert rec["rev"] == 1
    assert len(led.read("mechanism")) == 1


def test_u14_next_id_prefix_for_each_kind(tmp_path):
    """U14: next_id uses the right prefix for each of the five kinds."""
    led = Ledger(tmp_path)
    expected = {
        "sighting": "s-000001",
        "reject": "r-000001",
        "mechanism": "m-000001",
        "contradiction": "k-000001",
        "window": "w-000001",
    }
    for kind, want in expected.items():
        assert led.next_id(kind) == want, kind


# --- Round 3: H2 field matrix and fold pins ---

def test_h2_source_url_non_string_is_rejected(tmp_path):
    """source_url of a non-string is rejected with bad_field:source_url."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(source_url=123))
    assert rec is None
    assert rej["reason"] == "bad_field:source_url"
    assert led.read("sighting") == []


def test_h2_source_kind_non_string_is_rejected(tmp_path):
    """source_kind of a non-string is rejected with bad_field:source_kind."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(source_kind=["paper"]))
    assert rec is None
    assert rej["reason"] == "bad_field:source_kind"
    assert led.read("sighting") == []


def test_h2_source_date_non_string_is_rejected(tmp_path):
    """source_date of a non-string is rejected with bad_field:source_date."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(source_date=20260614))
    assert rec is None
    assert rej["reason"] == "bad_field:source_date"
    assert led.read("sighting") == []


def test_h2_claim_non_string_is_rejected(tmp_path):
    """claim of a non-string is rejected with bad_field:claim."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(claim={"text": "x"}))
    assert rec is None
    assert rej["reason"] == "bad_field:claim"
    assert led.read("sighting") == []


def test_h2_collector_empty_dict_is_rejected(tmp_path):
    """collector of {} is rejected with bad_field:collector."""
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(collector={}))
    assert rec is None
    assert rej["reason"] == "bad_field:collector"
    assert led.read("sighting") == []


# --- Lone UTF-16 surrogate in text fields (worker json.loads escape) ---

def test_lone_surrogate_span_round_trips(tmp_path):
    """A sighting whose span contains a lone surrogate writes and reads back unchanged."""
    lone = "\ud800"
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(span=lone))
    assert rej is None
    assert rec is not None
    assert rec["span"] == lone
    rows = led.read("sighting")
    assert len(rows) == 1
    assert rows[0]["span"] == lone


def test_lone_surrogate_in_invalid_row_becomes_reject(tmp_path):
    """Same lone surrogate in an otherwise invalid row yields a reject, not an exception."""
    lone = "\ud800"
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting(_complete_sighting(span=lone, primary=1))
    assert rec is None
    assert rej is not None
    assert rej["reason"] == "bad_field:primary"
    assert led.read("sighting") == []
    rejects = led.read("reject")
    assert len(rejects) == 1
    assert rejects[0]["payload"]["span"] == lone


# --- Fix-round 3: ledger record must be a JSON object (U1, U2) ------------

def test_r3_u1_json_array_line_raises_valueerror(tmp_path):
    """U1: a line containing a JSON array makes read raise ValueError naming file and line."""
    led = Ledger(tmp_path)
    path = tmp_path / "mechanism.jsonl"
    path.write_text("[1, 2, 3]\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc_info:
        led.read("mechanism")
    msg = str(exc_info.value)
    assert "line 1" in msg
    assert "mechanism.jsonl" in msg


def test_r3_u2_bare_number_line_raises_valueerror(tmp_path):
    """U2: a line containing a bare number makes read raise ValueError naming file and line."""
    led = Ledger(tmp_path)
    path = tmp_path / "sighting.jsonl"
    path.write_text("42\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc_info:
        led.read("sighting")
    msg = str(exc_info.value)
    assert "line 1" in msg
    assert "sighting.jsonl" in msg

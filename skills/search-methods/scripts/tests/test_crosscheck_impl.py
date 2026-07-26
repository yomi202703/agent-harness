from crosscheck_impl import (CROSSCHECK_SCHEMA, IMPL_LENSES, TARGET_SKILLS,
                             crosscheck, rank)
from ledger import Ledger
from worker import WorkerResult


def _mech(led, what):
    return led.append("mechanism", {"what": what, "prevents": "missed material",
                                    "applies_to": {"surfaces": ["paper"]},
                                    "sightings": ["s-000001"], "status": "admitted"})


def test_three_lenses_and_the_seven_targets():
    assert set(IMPL_LENSES) == {"implemented", "missing", "conflict"}
    assert "arxiv" in TARGET_SKILLS and "gh-seek" in TARGET_SKILLS
    assert len(TARGET_SKILLS) == 7


def test_schema_requires_a_file_line_for_implemented_and_conflict():
    props = CROSSCHECK_SCHEMA["properties"]["findings"]["items"]
    assert "where" in props["required"]
    assert "lens" in props["required"]


def test_conflict_outranks_missing_outranks_implemented():
    findings = [{"lens": "implemented", "where": "a.py:1"},
                {"lens": "conflict", "where": "b.py:2"},
                {"lens": "missing", "where": ""}]
    assert [f["lens"] for f in rank(findings)] == ["conflict", "missing", "implemented"]


def test_an_implemented_finding_without_a_location_is_downgraded_to_missing(tmp_path):
    led = Ledger(tmp_path)
    _mech(led, "bisect an over-budget window")
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"findings": [{"lens": "implemented", "mechanism_id": "m-000001",
                             "where": "", "detail": "feels covered"}]}, None, label)
    out = crosscheck(led, 1, "/repo", runner=runner)
    assert out[0]["lens"] == "missing"
    assert "no location" in out[0]["detail"]


def test_a_failed_lens_is_reported_not_swallowed(tmp_path):
    led = Ledger(tmp_path)
    _mech(led, "bisect")

    def runner(prompt, schema, label, **kw):
        if label.endswith("conflict"):
            return WorkerResult(False, None, "timeout", label)
        return WorkerResult(True, {"findings": []}, None, label)
    out = crosscheck(led, 1, "/repo", runner=runner)
    failures = [f for f in out if f["lens"] == "unevaluated"]
    assert len(failures) == 1
    assert "timeout" in failures[0]["detail"]


def test_d4_whitespace_where_on_implemented_is_downgraded_to_missing(tmp_path):
    # D4: whitespace-only where is absent, same as empty string.
    led = Ledger(tmp_path)
    _mech(led, "bisect an over-budget window")
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"findings": [{"lens": "implemented", "mechanism_id": "m-000001",
                             "where": "   \t  ", "detail": "feels covered"}]},
        None, label)
    out = crosscheck(led, 1, "/repo", runner=runner)
    assert out[0]["lens"] == "missing"
    assert "no location" in out[0]["detail"]


def test_l3_malformed_finding_is_unevaluated_good_rows_kept(tmp_path):
    led = Ledger(tmp_path)
    _mech(led, "bisect")
    good = {
        "lens": "missing", "mechanism_id": "m-000001",
        "where": "skills/x.py:1", "detail": "not present",
    }
    bad = {
        "mechanism_id": "m-000001", "where": "skills/y.py:2",
        "detail": "no lens key",
    }

    def runner(prompt, schema, label, **kw):
        if label.endswith("missing"):
            return WorkerResult(
                True, {"findings": [good, bad]}, None, label)
        return WorkerResult(True, {"findings": []}, None, label)

    out = crosscheck(led, 1, "/repo", runner=runner)
    uneval = [f for f in out if f["lens"] == "unevaluated"]
    kept = [f for f in out if f["lens"] == "missing"
            and f.get("mechanism_id") == "m-000001"]
    assert len(kept) == 1
    assert kept[0]["detail"] == "not present"
    assert len(uneval) == 1
    assert "index 1" in uneval[0]["detail"]
    assert "lens" in uneval[0]["detail"]

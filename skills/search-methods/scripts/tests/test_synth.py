from ledger import Ledger
from synth import generate, validate
from view import render


def _seed(tmp_path):
    led = Ledger(tmp_path)
    sight, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/a", "source_kind": "paper",
        "source_date": "2026-06-02", "primary": True,
        "span": "we bisect the window when a predicate exceeds the cap",
        "claim": "bisect an over-budget window",
        "collector": {"worker": "w", "model": "grok-4.5", "effort": "high"},
    })
    led.append("mechanism", {"what": "bisect an over-budget window",
                             "prevents": "silent truncation at a cap",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted",
                             "verdicts": []})
    led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000001"],
                                 "what_conflicts": "cap size differs",
                                 "evidence": [sight["id"]], "cause": "undecided",
                                 "resolution": "undecided", "grounds": "",
                                 "dug_at": None})
    return led


def test_generated_document_carries_ids_and_the_undecided_section(tmp_path):
    led = _seed(tmp_path)
    text = generate(led)
    assert "m-000001" in text
    assert "silent truncation at a cap" in text
    assert "undecided" in text.lower()
    assert "k-000001" in text


def test_generated_document_validates_against_its_own_ledger(tmp_path):
    led = _seed(tmp_path)
    verdict, findings = validate(led, generate(led))
    assert verdict == "pass", findings


def test_a_hand_added_claim_is_refused(tmp_path):
    led = _seed(tmp_path)
    tampered = generate(led) + "\n## m-000042 relevance ranking beats enumeration\n"
    verdict, findings = validate(led, tampered)
    assert verdict == "fail"
    assert any("m-000042" in f for f in findings)


def test_a_misquoted_span_is_refused(tmp_path):
    led = _seed(tmp_path)
    tampered = generate(led).replace("we bisect the window when a predicate exceeds the cap",
                                     "we always bisect the window")
    verdict, findings = validate(led, tampered)
    assert verdict == "fail"
    assert any("span" in f for f in findings)


def test_validating_against_an_empty_ledger_is_unevaluated(tmp_path):
    verdict, findings = validate(Ledger(tmp_path), "# anything")
    assert verdict == "unevaluated"


def test_view_renders_yaml_without_touching_the_jsonl(tmp_path):
    led = _seed(tmp_path)
    text = render(led)
    assert "m-000001" in text
    assert "prevents:" in text
    raw = (tmp_path / "mechanism.jsonl").read_text()
    assert raw.count("\n") == 1

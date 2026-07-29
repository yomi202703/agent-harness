from acquire import SIGHTING_SCHEMA, acquire, build_prompt
from ledger import Ledger
from worker import WorkerResult

GOOD = {
    "queries": ["search technique"],
    "hits": 2,
    "capped": False,
    "sightings": [
        {"source_url": "https://example.org/a", "source_kind": "paper",
         "source_date": "2026-06-02", "primary": True,
         "span": "we bisect the window when a predicate exceeds the cap",
         "claim": "bisect an over-budget window"},
        {"source_url": "https://example.org/b", "source_kind": "paper",
         "source_date": "2026-06-11", "primary": False,
         "span": "", "claim": "union ids before triage"},
    ],
}


def test_prompt_names_the_window_and_forbids_paraphrase():
    prompt = build_prompt("paper", "2026-06", "search the literature")
    assert "2026-06" in prompt
    assert "verbatim" in prompt.lower()
    assert "search the literature" in prompt


def test_schema_requires_a_span():
    item = SIGHTING_SCHEMA["properties"]["sightings"]["items"]
    assert "span" in item["required"]
    assert "source_url" in item["required"]
    assert "source_date" in item["required"]


def test_accepted_and_rejected_are_both_recorded(tmp_path):
    led = Ledger(tmp_path)
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, GOOD, None, "acq-paper"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "complete"
    assert len(result["accepted"]) == 1
    assert len(result["rejected"]) == 1
    assert led.read("reject")[0]["reason"] == "missing_field:span"
    assert led.latest("sighting")[0]["span_check"] == "verified"


def test_worker_failure_makes_the_window_failed_not_empty(tmp_path):
    led = Ledger(tmp_path)
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(False, None, "timeout", "acq-paper"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "failed"
    assert result["error"] == "timeout"
    assert result["accepted"] == []
    assert led.read("sighting") == []


def test_mismatched_span_is_kept_at_a_lower_grade(tmp_path):
    led = Ledger(tmp_path)
    acquire(led, 1, "2026-06", "paper", "instructions",
            runner=lambda *a, **k: WorkerResult(True, GOOD, None, "acq-paper"),
            span_checker=lambda span, url, surface: "mismatch")
    stored = led.latest("sighting")
    assert len(stored) == 1, "a mismatch lowers the grade, it never deletes"
    assert stored[0]["span_check"] == "mismatch"


def test_b7_non_dict_sightings_entry_becomes_bad_row_type_reject(tmp_path):
    led = Ledger(tmp_path)
    payload = {
        "queries": ["q"],
        "hits": 1,
        "capped": False,
        "sightings": ["not-a-dict-row"],
    }
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, payload, None, "acq"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "complete"
    assert result["accepted"] == []
    assert len(result["rejected"]) == 1
    assert result["rejected"][0]["reason"] == "bad_row_type"
    assert "not-a-dict-row" in result["rejected"][0]["payload"]
    assert led.read("sighting") == []
    assert led.read("reject")[0]["reason"] == "bad_row_type"


def test_b8_hits_positive_with_empty_sightings_is_complete(tmp_path):
    led = Ledger(tmp_path)
    payload = {
        "queries": ["q"],
        "hits": 12,
        "capped": False,
        "sightings": [],
    }
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, payload, None, "acq"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "complete"
    assert result["hits"] == 12
    assert result["accepted"] == []
    assert result["rejected"] == []
    assert led.read("sighting") == []


def test_f5_acquire_passes_max_turns_60(tmp_path):
    # Acquisition needs more turns than the worker default; pin the call site.
    led = Ledger(tmp_path)
    captured = {}

    def runner(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return WorkerResult(True, {
            "queries": ["q"], "hits": 0, "capped": False, "sightings": [],
        }, None, "acq")

    result = acquire(led, 1, "2026-06", "git", "instructions", runner=runner,
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "complete"
    assert captured["kwargs"].get("max_turns") == 60


def test_n1_empty_queries_list_is_failed_not_complete(tmp_path):
    # Worker said it searched nothing; must not look like a real empty result.
    led = Ledger(tmp_path)
    payload = {
        "queries": [],
        "hits": 0,
        "capped": False,
        "sightings": [],
    }
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, payload, None, "acq"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "failed"
    assert result["error"] == "worker reported no queries"
    assert result["accepted"] == []
    assert result["rejected"] == []
    assert led.read("sighting") == []


def test_n2_one_query_zero_sightings_is_complete(tmp_path):
    # A search that ran and found nothing is still a real result.
    led = Ledger(tmp_path)
    payload = {
        "queries": ["methodology survey"],
        "hits": 0,
        "capped": False,
        "sightings": [],
    }
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, payload, None, "acq"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "complete"
    assert result["error"] is None
    assert result["queries"] == ["methodology survey"]
    assert result["hits"] == 0
    assert result["accepted"] == []
    assert result["rejected"] == []
    assert led.read("sighting") == []


def test_n3_missing_queries_key_is_failed(tmp_path):
    led = Ledger(tmp_path)
    payload = {
        "hits": 0,
        "capped": False,
        "sightings": [],
    }
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, payload, None, "acq"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "failed"
    assert result["error"] == "worker reported no queries"
    assert led.read("sighting") == []


def test_n4_queries_as_string_is_failed(tmp_path):
    led = Ledger(tmp_path)
    payload = {
        "queries": "not-a-list",
        "hits": 0,
        "capped": False,
        "sightings": [],
    }
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, payload, None, "acq"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "failed"
    assert result["error"] == "worker reported no queries"
    assert result["queries"] == []
    assert led.read("sighting") == []


def test_n5_queries_and_sightings_still_complete(tmp_path):
    # Regression: normal success path with queries and sightings unchanged.
    led = Ledger(tmp_path)
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, GOOD, None, "acq-paper"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "complete"
    assert result["error"] is None
    assert result["queries"] == ["search technique"]
    assert len(result["accepted"]) == 1
    assert len(result["rejected"]) == 1
    assert led.latest("sighting")[0]["span_check"] == "verified"


def test_r10_acquire_reports_resumes(tmp_path):
    # Resume count must be visible on both success and failure paths so a
    # recovered cancelled turn cannot be mistaken for a silent retry.
    led = Ledger(tmp_path)

    ok = acquire(
        led, 1, "2026-06", "paper", "instructions",
        runner=lambda *a, **k: WorkerResult(
            True, GOOD, None, "acq-paper", resumes=1,
        ),
        span_checker=lambda span, url, surface: "verified",
    )
    assert ok["state"] == "complete"
    assert ok["resumes"] == 1

    failed = acquire(
        led, 1, "2026-06", "git", "instructions",
        runner=lambda *a, **k: WorkerResult(
            False, None, "structuredOutputError: cancelled", "acq-git",
            resumes=1,
        ),
        span_checker=lambda span, url, surface: "verified",
    )
    assert failed["state"] == "failed"
    assert failed["resumes"] == 1

from panel import LENSES, VERDICT_SCHEMA, convene, merge_allowed, panel_size
from worker import WorkerResult


def _runner(verdicts):
    calls = iter(verdicts)

    def runner(prompt, schema, label, **kwargs):
        return WorkerResult(True, next(calls), None, label)
    return runner


def test_lenses_are_distinct_and_cover_the_four_roles():
    assert set(LENSES) == {"attest", "refute", "primacy", "scope"}


def test_panel_sizes_follow_the_design():
    assert panel_size("mechanism") == 4
    assert panel_size("contradiction") == 6
    assert panel_size("recheck") == 3


def test_verdict_schema_demands_grounds():
    assert "grounds" in VERDICT_SCHEMA["required"]
    assert "same" in VERDICT_SCHEMA["required"]


def test_convene_records_one_verdict_per_lens():
    verdicts = [{"same": True, "grounds": "span matches"},
                {"same": True, "grounds": "no counter-condition found"},
                {"same": True, "grounds": "origin"},
                {"same": True, "grounds": "all surfaces"}]
    out = convene("subject text", LENSES, runner=_runner(verdicts))
    assert [v["lens"] for v in out] == list(LENSES)
    assert all(v["ok"] for v in out)


def test_a_failed_member_is_recorded_as_a_dissent_not_dropped():
    def runner(prompt, schema, label, **kwargs):
        if label.endswith("refute"):
            return WorkerResult(False, None, "timeout", label)
        return WorkerResult(True, {"same": True, "grounds": "g"}, None, label)
    out = convene("subject", LENSES, runner=runner)
    assert len(out) == 4
    failed = [v for v in out if not v["ok"]]
    assert len(failed) == 1
    allowed, why = merge_allowed(out)
    assert allowed is False
    assert "refute" in why


def test_merge_requires_unanimity():
    verdicts = [{"lens": "attest", "ok": True, "same": True, "grounds": "g"},
                {"lens": "refute", "ok": True, "same": True, "grounds": "g"},
                {"lens": "primacy", "ok": True, "same": True, "grounds": "g"},
                {"lens": "scope", "ok": True, "same": True, "grounds": "g"}]
    allowed, why = merge_allowed(verdicts)
    assert allowed is True


def test_one_dissent_keeps_them_apart():
    verdicts = [{"lens": "attest", "ok": True, "same": True, "grounds": "g"},
                {"lens": "refute", "ok": True, "same": False, "grounds": "differs"},
                {"lens": "primacy", "ok": True, "same": True, "grounds": "g"},
                {"lens": "scope", "ok": True, "same": True, "grounds": "g"}]
    allowed, why = merge_allowed(verdicts)
    assert allowed is False
    assert "refute" in why


def test_b1_empty_verdict_list_is_not_unanimity():
    allowed, why = merge_allowed([])
    assert allowed is False
    assert "no verdicts" in why


def test_b2_string_false_same_counts_as_dissent():
    verdicts = [{"lens": "attest", "ok": True, "same": "false", "grounds": "g"},
                {"lens": "refute", "ok": True, "same": True, "grounds": "g"},
                {"lens": "primacy", "ok": True, "same": True, "grounds": "g"},
                {"lens": "scope", "ok": True, "same": True, "grounds": "g"}]
    allowed, why = merge_allowed(verdicts)
    assert allowed is False
    assert "attest" in why
    assert "false" in why


def test_b3_missing_same_key_counts_as_dissent():
    verdicts = [{"lens": "attest", "ok": True, "grounds": "g"},
                {"lens": "refute", "ok": True, "same": True, "grounds": "g"},
                {"lens": "primacy", "ok": True, "same": True, "grounds": "g"},
                {"lens": "scope", "ok": True, "same": True, "grounds": "g"}]
    allowed, why = merge_allowed(verdicts)
    assert allowed is False
    assert "attest" in why

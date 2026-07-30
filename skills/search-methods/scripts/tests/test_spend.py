"""What a run consumed, from the envelope up to the window record.

The distinction every test here turns on: None means no invocation reported a
cost, 0.0 means one reported zero. Collapsing them would let a window whose CLI
printed no cost at all read as a window that was free.
"""

import json

from run_window import _sum_spend
from worker import _cost_from_envelope, run_worker

SCHEMA = {"type": "object", "required": ["ok"]}


def _envelope(**extra):
    body = {
        "text": '{"ok": true}',
        "stopReason": "EndTurn",
        "sessionId": "019f9d4f-9831-7330-bc6a-cc918eada7e2",
        "structuredOutput": {"ok": True},
    }
    body.update(extra)
    return json.dumps(body)


def test_a_ticks_are_preferred_over_the_float(tmp_path):
    # 307244000 ticks is 0.0307244 USD in the measured envelope.
    assert _cost_from_envelope(
        {"total_cost_usd_ticks": 307244000, "total_cost_usd": 0.9}
    ) == 307244000 / 1e9


def test_b_the_float_is_used_when_ticks_are_absent():
    assert _cost_from_envelope({"total_cost_usd": 0.25}) == 0.25


def test_c_an_absent_cost_is_none_not_zero():
    assert _cost_from_envelope({}) is None
    assert _cost_from_envelope({"total_cost_usd": None}) is None
    assert _cost_from_envelope({"total_cost_usd": True}) is None
    assert _cost_from_envelope(None) is None
    assert _cost_from_envelope({"total_cost_usd": 0}) == 0.0


def test_d_a_successful_call_carries_its_cost_and_session():
    def runner(cmd, timeout):
        return 0, _envelope(total_cost_usd=0.5), ""

    result = run_worker("p", SCHEMA, "label", runner=runner)

    assert result.ok
    assert result.cost_usd == 0.5
    assert result.invocations == 1
    assert result.session_id == "019f9d4f-9831-7330-bc6a-cc918eada7e2"


def test_e_a_resumed_call_sums_every_invocation():
    calls = []

    def runner(cmd, timeout):
        calls.append(cmd)
        if len(calls) == 1:
            # No structured output: this is the cancellation shape that resumes.
            return 0, json.dumps({
                "text": "", "stopReason": "Cancelled",
                "sessionId": "019f9d4f-9831-7330-bc6a-cc918eada7e2",
                "structuredOutputError": "model did not produce structured output",
                "total_cost_usd": 0.10,
            }), ""
        return 0, _envelope(total_cost_usd=0.05), ""

    result = run_worker("p", SCHEMA, "label", runner=runner)

    assert result.ok
    assert result.resumes == 1
    assert result.invocations == 2
    # The failed first invocation was billed too, so it is in the total.
    assert abs(result.cost_usd - 0.15) < 1e-12


def test_f_a_failed_call_still_reports_what_it_spent():
    def runner(cmd, timeout):
        return 0, json.dumps({
            "text": "", "stopReason": "EndTurn", "error": "boom",
            "total_cost_usd": 0.02,
        }), ""

    result = run_worker("p", SCHEMA, "label", runner=runner)

    assert not result.ok
    assert result.cost_usd == 0.02
    assert result.invocations == 1


def test_g_a_runner_that_raises_never_launched_anything():
    def runner(cmd, timeout):
        raise TimeoutError("no")

    result = run_worker("p", SCHEMA, "label", runner=runner)

    assert not result.ok
    assert result.cost_usd is None
    assert result.invocations == 0


def test_h_summing_keeps_unmeasured_distinct_from_free():
    unmeasured = [{"spend": {"cost_usd": None, "invocations": 2}}]
    assert _sum_spend(unmeasured) == {"cost_usd": None, "invocations": 2}

    free = [{"spend": {"cost_usd": 0.0, "invocations": 1}}]
    assert _sum_spend(free) == {"cost_usd": 0.0, "invocations": 1}


def test_i_summing_adds_what_is_known_and_ignores_what_is_not():
    entries = [
        {"spend": {"cost_usd": 0.25, "invocations": 1}},
        {"spend": {"cost_usd": None, "invocations": 3}},
        {"spend": {"cost_usd": 0.25, "invocations": 1}},
    ]
    assert _sum_spend(entries) == {"cost_usd": 0.5, "invocations": 5}


def test_j_records_with_no_spend_key_do_not_raise():
    assert _sum_spend([{}, None, {"spend": None}]) == {
        "cost_usd": None, "invocations": 0}
    assert _sum_spend([]) == {"cost_usd": None, "invocations": 0}
    assert _sum_spend(None) == {"cost_usd": None, "invocations": 0}


def test_k_a_bool_is_not_a_cost_and_not_an_invocation_count():
    entries = [{"spend": {"cost_usd": True, "invocations": True}}]
    assert _sum_spend(entries) == {"cost_usd": None, "invocations": 0}

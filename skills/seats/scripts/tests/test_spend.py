"""What one worker consumed, from the envelope up to its `WorkerResult`.

The distinction every test here turns on: None means no invocation reported a
cost, 0.0 means one reported zero. Collapsing them would let a call whose CLI
printed no cost at all read as a call that was free.

The four tests that summed spend across a window's records went with
`search-methods` on 2026-07-31 (d-ah-20260731-001): they exercised that skill's
`run_window._sum_spend`, which no longer exists. What is left is the launcher's
own half, the envelope up to one `WorkerResult`.
"""

import json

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


def test_h_a_successful_call_carries_its_tokens():
    def runner(cmd, timeout):
        return 0, _envelope(
            total_cost_usd=0.5,
            usage={
                "input_tokens": 100,
                "cache_read_input_tokens": 20,
                "output_tokens": 5,
            },
        ), ""

    result = run_worker("p", SCHEMA, "label", runner=runner)

    assert result.ok
    assert result.tokens == {
        "input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 5,
    }


def test_i_a_resumed_call_sums_every_invocation_tokens():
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
                "usage": {
                    "input_tokens": 100,
                    "cache_read_input_tokens": 10,
                    "output_tokens": 5,
                },
            }), ""
        return 0, _envelope(
            total_cost_usd=0.05,
            usage={
                "input_tokens": 50,
                "cache_read_input_tokens": 20,
                "output_tokens": 3,
            },
        ), ""

    result = run_worker("p", SCHEMA, "label", runner=runner)

    assert result.ok
    assert result.resumes == 1
    assert result.invocations == 2
    # Both invocations reported usage, so the total is their sum.
    assert result.tokens == {
        "input_tokens": 150, "cached_input_tokens": 30, "output_tokens": 8,
    }


def test_j_absent_usage_is_none_not_zeroes():
    def runner(cmd, timeout):
        return 0, _envelope(total_cost_usd=0.5), ""

    result = run_worker("p", SCHEMA, "label", runner=runner)

    assert result.ok
    assert result.tokens is None

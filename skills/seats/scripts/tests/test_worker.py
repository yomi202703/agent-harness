import json

import pytest

import worker
from worker import (WorkerResult, build_command, extract_payload, run_worker,
                    validate_object_list)

SCHEMA = {"type": "object", "properties": {"status": {"type": "string"}},
          "required": ["status"]}

SCHEMA_TWO = {
    "type": "object",
    "properties": {
        "status": {"type": "string"},
        "score": {"type": "number"},
    },
    "required": ["status", "score"],
}


def test_command_pins_the_model_and_effort():
    cmd = build_command("hello", SCHEMA, label="probe", model="grok-4.7",
                        effort="high", max_turns=5)
    assert cmd[0] == "grok"
    assert "-p" in cmd and "hello" in cmd
    assert cmd[cmd.index("-m") + 1] == "grok-4.7"
    assert cmd[cmd.index("--effort") + 1] == "high"
    assert cmd[cmd.index("--max-turns") + 1] == "5"
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == SCHEMA


def test_extract_payload_reads_a_bare_object():
    assert extract_payload('{"status": "ok"}') == {"status": "ok"}


def test_extract_payload_ignores_leading_noise():
    stdout = 'thinking about it\n{"status": "ok"}\n'
    assert extract_payload(stdout) == {"status": "ok"}


def test_extract_payload_returns_none_on_garbage():
    assert extract_payload("no json at all") is None


def test_extract_payload_reads_structured_output_envelope():
    # Shape measured in reference/grok-json.md
    stdout = json.dumps({
        "text": '{"status":"ok"}',
        "stopReason": "EndTurn",
        "structuredOutput": {"status": "ok"},
    })
    assert extract_payload(stdout) == {"status": "ok"}


def test_run_worker_reports_failure_instead_of_raising():
    def runner(cmd, timeout):
        raise TimeoutError("worker hung")
    result = run_worker("p", SCHEMA, label="acq-paper", runner=runner)
    assert isinstance(result, WorkerResult)
    assert result.ok is False
    assert result.payload is None
    assert "hung" in result.error
    assert result.label == "acq-paper"


def test_run_worker_reports_an_unparseable_payload_as_failure():
    def runner(cmd, timeout):
        return 0, "not json", ""
    result = run_worker("p", SCHEMA, label="acq-x", runner=runner)
    assert result.ok is False
    assert "unparseable" in result.error


def test_run_worker_prose_only_stdout_is_unparseable_not_empty():
    # grok -p can exit 0 after a tool call with only a narration line and no JSON.
    # That is not a worker that found nothing; it is an unparseable failure.
    def runner(cmd, timeout):
        return 0, "I'll search for that next.\n", ""
    result = run_worker("p", SCHEMA, label="acq-prose", runner=runner)
    assert result.ok is False
    assert result.payload is None
    assert "unparseable" in result.error
    assert result.label == "acq-prose"


def test_run_worker_nonzero_exit_is_failure_not_empty_result():
    def runner(cmd, timeout):
        return 2, "", "permission denied"
    result = run_worker("p", SCHEMA, label="acq-fail", runner=runner)
    assert result.ok is False
    assert result.payload is None
    assert "exit 2" in result.error
    assert "permission denied" in result.error


def test_run_worker_returns_the_payload_on_success():
    def runner(cmd, timeout):
        return 0, '{"status": "ok"}', ""
    result = run_worker("p", SCHEMA, label="acq-git", runner=runner)
    assert result.ok is True
    assert result.payload == {"status": "ok"}


# --- Fix-round pins (W1-W10) ---


def test_w1_empty_object_missing_required_status():
    def runner(cmd, timeout):
        return 0, "{}", ""
    result = run_worker("p", SCHEMA, label="w1", runner=runner)
    assert result.ok is False
    assert result.payload is None
    assert "status" in result.error
    assert "missing required" in result.error


def test_w2_payload_missing_one_of_two_required_keys():
    def runner(cmd, timeout):
        return 0, json.dumps({"status": "ok"}), ""
    result = run_worker("p", SCHEMA_TWO, label="w2", runner=runner)
    assert result.ok is False
    assert result.payload is None
    assert "score" in result.error
    assert "missing required" in result.error


def test_w3_required_keys_floor_allows_extra_keys():
    def runner(cmd, timeout):
        return 0, json.dumps({"status": "ok", "extra": 1, "noise": "x"}), ""
    result = run_worker("p", SCHEMA, label="w3", runner=runner)
    assert result.ok is True
    assert result.payload["status"] == "ok"
    assert result.payload["extra"] == 1


def test_w4_envelope_error_wins_over_text_field():
    def runner(cmd, timeout):
        return 0, json.dumps({
            "error": "model refused the schema",
            "text": '{"status":"ok"}',
            "stopReason": "EndTurn",
        }), ""
    result = run_worker("p", SCHEMA, label="w4", runner=runner)
    assert result.ok is False
    assert result.payload is None
    assert result.error == "model refused the schema"


def test_w5_stop_reason_included_when_no_payload():
    def runner(cmd, timeout):
        return 0, json.dumps({
            "text": "I will keep searching",
            "stopReason": "MaxTurns",
        }), ""
    result = run_worker("p", SCHEMA, label="w5", runner=runner)
    assert result.ok is False
    assert result.payload is None
    assert "MaxTurns" in result.error
    assert "unparseable" in result.error


def test_w6_non_serialisable_schema_raises_value_error_naming_schema():
    # Shape is valid so validation reaches the serialisation check.
    with pytest.raises(ValueError) as caught:
        build_command(
            "p",
            {"type": "object", "required": ["status"], "bad": object()},
            label="w6",
        )
    msg = str(caught.value)
    assert "schema" in msg
    assert "JSON serialisable" in msg or "JSON serializable" in msg


def test_w7_build_command_pins_boundary():
    cmd = build_command("probe-prompt", SCHEMA, label="w7",
                        model="grok-4.7", effort="high", max_turns=7)
    assert cmd[cmd.index("-m") + 1] == "grok-4.7"
    assert cmd[cmd.index("--effort") + 1] == "high"
    # No permission-mode flag: under auto the CLI cancels shell commands while
    # still exiting 0, and no --allow form lifts it (grok-manual.md §4.2).
    assert "--permission-mode" not in cmd
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == SCHEMA


def test_w8_structured_output_preferred_when_text_disagrees():
    stdout = json.dumps({
        "text": '{"status":"from-text"}',
        "stopReason": "EndTurn",
        "structuredOutput": {"status": "from-structured"},
    })
    assert extract_payload(stdout) == {"status": "from-structured"}

    def runner(cmd, timeout):
        return 0, stdout, ""
    result = run_worker("p", SCHEMA, label="w8", runner=runner)
    assert result.ok is True
    assert result.payload == {"status": "from-structured"}


def test_w9_double_encoded_text_alone_is_extracted():
    stdout = json.dumps({
        "text": '{"status":"ok"}',
        "stopReason": "EndTurn",
    })
    assert extract_payload(stdout) == {"status": "ok"}

    def runner(cmd, timeout):
        return 0, stdout, ""
    result = run_worker("p", SCHEMA, label="w9", runner=runner)
    assert result.ok is True
    assert result.payload == {"status": "ok"}


def test_w10_nonzero_exit_takes_priority_over_valid_stdout_payload():
    def runner(cmd, timeout):
        return 1, '{"status": "ok"}', "tool crashed"
    result = run_worker("p", SCHEMA, label="w10", runner=runner)
    assert result.ok is False
    assert result.payload is None
    assert "exit 1" in result.error
    assert "tool crashed" in result.error


# --- Fix-round 2 pins (X1-X6): schema validation before command build ---


def test_x1_schema_not_a_dict_raises_value_error_naming_schema():
    with pytest.raises(ValueError) as caught:
        build_command("p", ["not", "a", "dict"], label="x1")
    msg = str(caught.value)
    assert "schema" in msg
    assert "dict" in msg


def test_x2_schema_missing_required_key_raises_value_error():
    with pytest.raises(ValueError) as caught:
        build_command("p", {"type": "object"}, label="x2")
    msg = str(caught.value)
    assert "schema" in msg
    assert "required" in msg


def test_x3_schema_required_not_a_list_raises_value_error():
    with pytest.raises(ValueError) as caught:
        build_command(
            "p",
            {"type": "object", "required": "status"},
            label="x3",
        )
    msg = str(caught.value)
    assert "schema" in msg
    assert "required" in msg
    assert "list" in msg


def test_x4_schema_required_empty_raises_value_error():
    with pytest.raises(ValueError) as caught:
        build_command(
            "p",
            {"type": "object", "required": []},
            label="x4",
        )
    msg = str(caught.value)
    assert "schema" in msg
    assert "required" in msg
    assert "empty" in msg or "non-empty" in msg


def test_x5_schema_required_entry_not_string_raises_value_error():
    # Previously a dict entry could TypeError deep inside the floor
    # (unhashable key). Validation must raise ValueError at build_command.
    with pytest.raises(ValueError) as caught:
        build_command(
            "p",
            {"type": "object", "required": [{"not": "a string"}]},
            label="x5",
        )
    msg = str(caught.value)
    assert "schema" in msg
    assert "required" in msg
    assert "string" in msg


def test_x6_envelope_without_structured_output_or_text_rejected_by_floor():
    # extract_payload falls through to the whole object when neither
    # structuredOutput nor stopReason is present. With a non-empty required
    # list the floor must reject that object rather than accept it as payload.
    envelope = {
        "sessionId": "probe-session",
        "requestId": "probe-request",
        "usage": {"total_tokens": 1},
    }
    assert "structuredOutput" not in envelope
    assert "text" not in envelope
    assert extract_payload(json.dumps(envelope)) == envelope

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    result = run_worker("p", SCHEMA, label="x6", runner=runner)
    assert result.ok is False
    assert result.payload is None
    assert "missing required" in result.error
    assert "status" in result.error


# --- E2E pilot fix pins (F1-F4): first balanced object wins ---


def test_f1_text_field_same_object_concatenated_twice():
    # Pilot failure: text held the schema object repeated and concatenated so
    # json.loads on the whole field raised and extract_payload gave up.
    obj = {"queries": [], "hits": 0, "capped": False, "sightings": []}
    blob = json.dumps(obj) + json.dumps(obj)
    stdout = json.dumps({"text": blob, "stopReason": "EndTurn"})
    assert extract_payload(stdout) == obj


def test_f2_text_field_two_different_objects_takes_last_not_first():
    # Measured on 1.0.0: the model emits a "pending" placeholder object first
    # and the real answer after it. Taking the first returns the placeholder,
    # which satisfies the schema and reads as a healthy answer.
    placeholder = {"status": "pending", "hits": 0}
    answer = {"status": "second", "hits": 99}
    blob = json.dumps(placeholder) + json.dumps(answer)
    stdout = json.dumps({"text": blob, "stopReason": "end_turn"})
    assert extract_payload(stdout) == answer
    assert extract_payload(stdout) != placeholder


def test_f3_text_field_exactly_one_object():
    obj = {"status": "ok", "hits": 3}
    stdout = json.dumps({"text": json.dumps(obj), "stopReason": "EndTurn"})
    assert extract_payload(stdout) == obj


def test_f4_raw_stdout_fallback_takes_last_of_two():
    first = {"status": "first"}
    second = {"status": "second"}
    stdout = json.dumps(first) + "\n" + json.dumps(second)
    assert extract_payload(stdout) == second
    assert extract_payload(stdout) != first


def test_f4a_single_nested_object_is_not_mistaken_for_a_sibling():
    # A last-match scan that restarts at every '{' would decode the nested
    # child last and return it. The cursor jumps past a decoded object, so a
    # lone object with nesting still comes back whole.
    obj = {"status": "ok", "detail": {"inner": 1}, "tail": [{"x": 2}]}
    stdout = json.dumps({"text": json.dumps(obj) + json.dumps(obj),
                         "stopReason": "end_turn"})
    assert extract_payload(stdout) == obj
    assert extract_payload(json.dumps(obj)) == obj


def test_l4_validate_object_list_empty_for_well_formed_list():
    items = [
        {"sighting_id": "s-1", "verdict": "new", "what": "a",
         "prevents": "b", "applies_to": {}},
        {"sighting_id": "s-2", "verdict": "same", "what": "c",
         "prevents": "d", "applies_to": {"surfaces": ["paper"]}},
    ]
    fields = ("sighting_id", "verdict", "what", "prevents", "applies_to")
    assert validate_object_list(items, fields) == []


# --- Cancelled / structuredOutputError pins (W1-W5 of task 17) ---
# structuredOutputError is the CLI's statement that no schema-constrained
# output was produced. Falling through to a schema-shaped placeholder in text
# would make a cancelled run look like a worker that searched and found nothing.


ACQUIRE_SCHEMA = {
    "type": "object",
    "properties": {
        "queries": {"type": "array"},
        "hits": {"type": "number"},
        "capped": {"type": "boolean"},
        "sightings": {"type": "array"},
    },
    "required": ["queries", "hits", "capped", "sightings"],
}


def test_w1_structured_output_error_is_a_failure():
    # Envelope reports structuredOutputError; text still carries a valid
    # schema-shaped object. That object must not be treated as an answer.
    stdout = json.dumps({
        "text": json.dumps({"status": "ok"}),
        "stopReason": "Cancelled",
        "structuredOutput": None,
        "structuredOutputError": "model did not produce structured output",
    })

    def runner(cmd, timeout):
        return 0, stdout, ""

    result = run_worker("p", SCHEMA, label="soe-w1", runner=runner)
    assert result.ok is False
    assert result.payload == {}
    assert "model did not produce structured output" in result.error
    assert "Cancelled" in result.error


def test_w2_empty_structured_output_error_is_ignored():
    good = {"status": "ok"}
    for soe in ("", "   ", None):
        stdout = json.dumps({
            "text": json.dumps({"status": "from-text"}),
            "stopReason": "EndTurn",
            "structuredOutput": good,
            "structuredOutputError": soe,
        })

        def runner(cmd, timeout, _stdout=stdout):
            return 0, _stdout, ""

        result = run_worker("p", SCHEMA, label="soe-w2", runner=runner)
        assert result.ok is True, f"soe={soe!r} should be ignored"
        assert result.payload == good


def test_w3_non_string_structured_output_error_is_a_failure():
    soe = {"code": "cancelled", "detail": "budget"}
    stdout = json.dumps({
        "text": json.dumps({"status": "ok"}),
        "stopReason": "Cancelled",
        "structuredOutput": None,
        "structuredOutputError": soe,
    })

    def runner(cmd, timeout):
        return 0, stdout, ""

    result = run_worker("p", SCHEMA, label="soe-w3", runner=runner)
    assert result.ok is False
    assert result.payload == {}
    assert repr(soe) in result.error
    assert "Cancelled" in result.error


def test_w4_cancelled_probe_envelope_is_a_failure():
    # Verbatim shape from the 2026-07-26 git-surface acquisition probe
    # (/tmp/sm-git-probe.stdout). Trimmed ids/usage only; keys that matter
    # for the gate are unchanged.
    placeholder = (
        '{ "queries": [], "hits": 0, "capped": false, "sightings": [] }'
        '{ "queries": [], "hits": 0, "capped": false, "sightings": [] }'
    )
    stdout = json.dumps({
        "text": placeholder,
        "stopReason": "Cancelled",
        "sessionId": "019f9d4f-9831-7330-bc6a-cc918eada7e2",
        "requestId": "29c8b4c4-0961-4d02-bafa-e84fe78a8253",
        "thought": "mid-way through reading promising issues",
        "num_turns": 7,
        "structuredOutput": None,
        "structuredOutputError": "model did not produce structured output",
    })

    def runner(cmd, timeout):
        return 0, stdout, ""

    result = run_worker("p", ACQUIRE_SCHEMA, label="soe-w4", runner=runner)
    assert result.ok is False
    assert result.payload == {}
    assert "model did not produce structured output" in result.error
    assert "Cancelled" in result.error


def test_w5_structured_output_error_beats_missing_keys():
    # Without the gate, extract_payload would return {} and the required-keys
    # floor would report missing keys. The cancellation must win.
    stdout = json.dumps({
        "text": "{}",
        "stopReason": "Cancelled",
        "structuredOutput": None,
        "structuredOutputError": "model did not produce structured output",
    })

    def runner(cmd, timeout):
        return 0, stdout, ""

    result = run_worker("p", SCHEMA, label="soe-w5", runner=runner)
    assert result.ok is False
    assert result.payload == {}
    assert "model did not produce structured output" in result.error
    assert "Cancelled" in result.error
    assert "missing required" not in result.error


# --- Resume interrupted turns (r1-r9 of task 18) ---
# A cancelled envelope can leave recoverable work in the session. Resume asks
# only for structured emission of work already done; it is not a silent retry.


CANCELLED_ENVELOPE = {
    "text": (
        '{ "queries": [], "hits": 0, "capped": false, "sightings": [] }'
        '{ "queries": [], "hits": 0, "capped": false, "sightings": [] }'
    ),
    "stopReason": "Cancelled",
    "sessionId": "019f9d4f-9831-7330-bc6a-cc918eada7e2",
    "requestId": "29c8b4c4-0961-4d02-bafa-e84fe78a8253",
    "num_turns": 7,
    "structuredOutput": None,
    "structuredOutputError": "model did not produce structured output",
}

GOOD_ACQUIRE_PAYLOAD = {
    "queries": ["q1", "q2"],
    "hits": 73,
    "capped": False,
    "sightings": [
        {
            "source_url": "https://example.org/a",
            "source_kind": "git",
            "source_date": "2026-07-01",
            "primary": True,
            "span": "bisect the window",
            "claim": "bisect an over-budget window",
        },
    ],
}


def _good_envelope(payload=None, session_id="resume-ok-session"):
    body = payload if payload is not None else GOOD_ACQUIRE_PAYLOAD
    return {
        "text": json.dumps(body),
        "stopReason": "EndTurn",
        "sessionId": session_id,
        "structuredOutput": body,
        "structuredOutputError": None,
        "num_turns": 1,
    }


def test_r1_cancelled_then_resume_succeeds():
    calls = []

    def runner(cmd, timeout):
        calls.append(cmd)
        if len(calls) == 1:
            return 0, json.dumps(CANCELLED_ENVELOPE), ""
        return 0, json.dumps(_good_envelope()), ""

    result = run_worker("p", ACQUIRE_SCHEMA, label="r1", runner=runner)
    assert result.ok is True
    assert result.payload == GOOD_ACQUIRE_PAYLOAD
    assert result.resumes == 1
    assert len(calls) == 2


def test_r2_resume_uses_resume_flag_and_session_id():
    calls = []
    session_id = CANCELLED_ENVELOPE["sessionId"]

    def runner(cmd, timeout):
        calls.append(cmd)
        if len(calls) == 1:
            return 0, json.dumps(CANCELLED_ENVELOPE), ""
        return 0, json.dumps(_good_envelope()), ""

    run_worker("p", ACQUIRE_SCHEMA, label="r2", runner=runner)
    assert len(calls) == 2
    resume_cmd = calls[1]
    assert "--resume" in resume_cmd
    assert resume_cmd[resume_cmd.index("--resume") + 1] == session_id
    assert "-c" not in resume_cmd
    assert "--continue" not in resume_cmd


def test_r3_resume_follows_the_latest_session_id():
    calls = []
    session_a = "session-A"
    session_b = "session-B"
    first = dict(CANCELLED_ENVELOPE, sessionId=session_a)
    second = dict(CANCELLED_ENVELOPE, sessionId=session_b)

    def runner(cmd, timeout):
        calls.append(cmd)
        if len(calls) == 1:
            return 0, json.dumps(first), ""
        if len(calls) == 2:
            return 0, json.dumps(second), ""
        return 0, json.dumps(_good_envelope(session_id=session_b)), ""

    result = run_worker(
        "p", ACQUIRE_SCHEMA, label="r3", runner=runner, max_resumes=2,
    )
    assert result.ok is True
    assert result.resumes == 2
    assert len(calls) == 3
    resume1 = calls[1]
    resume2 = calls[2]
    assert resume1[resume1.index("--resume") + 1] == session_a
    assert resume2[resume2.index("--resume") + 1] == session_b


def test_r4_max_resumes_is_respected():
    calls = []

    def runner(cmd, timeout):
        calls.append(cmd)
        return 0, json.dumps(CANCELLED_ENVELOPE), ""

    result = run_worker(
        "p", ACQUIRE_SCHEMA, label="r4", runner=runner, max_resumes=2,
    )
    assert len(calls) == 3
    assert result.ok is False
    assert result.resumes == 2


def test_r5_max_resumes_zero_disables_resuming():
    calls = []

    def runner(cmd, timeout):
        calls.append(cmd)
        return 0, json.dumps(CANCELLED_ENVELOPE), ""

    result = run_worker(
        "p", ACQUIRE_SCHEMA, label="r5", runner=runner, max_resumes=0,
    )
    assert len(calls) == 1
    assert result.ok is False
    assert result.resumes == 0


def test_r6_no_session_id_cannot_resume():
    calls = []
    envelope = {k: v for k, v in CANCELLED_ENVELOPE.items() if k != "sessionId"}

    def runner(cmd, timeout):
        calls.append(cmd)
        return 0, json.dumps(envelope), ""

    result = run_worker("p", ACQUIRE_SCHEMA, label="r6", runner=runner)
    assert len(calls) == 1
    assert result.ok is False
    assert result.resumes == 0


def test_r13_whitespace_session_id_cannot_resume():
    # Whitespace-only and empty sessionId must not be treated as resumeable.
    # Assert call count: a resume that also fails would still yield ok=False.
    for bad_sid in ("   ", ""):
        calls = []
        envelope = dict(CANCELLED_ENVELOPE, sessionId=bad_sid)

        def runner(cmd, timeout):
            calls.append(cmd)
            return 0, json.dumps(envelope), ""

        result = run_worker("p", ACQUIRE_SCHEMA, label="r13", runner=runner)
        assert len(calls) == 1
        assert result.ok is False
        assert result.resumes == 0


def test_r7_resume_carries_the_same_schema():
    calls = []

    def runner(cmd, timeout):
        calls.append(cmd)
        if len(calls) == 1:
            return 0, json.dumps(CANCELLED_ENVELOPE), ""
        return 0, json.dumps(_good_envelope()), ""

    run_worker("p", ACQUIRE_SCHEMA, label="r7", runner=runner)
    first_schema = json.loads(calls[0][calls[0].index("--json-schema") + 1])
    resume_schema = json.loads(calls[1][calls[1].index("--json-schema") + 1])
    assert first_schema == ACQUIRE_SCHEMA
    assert resume_schema == first_schema


def test_r8_success_first_time_does_not_resume():
    calls = []

    def runner(cmd, timeout):
        calls.append(cmd)
        return 0, json.dumps(_good_envelope()), ""

    result = run_worker("p", ACQUIRE_SCHEMA, label="r8", runner=runner)
    assert len(calls) == 1
    assert result.ok is True
    assert result.resumes == 0


def test_r9_failure_error_names_the_resume_count():
    def runner(cmd, timeout):
        return 0, json.dumps(CANCELLED_ENVELOPE), ""

    result = run_worker(
        "p", ACQUIRE_SCHEMA, label="r9", runner=runner, max_resumes=2,
    )
    assert result.ok is False
    assert result.resumes == 2
    assert "2" in result.error
    assert "model did not produce structured output" in result.error
    assert "Cancelled" in result.error


def test_usage_from_envelope_reads_the_measured_grok_shape():
    # reference/grok-json.md, first measurement, verbatim key names.
    env = {"usage": {"input_tokens": 14434, "cache_read_input_tokens": 5248,
                     "output_tokens": 47, "reasoning_tokens": 37,
                     "total_tokens": 19729}}
    assert worker._usage_from_envelope(env) == {
        "input_tokens": 14434, "cached_input_tokens": 5248, "output_tokens": 47,
    }


def test_usage_from_envelope_reads_the_measured_opus_shape():
    # reference/opus-json.md: cache_creation_input_tokens has no grok twin and
    # is deliberately not summed into cached_input_tokens.
    env = {"usage": {"input_tokens": 900, "cache_creation_input_tokens": 12,
                     "cache_read_input_tokens": 400, "output_tokens": 30}}
    assert worker._usage_from_envelope(env) == {
        "input_tokens": 900, "cached_input_tokens": 400, "output_tokens": 30,
    }


def test_usage_from_envelope_absent_is_none_not_zero():
    assert worker._usage_from_envelope({}) is None
    assert worker._usage_from_envelope(None) is None
    assert worker._usage_from_envelope({"usage": {}}) is None


def test_usage_from_envelope_rejects_bool_and_non_int():
    env = {"usage": {"input_tokens": True, "output_tokens": "47"}}
    assert worker._usage_from_envelope(env) is None


def test_usage_from_envelope_keeps_partial_counts():
    env = {"usage": {"input_tokens": 100}}
    assert worker._usage_from_envelope(env) == {
        "input_tokens": 100, "cached_input_tokens": None, "output_tokens": None,
    }


def test_add_tokens_sums_across_invocations_treating_none_as_unknown():
    a = {"input_tokens": 10, "cached_input_tokens": None, "output_tokens": 1}
    b = {"input_tokens": 5, "cached_input_tokens": 2, "output_tokens": None}
    assert worker._add_tokens(a, b) == {
        "input_tokens": 15, "cached_input_tokens": 2, "output_tokens": 1,
    }
    assert worker._add_tokens(None, b) == b
    assert worker._add_tokens(a, None) == a
    assert worker._add_tokens(None, None) is None


def test_add_tokens_none_on_both_sides_stays_none():
    # Distinguishes None-as-unknown from a zero-reading implementation:
    # None + None must stay None, not become 0. The existing merge case
    # (None on one side only) cannot catch that bug.
    a = {"input_tokens": 10, "cached_input_tokens": None, "output_tokens": 3}
    b = {"input_tokens": 5, "cached_input_tokens": None, "output_tokens": 2}
    assert worker._add_tokens(a, b) == {
        "input_tokens": 15, "cached_input_tokens": None, "output_tokens": 5,
    }


def test_usage_from_envelope_reads_the_measured_codex_shape():
    # codex-manual.md §2 (codex-ops) turn.completed.usage: cached_input_tokens is the
    # native spelling (not cache_read_input_tokens). Numbers are verbatim.
    env = {"usage": {"input_tokens": 19354, "cached_input_tokens": 0,
                     "cache_write_input_tokens": 0, "output_tokens": 15,
                     "reasoning_output_tokens": 0}}
    assert worker._usage_from_envelope(env) == {
        "input_tokens": 19354, "cached_input_tokens": 0, "output_tokens": 15,
    }


def test_worker_result_carries_tokens_default_none():
    res = worker.WorkerResult(True, {"findings": []}, None, "seats:x")
    assert res.tokens is None



def test_model_from_envelope_reads_the_measured_grok_receipt():
    # modelUsage is keyed by the billing label of the model that answered.
    env = {"modelUsage": {"grok-4.7-build": {"input_tokens": 10851}}}
    assert worker._model_from_envelope(env) == "grok-4.7-build"


def test_model_from_envelope_is_a_receipt_not_an_echo():
    # The value is whatever key the envelope carries, including a label the
    # dispatch did not ask for.
    unpinned = {"modelUsage": {"grok-4.7-build": {}}}
    other = {"modelUsage": {"grok-4.7-build-fast": {}}}
    assert worker._model_from_envelope(unpinned) == "grok-4.7-build"
    assert worker._model_from_envelope(other) == "grok-4.7-build-fast"


def test_model_from_envelope_absent_is_none():
    # Absent instrument, not a claim about which model ran. Same rule as
    # cost_usd and tokens.
    assert worker._model_from_envelope({}) is None
    assert worker._model_from_envelope(None) is None
    assert worker._model_from_envelope({"modelUsage": {}}) is None
    assert worker._model_from_envelope({"modelUsage": "grok"}) is None
    assert worker._model_from_envelope({"modelUsage": {"": {}}}) is None


def test_merge_models_keeps_both_when_a_resume_lands_elsewhere():
    # A run whose resume answered on a different model is a real thing the
    # ledger should say out loud rather than average away by keeping the last.
    assert worker._merge_models("grok-4.7-build", "grok-4.7-build") == \
        "grok-4.7-build"
    assert worker._merge_models("grok-4.7-build", "grok-4.7-build-fast") == \
        "grok-4.7-build,grok-4.7-build-fast"
    assert worker._merge_models(None, "grok-4.7-build") == "grok-4.7-build"
    assert worker._merge_models("grok-4.7-build", None) == "grok-4.7-build"
    assert worker._merge_models(None, None) is None


def test_worker_result_carries_resolved_model_default_none():
    res = WorkerResult(True, {}, None, "probe")
    assert res.resolved_model is None


def test_clip_stderr_keeps_the_exception_line_a_head_clip_dropped():
    # r39's outside seat holed and the hole string held only ask.py's first
    # 400 characters: the frames, never the exception. The tail is the
    # diagnosis, so it is the end that must survive.
    trace = ("chatgpt-app: started a headless instance on port 9336\n"
             "Traceback (most recent call last):\n"
             + '  File "ask.py", line 1, in f\n    g()\n' * 40
             + "RuntimeError: the actual cause\n")
    out = worker.clip_stderr(trace)
    assert len(out) <= 400 + 40            # plus the drop marker
    assert out.startswith("chatgpt-app: started a headless instance")
    assert out.rstrip().endswith("RuntimeError: the actual cause")
    assert "chars dropped" in out


def test_clip_stderr_passes_short_text_through_unchanged():
    assert worker.clip_stderr("  boom  ") == "boom"
    assert worker.clip_stderr("") == ""
    assert worker.clip_stderr(None) == ""
    exact = "x" * 400
    assert worker.clip_stderr(exact) == exact
    assert "dropped" not in worker.clip_stderr(exact)


def test_clip_stderr_honours_a_smaller_limit():
    out = worker.clip_stderr("y" * 900, 200)
    assert len(out) <= 200 + 40
    assert out.endswith("y")
    assert "chars dropped" in out

"""The codex launcher, added during the grok suspension (d-ah-20260805-014, superseded by d-ah-20260810-001).

codex differs from the other two runtimes in two ways that these tests pin,
because both are places a reader could be misled: the payload arrives in a
file rather than in stdout, and there is no dollar cost to report. A codex
result whose cost_usd came back 0.0 would read as a free run rather than as an
absent instrument, which is the failure shape this harness has been bitten by
before.
"""
import json
import os

import pytest

import codex
import codex_client

VALID_SCHEMA = {
    "type": "object",
    "properties": {"findings": {"type": "array"}},
    "required": ["findings"],
}


THREAD = "019fd4fa-3db0-7601-846e-cd90c17b574a"


def _stream(*events):
    return "\n".join(json.dumps(e) for e in events) + "\n"


OK_STREAM = _stream(
    {"type": "thread.started", "thread_id": THREAD},
    {"type": "turn.started"},
    {"type": "turn.completed", "usage": {"input_tokens": 19354}},
)


def _out_path(cmd):
    return cmd[cmd.index("-o") + 1]


def runner_writing(payload, stream=OK_STREAM, code=0, stderr=""):
    """A fake runner that writes the last-message file the way codex does."""
    def run(cmd, timeout, cwd=None):
        text = payload if isinstance(payload, str) else json.dumps(payload)
        with open(_out_path(cmd), "w", encoding="utf-8") as handle:
            handle.write(text)
        return code, stream, stderr
    return run


def test_a_seat_runs_read_only_and_carries_the_schema_file():
    seen = {}

    def spy(cmd, timeout, cwd=None):
        seen["cmd"] = cmd
        with open(_out_path(cmd), "w", encoding="utf-8") as handle:
            handle.write('{"findings": []}')
        return 0, OK_STREAM, ""

    assert codex.run_codex_worker("do it", VALID_SCHEMA, "seats:x", tools=["read", "grep"],
                                  runner=spy).ok
    cmd = seen["cmd"]
    assert cmd[cmd.index("--sandbox") + 1] == "read-only"
    assert "--output-schema" in cmd and cmd[-1] == "do it"


def test_an_editing_seat_gets_workspace_write_and_nothing_else_does():
    """The one tool distinction codex can actually enforce."""
    assert codex.sandbox_for(["edit", "read"]) == "workspace-write"
    assert codex.sandbox_for(["read", "grep", "shell"]) == "read-only"
    # No declared binding is read-only, never the permissive default.
    assert codex.sandbox_for(None) == "read-only"
    assert codex.sandbox_for([]) == "read-only"


def test_the_over_grant_is_stated_rather_than_hidden():
    """A read-only codex seat can still shell out; the result must say so."""
    note = codex.granted_note(["read"])
    assert "grep" in note and "list" in note and "shell" in note
    # A seat already carrying everything codex grants has nothing extra.
    assert codex.granted_note(["read", "grep", "list", "shell"]) == ""


def test_a_good_run_returns_the_payload_and_the_thread_id():
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", tools=["read"],
        runner=runner_writing({"findings": []}),
    )
    assert res.ok
    assert res.payload == {"findings": []}
    assert res.session_id == THREAD
    assert res.invocations == 1


def test_cost_is_absent_rather_than_zero():
    """codex reports tokens, not money. None means unmeasured, 0.0 means free."""
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", runner=runner_writing({"findings": []}),
    )
    assert res.cost_usd is None


def test_an_empty_findings_list_is_a_success():
    """`findings: []` is a first-class answer and must stay cheap to give."""
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", runner=runner_writing({"findings": []}),
    )
    assert res.ok and res.error is None


def test_a_missing_required_key_is_a_hole_not_an_empty_answer():
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", runner=runner_writing({"other": 1}),
    )
    assert not res.ok
    assert "findings" in res.error
    assert res.payload is None


def test_a_null_required_value_is_a_hole():
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", runner=runner_writing({"findings": None}),
    )
    assert not res.ok


def test_unparseable_last_message_is_a_hole():
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", runner=runner_writing("not json at all"),
    )
    assert not res.ok
    assert "not JSON" in res.error


def test_a_non_zero_exit_is_a_hole_carrying_the_thread_id():
    def run(cmd, timeout, cwd=None):
        return 1, OK_STREAM, "boom"
    res = codex.run_codex_worker("b", VALID_SCHEMA, "seats:x", runner=run)
    assert not res.ok
    assert "exit 1" in res.error
    assert res.session_id == THREAD


def test_a_failed_turn_is_a_hole_even_on_a_zero_exit():
    stream = _stream(
        {"type": "thread.started", "thread_id": THREAD},
        {"type": "turn.failed", "error": {"message": "context length"}},
    )
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x",
        runner=runner_writing({"findings": []}, stream=stream),
    )
    assert not res.ok
    assert "context length" in res.error


def test_a_missing_last_message_file_is_a_hole():
    def run(cmd, timeout, cwd=None):
        return 0, OK_STREAM, ""
    res = codex.run_codex_worker("b", VALID_SCHEMA, "seats:x", runner=run)
    assert not res.ok
    assert "no answer file" in res.error


def test_an_unknown_event_type_does_not_fail_the_run():
    """The CLI adds event types; a launcher that broke on one breaks on upgrade."""
    stream = _stream(
        {"type": "thread.started", "thread_id": THREAD},
        {"type": "item.started", "item": {"type": "reasoning"}},
        {"type": "some.future.event"},
        {"type": "turn.completed", "usage": {}},
    )
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x",
        runner=runner_writing({"findings": []}, stream=stream),
    )
    assert res.ok


def test_a_malformed_schema_raises_rather_than_becoming_one_dead_seat():
    """A schema bug would otherwise kill every seat one hole at a time."""
    with pytest.raises(ValueError):
        codex.run_codex_worker("b", {"type": "object"}, "seats:x",
                               runner=runner_writing({"findings": []}))
    with pytest.raises(ValueError):
        codex.run_codex_worker("b", {"required": []}, "seats:x",
                               runner=runner_writing({"findings": []}))


def test_a_runner_that_raises_becomes_a_hole_not_an_exception():
    def run(cmd, timeout, cwd=None):
        raise TimeoutError("timed out")
    res = codex.run_codex_worker("b", VALID_SCHEMA, "seats:x", runner=run)
    assert not res.ok
    assert "TimeoutError" in res.error


def test_the_working_directory_reaches_the_command():
    seen = {}

    def run(cmd, timeout, cwd=None):
        seen["cmd"] = cmd
        seen["cwd"] = cwd
        with open(_out_path(cmd), "w", encoding="utf-8") as handle:
            handle.write('{"findings": []}')
        return 0, OK_STREAM, ""

    res = codex.run_codex_worker("b", VALID_SCHEMA, "seats:x", runner=run,
                                 cwd="/tmp")
    assert res.ok
    # The client resolves cwd, so /tmp arrives as its real path.
    real = os.path.realpath("/tmp")
    assert seen["cwd"] == real
    assert seen["cmd"][seen["cmd"].index("-C") + 1] == real


def test_the_schema_file_the_cli_reads_is_the_strict_form_of_the_one_given():
    seen = {}

    def run(cmd, timeout, cwd=None):
        path = cmd[cmd.index("--output-schema") + 1]
        with open(path, encoding="utf-8") as handle:
            seen["schema"] = json.load(handle)
        with open(_out_path(cmd), "w", encoding="utf-8") as handle:
            handle.write('{"findings": []}')
        return 0, OK_STREAM, ""

    codex.run_codex_worker("b", VALID_SCHEMA, "seats:x", runner=run)
    assert seen["schema"] == codex_client.strict_schema(VALID_SCHEMA)
    assert seen["schema"]["properties"] == VALID_SCHEMA["properties"]


def test_a_two_argument_runner_still_works():
    """Same injected-runner contract the other launchers keep."""
    def run(cmd, timeout):
        with open(_out_path(cmd), "w", encoding="utf-8") as handle:
            handle.write('{"findings": []}')
        return 0, OK_STREAM, ""

    assert codex.run_codex_worker("b", VALID_SCHEMA, "seats:x", runner=run).ok


def test_the_schema_on_the_wire_is_hardened_for_codex():
    """Measured requirement: codex rejects a schema without strict form.

    `additionalProperties` must be present and false at every object, and
    `required` must name every property.
    """
    src = {
        "type": "object",
        "properties": {
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"claim": {"type": "string"}},
                    "required": ["claim"],
                },
            },
            "looked_at": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["findings"],
    }
    out = codex_client.strict_schema(src)
    assert out["additionalProperties"] is False
    assert set(out["required"]) == {"findings", "looked_at"}
    item = out["properties"]["findings"]["items"]
    assert item["additionalProperties"] is False
    assert item["required"] == ["claim"]
    # The caller's schema is shared across every seat in a run and must not move.
    assert src["required"] == ["findings"]
    assert "additionalProperties" not in src


def test_looked_at_stays_optional_in_what_the_launcher_accepts_back():
    """The strict form is a wire demand, not a change to the payload floor."""
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x",
        runner=runner_writing({"findings": []}),
    )
    assert res.ok


def test_the_pin_survives_the_whole_run_path():
    """Not just build_command: what run_codex_worker actually launches."""
    seen = {}

    def spy(cmd, timeout, cwd=None):
        seen["cmd"] = cmd
        with open(_out_path(cmd), "w", encoding="utf-8") as handle:
            json.dump({"findings": []}, handle)
        return 0, OK_STREAM, ""

    res = codex.run_codex_worker("q", VALID_SCHEMA, "reach", runner=spy)
    assert res.ok
    assert seen["cmd"][seen["cmd"].index("-m") + 1] == "gpt-6.1-sol"
    assert f"model_reasoning_effort={codex.EFFORT}" in seen["cmd"]


def test_codex_worker_sums_usage_across_turn_completed_events(tmp_path):
    # codex emits one turn.completed per turn; the launcher must sum them,
    # because a multi-turn seat that reported only its last turn would
    # understate its own input. codex-ops' codex-manual.md §2 carries the shape.
    stream = "\n".join([
        json.dumps({"type": "thread.started", "thread_id": "t1"}),
        json.dumps({"type": "turn.completed",
                    "usage": {"input_tokens": 100, "cached_input_tokens": 10,
                              "output_tokens": 5}}),
        json.dumps({"type": "turn.completed",
                    "usage": {"input_tokens": 200, "cached_input_tokens": 20,
                              "output_tokens": 6}}),
    ])
    usages = [e["usage"] for e in codex_client.iter_events(stream) if "usage" in e]
    assert codex.usage_total(usages) == {
        "input_tokens": 300, "cached_input_tokens": 30, "output_tokens": 11,
    }


def test_run_codex_worker_returns_tokens_on_success():
    """run_codex_worker itself must set WorkerResult.tokens, not only usage_total."""
    stream = _stream(
        {"type": "thread.started", "thread_id": THREAD},
        {"type": "turn.started"},
        {"type": "turn.completed",
         "usage": {"input_tokens": 19354, "cached_input_tokens": 0,
                   "output_tokens": 15}},
    )
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x",
        runner=runner_writing({"findings": []}, stream=stream),
    )
    assert res.ok
    assert res.tokens == {
        "input_tokens": 19354, "cached_input_tokens": 0, "output_tokens": 15,
    }


def test_run_codex_worker_returns_tokens_on_failed_turn():
    """A turn.failed seat still consumed tokens; the worker must report them."""
    stream = _stream(
        {"type": "thread.started", "thread_id": THREAD},
        {"type": "turn.completed",
         "usage": {"input_tokens": 100, "cached_input_tokens": 10,
                   "output_tokens": 5}},
        {"type": "turn.failed", "error": {"message": "context length"}},
    )
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x",
        runner=runner_writing({"findings": []}, stream=stream),
    )
    assert not res.ok
    assert "context length" in res.error
    assert res.tokens == {
        "input_tokens": 100, "cached_input_tokens": 10, "output_tokens": 5,
    }


def test_codex_result_carries_no_model_receipt():
    """codex emits no model anywhere, measured 2026-08-13 across the --json
    stream, stderr, the -o payload file and the flag list (codex-manual.md §3).

    The assertion is that the launcher reports that absence honestly rather
    than backfilling from the model it passed on the command line. codex is
    the runtime where a request is most likely to differ from what ran -- a
    bare `codex exec` inherits ~/.codex/config.toml -- so a fabricated
    receipt here would be worse than none.
    """
    res = codex.run_codex_worker(
        "p", VALID_SCHEMA, "refuter", tools=["read"],
        runner=runner_writing({"findings": []}),
    )
    assert res.ok is True
    assert res.resolved_model is None


def test_resume_reaches_the_command_line_through_the_worker():
    """rounds.py passes resume as an opts cell; dispatch forwards it only if
    the launcher's signature names it. It has to name it."""
    seen = {}

    def spy(cmd, timeout, cwd=None):
        seen["cmd"] = cmd
        with open(_out_path(cmd), "w", encoding="utf-8") as handle:
            json.dump({"findings": []}, handle)
        return 0, OK_STREAM, ""

    res = codex.run_codex_worker("q", VALID_SCHEMA, "reach", runner=spy,
                                 resume="t9")
    assert res.ok
    assert seen["cmd"][:4] == ["codex", "exec", "resume", "t9"]


def test_the_runtime_row_says_codex_can_be_resumed():
    """rounds.py only continues a seat whose runtime row sets resumable, so
    the launcher's support is invisible until the table agrees."""
    import runtimes
    assert runtimes.get("codex").resumable is True
    assert "codex" in runtimes.resumable_names()


def test_compact_env_stays_none_for_codex_because_the_pin_is_a_flag():
    """The None here is not a gap: runtimes.compact_env carries an environment
    overlay, and codex's threshold is a config key on the command line."""
    import runtimes
    assert runtimes.compact_env("codex", 35) is None
    assert runtimes.get("codex").compact_var is None


def test_depth0_reaches_the_command_through_the_worker():
    """codex exec has subagents, and the client's switches take them away.
    They must land on the argv run_codex_worker launches, fresh or resumed."""
    for resume in (None, "t9"):
        seen = {}

        def spy(cmd, timeout, cwd=None):
            seen["cmd"] = cmd
            with open(_out_path(cmd), "w", encoding="utf-8") as handle:
                json.dump({"findings": []}, handle)
            return 0, OK_STREAM, ""

        res = codex.run_codex_worker("q", VALID_SCHEMA, "reach", runner=spy,
                                     resume=resume)
        assert res.ok
        want = list(codex_client.DEPTH0_ARGS)
        cmd = seen["cmd"]
        at = cmd.index(want[1])
        assert cmd[at - 1:at - 1 + len(want)] == want


def test_a_refused_binary_is_a_hole_and_launches_nothing(monkeypatch):
    """A seat run on a CLI codex-ops has not measured would read as one that
    ran under the measured contract."""
    def refuse(bin="codex", **_):
        raise codex_client.CodexOpsError("version", "found codex 0.158.0; tested 0.159.3")

    monkeypatch.setattr(codex_client, "check_version", refuse)
    calls = []

    def run(cmd, timeout, cwd=None):
        calls.append(cmd)
        return 0, OK_STREAM, ""

    res = codex.run_codex_worker("b", VALID_SCHEMA, "seats:x", runner=run)
    assert not res.ok
    assert res.payload is None
    assert "codex-ops refused" in res.error and "0.158.0" in res.error
    assert calls == []


def test_the_over_grant_reaches_the_result_and_not_just_the_helper():
    """granted_note had no production caller while its docstring claimed one.

    The sentence is computed from the seat's catalogue tools and names what the
    sandbox level permits beyond them. It is on every result a launched seat
    produces, hole included: a seat that died still ran under that containment.
    """
    # A read-only seat: the sandbox grants list, grep and shell beyond it.
    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", tools=["read"],
        runner=runner_writing({"findings": []}),
    )
    assert res.ok
    assert res.granted_beyond
    assert "could also use" in res.granted_beyond
    for tool in ("grep", "list", "shell"):
        assert tool in res.granted_beyond

    # A seat already holding everything the level grants reports no over-grant.
    res2 = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", tools=["read", "grep", "list", "shell"],
        runner=runner_writing({"findings": []}),
    )
    assert res2.ok
    assert res2.granted_beyond == ""


def test_a_hole_still_reports_the_containment_it_ran_under():
    def run(cmd, timeout, cwd=None):
        return 1, "", "codex: boom"

    res = codex.run_codex_worker(
        "b", VALID_SCHEMA, "seats:x", tools=["read"], runner=run,
    )
    assert not res.ok
    assert res.granted_beyond
    assert "could also use" in res.granted_beyond

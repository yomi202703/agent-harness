import json

import pytest

import opus

VALID_SCHEMA = {
    "type": "object",
    "properties": {"a": {"type": "string"}},
    "required": ["a"],
}


def test_command_pins_opus_and_carries_the_schema():
    schema = VALID_SCHEMA
    cmd = opus.build_command("do it", schema)
    assert cmd[0] == "claude"
    assert "--model" in cmd and cmd[cmd.index("--model") + 1] == opus.MODEL
    # The full name, never the alias: `opus` means "the latest opus"
    # and moves when Anthropic moves it (runtimes.py, measured
    # 2026-09-21).
    assert opus.MODEL == "claude-opus-5"
    assert "-p" in cmd
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == schema


def test_command_carries_output_format_json():
    """--output-format json is required or the schema object never appears."""
    cmd = opus.build_command("do it", VALID_SCHEMA)
    assert "--output-format" in cmd
    assert cmd[cmd.index("--output-format") + 1] == "json"


def test_command_grants_no_write_permission():
    """refuter is read-only; the command must not open write paths."""
    schema = VALID_SCHEMA
    cmd = opus.build_command("do it", schema, tools=["read", "grep"])
    assert "--permission-mode" not in cmd
    assert "--dangerously-skip-permissions" not in cmd
    assert "--allow-dangerously-skip-permissions" not in cmd
    assert "--tools" in cmd
    tools_avail = cmd[cmd.index("--tools") + 1]
    assert tools_avail != "default"
    # Availability bound to catalogue: Read and Grep only (no Glob).
    avail_set = {t.strip() for t in tools_avail.replace(",", " ").split() if t.strip()}
    assert avail_set == {"Read", "Grep"}
    assert "--allowedTools" in cmd
    tools = cmd[cmd.index("--allowedTools") + 1]
    allowed = {t.strip() for t in tools.replace(",", " ").split() if t.strip()}
    assert allowed == {"Read", "Grep"}
    write_side = {
        "Edit", "Write", "NotebookEdit", "Bash", "MultiEdit",
        "TodoWrite", "WebFetch", "WebSearch", "Glob",
    }
    assert allowed.isdisjoint(write_side)
    assert avail_set.isdisjoint(write_side)


def test_command_tools_bound_availability_to_read_and_grep():
    """--tools bounds what exists; --allowedTools bounds approval. Both match catalogue."""
    cmd = opus.build_command("do it", VALID_SCHEMA, tools=["read", "grep"])
    assert "--tools" in cmd
    tools_arg = cmd[cmd.index("--tools") + 1]
    avail = {t.strip() for t in tools_arg.replace(",", " ").split() if t.strip()}
    assert avail == {"Read", "Grep"}
    allowed_arg = cmd[cmd.index("--allowedTools") + 1]
    allowed = {t.strip() for t in allowed_arg.replace(",", " ").split() if t.strip()}
    assert allowed == {"Read", "Grep"}


def test_success_returns_the_payload():
    schema = VALID_SCHEMA
    envelope = {opus.PAYLOAD_KEY: {"a": "yes"}, opus.SESSION_KEY: "s-1",
                "is_error": False}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is True
    assert res.payload == {"a": "yes"}
    assert res.label == "refuter"


def test_non_zero_exit_is_a_failure_not_an_empty_finding():
    def runner(cmd, timeout):
        return 1, "", "boom"

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is False
    assert res.payload is None
    assert "boom" in res.error


def test_missing_required_key_is_a_failure():
    schema = VALID_SCHEMA
    envelope = {opus.PAYLOAD_KEY: {"b": 1}, opus.SESSION_KEY: "s-1"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is False
    assert "a" in res.error


def test_unparseable_stdout_is_a_failure():
    def runner(cmd, timeout):
        return 0, "not json at all", ""

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is False


def test_runner_exception_becomes_a_failure_result():
    def runner(cmd, timeout):
        raise TimeoutError("too slow")

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is False
    assert "TimeoutError" in res.error


def test_no_resume_path_exists():
    """No resume/continue in built argv; no public attribute names resume."""
    cmd = opus.build_command("do it", VALID_SCHEMA)
    joined = " ".join(str(part) for part in cmd).lower()
    assert "resume" not in joined
    assert "continue" not in joined
    public = [name for name in dir(opus) if not name.startswith("_")]
    for name in public:
        assert "resume" not in name.lower(), f"public attribute {name!r} mentions resume"


# --- D1: schema floor ---


def test_schema_without_required_raises_before_runner():
    called = []

    def runner(cmd, timeout):
        called.append(True)
        return 0, "{}", ""

    with pytest.raises(ValueError, match="required"):
        opus.run_opus_worker(
            "p", {"type": "object"}, "refuter", runner=runner,
        )
    assert called == [], "runner must not be invoked for a malformed schema"


def test_schema_with_empty_required_raises():
    with pytest.raises(ValueError, match="required"):
        opus.run_opus_worker(
            "p", {"type": "object", "required": []}, "refuter",
            runner=lambda c, t: (0, "{}", ""),
        )


def test_schema_none_raises_value_error_not_attribute_error():
    with pytest.raises(ValueError):
        opus.run_opus_worker(
            "p", None, "refuter",
            runner=lambda c, t: (0, "{}", ""),
        )


def test_schema_list_raises_value_error_not_attribute_error():
    with pytest.raises(ValueError):
        opus.run_opus_worker(
            "p", ["not", "a", "schema"], "refuter",
            runner=lambda c, t: (0, "{}", ""),
        )


# --- D2: null value on required key ---


def test_required_key_present_with_null_is_a_failure():
    schema = VALID_SCHEMA
    envelope = {opus.PAYLOAD_KEY: {"a": None}, opus.SESSION_KEY: "s-1",
                "is_error": False}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is False
    assert res.payload is None
    assert "a" in res.error


# --- D3: is_error surfaces stop_reason, not payload ---


def test_is_error_envelope_names_stop_reason_not_payload():
    schema = VALID_SCHEMA
    payload = {"a": "should-not-appear-in-error"}
    envelope = {
        "is_error": True,
        opus.PAYLOAD_KEY: payload,
        "stop_reason": "cancelled",
        "subtype": "error",
        opus.SESSION_KEY: "s-err",
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is False
    assert res.payload is None
    assert "stop_reason" in res.error
    assert "cancelled" in res.error
    assert "should-not-appear-in-error" not in res.error
    assert str(payload) not in res.error


# --- D4: bool is not a cost ---


def test_boolean_total_cost_usd_yields_none():
    schema = VALID_SCHEMA
    envelope = {
        opus.PAYLOAD_KEY: {"a": "yes"},
        opus.SESSION_KEY: "s-1",
        "is_error": False,
        "total_cost_usd": True,
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is True
    assert res.cost_usd is None


# --- D5: non-dict payload is not "missing keys" ---


def test_null_structured_output_says_payload_is_not_an_object():
    schema = {"type": "object", "required": ["a", "b"]}
    envelope = {opus.PAYLOAD_KEY: None, "is_error": False}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is False
    assert "not an object" in res.error
    assert "missing required keys: a, b" not in res.error


def test_list_structured_output_says_payload_is_not_an_object():
    schema = {"type": "object", "required": ["a", "b"]}
    envelope = {opus.PAYLOAD_KEY: [1, 2], "is_error": False}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is False
    assert "not an object" in res.error


def test_absent_structured_output_says_payload_is_not_an_object():
    schema = {"type": "object", "required": ["a", "b"]}
    envelope = {"is_error": False, opus.SESSION_KEY: "s-1"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is False
    assert "not an object" in res.error


# --- abstract tools vocabulary mapping ---


def test_build_command_maps_each_abstract_token_to_opus_names():
    expected = {
        "read": "Read",
        "grep": "Grep",
        "list": "Glob",
        "shell": "Bash",
        "edit": "Edit",
    }
    for abstract, concrete in expected.items():
        cmd = opus.build_command("do it", VALID_SCHEMA, tools=[abstract])
        assert "--tools" in cmd
        assert cmd[cmd.index("--tools") + 1] == concrete
        assert "--allowedTools" in cmd
        assert cmd[cmd.index("--allowedTools") + 1] == concrete

    cmd_web = opus.build_command("do it", VALID_SCHEMA, tools=["web"])
    tools_arg = cmd_web[cmd_web.index("--tools") + 1]
    names = {t.strip() for t in tools_arg.replace(",", " ").split() if t.strip()}
    assert names == {"WebSearch", "WebFetch"}
    allowed_arg = cmd_web[cmd_web.index("--allowedTools") + 1]
    allowed = {t.strip() for t in allowed_arg.replace(",", " ").split() if t.strip()}
    assert allowed == {"WebSearch", "WebFetch"}


def test_unmapped_tool_token_raises_in_opus():
    with pytest.raises(ValueError) as exc:
        opus.build_command("do it", VALID_SCHEMA, tools=["bash"])
    assert "bash" in str(exc.value)


def test_opus_never_emits_spawn_subagent():
    cmd = opus.build_command(
        "do it", VALID_SCHEMA,
        tools=["read", "grep", "list", "shell", "edit", "web"],
    )
    joined = " ".join(str(part) for part in cmd)
    assert "spawn_subagent" not in joined


def test_empty_tools_list_emits_no_tools_flag_in_opus():
    cmd = opus.build_command("do it", VALID_SCHEMA, tools=[])
    assert "--tools" not in cmd
    assert "--allowedTools" not in cmd


# --- token counts on WorkerResult (c1c2bbc wiring) ---


def test_opus_worker_reports_tokens_from_the_measured_envelope():
    """reference/opus-json.md: usage uses cache_read_input_tokens, not grok's twin."""
    envelope = {
        opus.PAYLOAD_KEY: {"a": "yes"},
        opus.SESSION_KEY: "s-1",
        "is_error": False,
        "total_cost_usd": 0.42,
        "usage": {
            "input_tokens": 900,
            "cache_creation_input_tokens": 12,
            "cache_read_input_tokens": 400,
            "output_tokens": 30,
        },
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is True
    assert res.tokens == {
        "input_tokens": 900,
        "cached_input_tokens": 400,
        "output_tokens": 30,
    }


def test_opus_worker_tokens_absent_stays_none():
    envelope = {
        opus.PAYLOAD_KEY: {"a": "yes"},
        opus.SESSION_KEY: "s-1",
        "is_error": False,
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is True
    assert res.tokens is None


def test_is_error_envelope_still_carries_tokens():
    """A failed seat still consumed tokens; cost_usd alone is not enough."""
    envelope = {
        "is_error": True,
        opus.PAYLOAD_KEY: {"a": "should-not-matter"},
        "stop_reason": "cancelled",
        "subtype": "error",
        opus.SESSION_KEY: "s-err",
        "total_cost_usd": 0.07,
        "usage": {
            "input_tokens": 500,
            "cache_read_input_tokens": 100,
            "output_tokens": 9,
        },
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is False
    assert res.cost_usd == 0.07
    assert res.tokens == {
        "input_tokens": 500,
        "cached_input_tokens": 100,
        "output_tokens": 9,
    }


# --- the model receipt (resolved_model) ---


def test_opus_worker_reports_the_model_that_answered():
    """reference/opus-json.md: claude spells the receipt as modelUsage keys,
    the same shape grok uses, so one reader serves both runtimes."""
    envelope = {
        opus.PAYLOAD_KEY: {"a": "yes"},
        opus.SESSION_KEY: "s-1",
        "is_error": False,
        "modelUsage": {"claude-opus-5": {"inputTokens": 900, "costUSD": 0.42}},
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is True
    assert res.resolved_model == "claude-opus-5"


def test_opus_worker_reports_the_receipt_on_a_failed_run_too():
    """A failure still consumed a model, and which one is part of reading the
    failure. Same rule cost_usd and tokens already follow."""
    envelope = {
        opus.SESSION_KEY: "s-1",
        "is_error": True,
        "modelUsage": {"claude-opus-5": {"inputTokens": 12}},
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is False
    assert res.resolved_model == "claude-opus-5"


def test_opus_worker_receipt_absent_stays_none():
    """Absent instrument, not a claim. Never backfilled from opus.MODEL --
    that would put the request where the receipt belongs."""
    envelope = {
        opus.PAYLOAD_KEY: {"a": "yes"},
        opus.SESSION_KEY: "s-1",
        "is_error": False,
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", VALID_SCHEMA, "refuter", runner=runner)
    assert res.ok is True
    assert res.resolved_model is None
    assert res.resolved_model != opus.MODEL


def test_build_command_resume_appends_flag_only_when_given():
    schema = {"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"]}
    base = opus.build_command("q", schema)
    assert "--resume" not in base
    cmd = opus.build_command("q", schema, resume="sess-1")
    assert cmd[-2:] == ["--resume", "sess-1"]
    assert cmd[:len(base)] == base


def test_run_opus_worker_passes_resume_to_command():
    schema = {"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"]}
    seen = {}
    def runner(cmd, timeout, cwd=None):
        seen["cmd"] = cmd
        return 0, json.dumps({"session_id": "sess-1", "structured_output": {"x": "y"}}), ""
    r = opus.run_opus_worker("q", schema, "lbl", runner=runner, resume="sess-1")
    assert r.ok and r.session_id == "sess-1"
    assert "--resume" in seen["cmd"] and seen["cmd"][seen["cmd"].index("--resume") + 1] == "sess-1"

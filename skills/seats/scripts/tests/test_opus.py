import json

import opus


def test_command_pins_opus_and_carries_the_schema():
    schema = {"type": "object", "properties": {"a": {"type": "string"}},
              "required": ["a"]}
    cmd = opus.build_command("do it", schema)
    assert cmd[0] == "claude"
    assert "--model" in cmd and cmd[cmd.index("--model") + 1] == "opus"
    assert "-p" in cmd
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == schema


def test_command_grants_no_write_permission():
    """refuter is read-only; the command must not open write paths."""
    schema = {"type": "object", "properties": {"a": {"type": "string"}},
              "required": ["a"]}
    cmd = opus.build_command("do it", schema)
    assert "--permission-mode" not in cmd
    assert "--dangerously-skip-permissions" not in cmd
    assert "--allowedTools" in cmd
    tools = cmd[cmd.index("--allowedTools") + 1]
    allowed = set(tools.split())
    assert allowed == {"Read", "Grep", "Glob"}
    write_side = {
        "Edit", "Write", "NotebookEdit", "Bash", "MultiEdit",
        "TodoWrite", "WebFetch", "WebSearch",
    }
    assert allowed.isdisjoint(write_side)


def test_success_returns_the_payload():
    schema = {"type": "object", "properties": {"a": {"type": "string"}},
              "required": ["a"]}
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

    res = opus.run_opus_worker("p", {"type": "object", "required": []},
                               "refuter", runner=runner)
    assert res.ok is False
    assert res.payload is None
    assert "boom" in res.error


def test_missing_required_key_is_a_failure():
    schema = {"type": "object", "properties": {"a": {"type": "string"}},
              "required": ["a"]}
    envelope = {opus.PAYLOAD_KEY: {"b": 1}, opus.SESSION_KEY: "s-1"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is False
    assert "a" in res.error


def test_unparseable_stdout_is_a_failure():
    def runner(cmd, timeout):
        return 0, "not json at all", ""

    res = opus.run_opus_worker("p", {"type": "object", "required": []},
                               "refuter", runner=runner)
    assert res.ok is False


def test_runner_exception_becomes_a_failure_result():
    def runner(cmd, timeout):
        raise TimeoutError("too slow")

    res = opus.run_opus_worker("p", {"type": "object", "required": []},
                               "refuter", runner=runner)
    assert res.ok is False
    assert "TimeoutError" in res.error


def test_no_resume_path_exists():
    assert not hasattr(opus, "build_resume_command")

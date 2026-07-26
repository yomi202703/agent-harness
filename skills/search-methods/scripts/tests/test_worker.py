import json

from worker import WorkerResult, build_command, extract_payload, run_worker

SCHEMA = {"type": "object", "properties": {"status": {"type": "string"}},
          "required": ["status"]}


def test_command_pins_the_model_and_effort():
    cmd = build_command("hello", SCHEMA, label="probe", model="grok-4.5",
                        effort="high", max_turns=5)
    assert cmd[0] == "grok"
    assert "-p" in cmd and "hello" in cmd
    assert cmd[cmd.index("-m") + 1] == "grok-4.5"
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

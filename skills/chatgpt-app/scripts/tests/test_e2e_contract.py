"""Exercise E2E failure recording without opening the app or sending."""
import contextlib
import subprocess
from types import SimpleNamespace

import pytest

import test_e2e_real_app as e2e


CAPTURE = SimpleNamespace(disabled=contextlib.nullcontext)


@pytest.mark.parametrize("rc,stdout", [(3, ""), (9, ""), (5, "issued-id\n"),
                                      (0, "first-id\nsecond-id\n")])
def test_failed_send_records_every_id_and_stops_the_suite(
        monkeypatch, capsys, tmp_path, rc, stdout):
    monkeypatch.setattr(e2e, "_ask", lambda *a: SimpleNamespace(
        returncode=rc, stdout=stdout, stderr="ERROR: refused\nNEXT: stop"))
    with pytest.raises(pytest.exit.Exception) as caught:
        e2e._send(CAPTURE, "case", "Reply OK.", "argv", tmp_path)
    assert caught.value.returncode == 1
    out = capsys.readouterr().out
    for conv in stdout.split():
        assert f"conversation {conv}" in out
    assert f"exit {rc}" in out and "sent " in out
    if not stdout:
        assert "no id" in out


@pytest.mark.parametrize("stdout", [None, b"issued-id\n"])
def test_subprocess_timeout_is_recorded_and_stops_the_suite(
        monkeypatch, capsys, tmp_path, stdout):
    def timeout(*a):
        raise subprocess.TimeoutExpired("ask.py", 420, output=stdout)
    monkeypatch.setattr(e2e, "_ask", timeout)
    with pytest.raises(pytest.exit.Exception):
        e2e._send(CAPTURE, "case", "Reply OK.", "file", tmp_path)
    out = capsys.readouterr().out
    assert "subprocess timeout" in out and "sent " in out
    assert ("conversation issued-id" if stdout else "no id") in out


def test_a_changed_stored_prompt_fails_without_normalising_it(monkeypatch, tmp_path):
    monkeypatch.setattr(e2e, "_send", lambda *a: "issued-id")
    monkeypatch.setattr(e2e, "_fetch", lambda *a: {
        "conversation_id": "issued-id", "settled": True,
        "turns": [{"user": e2e.ONE_WORD + "\n", "assistant": "OK"}]})
    with pytest.raises(AssertionError, match="different prompt"):
        e2e.test_the_stored_prompt_is_the_prompt_sent(
            "newline_file", tmp_path, CAPTURE)


def test_real_cases_are_paced_without_delaying_the_first(monkeypatch):
    pauses = []
    monkeypatch.setattr(e2e.time, "sleep", pauses.append)
    pacer = {"first": True}
    for _ in range(3):
        e2e.pace_cases.__wrapped__(pacer)
    assert pauses == [e2e.SEND_PAUSE_S] * 2
    assert e2e.SEND_PAUSE_S >= 60

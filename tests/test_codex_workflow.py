from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "harness/workers/scripts")]
import _common as common
import _start as start
import codex_client


CHOICE = {"provider": "codex", "model": "gpt-5.6-sol", "effort": "xhigh"}


def test_codex_workflow_runs_the_choice_for_the_pane(tmp_path):
    argv = codex_client.tui_args(choice=CHOICE)
    assert argv[argv.index("-m") + 1] == CHOICE["model"]
    assert {"model_reasoning_effort=xhigh", "service_tier=default"} <= set(argv)
    assert "model_reasoning_effort=medium" in codex_client.exec_argv(
        "ordinary work", access=codex_client.READ_ONLY, cwd=tmp_path)


def test_codex_start_waits_for_herdr_to_leave_blocked(monkeypatch):
    now = 0
    process = {"pid": 123}

    def sleep(seconds):
        nonlocal now
        now += seconds

    def run_herdr(argv, timeout):
        status = "blocked" if now < 20 else "working"
        agent = {"agent": "codex", "pane_id": "pane", "agent_status": status}
        return {"exit": 0, "json": {"result": {"agent": agent}}}

    monkeypatch.setattr(start.time, "monotonic", lambda: now)
    monkeypatch.setattr(common, "sleep", sleep)
    monkeypatch.setattr(common, "run_herdr", run_herdr)
    monkeypatch.setattr(start, "launched_process", lambda *args: (process, True))
    result = start.observe("pane", "codex", "name", "bootstrap", lambda: False)
    assert result["state"] == "confirmed"
    assert now == 20

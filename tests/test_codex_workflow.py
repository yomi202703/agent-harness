import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "harness/workers/scripts")]
import _common as common
import _start as start
import codex_client
import investigate
import outside_check


CHOICE = {"provider": "codex", "model": "gpt-5.6-sol", "effort": "xhigh"}


def test_codex_workflow_runs_the_choice_for_fresh_and_resumed_reviews(tmp_path, monkeypatch):
    commands = []

    def run(argv, **kwargs):
        commands.append(argv)
        answer = {"findings": []} if len(commands) <= 2 else {"complete": True, "read": [], "findings": []}
        Path(argv[argv.index("-o") + 1]).write_text(json.dumps(answer))
        events = [{"type": "thread.started", "thread_id": "review-thread"},
                  {"type": "turn.completed"}]
        return 0, "\n".join(map(json.dumps, events)), ""

    monkeypatch.setattr(codex_client, "check_version", lambda bin: None)
    monkeypatch.setattr(codex_client, "_subprocess_runner", run)
    earlier = [{"check": "previous", "findings": []}]
    assert investigate.barecheck.check(tmp_path, "target", "authority", 30,
                                       choice=CHOICE, earlier=earlier) == []
    session = {"directory": str(tmp_path)}
    for _ in range(2):
        outside_check.ask_codex("Review the change.", tmp_path, session, CHOICE)
    assert len(commands) == 4
    assert [command[1:4] for command in commands[1::2]] == [["exec", "resume", "review-thread"]] * 2
    for argv in [*commands, codex_client.tui_args(choice=CHOICE)]:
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


def test_codex_investigation_review_hides_global_instructions(tmp_path, monkeypatch):
    owner = tmp_path / "owner-codex"
    owner.mkdir()
    (owner / "AGENTS.md").write_text("Other repository material.")
    (owner / "auth.json").write_text("{}")
    monkeypatch.setenv("CODEX_HOME", str(owner))
    homes = []

    def review(argv, *, cwd, env, timeout, input):
        home = Path(env["CODEX_HOME"])
        assert not (home / "AGENTS.md").exists(), "review discovers global AGENTS.md"
        assert (home / "auth.json").resolve() == owner / "auth.json"
        assert "resume" not in argv
        homes.append(home)
        Path(argv[argv.index("-o") + 1]).write_text('{"findings": []}')
        events = [{"type": "thread.started", "thread_id": "bare-thread"}, {"type": "turn.completed"}]
        return 0, "\n".join(map(json.dumps, events)), ""

    monkeypatch.setattr(codex_client, "check_version", lambda bin: None)
    monkeypatch.setattr(codex_client, "_subprocess_runner", review)
    for number in (1, 2):
        work = tmp_path / f"work-{number}"
        work.mkdir()
        assert investigate.barecheck.check_investigation(work, "Review this Spec.", 30, choice=CHOICE) == []
    assert len(set(homes)) == 2

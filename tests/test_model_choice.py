"""Guards of the model choices (docs/specs/model-choice.md): a pass's notices, a command at its limit,
the event loop during a pass, a refused start, a round stored without a choice."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from git_fixtures import reached_without_mark, unmarked
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), *(str(ROOT / part) for part in (
    "scripts", "harness/workers/scripts", "harness/farm", "harness/supervisor", "harness/barecheck/scripts", "tests"))]
import _common
import _reports
import farm
import investigate
import models_job
import providers
import round as lane_round
import store
from test_supervisor import S, engine as engine, session

CLAUDE = {"provider": "claude", "model": "claude-opus-5-5", "effort": "high"}


def job(engine, commands=None, limits=None):
    resident = S.Resident(engine, dict(queues=[], file_notifications=False))
    return models_job.Job(resident, commands or {}, checkout=engine.directory, limits=limits)


def main_session(engine, runtime="claude", native="one", pid=10):
    key = session(engine, runtime, native, pid, worker=False)
    engine.s["sessions"][key].update(repository=str(engine.directory), liveness="open")
    return key


def test_every_fault_of_one_flush_reaches_a_waiter_session(engine):
    key = main_session(engine)
    work = job(engine)
    work.fault("claude_update", "FIRST REASON")
    work.fault("codex_list", "SECOND REASON")
    asyncio.run(work.flush())
    text = S.addressed_path(engine.directory, key, ".notice").read_text()
    assert "FIRST REASON" in text and "SECOND REASON" in text


def stub(path, text):
    path.write_text(f"#!{sys.executable}\n" + text)
    path.chmod(0o755)
    return str(path)


@pytest.mark.parametrize("command", ["read-list", "try"])
def test_a_codex_command_stopped_at_its_limit_keeps_the_login_it_refreshed(engine, tmp_path, monkeypatch, command):
    home, temp = tmp_path / "owner", tmp_path / "temp"
    home.mkdir()
    temp.mkdir()
    (home / "auth.json").write_text("OLD")
    monkeypatch.setenv("CODEX_HOME", str(home))
    monkeypatch.setenv("TMPDIR", str(temp))
    pidfile = tmp_path / "pid"
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    stub(tmp_path / "codex", f"""
import os, pathlib, sys, time
if '--version' in sys.argv:
    print('codex-cli 1.2.3'); sys.exit()
auth = pathlib.Path(os.environ['CODEX_HOME'], 'auth.json')
auth.unlink(); auth.write_text('REFRESHED')
pathlib.Path({str(pidfile)!r}).write_text(str(os.getpid()))
time.sleep(60)
""")
    base = [sys.executable, str(ROOT / "harness/workers/scripts/providers.py"), command, "codex"]
    argv = base + (["--version", "1.2.3"] if command == "read-list" else ["m", "low"])
    with pytest.raises(models_job.CommandFailed, match="did not end"):
        asyncio.run(job(engine, {"x": argv}).command("x", 3))
    assert pidfile.exists()
    assert (home / "auth.json").read_text() == "REFRESHED"
    assert not list(temp.iterdir()), "the command's directories are left"
    time.sleep(.2)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pidfile.read_text()), 0)


def test_the_event_loop_runs_while_a_pass_reads_models_toml(engine, tmp_path, monkeypatch):
    git = tmp_path / "git"
    git.write_text(f'#!/bin/sh\nsleep 4\ncat "{ROOT / providers.MODELS_PATH}"\n')
    git.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    work = job(engine)

    async def longest_gap():
        task, last, gap = asyncio.ensure_future(work.run()), time.monotonic(), 0
        while not task.done():
            await asyncio.sleep(.02)
            gap, last = max(gap, time.monotonic() - last), time.monotonic()
        await task
        return gap
    gap = asyncio.run(longest_gap())
    assert "models.toml" not in work.reports
    assert gap < 3


def test_start_refuses_a_choice_not_offered_before_it_makes_anything(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True, env=unmarked()).strip()
    git("init", "--initial-branch=main", "--quiet")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    (repo / ".agent-harness.json").write_text(
        '{"service":"github","repository":"example/fixture","remote":"origin","main_branch":"main"}')
    git("add", ".")
    git("commit", "--quiet", "-m", "base")
    base = git("rev-parse", "HEAD")
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setattr(investigate.records, "current_rows", lambda root: [dict(id="idea", status="idea", summary="x")])
    monkeypatch.setattr(investigate, "selected_main", lambda root: base)
    monkeypatch.setattr(investigate, "row_failures", lambda root, row: [])
    monkeypatch.setattr(providers, "committed_choice", lambda role, root=None: CLAUDE)

    def refuse(*args, **kwargs):
        raise providers.ChoiceRefused("not offered")
    monkeypatch.setattr(providers, "require_offered", refuse)

    def call(script, argv, cwd):
        raise investigate.Refused("spawn.py refused: not offered")
    monkeypatch.setattr(investigate, "herdr_call", call)
    reached_without_mark(monkeypatch)  # investigate.py removes the mark as it starts.
    understanding = tmp_path / "u.md"
    understanding.write_text("x")
    with pytest.raises(investigate.Refused, match="not offered"):
        investigate.start(SimpleNamespace(args="example", idea_row="idea", understanding=understanding), repo)
    assert git("branch", "--list", "investigate/example") == ""
    assert not (tmp_path / "investigate-example").exists()
    assert not (repo / "_dev/explore/example").exists()


def test_a_question_of_a_round_stored_without_a_choice_resumes_no_worker(tmp_path, monkeypatch):
    root, directory = tmp_path / "repo", tmp_path / "repo/_dev/farm/rounds/l1"
    run = directory / "round-1"
    run.mkdir(parents=True)
    worker = dict(kind="claude", attempt_id="a1", pane_id="p1", report=str(run / "report.md"))
    ledger = _common.new_ledger("w1")
    ledger["created"].append(dict(worker, name="w-l1", started_at=_common.now_iso()))
    _common.write_ledger(str(run / "ledger.json"), ledger)
    question = dict(kind="needs_decision", question_key="q", event_id="e1", attempt_id="a1", line="which?")
    path = directory / "round-1.json"
    path.write_text(json.dumps(dict(
        lane="l1", branch="lane/l1", base="b", row="t", worktree=str(root), round=1, loop_round=1,
        boot_id=_reports.current_boot_id(), boot_observed_at=_common.now_iso(), roles=["writer", "reviewer"],
        stage="wait_writer", stop_state="needs_decision", exit_code=12, findings=[], question=question,
        error=dict(code="needs_decision", message="which?", questions=[question]), writer=worker,
        reviewer=dict(kind="codex"), paths=dict(record=str(path), directory=str(run), ledger=str(run / "ledger.json")))))

    def unused(*args, **kwargs):
        raise AssertionError("not called here")
    reached_without_mark(monkeypatch)  # The Farm runs in the Supervisor, whose environment lacks it.
    work = farm.Farm(tmp_path / "registry", None, notify=unused, enroll=unused, submit=unused, fault=unused,
                     precise_start=unused, row_origin=unused)
    work.store = store.Store(work.directory, serve=True)
    monkeypatch.setattr(farm.records, "lanes", lambda root: [dict(lane="l1", worktree=str(root), base_commit="b")])
    monkeypatch.setattr(work, "row_status", lambda root, row: "open")
    monkeypatch.setattr(work, "lane_closed", lambda entry: False)
    work.store.add("requests", dict(kind="adopt", repository=str(root), lane="l1", row="t"))
    work.resume(root, dict(id="i1", lane="l1", rows=["t"], decision="which?", answer="ANSWER", evidence=dict(resume=12)))
    steps = [entry for _, entry in work.store.all("steps")]
    work.store.close()
    assert [(step["name"], step["ctx"].get("flags")) for step in steps] == [("round", ["--resume"])]
    assert "ANSWER" in work.judgments(root, "l1").read_text()

    monkeypatch.setattr(lane_round, "call", unused)
    with pytest.raises(lane_round.Refusal) as refused:
        lane_round.drive(SimpleNamespace(lane="l1", branch="lane/l1", base="b", row="t", worktree=str(root), resume=True),
                         directory)
    assert refused.value.error["code"] == "round_no_choice"
    assert json.loads(path.read_text())["stop_state"] == "terminal"

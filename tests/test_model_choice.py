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
from supervisor_support import S, engine as engine, session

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
    text = "".join(path.read_text() for path in S.notice_files.waiting(S.notice_files.directory_of(engine.directory, key)))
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
        asyncio.run(job(engine, {"x": argv}).command("x", 15))
    assert pidfile.exists()
    assert (home / "auth.json").read_text() == "REFRESHED"
    assert not list(temp.iterdir()), "the command's directories are left"
    time.sleep(.2)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pidfile.read_text()), 0)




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
    monkeypatch.setattr(providers, "supervisor_lists", lambda: {})
    monkeypatch.setattr(providers, "check_offered", refuse)

    def call(script, argv, cwd):
        raise investigate.Refused("spawn.py refused: not offered")
    monkeypatch.setattr(investigate, "herdr_call", call)
    reached_without_mark(monkeypatch)
    understanding = tmp_path / "u.md"
    understanding.write_text("x")
    with pytest.raises(investigate.Refused, match="not offered"):
        investigate.start(SimpleNamespace(args="example", idea_row="idea", understanding=understanding), repo)
    assert git("branch", "--list", "investigate/example") == ""
    assert not (tmp_path / "investigate-example").exists()
    assert not (repo / "_dev/explore/example").exists()



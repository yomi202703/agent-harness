"""Guards for an investigate agent's conversation going on in another session
(docs/specs/session-carry.md items 1 to 6).

The process tables, the `sessions/PID.json` files under a Claude config
directory and the investigations are made by each test.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm", "harness/workers/scripts")]
from test_supervisor import FakeFacts, engine, herdr_wake  # noqa: E402,F401
from test_inv_toolkit import FIRST, ask, investigation, repo, status_of  # noqa: E402,F401
from harness.supervisor import store  # noqa: E402
from harness.supervisor import supervisor as S  # noqa: E402
import _common  # noqa: E402
import _turn  # noqa: E402
import investigate as I  # noqa: E402
import investigation_states as states  # noqa: E402
import providers  # noqa: E402

JOB = "0123abcd"
STARTED = 1796886000  # The kernel's start time of the processes the tables hold.


def process(pid, parent, name):
    return dict(pid=pid, parent=parent, start=f"{STARTED + pid}.000001", name=name)


def process_file(config, pid, session_id, start=None, **fields):
    """`sessions/PID.json` as Claude Code writes it, `procStart` in `ps`'s UTC form."""
    path = config / "sessions" / f"{pid}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    began = int(float(start)) if start else STARTED + pid
    path.write_text(json.dumps(dict(pid=pid, procStart=time.asctime(time.gmtime(began)), sessionId=session_id,
                                    **fields)))
    return path


@pytest.fixture
def machine(engine, tmp_path):
    """A terminal's Claude (pid 10), another (pid 40) and Claude Code's daemon
    (pid 50) with two background processes under it (51 and 61), each of which
    runs its hooks as a child."""
    engine.test_table.update({each["pid"]: each for each in (
        process(10, 1, "claude"), process(12, 10, "python"),
        process(40, 1, "claude"), process(41, 40, "python"),
        process(50, 1, "claude"),
        process(51, 50, "bg-spare"), process(52, 51, "python"),
        process(61, 50, "bg-spare"), process(62, 61, "python"))})
    return SimpleNamespace(engine=engine, config=tmp_path / "claude-config")


def register(machine, native, hook, claude_pid=None):
    return machine.engine.register(dict(runtime="claude", session_id=native, config_dir=str(machine.config),
                                        claude_pid=str(claude_pid) if claude_pid else None), hook)


def end_pass(engine):
    engine.link_background()
    engine.forget_closed_sessions()
    engine.forget_lineage()
    engine.registry.save()


# ---------------------------------------------------------------- item 1 and item 2


def test_a_session_the_process_moved_to_is_still_answered_after_the_earlier_one_is_forgotten(engine):
    engine.register(dict(runtime="claude", session_id="one"), 10)
    engine.register(dict(runtime="claude", session_id="two"), 10)
    engine.forget_closed_sessions()
    assert "claude:one" not in engine.s["sessions"]
    assert engine.holds_session("claude:one", "claude:two")
    engine.register(dict(runtime="claude", session_id="three"), 10)
    engine.forget_closed_sessions()
    assert engine.holds_session("claude:one", "claude:three")
    assert not engine.holds_session("claude:three", "claude:one")
    # Kept with the registry, so it outlives a restart of the Supervisor.
    engine.registry.save()
    assert "claude:two" in json.loads(engine.registry.store.read_state())["lineage"]["claude:one"]


def test_a_chain_that_goes_back_to_its_first_session_is_walked_once(engine):
    for native in ("first", "second", "first"):
        engine.register(dict(runtime="codex", session_id=native), 20)
        end_pass(engine)
    assert engine.holds_session("codex:first", "codex:first")
    assert engine.holds_session("codex:first", "codex:second")
    assert engine.holds_session("codex:second", "codex:first")
    assert not engine.holds_session("codex:first", "codex:other")


def test_a_chain_is_kept_while_an_open_investigation_names_one_of_its_sessions(engine, repo):
    directory = investigation(repo.root, "alpha", FIRST)  # Its agent's session is claude:one.
    engine.enroll(str(repo.root))
    for native in ("one", "two"):
        engine.register(dict(runtime="claude", session_id=native), 10)
    for native in ("apart", "after"):
        engine.register(dict(runtime="codex", session_id=native), 20)
    engine.close_session("claude:two")
    engine.close_session("codex:after")
    end_pass(engine)
    assert not engine.s["sessions"]
    # The agent's chain stays; one no open investigation names is deleted.
    assert engine.holds_session("claude:one", "claude:two")
    assert not engine.holds_session("codex:apart", "codex:after")

    status = status_of(repo.root, "alpha")
    (directory / "status.json").write_text(json.dumps(dict(status, agent_state="ended")))
    end_pass(engine)
    assert not engine.s["lineage"]
    assert not engine.holds_session("claude:one", "claude:two")


# ---------------------------------------------------------------- item 3


def test_a_session_is_bound_to_the_process_claude_pid_names_never_to_the_daemon(machine):
    engine = machine.engine
    register(machine, "moved", 52, claude_pid=51)
    register(machine, "another", 62, claude_pid=61)
    sessions = engine.s["sessions"]
    assert (sessions["claude:moved"]["pid"], sessions["claude:another"]["pid"]) == (51, 61)
    assert all(sessions[key]["identity"] == "confirmed" and sessions[key]["liveness"] == "open"
               for key in ("claude:moved", "claude:another"))
    assert engine.identify(52)["key"] == "claude:moved" and engine.identify(62)["key"] == "claude:another"
    # A CLAUDE_PID the hook's ancestry does not hold is not used.
    register(machine, "one", 12, claude_pid=40)
    assert sessions["claude:one"]["pid"] == 10


def test_the_hook_reports_claude_pid_and_the_config_directory_of_a_claude_session_only(tmp_path):
    for runtime in ("claude", "codex"):
        state = tmp_path / runtime
        state.mkdir()
        done = subprocess.run(
            [sys.executable, str(ROOT / "harness/hooks/supervisor_signal.py"), runtime],
            input=json.dumps(dict(hook_event_name="SessionStart", session_id="one", source="startup")), text=True,
            env=dict({k: v for k, v in os.environ.items() if k != "AGENT_SUPERVISOR_USAGE_READ"},
                     AGENT_SUPERVISOR_STATE_DIR=str(state), CLAUDE_PID="4242", CLAUDE_CONFIG_DIR="/config/dir"),
            capture_output=True, timeout=60)
        assert done.returncode == 0
        kept = store.Store(state)
        try:
            [(_, request)] = kept.all("requests")
        finally:
            kept.close()
        sent = request["message"]
        expected = ("4242", "/config/dir") if runtime == "claude" else (None, None)
        assert (sent.get("claude_pid"), sent.get("config_dir")) == expected


def test_a_background_move_is_linked_from_the_process_files(machine):
    engine = machine.engine
    process_file(machine.config, 10, "one", kind="interactive")
    register(machine, "one", 12, claude_pid=10)
    process_file(machine.config, 51, "moved", kind="bg", jobId=JOB)
    register(machine, "moved", 52, claude_pid=51)
    end_pass(engine)
    before = engine.registry.db.serialize()
    end_pass(engine)  # No file parks the job, and a try that finds no link writes nothing.
    assert engine.registry.db.serialize() == before and "lineage" not in engine.s

    process_file(machine.config, 10, "one", kind="interactive", parkedJobId=JOB)
    end_pass(engine)  # Tried again at each pass.
    assert engine.s["lineage"]["claude:one"]["claude:moved"]["how"] == "background"
    before = engine.registry.db.serialize()
    end_pass(engine)
    assert engine.registry.db.serialize() == before
    assert engine.holds_session("claude:one", "claude:moved")
    assert engine.s["sessions"]["claude:one"]["pid"] == 10  # The terminal's session is left as it was.

    # A move whose files are there already is linked at the registration.
    process_file(machine.config, 40, "two", kind="interactive", parkedJobId="4567cdef")
    register(machine, "two", 41, claude_pid=40)
    process_file(machine.config, 61, "later", kind="bg", jobId="4567cdef")
    register(machine, "later", 62, claude_pid=61)
    assert engine.holds_session("claude:two", "claude:later")


def test_a_background_move_is_linked_only_from_exactly_one_matching_file(machine):
    engine = machine.engine
    process_file(machine.config, 10, "one", kind="interactive", parkedJobId=JOB)
    register(machine, "one", 12, claude_pid=10)
    process_file(machine.config, 40, "two", kind="interactive", parkedJobId=JOB)
    register(machine, "two", 41, claude_pid=40)
    process_file(machine.config, 51, "moved", kind="bg", jobId=JOB)
    register(machine, "moved", 52, claude_pid=51)
    end_pass(engine)  # Two candidate files.
    assert not engine.s.get("lineage")
    # A file written by an earlier process of that pid is no candidate, so one is left.
    process_file(machine.config, 40, "two", start=str(STARTED + 999), kind="interactive", parkedJobId=JOB)
    end_pass(engine)
    assert engine.holds_session("claude:one", "claude:moved")
    assert not engine.holds_session("claude:two", "claude:moved")


# ---------------------------------------------------------------- item 2


def test_inv_answers_the_background_session_and_says_so_when_it_cannot_link_one(machine, repo):
    engine, root = machine.engine, repo.root
    investigation(root, "alpha", FIRST)
    register(machine, "one", 12, claude_pid=10)
    process_file(machine.config, 51, "moved", kind="bg", jobId=JOB)
    register(machine, "moved", 52, claude_pid=51)
    refused = ask(engine, root, "alpha", "narrow", pid=52)
    assert refused["refused"]
    assert ("this conversation was moved to a background session the Supervisor could not link to the agent's"
            in refused["text"])
    # A session in a terminal is refused without those words.
    register(machine, "stranger", 41, claude_pid=40)
    other = ask(engine, root, "alpha", "narrow", pid=41)
    assert other["refused"] and "background" not in other["text"]

    process_file(machine.config, 10, "one", kind="interactive", parkedJobId=JOB)
    end_pass(engine)
    answer = ask(engine, root, "alpha", "narrow", pid=52)
    assert not answer["refused"], answer["text"]


# ---------------------------------------------------------------- item 5


@pytest.fixture
def pane(engine, repo, tmp_path, monkeypatch):
    """An investigation whose agent's session `one` is bound to a live process,
    this one, in a pane herdr shows `idle` with that session."""
    pid, start, config = os.getpid(), S.precise_start(os.getpid()), tmp_path / "claude-config"
    engine.test_table[pid] = dict(pid=pid, parent=1, start=start, name="claude")
    engine.register(dict(runtime="claude", session_id="one", config_dir=str(config), claude_pid=str(pid)), pid)
    engine.registry.save()
    monkeypatch.setenv("AGENT_SUPERVISOR_STATE_DIR", str(engine.directory))
    directory = investigation(repo.root, "alpha", FIRST)
    calls = []
    shown = {"agent": "claude", "agent_status": "idle", "state_change_seq": 4, "pane_id": "pane-alpha",
             "agent_session": {"agent": "claude", "kind": "id", "source": "herdr:claude", "value": "one"}}
    monkeypatch.setattr(_common, "run_herdr", lambda argv, timeout: calls.append(argv) or {
        "exit": 0, "json": {"result": {"agent": shown}}})
    monkeypatch.setattr(I, "bind_session", lambda *a, **k: None)

    def move():
        process_file(config, pid, "one", start=start, kind="interactive", parkedJobId=JOB)

    process_file(config, pid, "one", start=start, kind="interactive")
    return SimpleNamespace(directory=directory, calls=calls, move=move, root=repo.root, told=repo.told,
                           herdr=status_of(repo.root, "alpha")["herdr"])


def test_a_pane_whose_conversation_moved_to_the_background_is_unshown(pane):
    assert _turn.observe(pane.herdr) == ("idle", 4)
    pane.move()
    assert _turn.observe(pane.herdr) == (_turn.UNSHOWN, None)


def test_a_message_to_a_moved_agent_ends_unsent_and_the_notice_says_why(pane, monkeypatch):
    pane.move()
    message = pane.directory / "message-1.md"
    message.write_text("[lane] a message\n")
    status = status_of(pane.root, "alpha")
    status["messages"] = [dict(id=1, kind="row", state="waiting", file=str(message))]
    (pane.directory / "status.json").write_text(json.dumps(status))
    states.send_kept(_turn, pane.root, "alpha", pane.directory)
    [kept] = status_of(pane.root, "alpha")["messages"]
    assert (kept["state"], kept["ended_by"]) == ("ended", "unsent")
    [told] = pane.told
    assert "moved to a background session" in told["text"]
    assert pane.calls == []  # Nothing was asked of the pane, so nothing was typed into it.


def test_the_main_sessions_text_is_not_typed_into_a_moved_agents_pane(pane, monkeypatch):
    pane.move()
    typed = []
    monkeypatch.setattr(subprocess, "run", lambda argv, **kw: typed.append(argv) or SimpleNamespace(
        returncode=0, stdout="", stderr=""))
    with pytest.raises(I.Refused, match="moved to a background session"):
        I.tell(SimpleNamespace(name="alpha", text="hi"), pane.root)
    assert not any("deliver.py" in str(word) for argv in typed for word in argv)


def test_the_supervisor_types_no_notice_into_a_moved_workers_pane(machine, monkeypatch):
    register(machine, "one", 12, claude_pid=10)
    target = dict(machine.engine.s["sessions"]["claude:one"], agent="w", pane="p", text="hand-off")
    ready = [dict(agent="w", pane="p", pid=10, start=target["start"], ready=True, status="idle")]
    stayed = FakeFacts(ready)
    assert herdr_wake(monkeypatch, stayed, target)["result"] == "submitted"
    process_file(machine.config, 10, "one", kind="interactive", parkedJobId=JOB)
    moved = FakeFacts(ready)
    answer = herdr_wake(monkeypatch, moved, target)
    assert answer["result"] == "nothing_sent" and "background" in answer["reason"]
    assert moved.calls == []


# ---------------------------------------------------------------- item 4


def test_the_launch_of_a_claude_investigate_agent_holds_a_session_no_ledger_names_to_it(tmp_path, monkeypatch):
    # The guard the command runs is this tree's, not the main checkout's.
    monkeypatch.setattr(providers, "main_checkout", lambda: ROOT)
    main = tmp_path / "main"
    (main / "_dev/explore/demo").mkdir(parents=True)
    argv = providers.claude_worker_args("opus", "high", profile="investigate", investigation="demo",
                                        checkout=str(main))
    (group,) = json.loads(argv[argv.index("--settings") + 1])["hooks"]["PreToolUse"]
    (hook,) = group["hooks"]
    assert {"Bash", "Write", "Edit", "MultiEdit"} <= set(group["matcher"].split("|"))

    def call(tool, **given):
        payload = {"session_id": "named-by-no-ledger", "cwd": str(main), "tool_name": tool, "tool_input": given}
        return subprocess.run(hook["command"], shell=True, input=json.dumps(payload), capture_output=True, text=True)

    for refused in (call("Write", file_path=str(main / "notes.md"), content="words"),
                    call("Bash", command="echo words > notes.md")):
        assert refused.returncode == 2 and "outside _dev/explore/demo/" in refused.stderr, refused.stderr
    assert call("Write", file_path=str(main / "_dev/explore/demo/notes.md"), content="words").returncode == 0


# ---------------------------------------------------------------- item 6


def test_whoami_prints_each_lineage_entry_that_names_the_session(machine):
    engine = machine.engine
    register(machine, "zero", 12, claude_pid=10)
    process_file(machine.config, 10, "one", kind="interactive", parkedJobId=JOB)
    register(machine, "one", 12, claude_pid=10)
    process_file(machine.config, 51, "moved", kind="bg", jobId=JOB)
    register(machine, "moved", 52, claude_pid=51)
    at = S.local_time(engine.clock())
    came = f"lineage: claude:zero went on as claude:one (process, {at})"
    left = f"lineage: claude:one went on as claude:moved (background, {at})"

    def lines(pid):
        return sorted(line for line in engine.whoami(pid).splitlines() if line.startswith("lineage: "))

    # The terminal's session both came from one and went on as another.
    assert lines(12) == sorted([came, left])
    assert lines(52) == [left]

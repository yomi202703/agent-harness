from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm", "harness/workers/scripts")]
from test_supervisor import engine
from test_session_carry import STARTED, JOB, machine, process, process_file, register
from test_inv_toolkit import FIRST, investigation, repo
from harness.supervisor import claude_sessions
from harness.supervisor import supervisor as S
import _common
import _reports
import _turn
import deliver
import investigate as I
import _run_state as R
import _worker_failure as F

AGENT, NESTED = "claude:agent", "claude:nested"


def named(engine, native, pid=10, pane="pane-a"):
    return dict(agent="agent", pane=pane, runtime="claude", native=native, status="idle", ready=True,
                pid=pid, start=engine.test_table[pid]["start"])


def fetch(engine, *observations):
    resident = S.Resident(engine, {})

    async def snapshot():
        return list(observations)

    resident.snapshot = snapshot
    asyncio.run(resident.fetch())


def bindings(engine):
    return {key: (each.get("pid"), each.get("start"), each.get("identity"), each.get("binding"))
            for key, each in engine.s["sessions"].items() if each.get("identity") != "ended"}


def nested(machine):
    """The agent's session on process 10 and a nested session on process 40, each by its own hook."""
    process_file(machine.config, 10, "agent", kind="interactive")
    register(machine, "agent", 12, claude_pid=10)
    process_file(machine.config, 40, "nested", kind="interactive")
    register(machine, "nested", 41, claude_pid=40)
    return machine.engine


def agent_is_answered(engine):
    caller = engine.identify(12)["key"]
    assert caller == AGENT
    assert engine.holds_session(AGENT, caller)
    assert engine.whoami(12).splitlines()[0] == f"session: {AGENT}"
    assert engine.identify(41)["key"] == NESTED


def test_a_session_herdr_names_for_a_pane_whose_process_runs_another_is_set_aside(machine):
    engine = nested(machine)
    before = bindings(engine)
    for _ in range(3):
        fetch(engine, named(engine, "nested"))
        assert bindings(engine) == before
        assert all(each["identity"] == "confirmed" for each in engine.s["sessions"].values())
        agent_is_answered(engine)
    engine.s["sessions"][NESTED]["identity"] = "ambiguous"
    fetch(engine, named(engine, "nested"))
    assert (engine.s["sessions"][NESTED]["pid"], engine.s["sessions"][NESTED]["identity"]) == (40, "ambiguous")


def test_a_session_herdr_names_that_is_not_registered_gets_no_entry_when_the_file_contradicts_it(machine):
    engine = nested(machine)
    before = bindings(engine)
    for _ in range(2):
        fetch(engine, named(engine, "stranger"))
        assert bindings(engine) == before and "claude:stranger" not in engine.s["sessions"]
        agent_is_answered(engine)


def test_with_no_file_a_session_bound_to_a_live_process_is_not_moved_and_none_is_registered_over_one(machine):
    engine = nested(machine)
    machine.config.joinpath("sessions/10.json").unlink()
    before = bindings(engine)
    for native in ("nested", "stranger", "nested", "stranger"):
        fetch(engine, named(engine, native))
        assert bindings(engine) == before and "claude:stranger" not in engine.s["sessions"]
        agent_is_answered(engine)
    fetch(engine, named(engine, "nested", pid=50))
    assert bindings(engine) == before
    engine.s["sessions"][NESTED]["identity"] = "ambiguous"
    fetch(engine, named(engine, "nested"))
    assert (engine.s["sessions"][NESTED]["pid"], engine.s["sessions"][NESTED]["identity"]) == (40, "ambiguous")
    engine.s["sessions"][NESTED]["identity"] = "confirmed"
    engine.s["sessions"][AGENT]["liveness"] = "closed"
    fetch(engine, named(engine, "stranger"))
    assert "claude:stranger" in engine.s["sessions"]


def test_a_file_that_is_not_the_processs_own_counts_as_no_file(machine):
    engine = nested(machine)
    process_file(machine.config, 10, "elsewhere", start=str(STARTED + 999), kind="interactive")
    before = bindings(engine)
    fetch(engine, named(engine, "nested"), named(engine, "stranger"))
    assert bindings(engine) == before and "claude:stranger" not in engine.s["sessions"]
    agent_is_answered(engine)


def test_after_the_nested_process_exits_herdr_naming_its_session_still_leaves_the_agents_binding(machine):
    engine = nested(machine)
    fetch(engine, named(engine, "nested"))
    for gone in (40, 41):
        del engine.test_table[gone]
    for _ in range(3):
        fetch(engine, named(engine, "nested"))
        assert (engine.s["sessions"][AGENT]["pid"], engine.s["sessions"][AGENT]["identity"]) == (10, "confirmed")
        assert engine.identify(12)["key"] == AGENT and engine.holds_session(AGENT, AGENT)
        assert engine.whoami(12).splitlines()[0] == f"session: {AGENT}"
        assert not any(each.get("pid") == 10 for key, each in engine.s["sessions"].items() if key != AGENT)


def test_what_the_pane_process_agrees_with_is_used_as_before_beside_a_report_it_contradicts(machine):
    engine = nested(machine)
    engine.test_table.update({each["pid"]: each for each in (
        process(70, 1, "claude"), process(72, 70, "python"), process(80, 1, "claude"), process(82, 80, "python"),
        process(90, 1, "claude"), process(92, 90, "python"))})
    process_file(machine.config, 70, "first", kind="interactive")
    register(machine, "first", 72, claude_pid=70)
    process_file(machine.config, 70, "second", kind="interactive")
    process_file(machine.config, 90, "old", kind="interactive")
    register(machine, "new", 92, claude_pid=90)
    before = bindings(engine)
    fetch(engine, named(engine, "nested", pid=10), named(engine, "second", pid=70), named(engine, "solo", pid=80),
          named(engine, "new", pid=90))
    sessions = engine.s["sessions"]
    for key, pid in (("claude:second", 70), ("claude:solo", 80)):
        assert (sessions[key]["pid"], sessions[key]["identity"]) == (pid, "confirmed"), key
    assert engine.s["lineage"]["claude:first"]["claude:second"]["how"] == "process"
    assert engine.identify(72)["key"] == "claude:second"
    assert engine.holds_session("claude:first", "claude:second")
    assert {key: each for key, each in bindings(engine).items() if key in before} == {
        key: each for key, each in before.items() if key != "claude:first"}
    assert engine.identify(92)["key"] == "claude:new"
    agent_is_answered(engine)
    fetch(engine, named(engine, "solo", pid=80))
    assert (sessions["claude:solo"]["pid"], sessions["claude:solo"]["identity"]) == (80, "confirmed")
    fetch(engine, dict(named(engine, "drift", pid=10), ready=False))
    assert "claude:drift" in sessions
    held = [dict(pid=100, start=str(STARTED + 100), config_dir=str(machine.config))]
    process_file(machine.config, 100, "kept", kind="interactive")
    assert claude_sessions.counted(100, str(STARTED + 100), held)["sessionId"] == "kept"
    process_file(machine.config, 100, "", kind="interactive")
    assert claude_sessions.counted(100, str(STARTED + 100), held) is None


# --- item 2: a pane's process shown as the agent's session, and delivery ---

def ok(result):
    return {"exit": 0, "json": {"result": result}}


def seen(value, runtime="claude"):
    return {"agent": runtime, "kind": "id", "source": f"herdr:{runtime}", "value": value}


@pytest.fixture
def pane(engine, tmp_path, monkeypatch):
    """A pane whose process runs session one by its file, while herdr names another session."""
    pid, start, config = os.getpid(), S.precise_start(os.getpid()), tmp_path / "claude-config"
    engine.test_table[pid] = dict(pid=pid, parent=1, start=start, name="claude")
    engine.register(dict(runtime="claude", session_id="one", config_dir=str(config), claude_pid=str(pid)), pid)
    engine.registry.save()
    monkeypatch.setenv("AGENT_SUPERVISOR_STATE_DIR", str(engine.directory))
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setattr(S, "process_table", lambda: engine.test_table)
    monkeypatch.setattr(claude_sessions, "DEFAULT_DIRECTORY", str(tmp_path / "no-default-directory"))
    herdr = SimpleNamespace(named="nested", calls=[], foreground=[dict(pid=pid, name="claude")], pane="pane-alpha",
                            runtime="claude", tab="tab-w", info_exit=0)

    def run_herdr(argv, timeout):
        herdr.calls.append(list(argv))
        if argv[:2] == ["pane", "process-info"]:
            answer = ok({"process_info": {"foreground_processes": herdr.foreground}})
            return dict(answer, exit=herdr.info_exit)
        agent = dict(name="w", agent=herdr.runtime, agent_status="idle", state_change_seq=4, pane_id=herdr.pane,
                     tab_id=herdr.tab, agent_session=seen(herdr.named, herdr.runtime))
        return ok({"agents": [agent]} if argv[:2] == ["agent", "list"] else {"agent": agent})

    monkeypatch.setattr(_common, "run_herdr", run_herdr)
    process_file(config, pid, "one", start=start, kind="interactive")

    def other_process():
        parent = os.getppid()
        engine.test_table[parent] = dict(pid=parent, parent=1, start=S.precise_start(parent), name="claude")
        return engine.test_table[parent]

    def save(**changes):
        engine.s["sessions"]["claude:one"].update(changes)
        engine.registry.save()

    def reset():
        process_file(config, pid, "one", start=start, kind="interactive")
        herdr.foreground[:] = [dict(pid=pid, name="claude")]
        herdr.tab, herdr.info_exit = "tab-w", 0
        save(identity="confirmed", pid=pid, start=start)

    return SimpleNamespace(engine=engine, pid=pid, start=start, config=config, herdr=herdr, save=save,
                           other_process=other_process, reset=reset)


def break_it(pane, how):
    if how == "file names another":
        process_file(pane.config, pane.pid, "other", start=pane.start, kind="interactive")
    elif how == "no file":
        pane.config.joinpath(f"sessions/{pane.pid}.json").unlink()
    elif how == "file of another process":
        process_file(pane.config, pane.pid, "one", start=str(STARTED + 7), kind="interactive")
    elif how == "parkedJobId":
        process_file(pane.config, pane.pid, "one", start=pane.start, kind="interactive", parkedJobId=JOB)
    elif how == "no sessionId":
        path = pane.config / "sessions" / f"{pane.pid}.json"
        path.write_text(json.dumps({key: value for key, value in json.loads(path.read_text()).items()
                                    if key != "sessionId"}))
    elif how == "ambiguous":
        pane.save(identity="ambiguous")
    elif how == "identity_pending":
        pane.save(identity="identity_pending")
    elif how == "bound to another process":
        parent = pane.other_process()
        pane.save(pid=parent["pid"], start=parent["start"])
    elif how == "two claude processes":
        parent = pane.other_process()
        pane.herdr.foreground.append(dict(pid=parent["pid"], name="claude"))
    elif how == "no claude process":
        pane.herdr.foreground[:] = []
    elif how == "empty sessionId":
        path = pane.config / "sessions" / f"{pane.pid}.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), sessionId="")))
    elif how == "process-info fails":
        pane.herdr.info_exit = 1
    else:
        raise AssertionError(how)


BROKEN = ("file names another", "no file", "file of another process", "parkedJobId", "no sessionId", "ambiguous",
          "identity_pending", "bound to another process", "two claude processes", "no claude process",
          "empty sessionId", "process-info fails")


def ledger_entry(tmp_path, restored=True):
    report = str(tmp_path / "w" / "report.md")
    entry = dict(name="w", worker_id="w", run_id="follow-run", task_id="follow-task", attempt_id="w-attempt",
                 dispatch_id="w-dispatch", report=report, pane_id="pane-alpha", tab_id="tab-w", kind="claude",
                 spawn_state="running", agent_session=seen("one"))
    if restored:
        entry["restored_session"] = seen("one")
    R.atomic_json(report + ".identity.json", {key: entry[key] for key in (
        "run_id", "task_id", "worker_id", "attempt_id", "dispatch_id")})
    path = tmp_path / "run" / "ledger.json"
    R.atomic_json(path, {"run_id": entry["run_id"], "created": [entry]})
    return path


def delivered(path):
    import contextlib
    import io
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream), pytest.raises(SystemExit) as stopped:
        deliver.main(["--target", "w", "--created-file", str(path), "--text", "hello", "--only-working"])
    value = json.loads(stream.getvalue())
    if value.get("detail_path"):
        value = json.loads(Path(value["detail_path"]).read_text())
    return (value.get("error") or {}).get("code", value)


def sent(pane):
    return [argv for argv in pane.herdr.calls if argv[:2] not in (["agent", "get"], ["pane", "process-info"],
                                                                   ["agent", "list"])]


@pytest.fixture
def ledger(pane, repo, monkeypatch):
    monkeypatch.setattr(I, "bind_session", lambda *a, **k: None)
    directory = investigation(repo.root, "alpha", FIRST)
    return SimpleNamespace(directory=directory, root=repo.root, herdr=json.loads(
        (directory / "status.json").read_text())["herdr"])


def test_a_restored_pane_is_taken_as_holding_the_workers_session_only_when_every_condition_holds(
        pane, tmp_path, monkeypatch):
    monkeypatch.setattr(F, "infrastructure", lambda: None)
    path = ledger_entry(tmp_path)
    assert pane.herdr.named == "nested"
    assert delivered(path) == "not_working"
    for how in BROKEN:
        break_it(pane, how)
        assert delivered(path) == "reboot_recovery", how
        pane.reset()
    pane.herdr.tab = "tab-elsewhere"
    assert delivered(path) == "reboot_recovery"
    pane.reset()
    assert not sent(pane)
    pane.herdr.named = "one"
    for how in BROKEN:
        break_it(pane, how)
        assert delivered(path) == "not_working", how
        pane.reset()


def test_the_pane_is_taken_as_showing_the_ledgers_session_only_when_every_condition_holds(pane, ledger):
    assert pane.herdr.named == "nested"
    assert _turn.observe(ledger.herdr) == ("idle", 4)
    for how in BROKEN:
        break_it(pane, how)
        assert _turn.observe(ledger.herdr) == (_turn.UNSHOWN, None), how
        pane.reset()
    assert not sent(pane)
    pane.herdr.named = "one"
    for how in set(BROKEN) - {"parkedJobId"}:
        break_it(pane, how)
        assert _turn.observe(ledger.herdr) == ("idle", 4), how
        pane.reset()


# --- item 3: a ledger entry is not rebound to a pane another conversation took ---

@pytest.fixture
def rebinding(pane, repo):
    directory = investigation(repo.root, "alpha", FIRST)
    path = directory / "herdr/ledger.json"
    entry = json.loads(path.read_text())["created"][0]
    entry.update(tab_id="tab-old", pane_id="pane-gone")
    path.write_text(json.dumps({"run_id": "run-alpha", "created": [entry]}))
    pane.herdr.pane = "pane-new"
    pane.herdr.named = "one"
    return SimpleNamespace(path=str(path), attempt=entry["attempt_id"], pane=pane, entry=entry)


def placed_in(rebinding):
    [entry] = json.loads(Path(rebinding.path).read_text())["created"]
    return entry["pane_id"]


def test_an_entry_is_rebound_to_the_one_other_pane_only_when_its_process_file_names_the_session(rebinding):
    for how in ("file names another", "no file", "file of another process", "no claude process",
                "two claude processes", "no sessionId"):
        break_it(rebinding.pane, how)
        I.bind_session(rebinding.path, rebinding.attempt)
        assert placed_in(rebinding) == "pane-gone", how
        rebinding.pane.reset()
    I.bind_session(rebinding.path, rebinding.attempt)
    assert placed_in(rebinding) == "pane-new"
    rebinding.entry.update(kind="codex", agent_session=seen("one", "codex"), pane_id="pane-gone")
    Path(rebinding.path).write_text(json.dumps({"run_id": "run-alpha", "created": [rebinding.entry]}))
    rebinding.pane.herdr.runtime = "codex"
    rebinding.pane.herdr.foreground[:] = []
    I.bind_session(rebinding.path, rebinding.attempt)
    assert placed_in(rebinding) == "pane-new"


# --- the property over generated sequences ---

HOOKS = {10: 12, 40: 41, 50: 53}
PANES = {pid: f"pane-{pid}" for pid in HOOKS}


@pytest.mark.parametrize("seed", range(24))
def test_over_generated_sequences_a_contradicted_report_moves_no_binding_and_a_pane_is_shown_only_when_all_hold(
        machine, monkeypatch, seed):
    engine, chance = machine.engine, random.Random(seed)
    engine.test_table[53] = process(53, 50, "python")
    monkeypatch.setenv("AGENT_SUPERVISOR_STATE_DIR", str(engine.directory))
    monkeypatch.setattr(S, "process_table", lambda: engine.test_table)
    second = {pid: False for pid in HOOKS}
    parked = {pid: False for pid in HOOKS}
    exists = {pid: True for pid in HOOKS}
    current, count, ever = {}, 0, {pid: [] for pid in HOOKS}

    def run_herdr(argv, timeout):
        pid = next(pid for pid, pane in PANES.items() if pane == argv[argv.index("--pane") + 1])
        foreground = [dict(pid=pid, name="claude")] + ([dict(pid=os.getppid(), name="claude")] if second[pid] else [])
        return ok({"process_info": {"foreground_processes": foreground}})

    monkeypatch.setattr(_common, "run_herdr", run_herdr)
    engine.test_table[os.getppid()] = dict(pid=os.getppid(), parent=1, start=S.precise_start(os.getppid()),
                                           name="claude")

    def write(pid):
        path = machine.config / "sessions" / f"{pid}.json"
        if exists[pid]:
            process_file(machine.config, pid, current[pid], kind="interactive",
                         **(dict(parkedJobId=JOB) if parked[pid] else {}))
        elif path.exists():
            path.unlink()

    def begin(pid, name=None):
        nonlocal count
        count += 1
        current[pid] = name or f"s{count}"
        ever[pid].append(current[pid])
        write(pid)
        register(machine, current[pid], HOOKS[pid], claude_pid=pid)

    for pid in HOOKS:
        begin(pid)
    for step in range(14):
        pid = chance.choice(list(HOOKS))
        action = chance.choice(["begin", "resume", "file", "parked", "second", "report", "report", "report"])
        if action == "begin":
            begin(pid)
        elif action == "resume":
            begin(pid, chance.choice(ever[pid]))
        elif action == "file":
            exists[pid] = not exists[pid]
            write(pid)
        elif action == "parked":
            parked[pid] = not parked[pid]
            write(pid)
        elif action == "second":
            second[pid] = not second[pid]
        else:
            reporter = chance.choice(list(HOOKS) + [None])
            native = current[reporter] if reporter else "ghost"
            before = bindings(engine)
            fetch(engine, named(engine, native, pid=pid, pane=PANES[pid]))
            contradicted = exists[pid] and native != current[pid]
            if contradicted or not exists[pid]:
                assert bindings(engine) == before, (seed, step, native)
            assert "claude:ghost" not in engine.s["sessions"]
        engine.registry.save()
        for each in HOOKS:
            assert engine.s["sessions"][f"claude:{current[each]}"]["pid"] == each, (seed, step)
            assert engine.s["sessions"][f"claude:{current[each]}"]["identity"] == "confirmed"
            assert engine.identify(HOOKS[each])["key"] == f"claude:{current[each]}", (seed, step)
        for asked in HOOKS:
            for session in {*current.values(), *ever[asked], "ghost"}:
                expected = (session == current[asked] and exists[asked] and not parked[asked]
                            and not second[asked])
                assert _reports.pane_shows(seen(session), PANES[asked]) == expected, (seed, step, asked, session)

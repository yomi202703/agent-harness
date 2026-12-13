"""Guards for docs/specs/resume-tab.md: the ownership of an agent resumed in its own pane, `pane_shows`
from a fresh process, and `scripts/main resume`.

Each test makes the herdr answers, the process table, the registry state and the
`sessions/PID.json` files it judges.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import shlex
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm", "harness/workers/scripts")]
from test_supervisor import engine
from test_session_carry import process_file
from test_session_follow import BROKEN, break_it, pane, seen
from test_inv_toolkit import FIRST, investigation, repo
import _common
import cleanup
import _reports
import investigate as I
import investigation_links

LINE = "Read the launch brief."
# What the Spec names against confirming: the file, the registry's identity and process, herdr's session
# and a second claude process in the pane.
REFUSING = tuple(how for how in BROKEN if how != "process-info fails")


def launched_entry(pane, **changes):
    """A ledger entry whose launched process, pid 999, is not the one in the pane."""
    entry = dict(name="w", kind="claude", pane_id="pane-alpha", tab_id="tab-w", launch_line=LINE, start_pid=999,
                 agent_session=seen("one"))
    entry.update(changes)
    return entry


def answer(pane):
    """What herdr answers for the entry's pane now."""
    import _common
    return _common.run_herdr(["agent", "get", "pane-alpha"], 5)["json"]["result"]["agent"]


@pytest.fixture
def shown(pane):
    pane.herdr.named = "one"
    return pane


def test_an_agent_resumed_in_its_own_pane_is_the_entrys_own(shown):
    entry = launched_entry(shown)
    assert _reports.binding(entry, answer(shown)) is True
    assert cleanup.owned_tab(entry, {"pane_count": 1}) is True


def test_a_resumed_agent_is_not_taken_as_the_entrys_when_any_condition_fails(shown):
    entry = launched_entry(shown)
    for how in REFUSING:
        break_it(shown, how)
        assert _reports.binding(entry, answer(shown)) is False, how
        assert cleanup.owned_tab(entry, {"pane_count": 1}) is not True, how
        shown.reset()
    shown.herdr.named = "nested"
    assert _reports.binding(entry, answer(shown)) is False
    shown.herdr.named = "one"
    for changes in (dict(kind="codex"), dict(agent_session=None), dict(tab_id="tab-elsewhere")):
        assert _reports.binding(launched_entry(shown, **changes), answer(shown)) is False, changes
    shown.herdr.info_exit = 1
    assert _reports.binding(entry, answer(shown)) is None


def test_a_session_the_registry_holds_on_another_process_is_refused_when_the_file_is_still_read(
        shown, monkeypatch):
    from harness.supervisor import claude_sessions
    # With the default configuration directory the pane process's file is read whatever process is recorded.
    monkeypatch.setattr(claude_sessions, "DEFAULT_DIRECTORY", str(shown.config))
    entry = launched_entry(shown)
    assert _reports.binding(entry, answer(shown)) is True
    break_it(shown, "bound to another process")
    assert _reports.binding(entry, answer(shown)) is False


def test_the_launched_process_still_in_the_pane_and_a_restored_entry_are_judged_as_before(shown):
    shown.herdr.foreground[:] = [dict(pid=shown.pid, name="claude", argv=["claude", LINE])]
    shown.save(identity="ambiguous")
    shown.herdr.named = "nested"
    assert _reports.binding(launched_entry(shown, start_pid=shown.pid), answer(shown)) is True
    restored = launched_entry(shown, restored_session=seen("one"))
    assert _reports.binding(restored, answer(shown)) is False
    shown.herdr.named = "one"
    process_file(shown.config, shown.pid, "other", start=shown.start, kind="interactive")
    assert _reports.binding(restored, answer(shown)) is True


@pytest.mark.parametrize("seed", range(12))
def test_over_generated_states_a_resumed_agent_is_confirmed_only_when_every_condition_holds(shown, seed):
    chance = random.Random(seed)
    parent = shown.other_process()
    path = shown.config / "sessions" / f"{shown.pid}.json"
    for step in range(60):
        def often(usual, *others):
            return usual if chance.random() < .8 else chance.choice(others)

        entry = launched_entry(
            shown, kind=often("claude", "codex"), tab_id=often("tab-w", "tab-x"),
            pane_id="pane-alpha", agent_session=often(seen("one"), None, seen("nested"), seen("one", "codex")),
            start_pid=often(999, shown.pid, None))
        if chance.random() < .1:
            entry["restored_session"] = seen("one")
        file_names, parked = often("one", "nested", None), often(None, "job")
        identity, bound_pid = often("confirmed", "ambiguous", "identity_pending"), often("own", "other")
        launched, second = often(False, True), often(False, True)
        herdr_names, herdr_tab, herdr_kind = often("one", "nested"), often("tab-w", "tab-x"), often("claude", "codex")

        if file_names is None:
            path.unlink(missing_ok=True)
        else:
            process_file(shown.config, shown.pid, file_names, start=shown.start, kind="interactive",
                         **(dict(parkedJobId="job") if parked else {}))
        shown.save(identity=identity, **(dict(pid=shown.pid, start=shown.start) if bound_pid == "own"
                                         else dict(pid=parent["pid"], start=parent["start"])))
        process = dict(pid=shown.pid, name="claude", **(dict(argv=["claude", LINE]) if launched else {}))
        shown.herdr.foreground[:] = [process] + ([dict(pid=parent["pid"], name="claude")] if second else [])
        shown.herdr.named, shown.herdr.tab, shown.herdr.runtime = herdr_names, herdr_tab, herdr_kind
        agent = answer(shown)

        placed = herdr_tab == entry["tab_id"] and herdr_kind == entry["kind"]
        in_pane = launched and entry["kind"] == "claude" and entry["start_pid"] in (None, shown.pid)
        if entry.get("restored_session"):
            expected = placed and herdr_names == "one" and herdr_kind == "claude"
        else:
            expected = placed and (in_pane or (
                entry["kind"] == "claude" and entry["agent_session"] == seen(herdr_names) and herdr_names == "one"
                and file_names == "one" and not parked and identity == "confirmed" and bound_pid == "own"
                and not second))
        # A nested session the registry does not hold never satisfies pane_shows.
        assert _reports.binding(entry, agent) is bool(expected), (seed, step)


def test_pane_shows_answers_from_a_process_that_has_only_the_scripts_directory_on_its_path(tmp_path, engine):
    from harness.supervisor import supervisor as S
    # A real process that `ps` shows as `claude`.
    stand_in = tmp_path / "claude"
    stand_in.symlink_to("/bin/sleep")
    process = subprocess.Popen([str(stand_in), "120"])
    try:
        start, config = S.precise_start(process.pid), tmp_path / "claude-config"
        engine.test_table[process.pid] = dict(pid=process.pid, parent=1, start=start, name="claude")
        engine.register(dict(runtime="claude", session_id="one", config_dir=str(config),
                             claude_pid=str(process.pid)), process.pid)
        engine.registry.save()
        process_file(config, process.pid, "one", start=start, kind="interactive")
        herdr = tmp_path / "herdr"
        herdr.write_text("#!/bin/sh\nprintf '%s' " + repr(json.dumps({"result": {"process_info": {
            "foreground_processes": [{"pid": process.pid, "name": "claude"}]}}})) + "\n")
        herdr.chmod(0o755)
        asked = ("import sys; sys.path.insert(0, sys.argv[1]); import _reports; "
                 "{root}print(_reports.pane_shows({{'agent': 'claude', 'value': 'one'}}, 'pane-alpha'))")
        env = {**os.environ, "HERDR_BIN_PATH": str(herdr), "AGENT_SUPERVISOR_STATE_DIR": str(engine.directory),
               "PYTHONPATH": ""}

        def shows(root):
            done = subprocess.run(
                [sys.executable, "-c", asked.format(root=root), str(ROOT / "harness/workers/scripts")],
                cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
            assert done.returncode == 0, done.stderr
            return done.stdout.strip()

        assert shows(f"sys.path.append({str(ROOT)!r}); ") == "True"
        assert shows("") == "True"
    finally:
        process.kill()
        process.wait()


# --- items 3 and 4: the command that brings an ended agent back ---

SETTINGS = '{"env": {"A": "it\'s one"}, "hooks": {}}'
ROW = FIRST
NAMES = ("idle", "busy", "gone", "nosession", "codex")


def shell_pane(name):
    return dict(tab_id=f"tab-{name}", shell_pid=100, foreground_process_group_id=100,
                foreground_processes=[dict(pid=100, name="zsh", argv0="-zsh")])


def add_investigation(root, name, **changes):
    """An investigation whose agent's process has ended: its ledger entry, launch script and pane."""
    directory = investigation(root, name, ROW, session=f"session-{name}")
    ledger = directory / "herdr/ledger.json"
    saved = json.loads(ledger.read_text())
    entry = saved["created"][0]
    line = f"Read the brief of {name}, now."
    script = directory / f"start-attempt-{name}.sh"
    script.write_text("#!/bin/sh\nexec " + shlex.join(["claude", "--settings", SETTINGS, "--model", "m", line]) + "\n")
    directory.chmod(0o700)
    entry.update(pane_id=f"pane-{name}", tab_id=f"tab-{name}", launch_line=line, launch_script=str(script),
                 start_pid=999, cwd=str(root))
    entry.update(changes)
    for key in [key for key, value in entry.items() if value is None]:
        del entry[key]
    ledger.write_text(json.dumps(saved))
    return directory


# What the delivery, a process of its own, is answered by.
HERDR = """#!{python}
import json, os, sys
argv = sys.argv[1:]
with open({log!r}, "a") as log:
    log.write(json.dumps(argv) + "\\n")
if os.path.exists({log!r} + ".refuse") and argv[:2] == ["agent", "prompt"]:
    print(json.dumps(dict(error=dict(code="invalid_request", message="no"))))
    sys.exit(1)
pane = argv[2]
agent = dict(agent="claude", pane_id=pane, tab_id="tab-" + pane[5:], agent_status="idle", state_change_seq=1)
if argv[:2] == ["agent", "wait"]:
    agent.update(agent_status="working", state_change_seq=2)
print(json.dumps(dict(result=dict(agent=agent))))
"""


@pytest.fixture
def farm(engine, repo, tmp_path, monkeypatch):
    """Panes herdr lists, a real process `ps` shows as `claude`, and a Supervisor registry. A resume line
    run in a pane puts that process in it, running the session the line resumes."""
    import _start
    from harness.supervisor import supervisor as S
    stand_in = tmp_path / "claude"
    stand_in.symlink_to("/bin/sleep")
    monkeypatch.setenv("AGENT_SUPERVISOR_STATE_DIR", str(engine.directory))
    monkeypatch.setattr(_start, "LAUNCH_OBSERVE_S", 1.0)
    monkeypatch.setattr(_start, "LAUNCH_POLL_S", .05)
    monkeypatch.setattr(_start, "IDLE_INTERVAL_S", .01)
    log = tmp_path / "delivery.jsonl"
    herdr = tmp_path / "herdr"
    herdr.write_text(HERDR.format(python=sys.executable, log=str(log)))
    herdr.chmod(0o755)
    monkeypatch.setenv("HERDR_BIN_PATH", str(herdr))
    made = SimpleNamespace(panes={}, agents={}, ran=[], processes=[], root=repo.root, log=log, starts=True,
                           engine=engine, registers=True, status="idle", names=None, fails=(), argv=None)

    def start(pane_id, script):
        text = Path(script).read_text()
        words = shlex.split(text.split("\nexec ", 1)[1])
        session = words[words.index("--resume") + 1]
        process = subprocess.Popen([str(stand_in), "120"])
        made.processes.append(process)
        begun, config = S.precise_start(process.pid), tmp_path / "claude-config"
        engine.test_table[process.pid] = dict(pid=process.pid, parent=1, start=begun, name="claude")
        engine.register(dict(runtime="claude", session_id=session, config_dir=str(config),
                             claude_pid=str(process.pid)), process.pid)
        if made.registers:
            engine.registry.save()
            process_file(config, process.pid, session, start=begun, kind="interactive")
        running = dict(pid=process.pid, name="claude", argv0="claude", **(dict(argv=made.argv) if made.argv else {}))
        made.panes[pane_id].update(foreground_process_group_id=process.pid, foreground_processes=[running])
        made.agents[pane_id] = dict(agent="claude", pane_id=pane_id, tab_id=made.panes[pane_id]["tab_id"],
                                    agent_status=made.status, agent_session=seen(made.names or session))

    def missing(code):
        return {"exit": 1, "json": {"error": {"code": code, "message": code}}}

    def run_herdr(argv, timeout):
        def ok(result):
            return {"exit": 0, "json": {"result": result}}

        if argv[:2] == ["agent", "list"]:
            return ok({"agents": list(made.agents.values())})
        if " ".join(argv[:2]) in made.fails:
            return missing("timeout")
        pane_id = argv[argv.index("--pane") + 1] if "--pane" in argv else argv[2]
        if argv[:2] == ["agent", "get"]:
            held = made.agents.get(pane_id)
            return ok({"agent": held}) if held else missing("agent_not_found")
        if pane_id not in made.panes:
            return missing("pane_not_found")
        if argv[:2] == ["pane", "get"]:
            return ok({"pane": {"pane_id": pane_id, "tab_id": made.panes[pane_id]["tab_id"]}})
        if argv[:2] == ["pane", "process-info"]:
            return ok({"process_info": made.panes[pane_id]})
        assert argv[:2] == ["pane", "run"], argv
        made.ran.append((pane_id, argv[3]))
        if made.starts:
            start(pane_id, shlex.split(argv[3])[1])
        return ok({})

    monkeypatch.setattr(_common, "run_herdr", run_herdr)
    monkeypatch.setattr(investigation_links, "served_lines", lambda: [str(repo.root)])
    yield made
    for process in made.processes:
        process.kill()
        process.wait()


def five(farm):
    """One investigation per case; the pane of `gone` is not listed."""
    add_investigation(farm.root, "idle")
    add_investigation(farm.root, "busy")
    add_investigation(farm.root, "gone")
    add_investigation(farm.root, "nosession", agent_session=None)
    add_investigation(farm.root, "codex", kind="codex", agent_session=seen("session-codex", "codex"))
    farm.panes.update({f"pane-{name}": shell_pane(name) for name in NAMES if name != "gone"})
    farm.panes["pane-busy"]["foreground_processes"] = [dict(pid=200, name="claude", argv0="claude")]


def ledgers(root):
    return {str(path): path.read_bytes() for path in sorted(root.glob("_dev/explore/*/herdr/ledger.json"))}


def resume(farm, capsys, *names):
    import investigation_resume
    code = investigation_resume.run(SimpleNamespace(name=list(names) or None), farm.root)
    lines = capsys.readouterr().out.splitlines()
    prefix = f"{farm.root} "
    assert all(line.startswith(prefix) for line in lines if names), lines
    return code, {line[len(prefix):].split(": ")[0]: line[len(prefix):].split(": ", 1)[1]
                  for line in lines if line.startswith(prefix)}


def prompts(farm):
    calls = [json.loads(line) for line in farm.log.read_text().splitlines()] if farm.log.exists() else []
    return [(argv[2], argv[3]) for argv in calls if argv[:2] == ["agent", "prompt"]]


def test_resume_with_no_name_brings_back_the_ended_agent_and_names_what_it_passed_over(farm, capsys):
    five(farm)
    add_investigation(farm.root, "over")
    status = farm.root / "_dev/explore/over/status.json"
    status.write_text(json.dumps(dict(json.loads(status.read_text()), agent_state="ended")))
    add_investigation(farm.root, "failed")
    status = farm.root / "_dev/explore/failed/status.json"
    status.write_text(json.dumps(dict(json.loads(status.read_text()), state="failed")))
    farm.panes.update({f"pane-{name}": shell_pane(name) for name in ("over", "failed")})
    before = ledgers(farm.root)

    code, printed = resume(farm, capsys)

    assert printed["idle"] == "brought back", printed
    assert printed["busy"] == "passed over: its pane pane-busy holds an agent"
    assert printed["gone"] == "passed over: its pane pane-gone is gone"
    assert printed["nosession"] == "refused: its ledger entry records no agent_session"
    assert printed["codex"] == "refused: its agent is codex, and only a Claude Code agent is brought back"
    assert set(printed) == set(NAMES) and code == 1
    assert [pane_id for pane_id, _ in farm.ran] == ["pane-idle"]
    [(target, text)] = prompts(farm)
    assert target == "pane-idle" and text.startswith("[main session] Your process ended")
    assert ledgers(farm.root) == before


def test_the_resume_line_is_the_launch_command_with_the_session_resumed_in_place_of_its_prompt(farm, capsys):
    add_investigation(farm.root, "idle")
    farm.panes["pane-idle"] = shell_pane("idle")
    assert resume(farm, capsys, "idle") == (0, {"idle": "brought back"})
    [(_, line)] = farm.ran
    shell, script = shlex.split(line)
    assert shell == "/bin/sh"
    first, directory, command, *rest = Path(script).read_text().split("\n")
    assert directory == f"cd {shlex.quote(str(farm.root))} || exit 1" and rest == [""]
    assert shlex.split(command) == ["exec", "claude", "--settings", SETTINGS, "--model", "m",
                                    "--resume", "session-idle"]
    # The agent ends again, and the next run takes its pane as before.
    farm.processes[0].kill()
    farm.processes[0].wait()
    del farm.engine.test_table[farm.processes[0].pid]
    farm.panes["pane-idle"] = shell_pane("idle")
    del farm.agents["pane-idle"]
    assert resume(farm, capsys, "idle") == (0, {"idle": "brought back"})


def test_a_named_investigation_that_cannot_be_brought_back_is_refused_with_the_reason(farm, capsys):
    five(farm)
    add_investigation(farm.root, "over")
    status = farm.root / "_dev/explore/over/status.json"
    status.write_text(json.dumps(dict(json.loads(status.read_text()), agent_state="ended")))
    add_investigation(farm.root, "failed")
    status = farm.root / "_dev/explore/failed/status.json"
    status.write_text(json.dumps(dict(json.loads(status.read_text()), state="failed")))
    add_investigation(farm.root, "moved")
    farm.panes.update({f"pane-{name}": shell_pane(name) for name in ("over", "failed", "moved")})
    farm.panes["pane-moved"]["tab_id"] = "tab-elsewhere"
    add_investigation(farm.root, "noscript", launch_script=None)
    farm.panes["pane-noscript"] = shell_pane("noscript")
    add_investigation(farm.root, "working")
    farm.panes["pane-working"] = shell_pane("working")
    farm.panes["pane-working"]["foreground_process_group_id"] = 300
    before = ledgers(farm.root)

    code, printed = resume(farm, capsys, "busy", "gone", "nosession", "codex", "over", "failed", "moved",
                           "noscript", "working", "absent")

    assert code == 1 and all(each.startswith("refused: ") for each in printed.values()), printed
    reasons = {name: each.removeprefix("refused: ") for name, each in printed.items()}
    assert reasons["busy"] == "its pane pane-busy holds an agent"
    assert reasons["gone"] == "its pane pane-gone is gone"
    assert reasons["over"] == "it is over, as its agent state is ended"
    assert reasons["failed"] == "its start failed"
    assert "another tab" in reasons["moved"]
    assert reasons["noscript"] == "its ledger entry records no launch_script"
    assert reasons["working"].startswith("the shell of pane pane-working is not idle")
    assert reasons["absent"] == "there is no investigation absent in this repository"
    assert not farm.ran and not prompts(farm)
    assert ledgers(farm.root) == before


def test_a_session_whose_process_still_runs_is_not_resumed_beside_it(farm, engine, capsys):
    from harness.supervisor import supervisor as S
    add_investigation(farm.root, "idle")
    farm.panes["pane-idle"] = shell_pane("idle")
    pid = os.getpid()
    engine.test_table[pid] = dict(pid=pid, parent=1, start=S.precise_start(pid), name="claude")
    engine.register(dict(runtime="claude", session_id="session-idle", claude_pid=str(pid)), pid)
    engine.registry.save()
    code, printed = resume(farm, capsys, "idle")
    assert code == 1 and "still runs" in printed["idle"] and not farm.ran


def test_a_resume_line_that_brings_nothing_back_is_not_followed_by_a_message(farm, capsys):
    add_investigation(farm.root, "idle")
    farm.panes["pane-idle"] = shell_pane("idle")
    farm.starts = False
    code, printed = resume(farm, capsys, "idle")
    assert code == 1 and printed["idle"].startswith("refused: the resume line was run in pane pane-idle"), printed
    assert "did not name session session-idle" in printed["idle"] and not prompts(farm)


def test_the_word_resume_of_main_runs_the_command_with_and_without_names(tmp_path, monkeypatch):
    from test_main_skill import load_main
    module, ran = load_main(), []
    monkeypatch.setattr(module, "run", lambda script, *args, cwd: ran.append((script.name, args, cwd)) or 0)
    monkeypatch.chdir(tmp_path)
    assert module.main(["resume"]) == 0
    repository = tmp_path / "repo"
    repository.mkdir()
    subprocess.run(["git", "init", "-q", str(repository)], check=True)
    monkeypatch.chdir(repository)
    assert module.main(["resume", "one", "two"]) == 0
    assert ran == [("investigate.py", ("resume",), tmp_path.resolve()),
                   ("investigate.py", ("resume", "--name=one", "--name=two"), repository.resolve())]


def test_the_skill_main_lists_the_word_resume():
    text = (ROOT / "skills/main/SKILL.md").read_text(encoding="utf-8")
    assert "| `resume [NAME...]` |" in text


def alone(farm, name="idle", **changes):
    directory = add_investigation(farm.root, name, **changes)
    farm.panes[f"pane-{name}"] = shell_pane(name)
    return directory


@pytest.mark.parametrize("how, why", [
    (dict(registers=False), "did not show the session in the pane"),
    (dict(status="blocked"), "herdr shows the agent blocked"),
    # The launch's own process back in the pane confirms the entry, while herdr names another session.
    (dict(names="another", argv=["claude", "Read the brief of idle, now."]), "did not name session session-idle"),
    (dict(fails=("pane run",)), "herdr did not run the resume line"),
    (dict(fails=("pane get",)), "herdr did not say what pane pane-idle holds"),
])
def test_an_agent_not_confirmed_back_is_refused_and_sent_nothing(farm, capsys, how, why):
    alone(farm, start_pid=None)
    vars(farm).update(how)
    code, printed = resume(farm, capsys, "idle")
    assert code == 1 and printed["idle"].startswith("refused: ") and why in printed["idle"], printed
    assert not prompts(farm)


def test_an_entry_whose_pane_or_script_is_not_its_own_is_refused_and_nothing_is_run(farm, capsys):
    alone(farm, "rebooted", boot_id="a-boot-before-this-one")
    alone(farm, "nopane", pane_id=None)
    directory = alone(farm, "other-script")
    (directory / "start-attempt-other-script.sh").write_text("#!/bin/sh\nexec claude 'another brief'\n")
    directory = alone(farm, "unrecorded")
    status = directory / "status.json"
    saved = json.loads(status.read_text())
    saved["herdr"]["attempt_id"] = "another-attempt"
    status.write_text(json.dumps(saved))
    directory = alone(farm, "hosted")
    status = directory / "status.json"
    status.write_text(json.dumps(dict(json.loads(status.read_text()), herdr={"host_agent": "agent-1"})))
    code, printed = resume(farm, capsys, "rebooted", "nopane", "other-script", "unrecorded", "hosted")
    assert code == 1 and not farm.ran, printed
    assert "predates a reboot" in printed["rebooted"]
    assert printed["nopane"] == "refused: its ledger entry names no pane"
    assert "does not hold the launch command with its prompt" in printed["other-script"]
    assert printed["unrecorded"] == "refused: its ledger records no agent"
    assert "agent host" in printed["hosted"]
    # With no name, what has no pane of its own here is passed over and fails nothing.
    for name in ("rebooted", "nopane", "other-script"):
        (farm.root / "_dev/explore" / name / "status.json").unlink()
    code, printed = resume(farm, capsys)
    assert code == 0 and {each.split(": ")[0] for each in printed.values()} == {"passed over"}, printed


def test_a_message_that_does_not_arrive_is_said_of_an_agent_brought_back(farm, capsys):
    alone(farm)
    Path(str(farm.log) + ".refuse").touch()
    code, printed = resume(farm, capsys, "idle")
    assert code == 1 and printed["idle"].startswith("brought back: the message did not reach it"), printed


def test_with_no_name_every_listed_repository_is_looked_at_once_and_one_unreadable_stops_no_other(
        farm, tmp_path, monkeypatch, capsys):
    import investigation_resume
    other = tmp_path / "other"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    alone(farm)
    broken = farm.root / "_dev/explore/broken"
    broken.mkdir(parents=True)
    (broken / "status.json").write_text("{")
    add_investigation(other, "busy")
    farm.panes["pane-busy"] = shell_pane("busy")
    farm.panes["pane-busy"]["foreground_processes"] = [dict(pid=200, name="claude", argv0="claude")]
    monkeypatch.setattr(investigation_links, "served_lines",
                        lambda: [str(farm.root), str(other), str(farm.root)])
    assert investigation_resume.run(SimpleNamespace(name=None), farm.root) == 1
    lines = capsys.readouterr().out.splitlines()
    assert [line.split(": ")[:2] for line in lines] == [
        [f"{farm.root} broken", "refused"], [f"{farm.root} idle", "brought back"],
        [f"{other.resolve()} busy", "passed over"]], lines
    monkeypatch.setattr(investigation_links, "served_lines", lambda: [])
    assert investigation_resume.run(SimpleNamespace(name=None), farm.root) == 0
    assert capsys.readouterr().out.startswith("No investigation")

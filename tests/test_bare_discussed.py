"""Guards for docs/specs/bare-discussed.md: on the owner's `/inv discussed`, a
fresh agent that has not seen the discussion checks the Spec.

Each test makes its investigations in a temporary repository; the Supervisor's
answer is the engine's. The check's process is the test's own, run once the
tool has returned, and `claude` is a program the test writes.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import sys
import threading
import time
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm", "harness/workers/scripts")]
from test_inv_toolkit import FIRST, SECOND, ask, investigation, repo, status_of  # noqa: E402,F401
from test_pr_landing import commit, git, write  # noqa: E402
from test_supervisor import engine, session  # noqa: E402,F401
import investigate as I  # noqa: E402
import investigation_bare as bare  # noqa: E402
import investigation_states as states  # noqa: E402

SPAWN = bare.spawn  # The fixture `repo` replaces it.

# `claude`, as a bare check runs it: it keeps what it was given and answers as MODE says.
CLAUDE = """#!{python}
import json, os, sys, time
from pathlib import Path
here = Path({here!r})
argv = sys.argv[1:]
prompt = sys.stdin.read()
work = Path.cwd()
(here / "given.json").write_text(json.dumps(dict(
    argv=argv, prompt=prompt,
    files=sorted(str(p.relative_to(work)) for p in work.rglob("*") if ".git" not in p.relative_to(work).parts),
    head=os.popen("git -C repository rev-parse HEAD").read().strip())))
with (here / "runs").open("a") as runs:
    runs.write(f"{{os.getpid()}}\\n")
mode = (here / "mode").read_text()
if mode == "waits":
    time.sleep(60)
if mode == "fails":
    sys.exit("the model is overloaded")
answer = {{"findings": [{{"finding": "The Spec names a command that is not there.", "line": 3}},
                       {{"finding": "An adopted Spec's check would stop working.", "line": 7}}], "checked": []}}
if mode == "nothing":
    answer["findings"] = []
if mode == "unformed":
    answer = {{"verdict": "fine"}}
print(json.dumps(dict(type="result", session_id=argv[argv.index("--session-id") + 1], structured_output=answer)))
"""


@pytest.fixture
def claude(tmp_path, monkeypatch):
    here = tmp_path / "claude"
    (here / "bin").mkdir(parents=True)
    program = here / "bin/claude"
    program.write_text(CLAUDE.format(python=sys.executable, here=str(here)))
    program.chmod(0o755)
    (here / "mode").write_text("findings")
    monkeypatch.setenv("PATH", f"{here / 'bin'}{os.pathsep}{os.environ['PATH']}")
    choice = {"provider": "claude", "model": "claude-opus-5-5", "effort": "high"}
    monkeypatch.setattr(bare.providers, "committed_choice", lambda role, root: dict(choice, role=role))
    monkeypatch.setattr(bare.providers, "require_offered", lambda role, choice: None)
    monkeypatch.setattr(bare, "end_group", lambda: None)  # The group is the test run's.
    monkeypatch.setattr(bare, "LOOK_SECONDS", 0.05)

    def runs():
        return [int(pid) for pid in (here / "runs").read_text().split()] if (here / "runs").exists() else []

    return SimpleNamespace(
        runs=runs, mode=lambda mode: (here / "mode").write_text(mode),
        given=lambda: json.loads((here / "given.json").read_text()))


def run_check(repo):
    """The process of the check last started, run to its end."""
    check = repo.checks[-1]
    try:
        return bare.run(SimpleNamespace(name=check.name, run=check.run), repo.root)
    finally:
        os.close(check.lock)
        check.lock = None


def checked(root, name="alpha"):
    """The messages the investigation's agent is to get of its bare checks."""
    return [Path(each["file"]).read_text() for each in states.pending_messages(status_of(root, name))
            if each["kind"] == "bare"]


def while_it_runs(repo, claude, act):
    """Run the check with a session that does not answer, doing `act` once it has begun."""
    claude.mode("waits")
    begun = len(claude.runs())
    failed = []

    def later():
        deadline = time.monotonic() + 30
        while len(claude.runs()) == begun and time.monotonic() < deadline:
            time.sleep(0.05)
        try:
            act()
        except BaseException as error:  # Told to the test's own thread.
            failed.append(error)

    thread = threading.Thread(target=later)
    thread.start()
    started = time.monotonic()
    try:
        result = run_check(repo)
    finally:
        thread.join()
    assert not failed, failed
    assert time.monotonic() - started < 30, "the check was not stopped"
    # The session was killed with it.
    with pytest.raises(ProcessLookupError):
        os.kill(claude.runs()[-1], 0)
    return result


def test_discussed_starts_one_bare_check_returns_at_once_and_refuses_a_second(engine, repo, monkeypatch, tmp_path):
    root = repo.root
    session(engine)
    directory = investigation(root, "alpha", FIRST)
    slow = tmp_path / "slow.py"
    slow.write_text("import time\ntime.sleep(60)\n")
    monkeypatch.setattr(states, "SCRIPT", slow)
    monkeypatch.setattr(bare, "spawn", SPAWN)  # A real process, which outlives the answer.
    group = None
    try:
        answer = ask(engine, root, "alpha", "discussed")
        group = status_of(root, "alpha").get("bare_group")
        assert not answer["refused"], answer["text"]
        assert "bare check" in answer["text"] and "`[review] `" in answer["text"]
        for check_text in ("read the whole of your own Spec", "Questions\n", "- Conflict:", "- Outside:"):
            assert check_text not in answer["text"]
        os.kill(group, 0)  # Still running.
        second = ask(engine, root, "alpha", "discussed")
        assert second["refused"] and "a bare check of investigation alpha is running" in second["text"]
        assert status_of(root, "alpha")["bare_group"] == group and not checked(root)
        assert [each["kind"] for each in repo.told] == ["watch"]
    finally:
        if group:
            os.killpg(group, signal.SIGKILL)
    # A check whose process is gone without a result has failed, and the next `/inv discussed` starts another.
    check = status_of(root, "alpha")["bare_check"]
    deadline = time.monotonic() + 10
    while bare.alive(directory, check) and time.monotonic() < deadline:
        time.sleep(0.05)
    monkeypatch.setattr(states, "SCRIPT", slow)
    again = ask(engine, root, "alpha", "discussed")
    try:
        assert not again["refused"], again["text"]
        [message] = checked(root)
        assert message.startswith("[review] The review failed.\n") and "process is gone" in message
    finally:
        os.killpg(status_of(root, "alpha")["bare_group"], signal.SIGKILL)


def test_the_bare_check_is_given_the_questions_the_numbered_spec_and_main_and_nothing_of_the_discussion(
        engine, repo, claude):
    root = repo.root
    session(engine)
    write(root, "docs/specs/earlier.md", "# earlier\n\n## Aim\n\nAn adopted aim.\n")
    write(root, "tool.py", "print('the implementation')\n")
    commit(root, "Land the earlier work")
    directory = investigation(root, "alpha", FIRST)
    investigation(root, "beta", SECOND, session="two")
    spec = (directory / "alpha.md").read_text()
    # What the discussion left beside the Spec.
    (directory / "brief.md").write_text("OWNER-WORDS-OUTSIDE-THE-SPEC\n")
    (directory / "report.md").write_text("THE-AGENTS-REPORT\n")
    (directory / "bare-answer.json").write_text(json.dumps({"findings": [{"finding": "AN-EARLIER-FINDING",
                                                                          "line": 1}], "checked": []}))
    status = status_of(root, "alpha")
    states.add_message(directory, status, "bare", "[review] AN-EARLIER-FINDING")
    I.write_json(directory / "status.json", status)

    assert not ask(engine, root, "alpha", "discussed")["refused"]
    run_check(repo)
    given = claude.given()
    prompt = given["prompt"]
    for words in ("A finding answers a question under Questions with yes. Nothing else is a finding: a gap, an "
                  "ambiguity or a disagreement within the current Spec is not one.",
                  "- Conflict: Does the work, built as written, break something of substance that the work of an "
                  "adopted Spec does, which the current Spec does not set out to change?",
                  "- Current: Does what the Spec says or takes as given about the implementation differ from the "
                  "implementation as it stands now?",
                  "- Outside: Does current official documentation or another outside source show a concern about, or "
                  "an improvement to, what the Spec relies on or sets out?"):
        assert words in prompt
    numbered = prompt.split("numbers are not part of the Spec.\n\n")[1].splitlines()
    assert [line.split("\t")[0] for line in numbered] == [str(n) for n in range(1, len(numbered) + 1)]
    whole = iter(line.split("\t", 1)[1] for line in numbered)
    assert all(line in whole for line in spec.splitlines()), "a line of the Spec is missing or out of order"
    for absent in ("OWNER-WORDS-OUTSIDE-THE-SPEC", "THE-AGENTS-REPORT", "AN-EARLIER-FINDING"):
        assert absent not in prompt

    assert {"repository/tool.py", "adopted/earlier.md", "drafts/beta.md"} <= set(given["files"])
    assert "drafts/alpha.md" not in given["files"]
    assert given["head"] == git(root, "rev-parse", "main").strip()
    argv = given["argv"]
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5" and argv[argv.index("--effort") + 1] == "high"
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob,WebSearch,WebFetch"
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk" and "--safe-mode" in argv


@pytest.mark.parametrize("mode", ["findings", "nothing", "fails", "unformed"])
def test_what_a_bare_check_comes_to_reaches_the_agent_as_one_review_message(engine, repo, claude, mode):
    root = repo.root
    session(engine)
    investigation(root, "alpha", FIRST)
    claude.mode(mode)
    assert not ask(engine, root, "alpha", "discussed")["refused"]
    repo.told.clear()
    run_check(repo)
    [message] = checked(root)
    assert message.startswith("[review] ")
    if mode == "findings":
        assert message.startswith("[review] The review found 2 findings.\n")
        assert "\n- The Spec names a command that is not there.\n" in message
        assert "\n- An adopted Spec's check would stop working.\n" in message
        assert "only on the owner's word" in message
    elif mode == "nothing":
        assert message == "[review] The review found nothing.\nTell the owner.\n"
    else:
        assert message.startswith("[review] The review failed.\n")
        reason = "the model is overloaded" if mode == "fails" else "only a findings list and a checked list"
        for attempt in (1, 2, 3):
            assert f"- attempt {attempt}: " in message
        assert reason in message
    assert len(claude.runs()) == (3 if mode in ("fails", "unformed") else 1)
    assert [each["kind"] for each in repo.told] == ["watch"]
    status = status_of(root, "alpha")
    assert "bare_check" not in status and states.current(root, "alpha", status) == "discussing"


@pytest.mark.parametrize("when", ["never run", "found something", "running"])
def test_adopt_starts_the_adoption_whatever_the_bare_check_did(engine, repo, claude, monkeypatch, when):
    root = repo.root
    session(engine)
    investigation(root, "alpha", FIRST)
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt"})

    def adopt():
        assert ask(engine, root, "alpha", "adopt")["adopt"] is True
        assert states.adopt(root, "alpha")["state"] == "adopting"

    if when == "never run":
        adopt()
        assert not repo.checks and not claude.runs()
    elif when == "found something":
        assert not ask(engine, root, "alpha", "discussed")["refused"]
        run_check(repo)
        assert checked(root)
        adopt()
    else:
        assert not ask(engine, root, "alpha", "discussed")["refused"]
        # The engine's store is its own thread's, so the adoption alone is started beside the check.
        assert while_it_runs(repo, claude, lambda: states.adopt(root, "alpha"))["stopped"]
        assert not checked(root)
    status = status_of(root, "alpha")
    assert states.current(root, "alpha", status) == "adopting" and "bare_check" not in status
    assert [each["kind"] for each in repo.told].count("adopt") == 1


def test_a_change_to_the_spec_stops_the_bare_check_and_the_agent_is_told(engine, repo, claude):
    root = repo.root
    session(engine)
    directory = investigation(root, "alpha", FIRST)
    spec = directory / "alpha.md"
    assert not ask(engine, root, "alpha", "discussed")["refused"]
    changed = spec.read_text().replace("The aim.", "Another aim.")
    assert while_it_runs(repo, claude, lambda: spec.write_text(changed))["stopped"]
    [message] = checked(root)
    assert message == ("[review] The review was stopped because the Spec changed.\n"
                       "The owner's `/inv discussed` in this tab starts it again on the Spec as it then stands.\n")
    assert len(claude.runs()) == 1 and "bare_check" not in status_of(root, "alpha")
    # The next one reads the Spec as it then stands.
    claude.mode("nothing")
    assert not ask(engine, root, "alpha", "discussed")["refused"]
    run_check(repo)
    assert "Another aim." in claude.given()["prompt"]

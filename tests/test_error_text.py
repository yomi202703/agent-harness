"""Guards for docs/specs/error-text.md: every error text is one sentence on one
line, every argparse parser answers a wrong command line with one line, and
the Supervisor's hand-off text is one sentence."""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from git_fixtures import unmarked

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts/check_error_text.py"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import check_error_text  # noqa: E402
from harness.supervisor import supervisor as S  # noqa: E402

WRONG = "--error-text-no-such-option"
# A script whose own words come before its parser: the wrong command line
# that reaches the parser.
REACHING = {"skills/chatgpt-app/scripts/agent.py": ["verify", WRONG]}
KNOWS = hasattr(argparse.ArgumentParser(), "suggest_on_error") and hasattr(argparse.ArgumentParser(), "color")


def one_sentence(text: str) -> bool:
    return check_error_text.breaks(text) is None


def parser_scripts() -> list[str]:
    """The scripts of item 7: each tracked file that builds a parser and runs as a program."""
    found = []
    for path in check_error_text.tracked_python(ROOT):
        source = (ROOT / path).read_text(encoding="utf-8")
        if "__main__" in source and check_error_text.parser_sites(path, ast.parse(source)):
            found.append(path)
    return found


def git(repo, *args):
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=unmarked())
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout.strip()


# ------------------------------------------------------------------ item 4


def test_the_check_passes_on_the_tree_and_names_the_file_and_line_of_each_break(tmp_path):
    passed = subprocess.run([sys.executable, str(CHECK)], cwd=ROOT, capture_output=True, text=True)
    assert passed.returncode == 0, passed.stdout + passed.stderr

    copy = tmp_path / "copy"
    for path in git(ROOT, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"):
        source = ROOT / path
        if path and not path.startswith("_dev/") and source.is_file() and not source.is_symlink():
            (copy / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, copy / path)
    (copy / "scripts/error_text_breaks.py").write_text(
        "import argparse\n"
        "import sys\n"
        "\n"
        "\n"
        "def main():\n"
        "    parser = argparse.ArgumentParser()\n"
        "    parser.parse_args()\n"
        "    print('the run failed. Run it again', file=sys.stderr)\n", encoding="utf-8")
    git(copy, "init", "-q")
    git(copy, "add", "-A")
    failed = subprocess.run([sys.executable, str(copy / "scripts/check_error_text.py")], cwd=copy,
                            capture_output=True, text=True)
    assert failed.returncode == 1, failed.stdout + failed.stderr
    named = [line for line in failed.stdout.splitlines() if line.startswith("scripts/error_text_breaks.py:")]
    assert any(line.startswith("scripts/error_text_breaks.py:8: error text") for line in named), failed.stdout
    assert any(line.startswith("scripts/error_text_breaks.py:6: parser") for line in named), failed.stdout
    assert len(named) == 2, failed.stdout


# ------------------------------------------------------------------ item 7


def test_a_wrong_command_line_prints_one_line_and_no_usage_text(tmp_path):
    scripts = parser_scripts()
    assert len(scripts) > 50
    env = {key: value for key, value in os.environ.items() if key != "HERDR_ENV"}

    def run(path):
        return path, subprocess.run([sys.executable, str(ROOT / path), *REACHING.get(path, [WRONG])],
                                    cwd=tmp_path, env=env,
                                    capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)

    wrong = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for path, done in pool.map(run, scripts):
            lines = done.stderr.splitlines()
            name = Path(path).stem
            if (done.returncode != 2 or len(lines) != 1 or not done.stderr.endswith("\n")
                    or name not in lines[0] or lines[0].startswith("usage:") or "--help" in lines[0]
                    or "\x1b[" in done.stderr):
                wrong.append(f"{path}: exit {done.returncode}, stderr {done.stderr!r}")
    assert not wrong, "\n".join(wrong)


READ_AS_BUILT = r'''
import argparse, json, os, runpy, sys
path, argv = sys.argv[1], json.loads(sys.argv[2])
sys.path.insert(0, os.path.dirname(path))
built = []
start = argparse.ArgumentParser.__init__


def record(self, *args, **kwargs):
    start(self, *args, **kwargs)
    built.append(self)


class Stop(BaseException):
    pass


def stop(self, *args, **kwargs):
    raise Stop


argparse.ArgumentParser.__init__ = record
argparse.ArgumentParser.parse_known_args = stop
argparse.ArgumentParser.parse_known_intermixed_args = stop
sys.argv = [path, *argv]
try:
    runpy.run_path(path, run_name="__main__")
except (Stop, SystemExit):
    pass
print("READ-AS-BUILT " + json.dumps([[p.prog, p.suggest_on_error, p.color] for p in built]))
'''


@pytest.mark.skipif(not KNOWS, reason="this Python's argparse knows neither suggest_on_error nor color")
def test_each_parser_and_subparser_read_as_built_suggests_and_holds_no_colour(tmp_path):
    env = {key: value for key, value in os.environ.items() if key != "HERDR_ENV"}

    def read(path):
        done = subprocess.run([sys.executable, "-c", READ_AS_BUILT, str(ROOT / path),
                               json.dumps(REACHING.get(path, [WRONG]))], cwd=tmp_path, env=env,
                              capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        marked = [line for line in done.stdout.splitlines() if line.startswith("READ-AS-BUILT ")]
        return path, json.loads(marked[-1].split(" ", 1)[1]) if marked else None, done.stderr

    wrong = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for path, built, stderr in pool.map(read, parser_scripts()):
            if not built:
                wrong.append(f"{path}: no parser read as built ({stderr.strip()[-200:]})")
            wrong += [f"{path}: {prog} has suggest_on_error {suggest} and color {color}"
                      for prog, suggest, color in built or [] if suggest is not True or color is not False]
    assert not wrong, "\n".join(wrong)


# ------------------------------------------------------------------ item 8


@pytest.fixture
def ledger(tmp_path):
    path = tmp_path / "repo"
    (path / "docs/decisions/units").mkdir(parents=True)
    (path / "docs/decisions/relations").mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "fixture")
    git(path, "config", "user.email", "fixture@invalid")
    git(path, "config", "commit.gpgsign", "false")
    (path / ".agent-harness.json").write_text(json.dumps(
        {"service": "local", "main_branch": "main", "landing_mode": "pr"}) + "\n")
    (path / "docs/decisions/units/.keep").write_text("")
    (path / "docs/decisions/relations/.keep").write_text("")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "base")
    return path


BODY = ("- question: Q?\n- choice: C\n- rejected:\n  - R - why\n- unknown-then: UNKNOWN: nothing was unknown.\n"
        "- retrigger: T\n- confirmation: `python3 -c 1`\n"
        "- provenance: date=2026-11-01; actor=test; model=test; kind=test\n")


def says_not_again(text):
    return all(words in text for words in ('unless this run ends with a result that says "landed": true',
                                           "run this command neither again for this record nor for a newer "
                                           "one in its place", "tell the owner the reason and what the run left",
                                           "wait for what the owner says"))


def test_new_decision_texts_while_a_record_lands_and_when_it_is_not_committed_are_one_sentence(ledger):
    git(ledger, "switch", "-qc", "session")
    written = subprocess.run([sys.executable, str(ROOT / "scripts/new_decision.py"), "unit", "--prefix", "d-ah-"],
                             cwd=ledger,
                             input=BODY, capture_output=True, text=True)
    assert written.returncode == 0, written.stderr
    lines = written.stderr.splitlines()
    assert len(lines) == 1 and one_sentence(lines[0]), written.stderr
    made = sorted((ledger / "docs/decisions/units").glob("d-*.json"))
    assert len(made) == 1
    assert made[0].stem in lines[0] and str(made[0]) in lines[0] and "not committed" in lines[0]
    assert says_not_again(lines[0])

    git(ledger, "switch", "-q", "main")
    git(ledger, "clean", "-fdq")
    landing = subprocess.run([sys.executable, str(ROOT / "scripts/new_decision.py"), "unit", "--prefix", "d-ah-"],
                             cwd=ledger,
                             input=BODY, capture_output=True, text=True)
    first = landing.stderr.splitlines()[0]
    assert "is being committed and landed" in first and one_sentence(first), landing.stderr
    assert re.search(r"unit d-[a-z]+-\d{8}-\d{6}", first) and says_not_again(first)


def test_send_back_refusals_are_one_sentence_and_its_help_holds_what_briefs_said(tmp_path):
    tool = ROOT / "harness/workers/scripts/send_back.py"
    report = tmp_path / "round" / "w" / "report.md"
    report.parent.mkdir(parents=True)

    def send(*argv):
        return subprocess.run([sys.executable, str(tool), "--report", str(report), "--attempt-id", "a1", *argv],
                              capture_output=True, text=True)

    refusals = [send("report")]
    identity = dict(run_id="r", task_id="t", worker_id="w", attempt_id="a1", dispatch_id="d")
    Path(str(report) + ".identity.json").write_text(json.dumps(identity))
    refusals += [send("report"), send("question", "--key=-bad", "text"), send("blocked", "--key", "k", " ")]
    (report.parent.parent / "ledger.json").write_text(json.dumps(
        {"created": [{"attempt_id": "a1", "role": "reviewer"}]}))
    Path(str(report) + ".tmp").write_text("verdict: fine\n")
    refusals.append(send("report"))
    for done in refusals:
        assert done.returncode == 2, done.stdout + done.stderr
        line = done.stderr.removeprefix("send_back refused: ")
        assert done.stderr.count("\n") == 1 and one_sentence(line.rstrip("\n")), done.stderr
        assert ", so " in line, done.stderr
    shown = subprocess.run([sys.executable, str(tool), "--report", str(report), "--attempt-id", "a1", "--help"],
                           capture_output=True, text=True).stdout
    for words in (f"{report}.tmp", "publishes the report", "needs-decision: [key=KEY] TEXT", "KEY starts",
                  "scratch", "fixing reviewer's report"):
        assert words in shown, words


# ------------------------------------------------------------------ items 5 and 6


def notice(recipient="owner", kept=None):
    record = dict(type="ESCALATION", rows=["t-ah-1"], recipient=recipient, request="the request words",
                  lane="lane-1", id="item-1")
    if kept:
        record["kept"] = kept
    return dict(key="/repo#key-1", record=record, origin=("claude", "s"), repository="/repo")


def test_the_hand_off_text_and_show_say_what_items_5_and_6_set_out(monkeypatch):
    command = shlex.join(["python3", f"{S.ROOT}/harness/supervisor/supervisor.py", "show", "/repo#key-1"])
    texts = []
    for each in (notice(), notice("session"), notice("session", kept="inv-1")):
        text = S.handoff(each)
        texts.append(text)
        assert one_sentence(text) and "\n" not in text
        assert "Supervisor has a request for this session that is not an error" in text
        assert f"`{command}` in this turn and do what it prints" in text
        assert "no such file" not in text.lower() and "can't open" not in text.lower()
    assert texts[0] == texts[1] == texts[2]

    monkeypatch.setattr(S.kept_agent, "load", lambda *_: {"items": {"item-1": {"case": "gone"}}})
    fields = ["key: /repo#key-1", "type: ESCALATION", "rows: ['t-ah-1']", "origin: ('claude', 's')",
              "request: the request words"]
    owner = S.Supervisor.show_text(notice()).splitlines()
    assert owner[:3] + owner[4:6] == fields and owner[3] == "recipient: owner"
    assert owner[6:] == ["Tell the owner the request in this turn's reply."]
    session = S.Supervisor.show_text(notice("session")).splitlines()
    assert session[3] == "recipient: session" and len(session) == 6
    kept = S.Supervisor.show_text(notice("session", kept="inv-1")).splitlines()
    assert len(kept) == 7 and one_sentence(kept[6])
    assert "investigate agent of inv-1" in kept[6] and "did not arrive, as the agent is gone" in kept[6]
    assert all(texts[0] not in "\n".join(shown) for shown in (owner, session, kept))

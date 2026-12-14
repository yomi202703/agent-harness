from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm")]
from git_fixtures import configure, reached_without_mark
from pr_landing_support import commit, git, write
from supervisor_support import engine, session
import investigate as I
import investigation_bare
import investigation_links as links
import investigation_merge
import investigation_send
import investigation_states as states
import investigation_tools as tools
import records
import todo_v3

ROWS = {"t-ah-20260101-000001": "The first matter.", "t-ah-20260101-000002": "The second matter.",
        "t-ah-20260101-000003": "A third matter.", "t-ah-20260101-000004": "A later matter of the second."}
FIRST, SECOND, THIRD, FOLLOW = ROWS
PREFIX = re.compile(r"\A\[[^\]\n]+\] ")


def spec_text(name, narrow=False):
    narrow_path = "## Narrow path\n\n" if narrow else ""
    return (f"# {name}\n\n## Aim\n\nThe aim.\n\n## Scope\n\n1. The work.\n\n## Verification\n\n"
            f"- Test: the work holds.\n\n## Preconditions\n\n{narrow_path}## Constraints\n\n## Non-goals\n\n"
            "## Follow-ups\n")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-qb", "main")
    git(root, "config", "user.name", "Inv Toolkit Test")
    git(root, "config", "user.email", "inv@example.invalid")
    write(root, ".gitignore", "/_dev/\n")
    configure(root)
    for number, (row, text) in enumerate(ROWS.items(), 1):
        write(root, f"docs/rows/20260101-00000{number}.json", json.dumps(dict(
            id=row, spec=None, status="idea", depends_on=[], reason="", summary=text, summary_date="2026-01-01")))
    commit(root)
    told = []
    monkeypatch.setattr(states, "hand_over", lambda request: told.append(request) or "request")
    monkeypatch.setattr(states, "supervisor_rows", lambda: ([], []))
    checks = []

    def spawn(root, name, directory, run_id, lock):
        checks.append(SimpleNamespace(name=name, run=run_id, lock=os.dup(lock)))
        return 999999

    monkeypatch.setattr(investigation_bare, "spawn", spawn)
    root = root.resolve()
    yield SimpleNamespace(root=root, told=told, checks=checks)
    for check in checks:
        if check.lock is not None:
            os.close(check.lock)


def investigation(root, name, row, *, session="one", inv=True, agent_state="discussing", narrow=False, **extra):
    directory = root / "_dev/explore" / name
    (directory / "herdr").mkdir(parents=True)
    (directory / f"{name}.md").write_text(spec_text(name, narrow), encoding="utf-8")
    ledger = directory / "herdr/ledger.json"
    ledger.write_text(json.dumps({"run_id": f"run-{name}", "created": [{
        "attempt_id": f"attempt-{name}", "name": name, "kind": "claude", "pane_id": f"pane-{name}",
        "agent_session": {"agent": "claude", "kind": "id", "source": "herdr:claude", "value": session}}]}))
    states_of_row = records.row_states(root).get(row) or [[None]]
    status = {"state": "running", "spec": f"docs/specs/{name}.md", "draft": f"_dev/explore/{name}/{name}.md",
              "started_at": "2026-01-02T00:00:00+00:00", "idea_row": row, "row_state": states_of_row[-1][0],
              "session": f"main-of-{name}", "runtime": "claude", "agent_state": agent_state,
              "herdr": {"ledger": str(ledger), "attempt_id": f"attempt-{name}", "report": str(directory / "report.md")},
              **extra}
    if inv:
        status["inv"] = tools.fresh()
    (directory / "status.json").write_text(json.dumps(status))
    return directory


def status_of(root, name):
    return json.loads((root / "_dev/explore" / name / "status.json").read_text())


def ask(e, root, name, *words, pid=12):
    return e.handle(dict(op="inv_tool", repository=str(root), investigation=name, words=list(words)), pid)




































FAKE_HERDR = """#!/usr/bin/env python3
import json, os, sys
log = os.environ["FAKE_HERDR_LOG"]
shown = json.load(open(os.environ["FAKE_HERDR_SHOWN"]))
args = sys.argv[1:]
with open(log, "a") as stream:
    stream.write(json.dumps(args) + "\\n")
if args[:2] == ["agent", "get"]:
    status = shown.get(args[2], "idle")
    print(json.dumps({"result": {"agent": {"agent_status": status, "state_change_seq": 1, "pane_id": args[2],
                                           "agent": "claude"}}}))
elif args[:2] == ["agent", "wait"]:
    print(json.dumps({"result": {"agent": {"agent_status": "working", "state_change_seq": 2}}}))
else:
    print(json.dumps({"result": {}}))
"""


def lane_round(root, tmp_path, lane, shown):
    rounds = tmp_path / "rounds" / lane
    run = rounds / "round-1"
    run.mkdir(parents=True)
    created = []
    for number, status in enumerate(shown, 1):
        report = run / f"w{number}/report.md"
        report.parent.mkdir()
        created.append({"attempt_id": f"a{number}", "name": f"w{number}", "role": "writer" if number == 1 else
                        "reviewer", "kind": "claude", "pane_id": f"p{number}", "report": str(report),
                        "spawn_state": "running", "lane": {"name": lane, "repo": str(root)}})
    (run / "ledger.json").write_text(json.dumps({"run_id": "run-lane", "created": created}))
    (rounds / "round-1.json").write_text(json.dumps({"round": 1, "paths": {"directory": str(run)}}))
    holder = subprocess.Popen([sys.executable, "-c", (
        "import fcntl, sys, time\n"
        f"f = open({str(rounds / 'round.lock')!r}, 'a'); fcntl.flock(f, fcntl.LOCK_EX)\n"
        "print('held', flush=True); time.sleep(600)")], stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == "held"
    index = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "herdr-ops/lane-runs"
    index.mkdir(parents=True, exist_ok=True)
    (index / f"{lane}.txt").write_text(str(run / "ledger.json") + "\n")
    herdr = tmp_path / "herdr"
    herdr.write_text(FAKE_HERDR)
    herdr.chmod(0o755)
    return holder, herdr



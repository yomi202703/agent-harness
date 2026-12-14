from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from git_fixtures import reached_without_mark, unmarked
ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts/new_decision.py"
sys.path.insert(0, str(ROOT / "harness/farm"))
sys.path.insert(0, str(ROOT / "scripts"))

UNIT = """# d-ah-20261101-000001

- id: d-ah-20261101-000001
- question: Which form does a record take?
- choice: One JSON file.
- rejected:
  - One markdown file - no machine reads it
    without parsing prose
  - One shared file - every writer appends to it
- unknown-then: UNKNOWN: nothing was unknown.
- retrigger: The form fails a reader.
- confirmation: `python3 scripts/new_decision.py check`
- provenance: date=2026-11-01; actor=test; model=test; kind=test
"""


def run(repo, *argv, input=None, env=None):
    return subprocess.run(argv, cwd=repo, input=input, text=True, capture_output=True, env=env)


def git(repo, *args):
    p = run(repo, "git", *args, env=unmarked())
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout.strip()


def tool(repo, *args, input=None):
    return run(repo, sys.executable, str(TOOL), *args, input=input)


def unit(record_id, **fields):
    base = {"id": record_id, "question": "Q?", "choice": "C", "rejected": ["R - why"],
            "unknown-then": "UNKNOWN: nothing was unknown.", "retrigger": "T",
            "confirmation": "`python3 -c 1`",
            "provenance": "date=2026-11-01; actor=test; model=test; kind=test"}
    return {**base, **fields}


def relation(record_id, subject, kind, obj, **fields):
    return {"id": record_id, "subject": subject, "type": kind, "object": obj,
            "description": "how they relate", "provenance": "date=2026-11-01; actor=test", **fields}


def put(repo, kind, record):
    path = repo / "docs/decisions" / kind / f"{record['id']}.json"
    path.write_text(json.dumps(record, indent=2) + "\n")


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    (path / "docs/decisions/units").mkdir(parents=True)
    (path / "docs/decisions/relations").mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "fixture")
    git(path, "config", "user.email", "fixture@invalid")
    git(path, "config", "commit.gpgsign", "false")
    (path / ".agent-harness.json").write_text(json.dumps(
        {"service": "github", "repository": "fixture/repo", "remote": "origin",
         "main_branch": "main", "landing_mode": "pr"}) + "\n")
    git(path, "symbolic-ref", "refs/remotes/origin/main", "refs/heads/main")
    return path










def test_unit_nesting_a_relation_is_refused_in_the_json_form(repo):
    git(repo, "switch", "-qc", "session")
    put(repo, "units", unit("d-ah-20261101-000001"))
    body = ("- question: Q?\n- choice: C\n- rejected:\n  - R - why\n"
            "- unknown-then:\n  - supersedes: d-ah-20261101-000001\n- retrigger: T\n"
            "- confirmation: `python3 -c 1`\n"
            "- provenance: date=2026-11-01; actor=test; model=test; kind=test\n")
    written = tool(repo, "unit", input=body)
    assert written.returncode != 0 and "nested relation" in written.stderr
    put(repo, "units", unit("d-ah-20261101-000002",
                            **{"unknown-then": "supersedes: d-ah-20261101-000001"}))
    refused = tool(repo, "check")
    assert refused.returncode == 1 and "nested relation" in refused.stderr


def test_migrate_keeps_a_field_line_that_starts_with_a_relation_name(repo):
    (repo / "docs/decisions/units/d-ah-20261101-000001.md").write_text(UNIT)
    (repo / "docs/decisions/units/d-ah-20261101-000002.md").write_text(
        UNIT.replace("d-ah-20261101-000001", "d-ah-20261101-000002").replace(
            "- unknown-then: UNKNOWN: nothing was unknown.",
            "- unknown-then: supersedes: d-ah-20261101-000001 was assumed"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "markdown ledger")
    assert tool(repo, "check").returncode == 0
    done = tool(repo, "migrate")
    assert done.returncode == 0, done.stderr
    git(repo, "add", "-A")
    assert tool(repo, "check").returncode == 0


def test_a_run_that_cannot_write_the_mark_leaves_nothing(repo):
    git(repo, "switch", "-qc", "session")
    old = "d-ah-20261101-000001"
    put(repo, "units", unit(old))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    (repo / f"docs/decisions/units/{old}.json").chmod(0o444)
    body = ("- question: Q?\n- choice: C\n- rejected:\n  - R - why\n"
            "- unknown-then: UNKNOWN: nothing was unknown.\n- retrigger: T\n"
            "- confirmation: `python3 -c 1`\n"
            "- provenance: date=2026-11-01; actor=test; model=test; kind=test\n"
            f"- supersedes: {old} whole it replaces it\n")
    assert tool(repo, "unit", input=body).returncode != 0
    assert git(repo, "status", "--porcelain") == ""

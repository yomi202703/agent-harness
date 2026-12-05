"""Guards for decision records as one JSON file each (t-ah-20261112-202643).

docs/specs/decisions-json.md, Finished items 2-8. Every test uses a
disposable repository, never the ledger itself.
"""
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
    # The checks read main as the configured remote's main
    # (check_decision_records.main_base); here it follows the local main.
    (path / ".agent-harness.json").write_text(json.dumps(
        {"service": "github", "repository": "fixture/repo", "remote": "origin",
         "main_branch": "main", "landing_mode": "pr"}) + "\n")
    git(path, "symbolic-ref", "refs/remotes/origin/main", "refs/heads/main")
    return path


def test_migrate_writes_each_record_as_parsed_and_markdown_is_refused_after(repo):
    (repo / "docs/decisions/units/d-ah-20261101-000001.md").write_text(UNIT)
    (repo / "docs/decisions/relations/r-ah-20261101-000002.md").write_text(
        "# r-ah-20261101-000002\n\n- id: r-ah-20261101-000002\n- subject: d-ah-20261101-000001\n"
        "- type: supersedes\n- object: d-ah-20261101-000001\n- provenance: date=2026-11-01\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "markdown ledger")
    # A self-supersession is a cycle: the result would fail check, so nothing is written.
    refused = tool(repo, "migrate")
    assert refused.returncode != 0 and "cycle" in refused.stderr
    assert sorted(p.name for p in (repo / "docs/decisions").rglob("*.json")) == []
    (repo / "docs/decisions/relations/r-ah-20261101-000002.md").unlink()
    git(repo, "commit", "-qam", "drop the cycle")
    done = tool(repo, "migrate")
    assert done.returncode == 0, done.stderr
    record = json.loads((repo / "docs/decisions/units/d-ah-20261101-000001.json").read_text())
    assert list(record) == ["id", "question", "choice", "rejected", "unknown-then", "retrigger",
                            "confirmation", "provenance"]
    assert record["rejected"] == ["One markdown file - no machine reads it\nwithout parsing prose",
                                  "One shared file - every writer appends to it"]
    assert not (repo / "docs/decisions/units/d-ah-20261101-000001.md").exists()
    git(repo, "add", "-A")
    assert tool(repo, "check").returncode == 0
    git(repo, "commit", "-qm", "migrated")
    (repo / "docs/decisions/units/d-ah-20261101-000003.md").write_text(
        UNIT.replace("000001", "000003"))
    late = tool(repo, "check")
    assert late.returncode == 1 and "new_decision.py migrate" in late.stderr


def test_show_follows_supersedes_to_the_current_answer(repo):
    a, b, c, d = (f"d-ah-20261101-00000{n}" for n in range(1, 5))
    for identity in (a, b, c, d):
        put(repo, "units", unit(identity))
    # b replaces part of a (no extent: read as partial); c replaces all of b.
    put(repo, "relations", relation("r-ah-20261101-000011", b, "supersedes", a))
    put(repo, "relations", relation("r-ah-20261101-000012", c, "supersedes", b, extent="whole"))
    put(repo, "relations", relation("r-ah-20261101-000013", c, "constrained-by", d))
    out = tool(repo, "show", a)
    assert out.returncode == 0, out.stderr
    lines = out.stdout.splitlines()
    assert lines[0] == "# looked up" and json.loads(lines[1])["id"] == a
    assert json.loads(lines[2])["id"] == "r-ah-20261101-000011"
    superseded = lines.index("# superseded")
    current = lines.index("# current answer")
    middle = lines[superseded + 1:current]
    assert middle[0] == f"superseded: {b} by {c}"
    assert {json.loads(line)["id"] for line in middle[1:]} == {"r-ah-20261101-000011",
                                                               "r-ah-20261101-000012"}
    tail = [json.loads(line) for line in lines[current + 1:]]
    assert tail[0]["id"] == c
    assert [r["id"] for r in tail[1:]] == ["r-ah-20261101-000012", "r-ah-20261101-000013"]
    assert tail[1] == {"id": "r-ah-20261101-000012", "subject": c, "type": "supersedes",
                       "object": b, "description": "how they relate", "extent": "whole"}
    same = tool(repo, "show", c).stdout.splitlines()
    assert same[-2:] == ["# current answer", f"same as looked up: {c}"]
    unknown = tool(repo, "show", "d-ah-20261101-000009")
    assert unknown.returncode != 0 and "d-ah-20261101-000009" in unknown.stderr
    put(repo, "relations", relation("r-ah-20261101-000014", a, "supersedes", c, extent="partial"))
    cycle = tool(repo, "show", a)
    assert cycle.returncode != 0 and "cycle" in cycle.stderr
    assert tool(repo, "check").returncode == 1


def test_new_relation_carries_description_and_supersedes_extent(repo):
    put(repo, "units", unit("d-ah-20261101-000001"))
    put(repo, "units", unit("d-ah-20261101-000002"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "units")
    # On a branch of its own the record is written and nothing is committed
    # (docs/specs/hands-off.md item 5), so the file is read where it was written.
    git(repo, "switch", "-qc", "session")
    body = ("- subject: d-ah-20261101-000002\n- type: supersedes\n"
            "- object: d-ah-20261101-000001\n- provenance: date=2026-11-01; actor=test\n")
    bare = tool(repo, "relation", input=body)
    assert bare.returncode != 0
    assert "'description'" in bare.stderr and "'extent'" in bare.stderr
    assert list((repo / "docs/decisions/relations").iterdir()) == []
    written = tool(repo, "relation",
                   input=body + "- description: replaces it\n- extent: whole\n")
    assert written.returncode == 0, written.stderr
    path = Path(written.stdout.strip())
    assert path.suffix == ".json"
    record = json.loads(path.read_text())
    assert (record["description"], record["extent"]) == ("replaces it", "whole")
    # A relation not on main and not migrated, written by hand without them, fails check.
    put(repo, "relations", relation("r-ah-20261101-000009", "d-ah-20261101-000002",
                                    "supersedes", "d-ah-20261101-000001"))
    failed = tool(repo, "check")
    assert failed.returncode == 1 and "r-ah-20261101-000009" in failed.stderr
    assert "'extent'" in failed.stderr


def test_admission_markdown_unit_counts_unchanged_when_migrated(repo, monkeypatch):
    import integrate
    path = "docs/decisions/units/d-ah-20261101-000001.md"
    (repo / path).write_text(UNIT)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "admission")
    admitted = git(repo, "rev-parse", "HEAD")
    assert tool(repo, "migrate").returncode == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "migrate")
    head = git(repo, "rev-parse", "HEAD")
    reached_without_mark(monkeypatch)  # integrate.py removes the mark as it starts.
    assert integrate.migrated_unit(repo, admitted, head, path)
    json_path = repo / Path(path).with_suffix(".json")
    json_path.write_text(json_path.read_text().replace("One JSON file.", "Something else."))
    git(repo, "commit", "-qam", "rewrite")
    assert not integrate.migrated_unit(repo, admitted, git(repo, "rev-parse", "HEAD"), path)


def test_unit_nesting_a_relation_is_refused_in_the_json_form(repo):
    # A branch of its own: the unborn main has no HEAD to make a worktree at.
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
    # The markdown rule never judged the field line's own text, so a unit
    # whose value starts with `supersedes:` migrates and passes check after.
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

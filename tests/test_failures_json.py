"""Guards for filing and validating failure records (t-ah-20261103-223933).

A failure record is its six original fields (docs/specs/failure-merge.md).
Every test uses a disposable repository, never the historical records.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from git_fixtures import configure, unmarked
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_failure_records as form  # noqa: E402

ID = "f-ah-20261103-000001"
REL = "docs/failures/failures.jsonl"
RECORDS = "docs/failures/records"


def run(repo, *argv, input=None, env=None):
    return subprocess.run(argv, cwd=repo, input=input, text=True, capture_output=True, env=env)


def git(repo, *args):
    p = run(repo, "git", *args, env=unmarked())
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout.strip()


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "fixture")
    return git(repo, "rev-parse", "HEAD")


def record(record_id=ID):
    return dict(id=record_id, premise="the operation is stopped", source="UNKNOWN",
                broke="the operation went through", decision="UNKNOWN",
                provenance="date=2026-11-03; actor=test; model=test; observed=2026-11-03; git=fixture")


def write(repo, *rows):
    path = repo / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def read(repo):
    return [json.loads(line) for line in (repo / REL).read_text().splitlines()]


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "fixture")
    git(path, "config", "user.email", "fixture@invalid")
    git(path, "config", "commit.gpgsign", "false")
    (path / "README.md").write_text("fixture\n")
    configure(path)
    write(path, record())
    commit(path)
    return path


def validate(repo):
    return run(repo, sys.executable, str(ROOT / "scripts/check_failure_records.py"), "--root", str(repo))


@pytest.mark.parametrize("field", ["premise", "source", "broke", "decision", "provenance", "id", "delete", "delete-directory"])
def test_staged_change_keeps_original_fields_and_records(repo, field):
    r = record()
    if field == "delete-directory":
        (repo / REL).unlink()
        (repo / REL).parent.rmdir()
        (repo / "docs").rmdir()
    elif field == "delete":
        write(repo)
    else:
        r[field] = "f-ah-20261103-000002" if field == "id" else "changed"
        write(repo, r)
    git(repo, "add", "-A")
    p = validate(repo)
    assert p.returncode != 0 and ("cannot be changed or removed" in p.stderr or
                                "cannot be deleted" in p.stderr), p.stderr


def body():
    return """- premise: the operation is stopped
- source: UNKNOWN
- broke: the operation went through
- decision: UNKNOWN
- provenance: date=2026-11-03; actor=test; model=test
"""


def filer(repo, text=None):
    return run(repo, sys.executable, str(ROOT / "scripts/new_decision.py"), "failure",
               "--prefix", "f-ah-", input=body() if text is None else text)


def prepare_filer(repo):
    (repo / "docs/decisions/units").mkdir(parents=True)
    (repo / "docs/decisions/relations").mkdir()


def records(tree):
    return [json.loads(p.read_text()) for p in sorted((tree / RECORDS).glob("*.json"))]


def file_one(repo):
    """File a valid body; check the printed path is its record file; return its id."""
    p = filer(repo)
    assert p.returncode == 0, p.stderr
    path, _, identity = p.stdout.strip().rpartition(" id ")
    assert Path(path) == repo / RECORDS / f"{identity}.json"
    return identity


def test_defective_filing_costs_no_id_and_every_repository_gets_a_record_file(repo):
    prepare_filer(repo)
    before = git(repo, "status", "--porcelain")
    assert filer(repo, "- premise: incomplete\n").returncode != 0
    assert git(repo, "status", "--porcelain") == before
    assert not (repo / ".git/decision-ids").exists()
    shared = (repo / REL).read_bytes()
    markdown = repo / "docs/failures/f-ah-20261103-000009.md"
    markdown.write_text("markdown beside it\n")
    beside = file_one(repo)
    assert (repo / REL).read_bytes() == shared
    # A failures directory holding neither failures.jsonl nor markdown.
    (repo / REL).unlink()
    markdown.unlink()
    alone = file_one(repo)
    assert [r["id"] for r in records(repo)] == [beside, alone]
    assert all(set(r) == set(form.FIELDS) for r in records(repo))


def test_main_and_two_worktrees_allocate_distinct_ids(repo, tmp_path):
    prepare_filer(repo)
    # Empty ledger directories do not survive checkout; pass their location
    # explicitly in each worktree by creating the same empty fixture there.
    trees = [repo]
    for name in ("lane-one", "lane-two"):
        tree = tmp_path / name
        # A configured repository takes a record from a linked worktree only on a lane's branch.
        git(repo, "worktree", "add", "-qb", f"lane/{name}", str(tree))
        prepare_filer(tree)
        trees.append(tree)
    jobs = [subprocess.Popen([sys.executable, str(ROOT / "scripts/new_decision.py"), "failure", "--prefix", "f-ah-"],
                             cwd=tree, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for tree in trees]
    for job in jobs:
        job.stdin.write(body())
        job.stdin.close()
        job.stdin = None
    for job in jobs:
        out = job.communicate(timeout=30)
        assert job.returncode == 0, out
    ids = [r["id"] for tree in trees for r in records(tree)]
    assert len(ids) == 3 and len(set(ids)) == 3
    assert all(set(r) == set(form.FIELDS) for tree in trees for r in records(tree))


def test_staged_markdown_deletion_beside_unchanged_json_needs_its_record(repo):
    other = "f-ah-20261103-000002"
    r = record(other)
    md = repo / f"docs/failures/{other}.md"
    md.write_text(f"# {other}\n\n" + "".join(f"- {k}: {r[k]}\n" for k in form.FIELDS))
    commit(repo)
    md.unlink()
    git(repo, "add", "-A")
    refused = validate(repo)
    assert refused.returncode != 0 and "cannot be changed or removed" in refused.stdout + refused.stderr
    git(repo, "reset", "-q", "--hard")
    write(repo, record(), r)
    commit(repo)
    md.unlink()
    git(repo, "add", "-A")
    assert validate(repo).returncode == 0


def test_staged_repair_of_a_committed_reused_id_or_malformed_line_is_allowed(repo):
    other = "f-ah-20261103-000002"
    path = repo / REL
    write(repo, record(), record(other), record(other))
    path.write_text(path.read_text() + "{not json\n")
    commit(repo)
    write(repo, record(), record(other))
    git(repo, "add", "-A")
    p = validate(repo)
    assert p.returncode == 0, p.stdout + p.stderr

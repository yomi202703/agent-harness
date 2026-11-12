"""Guards for filing and validating failure records (t-ah-20261103-223933).

A failure record is its six original fields (docs/specs/failure-merge.md).
Every test uses a disposable repository, never the historical records.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_failure_records as form  # noqa: E402

ID = "f-ah-20261103-000001"
REL = "docs/failures/failures.jsonl"


def run(repo, *argv, input=None):
    return subprocess.run(argv, cwd=repo, input=input, text=True, capture_output=True)


def git(repo, *args):
    p = run(repo, "git", *args)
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
def repo(tmp_path, monkeypatch):
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    git(path, "config", "user.name", "fixture")
    git(path, "config", "user.email", "fixture@invalid")
    git(path, "config", "core.hooksPath", str(tmp_path / "no-hooks"))
    git(path, "config", "commit.gpgsign", "false")
    (path / "README.md").write_text("fixture\n")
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


def test_union_merges_three_parallel_appenders_and_rejects_same_id_edits(repo):
    (repo / ".gitattributes").write_text((ROOT / ".gitattributes").read_text())
    base = commit(repo)
    branches = []
    for n in range(2, 5):
        git(repo, "checkout", "-qB", f"lane-{n}", base)
        write(repo, record(), record(f"f-ah-20261103-00000{n}"))
        branches.append(commit(repo))
    git(repo, "checkout", "-qB", "merged", branches[0])
    for sha in branches[1:]:
        tree = git(repo, "merge-tree", "--write-tree", "HEAD", sha)
        rows = git(repo, "show", f"{tree}:{REL}").splitlines()
        assert len(rows) == len({json.loads(line)["id"] for line in rows})
        git(repo, "merge", "-q", "--no-edit", sha)
    assert len(read(repo)) == 4
    # Both sides change the same record.
    base = git(repo, "rev-parse", "HEAD")
    for branch, source in [("edit-a", "a"), ("edit-b", "b")]:
        git(repo, "checkout", "-qB", branch, base)
        rows = read(repo)
        rows[0]["source"] = source
        write(repo, *rows)
        commit(repo)
    tree = git(repo, "merge-tree", "--write-tree", "edit-a", "edit-b")
    git(repo, "read-tree", "--reset", "-u", tree)
    assert validate(repo).returncode != 0
    assert "reused" in validate(repo).stderr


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


def test_defective_filing_costs_no_id_and_legacy_repository_stays_markdown(repo):
    prepare_filer(repo)
    before = git(repo, "status", "--porcelain")
    assert filer(repo, "- premise: incomplete\n").returncode != 0
    assert git(repo, "status", "--porcelain") == before
    assert not (repo / ".git/decision-ids").exists()
    (repo / REL).unlink()
    p = filer(repo)
    assert p.returncode == 0, p.stderr
    assert Path(p.stdout.strip()).suffix == ".md"
    assert not (repo / REL).exists()
    assert validate(repo).returncode == 0


def test_main_and_two_worktrees_allocate_distinct_ids(repo, tmp_path):
    prepare_filer(repo)
    # Empty ledger directories do not survive checkout; pass their location
    # explicitly in each worktree by creating the same empty fixture there.
    trees = [repo]
    for name in ("lane-one", "lane-two"):
        tree = tmp_path / name
        git(repo, "worktree", "add", "-qb", name, str(tree))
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
    ids = [read(tree)[-1]["id"] for tree in trees]
    assert len(set(ids)) == 3
    assert all(set(read(tree)[-1]) == set(form.FIELDS) for tree in trees)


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


def test_failure_lock_falls_back_to_msvcrt_without_fcntl(tmp_path, monkeypatch):
    # Native Windows has no fcntl; both writers must still take the lock.
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    calls = []
    fake = type(sys)("msvcrt")
    fake.LK_LOCK, fake.LK_UNLCK = 1, 0
    fake.locking = lambda descriptor, mode, size: calls.append((mode, size))
    monkeypatch.setitem(sys.modules, "fcntl", None)
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    with form.failure_lock(tmp_path):
        assert calls == [(1, 1)]
    assert calls == [(1, 1), (0, 1)]
    assert (tmp_path / ".git" / "failures-json.lock").exists()

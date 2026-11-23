"""Regression guards for local hosting review items 3:1 through 3:3."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = next(path for path in Path(__file__).resolve().parents if (path / "AGENTS.md").is_file())
sys.path.insert(0, str(ROOT / "tests"))
from git_fixtures import isolate_git
from test_pr_landing import commit, git, load_integrate, write

import open_pr


ROW = "t-ah-20261120-100000"
LANE = "example"
BRANCH = f"lane/{LANE}"


@pytest.fixture
def local_repo(monkeypatch, tmp_path):
    isolate_git(monkeypatch, tmp_path)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("CLAUDE_CODE_TMPDIR", str(tmp_path / "claude-tmp"))
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-qb", "main")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.invalid")
    config = dict(service="local", main_branch="main")
    write(repo, ".agent-harness.json", json.dumps(config))
    write(repo, ".agent-harness-check", "test -f fix.py\n")
    write(repo, ".gitignore", "/_dev/farm/\n/_dev/explore/\n")
    return repo, config


def test_dropped_row_closes_local_pr_with_worktree_held(local_repo, monkeypatch, tmp_path):
    repo, config = local_repo
    write(repo, "docs/rows/20261120-100000.json", json.dumps(dict(id=ROW, status="idea")))
    base = commit(repo)
    worktree = tmp_path / "lane"
    git(repo, "worktree", "add", "-qb", BRANCH, str(worktree))
    write(worktree, "docs/rows/20261120-100001.json", json.dumps(dict(id=ROW, status="open")))
    write(worktree, "fix.py", "value = 1\n")
    head = commit(worktree)
    integrate = load_integrate()
    records = integrate._records()
    write(repo, f"{records.STORE}/docs/lanes/opened/20261120-100001.json", json.dumps(dict(
        lane=LANE, worktree=str(worktree), contract=f"contracts/{LANE}.toml",
        row_id=ROW, contract_sha256="0" * 64, base_commit=base,
        admitted=head, opened_at="2026-11-20T10:00:01Z",
    )))
    host = integrate.hosting(repo, config)
    _, candidate = integrate.build_candidate(repo, LANE, base, head)
    pr = host.record_pr(BRANCH, "Ready lane", "", head, base, candidate, evidence={"judged": head})
    integrate.save_pr_journal(integrate.pr_journal(repo, LANE),
                              dict(lane=LANE, number=pr["number"], pr_head=head, judged=head))
    # The owner drops the row through the authoritative store. A process
    # outside the lane's workers keeps the worktree open during cleanup.
    write(repo, f"{records.STORE}/docs/rows/20261120-100002.json",
          json.dumps(dict(id=ROW, status="dropped")))
    material = integrate._load("row_material")
    monkeypatch.setattr(material.Removal, "stop_lane", lambda *args: None)
    monkeypatch.setattr(material.Removal, "held", lambda self, path: 42)
    removal = material.Removal(repo, ROW).run()
    assert any("left open" in item["reason"] for item in removal.kept)
    monkeypatch.setattr(integrate, "follow_remote", lambda *args, **kwargs: [])

    integrate.finish_merged(repo, LANE, argparse.Namespace())

    assert git(repo, "rev-parse", "main") == base
    assert host.read_pr(pr["number"])["state"] == "closed"
    assert worktree.is_dir()
    assert git(repo, "rev-parse", BRANCH) == head


def test_foreign_claude_project_leaves_landed_cleanup_free(local_repo, monkeypatch, tmp_path):
    repo, _ = local_repo
    config = dict(service="github", repository="example/repo", remote="origin", main_branch="main")
    write(repo, ".agent-harness.json", json.dumps(config))
    base = commit(repo)
    worktree = tmp_path / "lane.a"
    write(repo, "docs/lanes/opened/20261120-100000.json", json.dumps(dict(
        lane=LANE, worktree=str(worktree), contract=f"contracts/{LANE}.toml",
        row_id=ROW, contract_sha256="0" * 64, base_commit=base,
        opened_at="2026-11-20T10:00:00Z",
    )))
    write(repo, "docs/lanes/closed/20261120-100001.json", json.dumps(dict(
        lane=LANE, closed_at="2026-11-20T10:00:01Z",
    )))
    tip = commit(repo, "Land lane")
    git(repo, "worktree", "add", "-qb", BRANCH, str(worktree))
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(bare))
    git(repo, "remote", "add", "origin", str(bare))
    git(repo, "push", "-q", "origin", f"{tip}:refs/heads/{BRANCH}")
    integrate = load_integrate()
    close = integrate._load("close_lane")
    monkeypatch.setattr(close, "herdr_cleanup_script", lambda path: None)
    monkeypatch.setattr(close, "close_herdr_runs", lambda *args: "")
    claude = tmp_path / "claude"
    (claude / "sessions").mkdir(parents=True)
    project = claude / "projects" / close.claude_project_name(worktree.resolve())
    foreign = str(worktree.resolve().with_name("lane-a"))
    write(project, "transcript.jsonl", json.dumps(dict(cwd=foreign)))
    foreign_temp = close.claude_temp_dir(worktree)
    write(foreign_temp, "state", "keep")
    journal = integrate.pr_journal(repo, LANE)
    integrate.save_pr_journal(journal, dict(lane=LANE, pr_head=tip))
    runtime = repo / "_dev/farm/rounds" / LANE
    runtime.mkdir(parents=True)
    material = integrate._load("row_material")
    monkeypatch.setattr(material.Removal, "held", lambda *args: None)
    monkeypatch.setattr(material.Removal, "stop_lane", lambda *args: None)
    monkeypatch.setattr(material.Removal, "drop_supervisor_work", lambda *args: None)
    monkeypatch.setattr(integrate.GitHub, "open_prs", lambda *args: [])
    load = material._load
    monkeypatch.setattr(material, "_load", lambda name: integrate if name == "integrate" else load(name))

    def close_lanes(root, lanes):
        assert lanes == [LANE]
        rc = close.main([LANE, "--repo", str(root), "--after-merge"])
        return [f"close-lane exited {rc}"] if rc else []

    assert material.remove_completed_lanes(repo, [LANE], close_lanes, hosted=True) == []
    assert (project / "transcript.jsonl").exists()
    assert (foreign_temp / "state").exists()
    assert not worktree.exists()
    assert not runtime.exists()
    assert not journal.exists()
    assert not git(repo, "ls-remote", "origin", f"refs/heads/{BRANCH}")


def test_owner_merges_reviewed_non_record_local_session_pr(local_repo, tmp_path):
    repo, _ = local_repo
    base = commit(repo)
    # Exercise the real reference-transaction hook in the disposable repo.
    hooks = tmp_path / "hooks"
    write(hooks, "reference-transaction", f'#!/bin/sh\nexec "{sys.executable}" '
          f'"{ROOT / "scripts/repo_policy.py"}" reference-transaction "$@"\n')
    (hooks / "reference-transaction").chmod(0o755)
    worktree = tmp_path / "session"
    git(repo, "worktree", "add", "-qb", "session/fix", str(worktree))
    write(worktree, "fix.py", "value = 1\n")
    head = commit(worktree)
    open_pr.draft(worktree)
    pr = open_pr.open_pr(worktree)
    assert git(repo, "rev-parse", "main") == base
    assert git(repo, "remote") == ""

    def merge(approved_head):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/open_pr.py"), "merge", str(pr["number"]),
             "--head", approved_head, "--root", str(repo)],
            capture_output=True, text=True,
        )

    with pytest.MonkeyPatch.context() as env:
        env.setenv("GIT_CONFIG_VALUE_0", str(hooks))
        assert merge(base).returncode != 0
        assert git(repo, "rev-parse", "main") == base
        result = merge(head)
        assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["merged"] is True
    assert git(repo, "show", "-s", "--format=%P", "main").split() == [base, head]
    assert (repo / "fix.py").read_text() == "value = 1\n"

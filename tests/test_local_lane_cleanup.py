"""Cleanup guarantees for completed local lane PRs."""
import json

import pytest

from test_pr_landing import commit, git, load_integrate, write


@pytest.fixture
def landed_lane(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-qb", "main")
    git(root, "config", "user.name", "Local Git Test")
    git(root, "config", "user.email", "local-test@example.invalid")
    write(root, ".gitignore", "/_dev/farm/\n")
    config = dict(service="local", main_branch="main", landing_mode="pr")
    write(root, ".agent-harness.json", json.dumps(config))
    base = commit(root)

    lane = "example"
    branch = f"lane/{lane}"
    worktree = tmp_path / "lane"
    git(root, "worktree", "add", "-qb", branch, str(worktree))
    write(worktree, "docs/lanes/opened/20261120-100000.json", json.dumps(dict(
        lane=lane, worktree=str(worktree), contract=f"contracts/{lane}.toml",
        row_id="t-ah-20261120-100000",
        contract_sha256="0" * 64, base_commit=base, opened_at="2026-11-20T10:00:00Z",
    )))
    write(worktree, "docs/lanes/closed/20261120-100001.json", json.dumps(dict(
        lane=lane, closed_at="2026-11-20T10:00:01Z",
    )))
    head = commit(worktree, "Close lane in its PR")
    integrate = load_integrate()
    host = integrate.hosting(root, config)
    _, merge = integrate.build_candidate(root, lane, base, head)
    pr = host.record_pr(branch, "Example local PR", "", head, base, merge)
    host.merge_pr(pr["number"], head)
    integrate.save_pr_journal(integrate.pr_journal(root, lane), {"lane": lane, "number": pr["number"]})

    material = integrate._load("row_material")
    monkeypatch.setattr(material.Removal, "drop_supervisor_work", lambda self: None)
    load = integrate._load
    monkeypatch.setattr(integrate, "_load", lambda name: material if name == "row_material" else load(name))
    return root, worktree, lane, config, integrate


def test_local_cleanup_preserves_branch_when_close_keeps_new_work(landed_lane, monkeypatch):
    root, worktree, lane, config, integrate = landed_lane
    write(worktree, "new.py", "value = 1\n")
    new_work = commit(worktree, "Local work after the PR merge")
    git(root, "worktree", "remove", str(worktree))

    # close_lane --after-merge succeeds after reporting that the branch
    # is kept because it has commits outside main. Skip its herdr handoff.
    close = integrate._load("close_lane")

    def remove_closed(repo, lanes):
        assert lanes == [lane]
        assert "commits are not in main" in close.delete_lane_branch(repo, f"lane/{lane}", "main")
        return []

    monkeypatch.setattr(integrate, "remove_closed", remove_closed)
    problems = integrate.follow_remote(root, config)

    assert git(root, "rev-parse", "--verify", f"refs/heads/lane/{lane}", check=False) == new_work
    assert any(lane in problem for problem in problems)


def test_local_follow_cleans_completed_lane_runtime_after_worktree_retry(landed_lane, monkeypatch):
    root, worktree, lane, config, integrate = landed_lane
    journal = integrate.pr_journal(root, lane)
    runtime = root / "_dev/farm/rounds" / lane
    runtime.mkdir(parents=True)
    monkeypatch.setattr(integrate, "remove_closed", lambda repo, lanes: ["worktree is locked"])

    assert integrate.follow_remote(root, config)
    assert runtime.exists()

    def remove_closed(repo, lanes):
        assert lanes == [lane]
        git(repo, "worktree", "remove", str(worktree))
        git(repo, "branch", "-d", f"lane/{lane}")
        return []

    monkeypatch.setattr(integrate, "remove_closed", remove_closed)

    assert integrate.follow_remote(root, config) == []
    assert not runtime.exists()
    assert not journal.exists()


def test_after_merge_close_does_not_schedule_itself_when_the_branch_is_kept(
    landed_lane, monkeypatch
):
    repo, worktree, lane, _, integrate = landed_lane
    write(worktree, "new.py", "value = 1\n")
    tip = commit(worktree, "Keep new work")
    git(repo, "worktree", "remove", str(worktree))

    close = integrate._load("close_lane")
    queued = []
    monkeypatch.setattr(close, "_trigger_controller", queued.append)
    monkeypatch.setattr(close, "herdr_cleanup_script", lambda path: None)
    monkeypatch.setattr(close, "close_herdr_runs", lambda *args: "")
    monkeypatch.setattr(close, "close_claude_project", lambda *args: "")

    close.main([lane, "--repo", str(repo), "--after-merge"])

    assert git(repo, "rev-parse", f"refs/heads/lane/{lane}") == tip
    assert queued == []

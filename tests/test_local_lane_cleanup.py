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


def test_owner_abandons_a_landed_lane_whose_branch_moved_past_judged(monkeypatch, tmp_path, capsys):
    # docs/specs/git-hooks.md item 2: a landed lane whose branch moved past
    # the journal's judged head is kept, and the owner settles it through
    # --abandon (here --after-merge --abandon, since main holds its close).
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
    write(worktree, "work.py", "value = 0\n")
    commit(worktree, "Lane work")
    write(worktree, "docs/lanes/closed/20261120-100001.json", json.dumps(dict(
        lane=lane, closed_at="2026-11-20T10:00:01Z",
    )))
    judged = commit(worktree, "Close lane in its PR")
    integrate = load_integrate()
    tree, _ = integrate.build_candidate(root, lane, base, judged)
    published = git(root, "commit-tree", tree, "-p", base, "-m", "Lane PR")
    _, merge = integrate.build_candidate(root, lane, base, published)
    host = integrate.hosting(root, config)
    pr = host.record_pr(branch, "Example local PR", "", published, base, merge,
                        evidence={"judged": judged})
    host.merge_pr(pr["number"], published)
    integrate.save_pr_journal(integrate.pr_journal(root, lane), dict(
        lane=lane, number=pr["number"], pr_head=published, judged=judged))
    write(worktree, "later.py", "value = 1\n")
    later = commit(worktree, "Later round after the merge")
    close = integrate._load("close_lane")
    monkeypatch.setattr(close, "herdr_cleanup_script", lambda path: None)
    monkeypatch.setattr(close, "close_herdr_runs", lambda *args: "")
    monkeypatch.setattr(close, "close_claude_project", lambda *args: "")
    monkeypatch.setattr(close, "live_worker_tabs", lambda *args: [])

    assert close.main([lane, "--repo", str(root), "--after-merge", "--abandon"]) == 0

    err = capsys.readouterr().err
    assert not worktree.exists()
    assert git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False) == ""
    assert f"abandoning {later} Later round after the merge" in err
    assert "Lane work" not in err

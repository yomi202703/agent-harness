"""harness/git-guard/git keeps an agent session's git off main (docs/specs/main-guard.md)."""

import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

from git_fixtures import unmarked
ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "harness" / "git-guard" / "git"
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/barecheck/scripts", "harness/workers/scripts")]
import bare
import providers


@pytest.fixture
def repos(tmp_path):
    """A configured repository whose `ahead` branch main could take, a linked worktree, and the guard on PATH."""
    shim = tmp_path / "bin"
    shim.mkdir()
    (shim / "git").symlink_to(GUARD)
    plain = unmarked(dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                          GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid"))
    marked = dict(plain, PATH=f"{shim}{os.pathsep}{plain['PATH']}", AGENT_HARNESS_GIT_GUARD="1")

    def git(where, *args, env=marked):
        return subprocess.run(["git", *args], cwd=where, env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def setup(where, *args):
        done = git(where, *args, env=plain)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    main, linked = tmp_path / "main", tmp_path / "linked"
    setup(tmp_path, "init", "-q", "-b", "main", str(main))
    (main / ".agent-harness.json").write_text("{}")
    setup(main, "add", "-A")
    setup(main, "commit", "-qm", "base")
    setup(main, "worktree", "add", "-q", "-b", "ahead", str(linked))
    setup(linked, "commit", "-q", "--allow-empty", "-m", "ahead")
    return git, setup, main, linked, plain


def test_main_worktree_refuses_what_would_move_main(repos):
    git, setup, main, linked, plain = repos
    head = setup(main, "rev-parse", "main")
    for call in (["pull", "--ff-only", ".", "ahead"], ["merge", "--ff-only", "ahead"],
                 ["reset", "--hard", "ahead"], ["commit", "--allow-empty", "-m", "x"],
                 ["update-ref", "refs/heads/main", "ahead"], ["-c", "alias.up=merge ahead", "up"]):
        done = git(main, *call)
        assert done.returncode != 0 and "git-guard: refused" in done.stderr, call
        # Chosen by -C from elsewhere, the call is the main worktree's all the same.
        assert git(linked, "-C", str(main), *call).returncode != 0, call
    assert setup(main, "rev-parse", "main") == head
    assert git(linked, "commit", "-q", "--allow-empty", "-m", "lane work").returncode == 0
    unmarked = dict(plain, PATH=f"{main.parent / 'bin'}{os.pathsep}{plain['PATH']}")
    assert git(main, "merge", "--ff-only", "-q", "ahead", env=unmarked).returncode == 0


def test_only_reading_forms_run_in_the_main_worktree(repos):
    git, setup, main, linked, _ = repos
    setup(main, "config", "a.b", "kept")
    for call in (["config", "a.b"], ["config", "--get", "a.b"], ["remote", "-v"], ["stash", "list"],
                 ["symbolic-ref", "--short", "HEAD"], ["status", "--porcelain"]):
        assert git(main, *call).returncode == 0, call
    # git reads a word after the name as the value, whatever it looks like.
    for call in (["config", "a.b", "--global"], ["remote", "-v", "add", "o", "x"], ["stash"],
                 ["symbolic-ref", "HEAD", "refs/heads/ahead"]):
        done = git(main, *call)
        assert done.returncode != 0 and "git-guard: refused" in done.stderr, call
    assert setup(main, "config", "a.b") == "kept"
    assert git(linked, "config", "a.b", "changed").returncode == 0


def test_a_review_started_by_an_agent_session_copies_the_repository(repos, monkeypatch):
    _, setup, main, _, plain = repos
    (main / ".agent-harness.json").write_text(json.dumps({"service": "local", "main_branch": "main"}))
    (main / "docs/specs").mkdir(parents=True)
    (main / "docs/specs/kept.md").write_text("tracked")
    setup(main, "add", "-A")
    setup(main, "commit", "-qm", "configured")
    directory = main / "_dev/explore/example"
    directory.mkdir(parents=True)
    (directory / "example.md").write_text("# example\n")
    # This process is the review `state` started, so no watcher is asked for.
    (directory / "status.json").write_text(json.dumps(
        {"draft": True, "spec": "_dev/explore/example/example.md", "state": "checking", "bare_pid": os.getpid()}))
    copied = []

    def check(work, prompt, timeout, *, choice):
        copied.append((work / "adopted/kept.md").read_text())
        return {"findings": [], "checked": []}

    # The model's turn and the Supervisor's lists are replaced; the git is not.
    monkeypatch.setattr(bare, "check_investigation", check)
    monkeypatch.setattr(providers, "committed_choice",
                        lambda role, root=None: {"provider": "codex", "model": "m", "effort": "e"})
    monkeypatch.setattr(providers, "require_offered", lambda role, choice: None)
    monkeypatch.setenv("PATH", f"{main.parent / 'bin'}{os.pathsep}{plain['PATH']}")
    monkeypatch.setenv("AGENT_HARNESS_GIT_GUARD", "1")
    monkeypatch.chdir(main)
    monkeypatch.setattr(sys, "argv", ["investigate.py", "bare", "--name", "example"])
    with pytest.raises(SystemExit) as ended:
        runpy.run_path(str(ROOT / "scripts/investigate.py"), run_name="__main__")
    record = json.loads((directory / "status.json").read_text())["bare"]
    assert (ended.value.code, record["state"], copied) == (0, "completed", ["tracked"]), record

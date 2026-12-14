"""Guards for docs/specs/agent-review.md: the removed give-up path, the `trial` mode of `scripts/inv`, the
removal of a trial worktree a dropped row's investigation left, the Codex investigate agent's write in its
trial worktree, and the check line that lists failed tests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from git_fixtures import unmarked
from run_guard import private_machine  # noqa: F401
from test_main_skill import FIRST, investigation, make_repo, remove, todo
from test_pr_landing import commit, git, write

ROOT = Path(__file__).resolve().parents[1]
INV = ROOT / "scripts/inv"
GUARD = ROOT / "harness/hooks/spec_guard.py"
NAME = "topic"
NEEDED = "needed.txt"


@pytest.fixture(autouse=True)
def machine(tmp_path, private_machine, monkeypatch):
    (tmp_path / "machine/claude/projects").mkdir(parents=True)
    for variable in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(variable, "Agent Review Test")
    for variable in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(variable, "review@example.invalid")


def trial(repo, word, name=NAME):
    return subprocess.run([sys.executable, str(INV), name, "trial", word], cwd=repo, env=unmarked(),
                          capture_output=True, text=True, timeout=300)


def repo_with_check(tmp_path):
    repo = make_repo(tmp_path / "repo")
    write(repo, NEEDED, "kept\n")
    write(repo, ".agent-harness-check", f"test -f {NEEDED} && echo the-check-ran-here\n")
    commit(repo)
    write(repo, "data/secret.txt", "an ignored input\n")
    investigation(repo, NAME, FIRST)
    return repo


def listed(repo):
    return git(repo, "worktree", "list", "--porcelain")


def test_the_supervisors_farm_and_row_material_have_no_stop_investigation(tmp_path):
    sys.path.insert(0, str(ROOT / "harness/supervisor"))
    farm_text = (ROOT / "harness/supervisor/farm.py").read_text(encoding="utf-8")
    assert "stop-investigation" not in farm_text and "investigate-stop" not in farm_text
    assert "serve_stop" not in farm_text
    refused = subprocess.run([sys.executable, str(ROOT / "harness/farm/row_material.py"), "stop-investigation",
                              "--repo", str(tmp_path), "--name", NAME], capture_output=True, text=True)
    assert refused.returncode == 2 and "invalid choice" in refused.stderr, refused.stderr
    import row_material
    assert not hasattr(row_material, "GivenUp") and not hasattr(row_material, "stop_investigation")
    assert hasattr(row_material.Removal, "stop_investigation")


def test_a_trial_is_made_checked_as_often_as_asked_and_ended(tmp_path):
    repo = repo_with_check(tmp_path)
    tree = repo / "_dev/explore" / NAME / "trial"
    base = git(repo, "rev-parse", "main").strip()

    started = trial(repo, "start")
    assert started.returncode == 0, started.stderr
    said = json.loads(started.stdout)
    assert said["worktree"] == str(tree) and said["base"] == base
    assert (tree / NEEDED).is_file() and git(tree, "rev-parse", "HEAD").strip() == base
    assert (tree / "data/secret.txt").is_symlink() and (tree / "data/secret.txt").read_text() == "an ignored input\n"
    assert str(tree) in listed(repo)

    again = trial(repo, "start")
    assert again.returncode != 0 and "exists already" in again.stderr, again.stdout + again.stderr

    (tree / NEEDED).unlink()
    first = trial(repo, "check")
    assert first.returncode == 0, first.stdout + first.stderr
    said = json.loads(first.stdout)
    assert said["base"] == base and said["exit"] != 0
    output = Path(said["output"])
    assert output.parent == repo / "_dev/explore" / NAME and output.is_file()

    (tree / NEEDED).write_text("back\n")
    second = trial(repo, "check")
    assert second.returncode == 0, second.stdout + second.stderr
    said_again = json.loads(second.stdout)
    assert said_again["exit"] == 0 and Path(said_again["output"]) != output
    assert "the-check-ran-here" in Path(said_again["output"]).read_text()
    assert output.is_file() and "the-check-ran-here" not in output.read_text()

    ended = trial(repo, "end")
    assert ended.returncode == 0, ended.stderr
    assert not tree.exists() and str(tree) not in listed(repo)
    assert (repo / "data/secret.txt").read_text() == "an ignored input\n"
    assert output.is_file()
    assert trial(repo, "check").returncode != 0


def test_a_trial_worktree_left_by_a_dropped_rows_investigation_is_removed_with_its_material(tmp_path):
    repo = repo_with_check(tmp_path)
    tree = repo / "_dev/explore" / NAME / "trial"
    assert trial(repo, "start").returncode == 0
    assert trial(repo, "check").returncode == 0
    assert str(tree) in listed(repo)
    assert todo(repo, "drop", "--row", FIRST, "--reason=Given up.").returncode == 0

    removal = remove(repo, "remove", "--row", FIRST)

    assert removal.returncode == 0, removal.stdout + removal.stderr
    assert not (repo / "_dev/explore" / NAME).exists(), removal.stdout + removal.stderr
    assert str(tree) not in listed(repo)
    assert (repo / "data/secret.txt").read_text() == "an ignored input\n"
    saved = repo / "outputs/removed" / FIRST / "_dev/explore" / NAME
    assert (saved / "trial-check-0001.log").is_file() and not (saved / "trial").exists()


def patch_call(target, cwd):
    patch = "\n".join(["*** Begin Patch", f"*** Add File: {os.path.relpath(target, cwd)}", "+changed", "*** End Patch"])
    return {"cwd": str(cwd), "tool_name": "apply_patch", "tool_input": {"command": patch}}


def run_guard(payload, main):
    return subprocess.run([sys.executable, str(GUARD), "--codex", "--investigation", NAME, "--main", str(main)],
                          input=json.dumps(payload), capture_output=True, text=True, timeout=30)


def test_spec_guard_lets_a_codex_investigate_agent_write_in_its_trial_worktree(tmp_path):
    repo = repo_with_check(tmp_path)
    assert trial(repo, "start").returncode == 0
    tree = repo / "_dev/explore" / NAME / "trial"
    for target in (tree / "docs/specs/anything.md", tree / "tool.py", tree / NEEDED):
        allowed = run_guard(patch_call(target, tree), repo)
        assert allowed.returncode == 0, allowed.stderr
    redirected = run_guard({"cwd": str(tree), "tool_name": "Bash",
                            "tool_input": {"command": "echo changed > docs/specs/anything.md"}}, repo)
    assert redirected.returncode == 0, redirected.stderr
    outside = run_guard(patch_call(repo / "tool.py", repo), repo)
    assert outside.returncode == 2 and "outside _dev/explore/topic/" in outside.stderr


def test_setup_gives_a_new_repository_a_check_that_lists_failed_tests_and_keeps_one_it_made(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import setup_repo
    assert "-rfEs" in setup_repo.CHECK_LINE and not re.search(r"\s-rs\s", setup_repo.CHECK_LINE)
    assert "-rfEs" in (ROOT / ".agent-harness-check").read_text()
    made = tmp_path / "made"
    made.mkdir()
    old = made / ".agent-harness-check"
    old.write_text("python3 -m pytest -q -p no:cacheprovider -rs tests || [ $? -eq 5 ]\n")
    (made / "CONTRIBUTING.md").write_text("# Contributing\n")
    setup_repo.check_file(made)
    assert old.read_text() == "python3 -m pytest -q -p no:cacheprovider -rs tests || [ $? -eq 5 ]\n"
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    (fresh / "CONTRIBUTING.md").write_text("# Contributing\n")
    setup_repo.check_file(fresh)
    assert "-rfEs" in (fresh / ".agent-harness-check").read_text()

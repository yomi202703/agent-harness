"""Guards for an idea row dropped in the main checkout (docs/specs/row-queue.md item 3).

`drop` stores its record under `_dev/farm/records/`, which git ignores, while
`idea` and `merge` run in a worktree at main's HEAD that does not hold it yet.
"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from git_fixtures import isolate_git
from test_pr_landing import commit, git, write

ROOT = Path(__file__).resolve().parents[1]
KEPT, DROPPED = "t-ah-20260101-000001", "t-ah-20260101-000002"
TEXT = "A matter given up and taken up again."


def todo(root, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts/todo_v3.py"), *args, "--root", str(root)],
                          cwd=root, capture_output=True, text=True, check=False)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    isolate_git(monkeypatch, tmp_path)
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-qb", "main")
    git(root, "config", "user.name", "Dropped Rows Test")
    git(root, "config", "user.email", "dropped@example.invalid")
    write(root, ".gitignore", "/_dev/\n")
    write(root, ".agent-harness.json", json.dumps(dict(service="local", main_branch="main", landing_mode="pr")))
    for number, (row, text) in enumerate([(KEPT, "Another matter."), (DROPPED, TEXT)], 1):
        write(root, f"docs/rows/20260101-00000{number}.json", json.dumps(dict(
            id=row, spec=None, status="idea", depends_on=[], reason="", summary=text, summary_date="2026-01-01")))
    commit(root)
    done = todo(root, "drop", "--row", DROPPED, "--reason", "given up")
    assert done.returncode == 0, done.stderr
    return root


def test_the_text_of_a_dropped_row_is_recorded_again_as_a_new_row(repo):
    done = todo(repo, "idea", "--summary", TEXT)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["id"] != DROPPED


def test_a_dropped_row_is_not_merged(repo):
    done = todo(repo, "merge", "--row", KEPT, "--row", DROPPED)
    assert (done.returncode, f"{DROPPED} is dropped" in done.stderr) == (1, True)

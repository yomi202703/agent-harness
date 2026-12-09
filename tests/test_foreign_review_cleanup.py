import json
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "AGENTS.md").is_file())
sys.path.insert(0, str(ROOT / "harness/farm"))
import row_material
from git_fixtures import configure, reached_without_mark, unmarked

NAME = "example"


@pytest.fixture(autouse=True)
def without_mark(monkeypatch):
    # row_material.py removes the mark as it starts.
    reached_without_mark(monkeypatch)


def test_cleanup_leaves_a_same_named_review_of_another_repository(tmp_path, monkeypatch):
    # One agent-harness checkout serves every investigated repository.
    script = tmp_path / "agent-harness/scripts/investigate.py"
    script.parent.mkdir(parents=True)
    script.write_text("import time\ntime.sleep(60)\n")
    repos = {}
    for label, row in (("a", "ended-row"), ("b", "live-row")):
        repo = tmp_path / label
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
        configure(repo)
        directory = repo / row_material.EXPLORE / NAME
        directory.mkdir(parents=True)
        repos[label] = (repo, directory, row)
    repo_b, directory_b, _ = repos["b"]
    foreign = subprocess.Popen([sys.executable, str(script), "bare", "--name", NAME],
                               cwd=repo_b, start_new_session=True)
    try:
        (directory_b / "status.json").write_text(json.dumps(
            {"idea_row": "live-row", "state": "checking", "bare_pid": foreign.pid,
             "bare_group": foreign.pid}))
        repo_a, directory_a, _ = repos["a"]
        (directory_a / "status.json").write_text(json.dumps({"idea_row": "ended-row", "state": "idle"}))
        time.sleep(0.5)
        monkeypatch.setattr(row_material, "open_files", lambda: [])
        row_material.Removal(repo_a, "ended-row").run()
        assert foreign.poll() is None, "cleanup of repository a stopped repository b's review"
        assert not directory_a.exists()
    finally:
        foreign.kill()
        foreign.wait()

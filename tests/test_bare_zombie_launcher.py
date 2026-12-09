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


@pytest.fixture(autouse=True)
def without_mark(monkeypatch):
    # row_material.py removes the mark as it starts.
    reached_without_mark(monkeypatch)


def test_row_cleanup_preserves_scratch_when_the_detached_launcher_is_a_zombie(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    directory = repo / "_dev/explore/example"
    directory.mkdir(parents=True)
    status = directory / "status.json"
    scratch = tmp_path / "review-scratch"
    scratch.mkdir()
    index = directory / row_material.BARE_CODEX_SCRATCH
    index.write_text(f"{scratch}\n")
    row = "test-row"
    monkeypatch.setattr(row_material, "open_files", lambda: [])
    monkeypatch.setattr(row_material, "row_status", lambda *args: "done")
    wait_for_eof = [sys.executable, "-c", "import sys; sys.stdin.read()"]
    with subprocess.Popen(wait_for_eof, stdin=subprocess.PIPE, process_group=0) as launcher:
        with subprocess.Popen(wait_for_eof, stdin=subprocess.PIPE, process_group=launcher.pid) as member:
            launcher.stdin.close()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                state = subprocess.check_output(["ps", "-p", str(launcher.pid), "-o", "stat="], text=True)
                if state.strip().startswith("Z"):
                    break
                time.sleep(0.02)
            else:
                raise AssertionError("the exited launcher did not appear as a zombie")

            assert row_material.alive(-launcher.pid)
            assert member.poll() is None
            status.write_text(json.dumps({
                "idea_row": row, "runtime": "codex", "state": "checking",
                "bare_pid": launcher.pid, "bare_group": launcher.pid,
            }))
            removal = row_material.Removal(repo, row).run()
            assert status.exists(), "cleanup discarded the status while the review group was live"
            assert index.exists()
            assert scratch.exists()
            assert any(item["path"] == f"process group {launcher.pid}" for item in removal.kept)

    retried, = row_material.retry(repo)
    assert not retried.kept
    assert not scratch.exists()
    assert not directory.exists()

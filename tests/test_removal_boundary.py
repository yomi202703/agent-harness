import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "AGENTS.md").is_file())
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm")]
import row_material
from git_fixtures import configure, reached_without_mark, unmarked

@pytest.fixture(autouse=True)
def without_mark(monkeypatch):
    # row_material.py removes the mark as it starts.
    reached_without_mark(monkeypatch)


@pytest.fixture
def investigation(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    worktree = tmp_path / "worktree"
    spec = worktree / "docs/specs/example.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# example\n\n## Aim\n\n## Scope\n\nx\n\n## Verification\n\n- Test: x\n\n## Preconditions\n\n"
                    "## Narrow path\n\n## Constraints\n\n## Non-goals\n\n## Follow-ups\n")
    directory = repo / "_dev/explore/example"
    directory.mkdir(parents=True)
    status = directory / "status.json"
    status.write_text(json.dumps({
        "idea_row": "test-row", "spec": "docs/specs/example.md", "runtime": "codex",
        "worktree": str(worktree),
    }))
    monkeypatch.setattr(row_material.Removal, "investigation_worktree", lambda *args, **kwargs: True)
    monkeypatch.setattr(row_material, "open_files", lambda: [])
    monkeypatch.setattr(row_material, "row_status", lambda *args: "dropped")
    return repo, directory, status


def test_removal_retries_the_detached_group_after_its_launcher_exits(investigation, monkeypatch):
    repo, directory, status = investigation
    external = repo.parent / "external"
    external.mkdir()
    index = directory / row_material.BARE_CODEX_SCRATCH
    index.write_text(f"{external}\n")
    pid = 34567
    # A review run before docs/specs/review-rethink.md, whose launcher has
    # exited, left its detached group: what status.json and the process table
    # hold of it.
    processes = {pid: (1, "python3 scripts/investigate.py bare --name example")}
    stopped = []
    live_groups = {-pid}
    status.write_text(json.dumps({**json.loads(status.read_text()), "state": "checking", "bare_pid": pid,
                                  "bare_group": pid}))

    def stop(targets):
        stopped.append(targets)
        processes.clear()
        # A writer forked after the process snapshot and outlived the
        # review launcher. Its process group still belongs to the review.
        return [target for target in targets if target in live_groups]

    monkeypatch.setattr(row_material, "process_table", lambda: processes.copy())
    monkeypatch.setattr(row_material, "stop", stop)
    monkeypatch.setattr(row_material, "alive", live_groups.__contains__)

    row_material.Removal(repo, "test-row").run()
    assert stopped and -pid in stopped[-1], "cleanup missed a writer in the detached review group"
    assert all(path.exists() for path in (status, index, external))

    retried, = row_material.retry(repo)
    assert len(stopped) == 1, "cleanup must not signal an unverified process group"
    assert retried.kept
    assert all(path.exists() for path in (status, index, external))

    live_groups.clear()
    retried, = row_material.retry(repo)
    assert not retried.kept
    assert not external.exists()
    assert not directory.exists()

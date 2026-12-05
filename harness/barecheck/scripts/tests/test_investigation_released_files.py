from pathlib import Path
import subprocess
import sys

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "AGENTS.md").is_file())
sys.path.insert(0, str(ROOT / "harness/farm"))
import row_material
from git_fixtures import configure, reached_without_mark, unmarked


@pytest.fixture(autouse=True)
def without_mark(monkeypatch):
    # row_material.py removes the mark as it starts.
    reached_without_mark(monkeypatch)


def test_retry_prunes_released_files_while_another_log_is_open(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    row = "ended-row"
    directory = repo / row_material.EXPLORE / "example"
    directory.mkdir(parents=True)
    status = directory / "status.json"
    status.write_text('{"idea_row": "ended-row", "runtime": "codex"}')
    ledger = directory / "herdr" / "ledger.json"
    ledger.parent.mkdir()
    ledger.write_text('{"created": []}')
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    index = directory / row_material.BARE_CODEX_SCRATCH
    index.write_text(f"{scratch}\n")
    logs = directory / "logs"
    logs.mkdir()
    held_log = logs / "active.log"
    released_log = logs / "released.log"
    for path in (held_log, released_log):
        path.write_text("Review log")

    closed = subprocess.CompletedProcess([], 0, '{"result": {}}')
    open_paths = [scratch, held_log, released_log]
    monkeypatch.setattr(row_material.Removal, "discard_tabs", lambda self, path: closed if path.is_file() else None)
    monkeypatch.setattr(row_material, "open_files", lambda: [(12345, str(path)) for path in open_paths])
    monkeypatch.setattr(row_material, "process_table", lambda: {})
    monkeypatch.setattr(row_material, "row_status", lambda main, row_id: "done")

    first = row_material.Removal(repo, row).run()
    assert first.kept and all(path.exists() for path in (scratch, held_log, released_log))
    assert not ledger.exists()

    open_paths[:] = [held_log]
    second, = row_material.retry(repo)
    assert not scratch.exists()
    assert str(released_log) in second.removed
    assert not released_log.exists()
    assert held_log.exists() and status.exists()
    assert (repo / row_material.LEFTOVER / f"{row}.json").is_file()

    open_paths.clear()
    third, = row_material.retry(repo)
    assert not third.kept
    assert not directory.exists()
    assert not (repo / row_material.LEFTOVER / f"{row}.json").exists()

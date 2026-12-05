import json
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


def test_overlapping_cleanup_publishes_complete_retry_records(tmp_path, monkeypatch):
    repo = tmp_path.resolve() / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    row = "ended-row"
    investigation = repo / row_material.EXPLORE / "example"
    investigation.mkdir(parents=True)
    (investigation / "status.json").write_text(json.dumps({"idea_row": row, "runtime": "codex"}))
    scratch = repo.parent / "codex-scratch"
    scratch.mkdir()
    (investigation / row_material.BARE_CODEX_SCRATCH).write_text(f"{scratch}\n")
    open_files = [(12345, str(scratch))]
    monkeypatch.setattr(row_material, "open_files", lambda: open_files)
    monkeypatch.setattr(row_material, "process_table", lambda: {})
    monkeypatch.setattr(row_material, "row_status", lambda main, row_id: "done" if row_id == row else None)

    shorter = row_material.Removal(repo, row)
    shorter.keep(scratch, "open by a running process")
    longer = row_material.Removal(repo, row)
    longer.keep(scratch, "open by a running process (pid 12345)")
    longer.keep(investigation, "investigation material retained")
    leftover = repo / row_material.LEFTOVER / f"{row}.json"
    longer.settle()
    prior = leftover.read_bytes()
    open_path = Path.open
    discovered_during_write = None
    overlapped = False

    def open_with_overlap(path, mode="r", *args, **kwargs):
        nonlocal discovered_during_write, overlapped
        stream = open_path(path, mode, *args, **kwargs)
        publishing = mode == "w" and path.parent == leftover.parent and (
            path == leftover or path.name.startswith(f".{leftover.name}.")
        )
        if publishing and not overlapped:
            overlapped = True
            with monkeypatch.context() as reader:
                reader.setattr(row_material, "remove_rows", lambda main, rows, **_: rows)
                discovered_during_write = row_material.retry(repo)
            longer.settle()
        return stream

    with monkeypatch.context() as writer:
        writer.setattr(Path, "open", open_with_overlap)
        shorter.settle()

    assert overlapped
    retried, = row_material.retry(repo)
    assert retried.row == row
    assert retried.kept and scratch.is_dir()
    assert discovered_during_write == [row]
    assert len(leftover.read_bytes()) < len(prior)

    open_files.clear()
    released, = row_material.retry(repo)
    assert not released.kept
    assert not scratch.exists()
    assert not investigation.exists()
    assert not leftover.exists()

import errno
import json
from pathlib import Path
import shutil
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


@pytest.fixture
def cleanup(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    explore = repo / row_material.EXPLORE
    for name in ("example", "unrelated"):
        directory = explore / name
        directory.mkdir(parents=True)
        (directory / "status.json").write_text(json.dumps({"idea_row": "test-row"}))
    leftover = repo / row_material.LEFTOVER / "test-row.json"
    leftover.parent.mkdir(parents=True)
    leftover.write_text(json.dumps({"row": "test-row", "kept": [{"path": "earlier", "reason": "held"}]}))
    monkeypatch.setattr(row_material, "open_files", lambda: [])
    return repo, explore / "example", explore / "unrelated", leftover


@pytest.mark.parametrize("acquisition", [1, 2, 3], ids=["ending", "stop", "final"])
@pytest.mark.parametrize("disappearance", ["before-open", "after-open"])
def test_missing_investigation_does_not_interrupt_row_cleanup(
    cleanup, monkeypatch, acquisition, disappearance
):
    repo, directory, unrelated, leftover = cleanup
    lock = row_material.investigation_lock
    open_directory = lock.os.open
    acquisitions = 0

    def open_with_overlap(path, flags, *args, **kwargs):
        nonlocal acquisitions
        if path == directory and flags & lock.os.O_DIRECTORY:
            acquisitions += 1
            if acquisitions == acquisition:
                if disappearance == "before-open":
                    shutil.rmtree(directory)
                else:
                    fd = open_directory(path, flags, *args, **kwargs)
                    shutil.rmtree(directory)
                    return fd
        return open_directory(path, flags, *args, **kwargs)

    monkeypatch.setattr(lock.os, "open", open_with_overlap)
    removals = row_material.remove_rows(repo, ["test-row"])

    assert acquisitions >= acquisition
    assert len(removals) == 1, "a missing investigation aborted the row pass"
    assert not removals[0].kept
    assert not unrelated.exists()
    assert not leftover.exists()


@pytest.mark.parametrize("acquisition", [1, 2, 3], ids=["ending", "stop", "final"])
def test_replaced_investigation_is_preserved_and_reported(cleanup, monkeypatch, acquisition):
    repo, directory, unrelated, leftover = cleanup
    lock = row_material.investigation_lock
    open_directory = lock.os.open
    acquisitions = 0

    def replace_directory(path, flags, *args, **kwargs):
        nonlocal acquisitions
        if path == directory and flags & lock.os.O_DIRECTORY:
            acquisitions += 1
            if acquisitions == acquisition:
                # Keep the old inode alive and move it outside the exploration tree.
                if acquisition == 1:
                    fd = open_directory(path, flags, *args, **kwargs)
                directory.rename(repo.parent / "previous")
                directory.mkdir()
                (directory / "sentinel").write_text("new investigation")
                if acquisition == 1:
                    return fd
        return open_directory(path, flags, *args, **kwargs)

    monkeypatch.setattr(lock.os, "open", replace_directory)
    removals = row_material.remove_rows(repo, ["test-row"])

    assert acquisitions >= acquisition
    assert (directory / "sentinel").read_text() == "new investigation"
    assert len(removals) == 1
    assert not unrelated.exists()
    assert any(item["path"] == str(directory) and "replaced" in item["reason"]
               for item in json.loads(leftover.read_text())["kept"])


@pytest.mark.parametrize("acquisition", [1, 2, 3], ids=["ending", "stop", "final"])
def test_lock_error_is_reported_and_kept_for_retry(cleanup, monkeypatch, acquisition):
    repo, directory, unrelated, leftover = cleanup
    lock = row_material.investigation_lock
    open_directory = lock.os.open
    acquisitions = 0

    def fail_open(path, flags, *args, **kwargs):
        nonlocal acquisitions
        if path == directory and flags & lock.os.O_DIRECTORY:
            acquisitions += 1
            if acquisitions == acquisition:
                raise PermissionError(errno.EACCES, "lock open denied", path)
        return open_directory(path, flags, *args, **kwargs)

    monkeypatch.setattr(lock.os, "open", fail_open)
    removals = row_material.remove_rows(repo, ["test-row"])

    assert acquisitions >= acquisition
    assert len(removals) == 1
    assert directory.is_dir()
    assert not unrelated.exists()
    assert any(item["path"] == str(directory) and "lock open denied" in item["reason"]
               for item in json.loads(leftover.read_text())["kept"])


def test_investigation_removed_during_stops_does_not_interrupt_row_cleanup(cleanup, monkeypatch):
    repo, directory, unrelated, leftover = cleanup

    def discard_tabs(self, ledger):
        if directory in ledger.parents:
            shutil.rmtree(directory)

    monkeypatch.setattr(row_material.Removal, "discard_tabs", discard_tabs)
    removals = row_material.remove_rows(repo, ["test-row"])

    assert len(removals) == 1
    assert not removals[0].kept
    assert not directory.exists()
    assert not unrelated.exists()
    assert not leftover.exists()


def test_first_lock_does_not_mark_another_rows_replacement(cleanup, monkeypatch):
    repo, directory, unrelated, leftover = cleanup
    lock = row_material.investigation_lock
    open_directory = lock.os.open
    replaced = False

    def replace_directory(path, flags, *args, **kwargs):
        nonlocal replaced
        if path == directory and flags & lock.os.O_DIRECTORY and not replaced:
            directory.rename(repo.parent / "previous")
            directory.mkdir()
            (directory / "status.json").write_text('{"idea_row": "other-row"}')
            replaced = True
        return open_directory(path, flags, *args, **kwargs)

    monkeypatch.setattr(lock.os, "open", replace_directory)
    removals = row_material.remove_rows(repo, ["test-row"])

    assert replaced
    assert json.loads((directory / "status.json").read_text())["idea_row"] == "other-row"
    assert not (directory / lock.ENDING).exists()
    assert len(removals) == 1
    assert not unrelated.exists()
    assert not leftover.exists()


def test_retry_record_removed_by_overlapping_cleanup_is_skipped(cleanup, monkeypatch):
    repo, directory, unrelated, leftover = cleanup
    unlink = Path.unlink

    def unlink_with_overlap(path, missing_ok=False):
        if path == leftover:
            unlink(leftover)
        return unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink_with_overlap)
    removals = row_material.remove_rows(repo, ["test-row"])

    assert len(removals) == 1
    assert not directory.exists()
    assert not unrelated.exists()
    assert not leftover.exists()

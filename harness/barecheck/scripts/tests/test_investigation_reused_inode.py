import errno
import os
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


@pytest.mark.parametrize("phase", ["stop", "remove"])
def test_reused_inode_cannot_redirect_cleanup(tmp_path, monkeypatch, phase):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    directory = repo / row_material.EXPLORE / "example"
    directory.mkdir(parents=True)
    (directory / "status.json").write_text('{"idea_row": "ended-row", "runtime": "codex"}')
    original = directory.stat()
    replacement = None
    reused = False
    closed = []
    stopped = []
    processes = {}

    open_directory = os.open
    samestat = os.path.samestat

    def compare(left, right):
        if reused and ((samestat(left, original) and samestat(right, replacement))
                       or (samestat(right, original) and samestat(left, replacement))):
            return True
        return samestat(left, right)

    def replace_directory():
        nonlocal replacement, reused
        shutil.rmtree(directory)
        # Model a filesystem reassigning a freed inode. An open descriptor
        # still referencing the original directory prevents reuse.
        reused = True
        for number in os.listdir("/dev/fd"):
            try:
                entry = os.fstat(int(number))
            except OSError as exc:
                if exc.errno != errno.EBADF:
                    raise
            else:
                if samestat(entry, original):
                    reused = False
                    break
        directory.mkdir()
        (directory / "herdr").mkdir()
        (directory / "status.json").write_text('{"idea_row": "new-row", "runtime": "codex"}')
        (directory / "herdr" / "ledger.json").write_text('{"created": []}')
        processes[34567] = (1, "python3 scripts/investigate.py bare --name example")
        replacement = directory.stat()

    acquisitions = 0

    def open_with_replacement(path, flags, *args, **kwargs):
        nonlocal acquisitions
        if path == directory and flags & os.O_DIRECTORY:
            acquisitions += 1
            if acquisitions == (2 if phase == "stop" else 3):
                replace_directory()
        return open_directory(path, flags, *args, **kwargs)

    def discard_tabs(self, ledger):
        if ledger.is_file():
            closed.append(ledger)

    monkeypatch.setattr(os, "open", open_with_replacement)
    monkeypatch.setattr(os.path, "samestat", compare)
    monkeypatch.setattr(row_material.Removal, "discard_tabs", discard_tabs)
    monkeypatch.setattr(row_material, "stop", lambda targets: stopped.extend(targets) or [])
    monkeypatch.setattr(row_material, "process_table", lambda: processes.copy())
    monkeypatch.setattr(row_material, "open_files", lambda: [])

    removal = row_material.Removal(repo, "ended-row").run()

    assert replacement is not None
    assert (closed, stopped, directory.is_dir()) == ([], [], True)
    assert (directory / "herdr" / "ledger.json").is_file()
    assert any(item["path"] == str(directory) and "replaced" in item["reason"] for item in removal.kept)

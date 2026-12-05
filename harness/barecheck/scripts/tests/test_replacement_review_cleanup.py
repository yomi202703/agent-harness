from contextlib import contextmanager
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


def test_stale_cleanup_never_stops_a_replacement_investigation(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    directory = repo / row_material.EXPLORE / "example"
    directory.mkdir(parents=True)
    (directory / "status.json").write_text('{"idea_row": "ended-row", "runtime": "codex"}')
    unrelated = directory.with_name("unrelated")
    unrelated.mkdir()
    (unrelated / "status.json").write_text('{"idea_row": "ended-row"}')
    ledger = directory / "herdr" / "ledger.json"
    closed = []
    stopped = []
    processes = {}

    def discard_tabs(self, path):
        if path.is_file():
            closed.append(json.loads(path.read_text())["created"][0]["tab_id"])

    @contextmanager
    def replace_after_ending(self, path, *, expected=None):
        with lock(self, path, expected=expected) as identity:
            yield identity
        if (path == directory and expected is None
                and (directory / row_material.investigation_lock.ENDING).exists()):
            # Another cleanup finished with the old directory, then a new
            # row opened an investigation at the same name.
            directory.rename(tmp_path / "finished-investigation")
            ledger.parent.mkdir(parents=True)
            (directory / "status.json").write_text('{"idea_row": "new-row", "runtime": "codex"}')
            ledger.write_text('{"created": [{"tab_id": "replacement-tab"}]}')
            processes[34567] = (1, "python3 scripts/investigate.py bare --name example")

    lock = row_material.Removal.lock_investigation
    monkeypatch.setattr(row_material.Removal, "lock_investigation", replace_after_ending)
    monkeypatch.setattr(row_material.Removal, "discard_tabs", discard_tabs)
    monkeypatch.setattr(row_material, "stop", lambda targets: stopped.extend(targets) or [])
    monkeypatch.setattr(row_material, "process_table", lambda: processes.copy())
    monkeypatch.setattr(row_material, "open_files", lambda: [])

    removal = row_material.Removal(repo, "ended-row").run()

    assert (closed, stopped) == ([], []), "stale cleanup acted on the replacement's tab or review"
    assert not (directory / row_material.investigation_lock.ENDING).exists()
    assert ledger.is_file()
    assert not unrelated.exists()
    assert any(item["path"] == str(directory) and "replaced" in item["reason"] for item in removal.kept)

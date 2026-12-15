from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts",
                                              "harness/supervisor")]
import board_service
import board_store
import todo_v3


class Store:
    def __init__(self):
        self.tables = {}

    def all(self, table):
        return list(self.tables.get(table, {}).items())

    def delete(self, table, key):
        self.tables.get(table, {}).pop(key, None)

    def update(self, table, key, change):
        change(self.tables.setdefault(table, {}).setdefault(key, {}))


def test_an_answer_with_no_author_is_written_under_the_system_after_an_earlier_answer_by_an_agent_raised(
        tmp_path, monkeypatch):
    from farm import Farm
    import board_farm
    root = tmp_path / "repo"
    directory = root / "_dev/explore/alpha"
    directory.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (directory / "status.json").write_text(json.dumps({"agent_state": "discussing", "herdr": {"ledger": "x"},
                                                        "idea_row": "t-ah-00000000000000000000000000000001"}))
    state = tmp_path / "state"
    tid = board_service.ensure_investigation_thread(state, root, "alpha")
    agent = board_store.inv_key(root, "alpha")
    identity = "0123456789abcdef0123"
    items = root / "docs/human-input/items"
    items.mkdir(parents=True)
    (items / f"item-{identity}.json").write_text(json.dumps(dict(
        id=identity, type="ESCALATION", recipient="owner", rows=[], lane=None, decision="asked",
        evidence=dict(kind="board-up-main", author=agent, tid=tid))))
    monkeypatch.setattr(board_farm.records, "lanes", lambda root: [])
    farm = Farm.__new__(Farm)
    farm.directory, farm.store, farm.notify = state, Store(), lambda *args: None
    farm.board_sync(root)

    with pytest.raises(todo_v3.V3Error):
        farm.serve_answer("1", dict(kind="answer", repository=str(root), id=identity, text=" ", author=agent))
    farm.serve_answer("2", dict(kind="answer", repository=str(root), id=identity, text="TXT0001"))
    farm.board_sync(root)

    answer = next(text for text in board_store.read_thread(state, tid)["texts"] if text["kind"] == "answer")
    assert answer["author"] == "system"
    assert agent in answer["recipients"]

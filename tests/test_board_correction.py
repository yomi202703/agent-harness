from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts")]
import board_service
import board_store


def test_an_answered_item_of_an_investigation_with_no_lane_takes_a_correction_while_its_thread_is_open(tmp_path):
    root = tmp_path / "repo"
    directory = root / "_dev/explore/alpha"
    directory.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (directory / "status.json").write_text(json.dumps({"agent_state": "discussing", "herdr": {"ledger": "x"},
                                                        "idea_row": "t-ah-00000000000000000000000000000001"}))
    state = tmp_path / "state"
    tid = board_service.ensure_investigation_thread(state, root, "alpha")
    with board_store.locked(state, tid) as thread:
        thread["items"]["0123456789abcdef0123"] = dict(state="answered", recipient="main", type="ESCALATION")
    item = dict(id="0123456789abcdef0123", type="ESCALATION", status="answered", rows=[], lane=None,
                evidence=dict(kind="board-up-main", author=board_store.inv_key(root, "alpha"), tid=tid))

    assert board_service.correctable(state, root, item)


def test_the_answer_to_an_item_of_an_investigation_with_no_lane_is_written_to_its_thread(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "harness/supervisor"))
    import board_farm
    root = tmp_path / "repo"
    directory = root / "_dev/explore/alpha"
    directory.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (directory / "status.json").write_text(json.dumps({"agent_state": "discussing", "herdr": {"ledger": "x"},
                                                        "idea_row": "t-ah-00000000000000000000000000000001"}))
    state = tmp_path / "state"
    tid = board_service.ensure_investigation_thread(state, root, "alpha")
    item = dict(id="0123456789abcdef0123", type="ESCALATION", status="pending", rows=[], lane=None,
                decision="asked", evidence=dict(kind="board-up-main", author=board_store.inv_key(root, "alpha"),
                                                tid=tid))

    class Work(board_farm.BoardWork):
        directory = state

        @staticmethod
        def items_evidence(item):
            return item["evidence"]

    monkeypatch.setattr(board_farm.records, "lanes", lambda root: [])
    monkeypatch.setattr(board_farm.V, "input_records", lambda root: [item])
    Work().board_sync(root)
    item.update(status="answered", answer="TXT0001")
    Work().board_sync(root)

    thread = board_store.read_thread(state, tid)
    assert thread["items"][item["id"]]["state"] == "answered"
    assert any("TXT0001" in text["body"] for text in thread["texts"])

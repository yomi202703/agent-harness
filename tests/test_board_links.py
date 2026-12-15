from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts")]
import board_service
import board_store
import investigation_bare
import investigation_links


def repository(tmp_path: Path, *names: str) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for name in names:
        directory = root / "_dev/explore" / name
        directory.mkdir(parents=True)
        (directory / "status.json").write_text(json.dumps({"agent_state": "discussing", "herdr": {"ledger": "x"}}))
    return root


def test_a_refused_post_to_another_investigations_thread_leaves_no_participant_in_the_callers_thread(tmp_path):
    root = repository(tmp_path, "alpha", "beta")
    state = tmp_path / "state"
    mine = board_service.ensure_investigation_thread(state, root, "alpha")
    board_service.ensure_investigation_thread(state, root, "beta")
    caller = dict(kind="inv", repository=str(root), name="alpha")

    with pytest.raises(board_store.Refused):
        board_service.post(state, caller, text="hello", to=["nobody"], work="beta", repository=None, root=root)

    assert investigation_links.read(root) == []
    assert board_store.participant_keys(board_store.read_thread(state, mine)) == [
        board_store.inv_key(root, "alpha")], "a refused post made beta a participant of alpha's thread"


def test_the_bare_check_reads_the_links_of_an_investigation_linked_in_its_own_repository(tmp_path):
    root = repository(tmp_path, "alpha", "beta")
    (root / "_dev/explore/links.json").write_text(json.dumps({"links": [{"names": ["alpha", "beta"]}]}))

    assert investigation_bare.linked_specs(root, "alpha", {}) == []

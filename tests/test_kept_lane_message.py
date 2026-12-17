from __future__ import annotations

from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm")]
import kept

DATA = {"lane": "lane-1", "investigation": "alpha"}


@pytest.mark.parametrize("kind, wanted", [
    (kept.TESTS, "Lane tests: run with `"),
    (kept.LOOK, "Accepted by the owner: run `"),
])
def test_a_lane_stop_item_that_starts_a_round_keeps_what_its_kind_asks_of_the_agent(tmp_path, kind, wanted):
    evidence = dict(kind=kind, resume="lane", starts_round=True)
    lines = kept.what_to_do(tmp_path, DATA, evidence)
    assert any(line.startswith(wanted) for line in lines), lines
    assert any(line.startswith("Answering this item starts the lane's next round") for line in lines), lines

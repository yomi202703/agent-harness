from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "harness/farm"), str(ROOT)]
import kept
from harness.supervisor import supervisor

LANE, ITEM = "lane-1", "item-1"


def test_the_main_session_is_not_told_to_leave_an_item_to_the_agent_of_a_closed_lane(tmp_path):
    kept.write(tmp_path, {"lane": LANE, "investigation": "alpha", "closed": True,
                          "items": {ITEM: {"state": "ended", "parked": {"until": "the owner's step", "at": 1.0}}}})
    notice = dict(repository=str(tmp_path), record=dict(lane=LANE, id=ITEM, kept="alpha"))
    text = supervisor.agent_case(notice)
    assert "leaves it to that agent" not in text, text
    assert "this session answers it in that agent's place" in text, text

from __future__ import annotations

import contextlib
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts")]
sys.path.insert(0, str(ROOT))
import _turn
import kept
import lane_agent

LANE, ITEM, ASKED = "lane-1", "item-1", "the item"


def test_an_item_whose_answer_is_recorded_after_the_agents_turn_ended_is_typed_once(tmp_path, monkeypatch):
    clock = dict(now=1000.0)
    agent = dict(status="idle", seq=1)
    sent, queue = [], dict(status="pending")
    kept.write(tmp_path, {"lane": LANE, "investigation": "alpha", "testing": None, "items": {ITEM: {"state": "new"}}})

    def send(root, name, herdr, text, lock):
        assert agent["status"] in _turn.FREE
        sent.append(text)
        agent.update(status="working", seq=agent["seq"] + 1)
        return "started", ""

    monkeypatch.setattr(_turn, "observe", lambda herdr: (agent["status"], agent["seq"]))
    monkeypatch.setattr(_turn, "send", send)
    monkeypatch.setattr(_turn, "sending", lambda root, name: contextlib.nullcontext(0))
    monkeypatch.setattr(_turn, "moved", lambda herdr: False)
    monkeypatch.setattr(_turn, "turn_failure", lambda herdr, provider: None)
    monkeypatch.setattr(_turn, "background_work", lambda herdr, since, wait=True: (False, None))
    monkeypatch.setattr(kept, "status_of", lambda root, name: dict(herdr=dict(ledger="ledger"), provider="claude",
                                                                    escalations=0))
    monkeypatch.setattr(kept, "message", lambda root, data, item: ASKED)
    monkeypatch.setattr(lane_agent, "time", SimpleNamespace(time=lambda: clock["now"], sleep=lambda seconds: None))
    monkeypatch.setattr(lane_agent, "lane_record", lambda root, lane: {})
    monkeypatch.setattr(lane_agent.Carrier, "queue_item",
                        lambda carrier: dict(id=ITEM, status=queue["status"], decision="decide"))
    carrier = lane_agent.Carrier(tmp_path, LANE, ITEM)

    def run(seconds):
        for _ in range(int(seconds / .5)):
            clock["now"] += .5
            carrier.step()

    run(1)
    run(22)
    agent.update(status="done", seq=agent["seq"] + 1)
    run(3)
    queue["status"] = "answered"
    run(4)
    assert sent == [ASKED]
    assert kept.load(tmp_path, LANE)["items"][ITEM]["state"] == "ended"

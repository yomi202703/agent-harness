from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm", "harness/workers/scripts")]
sys.path.insert(0, str(ROOT))
from git_fixtures import MARK
from inv_toolkit_support import investigation
from supervisor_support import engine
from harness.supervisor import store, supervisor
import _turn
import investigation_states
import kept
import lane_agent






def test_a_waiting_delivery_waits_for_the_stop_report_of_the_turn_the_agent_was_busy_with(tmp_path, monkeypatch):
    investigation(tmp_path, "alpha", "row", session="one")
    since = time.time()
    kept.write(tmp_path, {"lane": "lane-1", "investigation": "alpha", "testing": None,
                          "items": {"item-1": {"state": "delivered", "redeliver": True, "since": since,
                                               "escalations": 0}}})
    stopped = time.time() + .5
    sent = []
    monkeypatch.setenv("AGENT_HARNESS_STOP_REPORT_WAIT_S", "5")
    monkeypatch.setattr(_turn, "observe", lambda herdr: ("done", 5))
    monkeypatch.setattr(_turn, "send", lambda root, name, herdr, text, lock: sent.append(text) or ("started", ""))
    monkeypatch.setattr(_turn, "registry_state", lambda: {"stops": {"claude:one": dict(
        at=stopped, background=[dict(id="a", type="shell")])}} if time.time() >= stopped else {})
    monkeypatch.setattr(kept, "message", lambda root, data, item: "the item")
    monkeypatch.setattr(lane_agent, "lane_record", lambda root, lane: {})
    monkeypatch.setattr(lane_agent.Carrier, "queue_item", lambda self: {"id": "item-1", "status": "pending"})

    lane_agent.Carrier(tmp_path, "lane-1", "item-1").step()
    item = kept.load(tmp_path, "lane-1")["items"]["item-1"]
    assert not sent and item["state"] == "delivered" and not item["redeliver"]


def test_the_turn_the_vendor_woke_while_a_waiting_delivery_waited_counts(tmp_path, monkeypatch):
    investigation(tmp_path, "alpha", "row", session="one")
    agent, stops, sent = {}, {}, []
    monkeypatch.setenv("AGENT_HARNESS_STOP_REPORT_WAIT_S", "0")
    monkeypatch.setattr(_turn, "observe", lambda herdr: (agent["status"], agent["seq"]))
    monkeypatch.setattr(_turn, "send", lambda root, name, herdr, text, lock: sent.append(text) or ("started", ""))
    monkeypatch.setattr(_turn, "turn_failure", lambda herdr, provider: None)
    monkeypatch.setattr(_turn, "registry_state", lambda: {"stops": dict(stops)})
    monkeypatch.setattr(kept, "message", lambda root, data, item: "the item")
    monkeypatch.setattr(lane_agent, "lane_record", lambda root, lane: {})
    monkeypatch.setattr(lane_agent.Carrier, "queue_item", lambda self: {"id": "item-1", "status": "pending"})

    for taken_over in (False, True):
        since = time.time() - 10
        kept.write(tmp_path, {"lane": "lane-1", "investigation": "alpha", "testing": None,
                              "items": {"item-1": {"state": "delivered", "redeliver": True, "since": since,
                                                   "escalations": 0}}})
        agent.update(status="working", seq=10)
        stops["claude:one"] = dict(at=since + 1, background=[dict(id="a", type="shell")])
        sent.clear()
        carrier = lane_agent.Carrier(tmp_path, "lane-1", "item-1")
        carrier.step()
        assert not sent
        if taken_over:
            carrier = lane_agent.Carrier(tmp_path, "lane-1", "item-1")
        agent.update(status="done", seq=11)
        stops["claude:one"] = dict(at=time.time(), background=[])
        carrier.step()
        assert sent == ["the item"] and kept.load(tmp_path, "lane-1")["items"]["item-1"]["state"] == "again"


def test_a_waiting_delivery_does_not_take_the_end_herdr_has_yet_to_show_for_the_woken_turns(tmp_path, monkeypatch):
    investigation(tmp_path, "alpha", "row", session="one")
    since = time.time() - 10
    kept.write(tmp_path, {"lane": "lane-1", "investigation": "alpha", "testing": None,
                          "items": {"item-1": {"state": "delivered", "since": since, "escalations": 0}}})
    agent, stops, sent, handed = dict(status="done", seq=9), {}, [], []
    monkeypatch.setenv("AGENT_HARNESS_STOP_REPORT_WAIT_S", "0")
    monkeypatch.setattr(_turn, "observe", lambda herdr: (agent["status"], agent["seq"]))
    monkeypatch.setattr(_turn, "send", lambda root, name, herdr, text, lock: sent.append(text) or ("started", ""))
    monkeypatch.setattr(_turn, "turn_failure",
                        lambda herdr, provider: agent["seq"] == 9 and agent.update(status="working", seq=10))
    monkeypatch.setattr(_turn, "registry_state", lambda: {"stops": dict(stops)})
    monkeypatch.setattr(kept, "message", lambda root, data, item: "the item")
    monkeypatch.setattr(lane_agent, "lane_record", lambda root, lane: {})
    monkeypatch.setattr(lane_agent.Carrier, "queue_item", lambda self: {"id": "item-1", "status": "pending"})
    monkeypatch.setattr(investigation_states, "hand_over", handed.append)

    def item():
        return kept.load(tmp_path, "lane-1")["items"]["item-1"]

    stops["claude:one"] = dict(at=since + 1, background=[])
    carrier = lane_agent.Carrier(tmp_path, "lane-1", "item-1")
    carrier.step()
    assert not sent and item()["redeliver"]
    stops["claude:one"] = dict(at=time.time(), background=[dict(id="a", type="shell")])
    carrier.step()
    agent.update(status="done", seq=11)
    carrier.step()
    carrier.step()
    assert not sent and not handed and item()["state"] == "delivered"
    agent.update(status="working", seq=12)
    carrier.step()
    agent.update(status="done", seq=13)
    stops["claude:one"] = dict(at=time.time(), background=[])
    carrier.step()
    assert sent == ["the item"] and item()["state"] == "again"

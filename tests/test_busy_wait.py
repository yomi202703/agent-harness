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
from test_inv_toolkit import investigation
from test_supervisor import engine
from harness.supervisor import store, supervisor
import _turn
import investigation_states
import kept
import lane_agent


def test_a_stop_reports_its_running_background_work_even_when_the_waiter_lock_is_held(engine):
    lock_path = supervisor.addressed_path(engine.directory, "claude:one", ".lock")
    lock_path.parent.mkdir(exist_ok=True)
    stop = dict(session_id="one", background_tasks=[
        dict(id="a", type="shell", status="running", command="not to be reported"),
        dict(id="b", type="subagent", status="running"),
        dict(id="c", type="shell", status="completed")])
    env = dict(os.environ, AGENT_SUPERVISOR_STATE_DIR=str(engine.directory),
               STAND_IN_RUN=str(ROOT / "harness/hooks/supervisor_waiter.py"), STAND_IN_TERMINAL="1", **{MARK: "1"})
    with lock_path.open("a") as lock:
        fcntl.lockf(lock, fcntl.LOCK_EX)
        # As under an interactive `claude`: a parent with a controlling terminal of its own.
        done = subprocess.run([sys.executable, str(ROOT / "tests/stand_in_parent.py")], input=json.dumps(stop),
                              capture_output=True, text=True, env=env, timeout=10, start_new_session=True)
    assert done.returncode == 0 and not done.stdout and not done.stderr
    reader = store.Store(engine.directory, readonly=True)
    try:
        [(_, request)] = reader.all("requests")
    finally:
        reader.close()
    engine.handle(request["message"])
    assert engine.s["stops"]["claude:one"]["background"] == [dict(id="a", type="shell"),
                                                             dict(id="b", type="subagent")]


def test_a_turn_end_with_background_work_leaves_the_item_and_sends_nothing(engine, tmp_path, monkeypatch):
    investigation(tmp_path, "alpha", "row", session="one")
    kept.write(tmp_path, {"lane": "lane-1", "investigation": "alpha", "testing": None,
                          "items": {"item-1": {"state": "new"}}})
    agent = dict(status="idle", seq=1)
    sent, handed = [], []
    monkeypatch.setenv("AGENT_SUPERVISOR_STATE_DIR", str(engine.directory))
    monkeypatch.setenv("AGENT_HARNESS_STOP_REPORT_WAIT_S", "0")
    monkeypatch.setattr(_turn, "observe", lambda herdr: (agent["status"], agent["seq"]))
    monkeypatch.setattr(_turn, "send", lambda root, name, herdr, text, lock: sent.append(text) or ("started", ""))
    monkeypatch.setattr(_turn, "turn_failure", lambda herdr, provider: None)
    monkeypatch.setattr(kept, "message", lambda root, data, item: "the item")
    monkeypatch.setattr(lane_agent, "lane_record", lambda root, lane: {})
    monkeypatch.setattr(lane_agent.Carrier, "queue_item", lambda self: {"id": "item-1", "status": "pending"})
    monkeypatch.setattr(investigation_states, "hand_over", handed.append)

    def turn_ends(*background):
        agent.update(status="done", seq=agent["seq"] + 2)
        engine.handle(dict(op="background", session_id="one", observed_at=time.time(),
                           background=[dict(id=each, type="shell") for each in background]))
        engine.registry.save()

    def item():
        return kept.load(tmp_path, "lane-1")["items"]["item-1"]

    carrier = lane_agent.Carrier(tmp_path, "lane-1", "item-1")
    carrier.step()
    assert item()["state"] == "delivered" and len(sent) == 1
    for _ in range(3):
        turn_ends("a")
        carrier.step()
        carrier.step()
        assert item()["state"] == "delivered" and len(sent) == 1 and not handed
    carrier = lane_agent.Carrier(tmp_path, "lane-1", "item-1")
    carrier.step()
    assert item()["state"] == "delivered" and len(sent) == 1
    turn_ends()
    carrier.step()
    assert item()["state"] == "again" and len(sent) == 2
    turn_ends("a")
    carrier.step()
    assert item()["state"] == "again" and len(sent) == 2 and not handed
    agent.update(seq=agent["seq"] + 2)
    carrier.step()
    carrier.step()
    assert item()["state"] == "again" and len(sent) == 2 and not handed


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

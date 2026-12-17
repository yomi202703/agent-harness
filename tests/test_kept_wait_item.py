from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts")]
sys.path.insert(0, str(ROOT))
import _turn
import investigation_states
import kept
import lane_agent
from harness.supervisor import page_view

LANE, ITEM, ASKED = "lane-1", "item-1", "the item"


class World:
    def __init__(self, root: Path, monkeypatch):
        self.root = root
        self.now = 1000.0
        self.agent = dict(status="idle", seq=1, ending=None, ended_at=0.0, background=False)
        self.report = None
        self.gone = self.unshown = self.moved = False
        self.refusal = self.vanishes = None
        self.escalations = 0
        self.item = "pending"
        self.runs, self.produced, self.sent, self.handed = [], [], [], []
        self.carrier = None
        kept.write(root, {"lane": LANE, "investigation": "alpha", "testing": None,
                          "items": {ITEM: {"state": "new"}}})
        patch = monkeypatch.setattr
        patch(_turn, "observe", self.observe)
        patch(_turn, "send", self.send)
        patch(_turn, "sending", lambda root, name: contextlib.nullcontext(0))
        patch(_turn, "moved", lambda herdr: self.moved)
        patch(_turn, "turn_failure", self.turn_failure)
        patch(_turn, "background_work", self.background_work)
        patch(kept, "status_of", lambda root, name: dict(herdr=dict(ledger="ledger"), provider="claude",
                                                          escalations=self.escalations))
        patch(kept, "message", lambda root, data, item: ASKED)
        patch(lane_agent, "time", SimpleNamespace(time=lambda: self.now, sleep=lambda seconds: None))
        patch(lane_agent, "alive", lambda pid: pid in self.runs)
        patch(lane_agent, "lane_record", lambda root, lane: {})
        patch(lane_agent.Carrier, "queue_item",
              lambda carrier: dict(id=ITEM, status=self.item, decision="decide"))
        patch(investigation_states, "hand_over", self.handed.append)


    def observe(self, herdr):
        if self.gone:
            return _turn.GONE, None
        if self.unshown or self.moved:
            return _turn.UNSHOWN, None
        return self.agent["status"], self.agent["seq"]

    def turn_failure(self, herdr, provider):
        return None if self.agent["ending"] in (None, "completed") else self.agent["ending"]

    def background_work(self, herdr, since, wait=True):
        if self.report and self.report[1] > since:
            return self.report
        return False, None

    def send(self, root, name, herdr, text, lock):
        if self.refusal:
            if self.vanishes:
                setattr(self, self.vanishes, True)
            return self.refusal, f"refused as {self.refusal}"
        assert self.observe(herdr)[0] in _turn.FREE, "sent to an agent that was not free"
        self.sent.append(text)
        self.begin()
        return "started", ""

    def begin(self):
        self.agent.update(status="working", seq=self.agent["seq"] + 1, ending=None, background=False)


    def happen(self, event, *args):
        self.now += 1
        free = self.agent["status"] in _turn.FREE and not (self.gone or self.unshown or self.moved)
        working = self.agent["status"] == "working"
        if event == "start" and free:
            self.begin()
        elif event == "end" and working:
            ending, background = args
            self.agent.update(status="done", seq=self.agent["seq"] + 1, ending=ending, ended_at=self.now,
                              background=background and ending == "completed")
            if ending == "completed":
                self.report = (self.agent["background"], self.now)
        elif event == "escalate" and working:
            self.escalations += 1
        elif event == "gone":
            self.gone = True
        elif event == "unshown":
            self.unshown = True
        elif event == "moved":
            self.moved = True
        elif event == "back":
            self.gone = self.unshown = self.moved = False
        elif event == "refuse":
            self.refusal = args[0]
        elif event == "accept":
            self.refusal = None
        elif event == "later":
            self.now += 700
        elif event in ("tests", "tests-end", "tests-die"):
            self.lane_run(event)

    def lane_run(self, event):
        with kept.locked(self.root, LANE) as data:
            run = data["testing"]
            if event == "tests" and not run:
                self.runs.append(len(self.produced) + 1)
                data["testing"] = dict(item=ITEM, pid=self.runs[-1], started_at="now")
            elif event == "tests-end" and run and run["pid"] in self.runs:
                self.runs.remove(run["pid"])
                self.produced.append(f"result {run['pid']} of the lane tests")
                data["testing"] = None
                data["items"][ITEM].setdefault("results", []).append(self.produced[-1])
            elif event == "tests-die" and run and run["pid"] in self.runs:
                self.runs.remove(run["pid"])
                self.produced.append("The run of the lane tests ended without a result")


    def replace(self):
        self.carrier = None

    def step(self, times=1):
        for _ in range(times):
            if self.carrier is None:
                self.carrier = lane_agent.Carrier(self.root, LANE, ITEM)
            self.now += .2
            self.carrier.step()

    def record(self):
        return kept.load(self.root, LANE)["items"][ITEM]

    def delivered(self, result):
        return sum(result in text for text in self.sent)

    def unsent(self):
        record = self.record()
        return lane_agent.results_of(record)


def script(world, events):
    for event in events:
        if event == "replace":
            world.replace()
        elif event == "step":
            world.step()
        else:
            world.happen(*event)


DELIVERED = ["step", "step"]


WAITING = {
    "an error stopped it": (DELIVERED + [("end", "failed", False), "step"], "エラーで止まった", ()),
    "the owner stopped it": (DELIVERED + [("end", "interrupted", False), "step"], "中断された", ()),
    "gone at the first sending": ([("gone",), "step"], "エージェントがいない", [("back",)]),
    "moved away": (DELIVERED + [("moved",), "step"], "バックグラウンドに移った", [("back",)]),
    "not to be read": (DELIVERED + [("unshown",), "step"], "状態が読めない", [("back",)]),
    "not sent": ([("refuse", "unsent"), "step"], "送信に失敗", [("accept",), ("later",)]),
    "not seen to start": ([("refuse", "unstarted"), "step"], "着手が確認できない", [("accept",), ("later",)]),
    "gone while sending": ([("vanish", "gone"), ("refuse", "unsent"), "step"], "エージェントがいない",
                           [("back",), ("accept",), ("later",)]),
    "moved while sending": ([("vanish", "moved"), ("refuse", "unsent"), "step"], "バックグラウンドに移った",
                            [("back",), ("accept",), ("later",)]),
    "the lane tests run": (DELIVERED + [("tests",), ("end", "completed", False), "step"], "テストの終了を", ()),
    "it asks the owner": (DELIVERED + [("escalate",), ("end", "completed", False), "step"], "オーナーの回答", ()),
    "background work runs": (DELIVERED + [("end", "completed", True), "step"], "バックグラウンド作業", ()),
    "two turns without an answer": (DELIVERED + [("end", "completed", False), "step", "step",
                                                 ("end", "completed", False), "step"], "回答せずに", ()),
    "not yet delivered": ([("start",), "step"], "届けるのを待って", ()),
    "delivered": (DELIVERED, "エージェントの回答を待っています", ()),
}






STALE_REPORT = {
    "an error": ([("end", "completed", True), ("start",), ("end", "failed", False)], "error"),
    "the owner": ([("end", "completed", True), ("start",), ("end", "interrupted", False)], "interrupted"),
    "an error, after a turn without an answer": ([("refuse", "unsent"), ("end", "completed", False), "step",
                                             ("start",), ("end", "completed", True), ("start",),
                                             ("end", "failed", False), ("accept",), ("later",)], "error"),
}


@pytest.mark.parametrize("name", STALE_REPORT)
def test_a_turn_that_did_not_complete_is_judged_by_how_it_ended_not_by_an_earlier_turns_background_work(
        name, tmp_path, monkeypatch):
    events, stopped = STALE_REPORT[name]
    world = World(tmp_path, monkeypatch)
    script(world, DELIVERED + events + ["step", "step", "step"])

    record = world.record()
    assert world.sent == [ASKED] and world.unsent() == world.produced and not world.handed, (world.sent, record)
    assert (record["state"], record.get("stopped")) == ("delivered", stopped), record


def said(*words):
    return dict(role="user", content=[dict(type="text", text=each) for each in words])


ANSWERED = dict(type="assistant", message=dict(role="assistant", content=[dict(type="text", text="done")]))
ERRED = dict(type="assistant", isApiErrorMessage=True, error="server_error",
             message=dict(role="assistant", content=[dict(type="text", text="API Error: 500")]))
LIMITED = dict(ERRED, error="rate_limit")
STOPPED = dict(type="user", message=said("[Request interrupted by user]"))
STOPPED_AT_A_TOOL = dict(type="user", message=said("[Request interrupted by user for tool use]"))
ASKED_AGAIN = dict(type="user", message=dict(role="user", content="go on"))
LOCAL = [dict(type="user", message=dict(role="user", content=f"<{tag}>x</{tag}>"))
         for tag in ("command-name", "local-command-stdout")]
ASIDE = dict(STOPPED, isSidechain=True)
BOOKKEEPING = dict(type="system", subtype="turn_duration")





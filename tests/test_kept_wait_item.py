"""Guards for docs/specs/kept-wait.md item 2, "A kept item never goes to the main session".

The lane-agent step is the real one. The agent it carries to, the clock and the runs of the lane tests are
simulated: each event is something the agent, the owner or the machine does between two passes of the step."""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts")]
sys.path.insert(0, str(ROOT))
import _turn  # noqa: E402
import investigation_states  # noqa: E402
import kept  # noqa: E402
import lane_agent  # noqa: E402
from harness.supervisor import page_view  # noqa: E402

LANE, ITEM, ASKED = "lane-1", "item-1", "the item"
ENDINGS = ("completed", "interrupted", "failed", "usage_limit")


class World:
    def __init__(self, root: Path, monkeypatch):
        self.root = root
        self.now = 1000.0
        self.agent = dict(status="idle", seq=1, ending=None, ended_at=0.0, background=False)
        self.report = None  # the Stop report of the last turn that completed: (background running, at)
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

    # The agent.

    def observe(self, herdr):
        if self.gone:
            return _turn.GONE, None
        if self.unshown or self.moved:
            return _turn.UNSHOWN, None
        return self.agent["status"], self.agent["seq"]

    def turn_failure(self, herdr, provider):
        return None if self.agent["ending"] in (None, "completed") else self.agent["ending"]

    def background_work(self, herdr, since, wait=True):
        # A turn an error ended or the owner stopped brings no Stop report: the last one stays the Supervisor's.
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

    # What happens between two passes.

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

    # The step.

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
    """Run EVENTS: a tuple is something that happens, `step` a pass of the step, `replace` another step in its
    place."""
    for event in events:
        if event == "replace":
            world.replace()
        elif event == "step":
            world.step()
        else:
            world.happen(*event)


DELIVERED = ["step", "step"]
SCENARIOS = {
    "waits after an error": (
        DELIVERED + [("end", "failed", False), "step", "step"],
        ["step", "step", ("start",), "step", ("end", "completed", False), "step", "step"],
        lambda record: record["stopped"] == "error"),
    "its redelivery used": (
        DELIVERED + [("end", "completed", False), "step", "step"],
        ["step", ("end", "completed", False), "step", "step"],
        lambda record: record["state"] == "again" and record["redelivered"]),
    "a result waits unsent": (
        DELIVERED + [("tests",), ("end", "completed", False), "step", ("refuse", "unsent"), ("tests-end",), "step"],
        ["step", ("accept",), ("later",), "step", "step"],
        lambda record: record["results"]),
    "a turn starts and ends with no step running": (
        DELIVERED + [("end", "completed", True), "step", "step"],
        [("start",), ("end", "completed", False), "step", "step"],
        lambda record: record["background"]),
}


@pytest.mark.parametrize("name", SCENARIOS)
def test_a_replaced_step_sends_and_records_what_the_step_it_replaced_would(name, tmp_path, monkeypatch):
    before, after, reached = SCENARIOS[name]
    seen = []
    for replaced in (False, True):
        with monkeypatch.context() as patched:
            world = World(tmp_path / str(replaced), patched)
            script(world, before)
            assert reached(world.record()), world.record()
            sent_before = len(world.sent)
            if replaced:
                world.replace()
            script(world, after)
            seen.append((world.sent, world.record(), world.handed))
    assert seen[0] == seen[1]
    if name == "a turn starts and ends with no step running":
        assert len(seen[1][0]) == sent_before + 1  # the turn was judged: delivered once again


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


@pytest.mark.parametrize("name", WAITING)
def test_the_page_says_what_an_item_waits_on_and_an_item_that_could_not_be_sent_is_sent_later(name, tmp_path,
                                                                                             monkeypatch):
    events, says, heals = WAITING[name]
    world = World(tmp_path, monkeypatch)
    for event in events:
        if event != "step" and event[0] == "vanish":
            world.vanishes = event[1]
        else:
            script(world, [event])

    [line] = page_view.waits(str(world.root), LANE)
    assert says in line, (line, world.record())
    assert not any(vendor in line.lower() for vendor in ("claude", "codex"))
    assert not world.handed

    if heals:
        sent, world.vanishes = len(world.sent), None
        script(world, [*heals, "step", "step"])
        # What never reached the agent reaches it now; what had reached it is not sent again.
        assert len(world.sent) == (sent or 1), world.record()
        [line] = page_view.waits(str(world.root), LANE)
        assert says not in line

    world.item = "answered"
    world.step()
    assert page_view.waits(str(world.root), LANE) == []


def test_a_result_that_ends_while_an_error_is_waited_out_is_sent_after_the_next_turn_in_place_of_the_item(
        tmp_path, monkeypatch):
    world = World(tmp_path, monkeypatch)
    script(world, DELIVERED + [("end", "failed", False), "step", ("tests",), ("tests-end",), "step", "step"])
    [result] = world.produced
    assert world.sent == [ASKED] and world.unsent() == [result], world.record()

    script(world, [("start",), "step", ("end", "completed", False), "step", "step"])
    assert len(world.sent) == 2 and result in world.sent[1] and "decide" in world.sent[1], world.sent
    assert not world.unsent()

    # The result stood for the item's delivery again, so a turn without an answer brings nothing more.
    script(world, [("end", "completed", False), "step", "step"])
    assert len(world.sent) == 2 and world.record()["silent"], world.record()


# Two turns end between two passes of the step: one that completed leaving background work running, then one
# that the agent started and an error ended or the owner stopped. The Stop report is the first turn's, and the
# last turn is judged by how it ended: after an error nothing is sent, a result of the lane tests included, and
# after a stop not the item.
STALE_REPORT = {
    "an error": ([("end", "completed", True), ("start",), ("end", "failed", False), ("tests",), ("tests-end",)],
                 "error"),
    "the owner": ([("end", "completed", True), ("start",), ("end", "interrupted", False)], "interrupted"),
    "an error, with a delivery again due": ([("refuse", "unsent"), ("end", "completed", False), "step",
                                             ("start",), ("end", "completed", True), ("start",),
                                             ("end", "failed", False), ("accept",), ("later",), ("tests",),
                                             ("tests-end",)], "error"),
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


# What the agent did between a delivery again that could not be sent and the first pass at which it can be, what
# is sent then, and the item's state.
SINCE = {
    "nothing": ([], [ASKED], "again", None),
    "a turn an error ended": ([("start",), ("end", "failed", False)], [], "delivered", "error"),
    "a turn the owner stopped": ([("start",), ("end", "interrupted", False)], [], "delivered", "interrupted"),
    "a question to the owner": ([("start",), ("escalate",), ("end", "completed", False)], [], "asked", None),
    "a question to the owner, in a turn still running at that pass": (
        [("start",), ("escalate",), ("accept",), ("later",), "step", ("end", "completed", False)], [], "asked", None),
    "the lane tests, still running": ([("tests",)], [], "testing", None),
    "the lane tests, ended": ([("tests",), ("tests-end",)], ["result 1"], "delivered", None),
    "background work, still running": ([("start",), ("end", "completed", True)], [], "delivered", None),
}


@pytest.mark.parametrize("name", SINCE)
def test_a_delivery_again_that_could_not_be_sent_is_judged_by_what_the_agent_did_since(name, tmp_path,
                                                                                      monkeypatch):
    since, sends, state, stopped = SINCE[name]
    world = World(tmp_path, monkeypatch)
    script(world, DELIVERED + [("refuse", "unsent"), ("end", "completed", False), "step"])
    assert world.sent == [ASKED]

    script(world, [*since, ("accept",), ("later",), "step", "step"])

    assert len(world.sent) == 1 + len(sends), world.sent
    assert all(said in sent for said, sent in zip(sends, world.sent[1:])), world.sent
    record = world.record()
    assert (record["state"], record.get("stopped")) == (state, stopped) and not world.handed, record


@pytest.mark.parametrize("held, state", [(("escalate",), "asked"), (("tests",), "testing")], ids=["asked", "testing"])
def test_an_item_delivered_again_is_not_delivered_again_after_asked_or_testing(held, state, tmp_path, monkeypatch):
    world = World(tmp_path, monkeypatch)
    script(world, DELIVERED + [("end", "completed", False), "step", "step"])
    assert world.sent == [ASKED, ASKED]

    script(world, [held, ("end", "completed", False), "step"])
    assert world.record()["state"] == state
    script(world, [("tests-die",), ("start",), "step", ("end", "completed", False), "step", "step"])

    assert world.sent.count(ASKED) == 2 and not world.handed, world.sent


def test_a_run_of_the_lane_tests_keeps_the_results_not_yet_sent(tmp_path, monkeypatch):
    kept.write(tmp_path, {"lane": LANE, "investigation": "alpha", "testing": dict(item=ITEM, pid=os.getpid()),
                          "items": {ITEM: {"state": "delivered", "results": ["an earlier result"]}}})
    monkeypatch.setattr(lane_agent.signal, "signal", lambda *args: None)
    monkeypatch.setattr(lane_agent, "worktree_of_lane", lambda root, lane: root)
    monkeypatch.setattr(lane_agent.T, "run", lambda *args: {})
    monkeypatch.setattr(lane_agent.T, "summary", lambda results: "a later summary")

    lane_agent.run_tests(SimpleNamespace(lane=LANE, id=ITEM), tmp_path)

    record = kept.load(tmp_path, LANE)
    earlier, later = lane_agent.results_of(record["items"][ITEM])
    assert earlier == "an earlier result" and "a later summary" in later and record["testing"] is None


def events_of(seed):
    rng = random.Random(seed)
    choices = ([("start",)] * 4 + [("end", ending, background) for ending in ENDINGS for background in (False, True)]
               + [("escalate",), ("tests",), ("tests",), ("tests-end",), ("tests-end",), ("tests-die",), ("gone",),
                  ("unshown",), ("moved",), ("back",), ("back",), ("back",), ("refuse", "unsent"),
                  ("refuse", "unstarted"), ("refuse", "held"), ("accept",), ("accept",), ("later",), ("later",)])
    events = []
    for _ in range(rng.randrange(10, 60)):
        events.append(rng.choice(choices))
        events.extend(["step"] * rng.choice((0, 1, 1, 2, 3)))
    return rng, events


def redeliveries_within_bound(world):
    """The item is delivered again at most once for each message the lane sends the agent: the item, and each
    result after it."""
    lane = [i for i, text in enumerate(world.sent) if text != ASKED]
    bounds = [-1, *lane, len(world.sent)]
    return all(sum(text == ASKED for text in world.sent[low + 1:high]) <= (2 if low == -1 else 1)
               for low, high in zip(bounds, bounds[1:]))


class Waits:
    """What the agent's last turn since the item reached it leaves the step to wait for: after a turn an error
    ended nothing is sent, and after one the owner stopped not the item, until the agent starts a turn again."""

    def __init__(self):
        self.error = self.stop = False

    def after(self, world, event, was, sent_before):
        new = world.sent[sent_before:]
        wrong = []
        if event != "step" and event[0] == "end" and was["status"] == "working" and sent_before:
            self.error, self.stop = event[1] in ("failed", "usage_limit"), event[1] == "interrupted"
        elif event != "step" and was["status"] != "working" and world.agent["status"] == "working" and not new:
            self.error = self.stop = False
        if new and self.error:
            wrong.append(f"sent {new[0]!r} after a turn an error ended, before the agent started one")
        if new and self.stop and ASKED in new:
            wrong.append("sent the item after a turn the owner stopped, before the agent started one")
        if new:
            self.error = self.stop = False  # the sending started a turn
        return wrong


@pytest.mark.parametrize("seed", range(400))
def test_no_sequence_of_turn_ends_and_faults_hands_the_item_to_the_main_session(seed, tmp_path, monkeypatch):
    rng, events = events_of(seed)
    seen = []
    for replacing in (False, True):
        with monkeypatch.context() as patched:
            world = World(tmp_path / str(replacing), patched)
            places = random.Random(seed + 1)
            waits = Waits()
            for event in events:
                if replacing and places.random() < .15:
                    world.replace()
                was, sent_before = dict(world.agent), len(world.sent)
                script(world, [event])
                assert not waits.after(world, event, was, sent_before), (events, world.sent)
                assert not world.handed and world.record()["state"] in ("new", "delivered", "again", "asked",
                                                                       "testing")
                # A result leaves the record only once it has been sent.
                assert all(world.delivered(r) or r in world.unsent() for r in world.produced
                           if "without a result" not in r)
                assert redeliveries_within_bound(world), world.sent
            seen.append((world.sent, world.record()))

            # The agent is reachable again and takes each turn to its end: what is unsent reaches it, and the
            # item still waits with it.
            world.happen("back")
            world.happen("accept")
            for event in (("tests-end",), ("later",)):
                world.happen(*event)
            for _ in range(2 * len(world.produced) + 6):
                world.happen("later")
                world.step(2)
                world.happen("start")
                world.step()
                world.happen("end", "completed", False)
                world.step(2)
            assert not world.unsent() and not world.handed, world.record()
            dead = "without a result"
            assert world.delivered(dead) == sum(dead in r for r in world.produced), world.sent
            assert [world.delivered(r) for r in world.produced if "without a result" not in r] == [
                1 for r in world.produced if "without a result" not in r]
            assert world.record()["state"] in ("delivered", "again", "asked", "testing")
            assert redeliveries_within_bound(world), world.sent
            if rng.random() < .5:
                world.item = "answered"
            else:
                with kept.locked(world.root, LANE) as data:
                    data["closed"] = True
            world.step()
            assert world.record()["state"] == "ended" and not world.handed
    assert json.dumps(seen[0], sort_keys=True) == json.dumps(seen[1], sort_keys=True)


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


@pytest.mark.parametrize("records, ending", [
    ([ASKED_AGAIN, ANSWERED, BOOKKEEPING], None),
    ([ASKED_AGAIN, STOPPED, BOOKKEEPING], "interrupted"),
    ([ASKED_AGAIN, STOPPED_AT_A_TOOL], "interrupted"),
    ([STOPPED, *LOCAL], "interrupted"),
    ([STOPPED, ASKED_AGAIN, ANSWERED], None),
    ([ANSWERED, ASIDE], None),
    ([ASKED_AGAIN, ERRED, BOOKKEEPING], "failed"),
    ([ASKED_AGAIN, LIMITED], "usage_limit"),
    ([LIMITED, ASKED_AGAIN, ANSWERED], None),
    ([ERRED, ASKED_AGAIN], None),
], ids=["answered", "stopped", "stopped at a tool", "a local command after the stop", "a turn after the stop",
        "a subagent stopped", "an error", "a usage limit", "a turn after a limit", "a record not yet written"])
def test_how_a_turn_of_a_claude_agent_in_herdr_ended_is_read_from_its_transcript(records, ending, tmp_path,
                                                                                  monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    (tmp_path / "projects/repo").mkdir(parents=True)
    (tmp_path / "projects/repo/one.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records) + "{half")
    ledger = tmp_path / "ledger.json"
    ledger.write_text(json.dumps(dict(run_id="run", created=[dict(
        attempt_id="attempt", agent_session=dict(agent="claude", value="one"))])))

    assert _turn.turn_failure(dict(ledger=str(ledger), attempt_id="attempt"), "claude") == ending


@pytest.mark.parametrize("row, ending", [
    (dict(last_outcome="completed"), None),
    (dict(last_outcome="interrupted"), "interrupted"),
    (dict(last_outcome="failed"), "failed"),
    (dict(last_outcome="cut_off"), "cut_off"),
    (dict(last_outcome="completed", limit=dict(reset_at=1)), "usage_limit"),
    (dict(last_outcome=None), None),
])
def test_how_a_turn_of_a_hosted_agent_ended_is_the_hosts_word(row, ending, monkeypatch):
    monkeypatch.setattr(_turn, "hosted_row", lambda herdr: row)
    assert _turn.turn_failure(dict(host_agent="agent"), "claude") == ending

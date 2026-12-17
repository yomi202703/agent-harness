from __future__ import annotations

import contextlib
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts",
                                              "harness/supervisor")]
import board_service
import board_store as B
import investigation_states


class Clock:
    def __init__(self):
        self.at = 1_000_000.0

    def __call__(self):
        return self.at


class Agent:
    def __init__(self, clock):
        self.clock = clock
        self.status = "working"
        self.typed = []
        self.turn = SimpleNamespace(
            GONE="gone", UNSHOWN="unshown", FREE=("idle", "done"), observe=lambda herdr: (self.status, 1),
            sending=lambda root, name: contextlib.nullcontext(0), poll_seconds=lambda: 0, send=self.send)

    def send(self, root, name, herdr, text, lock):
        self.typed.append((self.clock(), text))
        return "started", ""


def board_world(tmp_path, monkeypatch, herdr):
    from farm import Farm
    import board_farm
    root = tmp_path / "repo"
    directory = root / "_dev/explore/alpha"
    directory.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (directory / "status.json").write_text(json.dumps({"agent_state": "discussing", "herdr": herdr}))
    state = tmp_path / "state"
    clock = Clock()
    monkeypatch.setattr(B, "now", clock)
    tid = board_service.ensure_investigation_thread(state, root, "alpha")
    agent = B.inv_key(root, "alpha")
    with B.locked(state, tid) as thread:
        B.write_text(thread, kind="text", author="someone", body="look at this", recipients=[agent])
    farm = Farm.__new__(Farm)
    farm.directory = state
    farm.watch_pending = lambda root, name: None
    monkeypatch.setattr(board_farm.BoardWork, "board_moved", lambda self, herdr: None)
    return farm, clock, root, directory, state


def tick(farm, clock, agent, root, directory, seconds, every=5):
    for _ in range(int(seconds // every)):
        clock.at += every
        farm.board_deliver()
        investigation_states.send_kept(agent.turn, root, "alpha", directory)


def test_a_board_notice_typed_when_a_long_turn_ends_is_not_followed_by_a_second_within_30_seconds(
        tmp_path, monkeypatch):
    farm, clock, root, directory, state = board_world(tmp_path, monkeypatch, {"ledger": "x"})
    agent = Agent(clock)
    tick(farm, clock, agent, root, directory, 60)
    assert agent.typed == []
    agent.status = "idle"
    tick(farm, clock, agent, root, directory, 5)
    assert len(agent.typed) == 1
    typed_at = agent.typed[0][0]
    tick(farm, clock, agent, root, directory, 20)
    assert len(agent.typed) == 1
    tick(farm, clock, agent, root, directory, 15)
    assert len(agent.typed) == 2 and agent.typed[1][0] - typed_at >= 30


def test_a_board_notice_that_does_not_reach_a_gone_agent_is_not_put_again_every_poll(tmp_path, monkeypatch):
    farm, clock, root, directory, state = board_world(tmp_path, monkeypatch, {"ledger": "x"})
    agent = Agent(clock)
    agent.status = "gone"
    told = []
    monkeypatch.setattr(investigation_states, "notice", lambda root, status, text: told.append(text))
    tick(farm, clock, agent, root, directory, 60)
    assert len(told) == 2

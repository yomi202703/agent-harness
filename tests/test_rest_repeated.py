from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts",
                                              "harness/supervisor")]
sys.path.insert(0, str(ROOT))
import _run_state as R

ATTEMPT = "attempt-1"
LINE = "blocked: [key=abc] waits on a decision"


class Store:
    def __init__(self):
        self.tables = {}
        self.count = 0

    def all(self, table):
        return list(self.tables.get(table, {}).items())

    def get(self, table, key):
        return self.tables.get(table, {}).get(key)

    def add(self, table, value):
        self.count += 1
        self.tables.setdefault(table, {})[self.count] = value
        return self.count

    def delete(self, table, key):
        self.tables.get(table, {}).pop(key, None)

    def update(self, table, key, change):
        change(self.tables[table][key])

    def transaction(self):
        return mock.MagicMock()


def test_a_worker_that_only_replies_to_each_answer_and_rests_with_the_same_status_line_is_raised_once(
        tmp_path, monkeypatch):
    from farm import Farm
    monkeypatch.setattr(R, "wait_ended", lambda directory, attempt: None)
    now = [1_800_000_000.0]
    root = tmp_path / "repo"
    run = tmp_path / "run"
    (root / "_dev/farm/rounds/lane-1").mkdir(parents=True)
    run.mkdir()
    (root / "_dev/farm/rounds/lane-1/round-1.json").write_text(json.dumps(dict(round=1, paths=dict(directory=str(run)))))
    config = tmp_path / "claude"
    (config / "projects/p").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    transcript = config / "projects/p/session-1.jsonl"
    (run / "ledger.json").write_text(json.dumps(dict(run_id="run-1", created=[dict(
        attempt_id=ATTEMPT, role="writer", name="writer", pane_id="pane-1", report=str(tmp_path / "report.md"),
        agent_session=dict(agent="claude", kind="id", source="x", value="session-1"))])))
    state = R.initial_state("run-1")
    state["workers"][ATTEMPT] = dict(episode=0)
    R.commit(run, state, [])
    farm = Farm.__new__(Farm)
    farm.directory, farm.store, farm.clock = tmp_path / "state", Store(), lambda: now[0]
    raised = []
    farm.escalate = lambda *args, **kwargs: raised.append(args[3]) or dict(id=f"item-{len(raised)}", **kwargs)
    farm.hold_worker_item = lambda *args: None
    farm.board_lane_agent = lambda *args, **kwargs: False
    farm.board_workers = lambda *args: None
    farm.start_sends = lambda: None
    farm.apply = lambda **kwargs: None
    lines = []

    def rest_again(episode):
        now[0] += 20
        state, _ = R.load(run, "run-1")
        state["workers"][ATTEMPT]["rest"] = dict(episode=episode, status="idle", line=LINE, screen=None, at=now[0])
        R.commit(run, state, [])
        farm.read_workers(root, "lane-1", "row-1")

    rest_again(1)
    assert len(raised) == 1
    for episode in range(2, 8):
        item = dict(id=f"item-{episode}", lane="lane-1", rows=["row-1"])
        evidence = dict(kind="worker-rest", run=str(run), attempt=ATTEMPT, round=1, role="writer", pane="pane-1",
                        episode=episode - 1, status="idle", line=LINE)
        farm.answer_worker(root, item, evidence, "go on")
        key = max(key for key, _ in farm.store.all("workers"))
        now[0] += 5
        farm.on_send_text("step", dict(ctx=dict(send=key)), 0)
        now[0] += 5
        stamp = datetime.fromtimestamp(now[0], timezone.utc).isoformat().replace("+00:00", "Z")
        lines.append(json.dumps(dict(type="assistant", timestamp=stamp,
                                     message=dict(role="assistant", content=[dict(type="text", text="done")]))))
        transcript.write_text("\n".join(lines) + "\n")
        rest_again(episode)
    assert len(raised) == 1

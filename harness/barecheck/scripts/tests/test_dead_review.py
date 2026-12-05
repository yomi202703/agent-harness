"""Guard of docs/specs/spec-form.md, rows T14 and T19: a review whose process is
gone without a result reaches the agent as one that failed, also when the agent
set `escalation` before the watcher looked."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "AGENTS.md").is_file())
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/workers/scripts")]
import _turn
import investigation_states
from git_fixtures import configure, reached_without_mark, unmarked


@pytest.fixture(autouse=True)
def without_mark(monkeypatch):
    # investigate.py removes the mark as it starts, and the Supervisor starts `watch`.
    reached_without_mark(monkeypatch)


def test_escalation_does_not_lose_a_review_whose_process_is_gone(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    directory = repo / "_dev/explore/example"
    directory.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    status = directory / "status.json"
    status.write_text(json.dumps({"idea_row": "test-row", "spec": "docs/specs/example.md", "draft": True,
                                  "agent_state": "checking", "herdr": {"ledger": "unused", "attempt_id": "unused"}}))
    sent = []
    monkeypatch.setattr(investigation_states, "supervisor_rows", lambda: ([], []))
    monkeypatch.setattr(_turn, "observe", lambda herdr: ("idle", 1))
    monkeypatch.setattr(_turn, "send", lambda root, name, herdr, text, lock: (sent.append(text), ("started", ""))[1])
    monkeypatch.setattr(_turn, "poll_seconds", lambda: 0)

    investigation_states.state(SimpleNamespace(name="example", state="escalation"), repo)
    investigation_states.watch(SimpleNamespace(name="example"), repo)

    assert len(sent) == 1, "the agent was not told that the review failed"
    assert sent[0].startswith("[review] The review failed.")
    after = json.loads(status.read_text())
    assert (after["agent_state"], after["escalations"]) == ("escalation", 1)

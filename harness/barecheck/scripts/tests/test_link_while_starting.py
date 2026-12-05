"""A message recorded for an investigation whose `start` or `spin-off` is still
starting its agent stays (docs/specs/spec-link.md item 1)."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "AGENTS.md").is_file())
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/barecheck/scripts", "tests")]
from git_fixtures import configure, isolate_git, reached_without_mark
import investigate
import investigation_links
import investigation_states
from git_fixtures import unmarked


@pytest.mark.parametrize("fails", [False, True])
def test_a_link_made_while_the_agent_starts_keeps_its_message(tmp_path, monkeypatch, fails):
    isolate_git(monkeypatch, tmp_path)
    reached_without_mark(monkeypatch)  # investigate.py removes the mark as it starts.
    repo = tmp_path / "repo"
    other = repo / "_dev/explore/other"
    other.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    (other / "status.json").write_text(json.dumps(
        {"idea_row": "other-row", "draft": "_dev/explore/other/other.md", "agent_state": "escalation"}))
    monkeypatch.setattr(investigation_states, "hand_over", lambda request: None)
    monkeypatch.setattr(investigation_states, "supervisor_rows", lambda: ([], []))
    monkeypatch.setattr(investigate, "bind_session", lambda *args, **kwargs: None)

    def herdr_call(script, argv, cwd):
        if script == "spawn.py":
            investigation_links.link(SimpleNamespace(name="other", other="new", first=None), repo)
            if fails:
                raise investigate.Refused("no tab")
        return {"tab_id": "tab", "pane_id": "pane", "attempt_id": "attempt"}

    monkeypatch.setattr(investigate, "herdr_call", herdr_call)
    choice = {"provider": "claude", "model": "model", "effort": "high"}
    try:
        investigate.launch(repo, "new", "new-row", "understanding", [], choice,
                           {"session": "main", "runtime": "claude"})
    except investigate.Refused:
        assert fails

    status = json.loads((repo / "_dev/explore/new/status.json").read_text())
    assert [(m["kind"], m["with"]) for m in status.get("messages", [])] == [("link", "other")]
    assert status["state"] == ("failed" if fails else "running")
    assert fails or status["herdr"]["attempt_id"] == "attempt"

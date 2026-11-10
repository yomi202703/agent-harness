"""spec_guard tells the investigate agent the one Spec spelling its permission rule allows."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness/hooks"))
import spec_guard as G  # noqa: E402


def agent_main(tmp_path, monkeypatch):
    main = tmp_path / "main"
    (main / "docs/specs").mkdir(parents=True)
    (main / "_dev/explore/topic").mkdir(parents=True)
    (main / "_dev/explore/topic/status.json").write_text(json.dumps(
        {"spec": "docs/specs/topic.md", "herdr": {"pane_id": "p1"}}))
    monkeypatch.setenv("HERDR_PANE_ID", "p1")
    return main.resolve()


def payload(path, cwd):
    return {"tool_name": "Edit", "cwd": str(cwd), "tool_input": {"file_path": path}}


def test_agent_absolute_spec_path_is_answered_with_the_relative_spelling(tmp_path, monkeypatch):
    """f-ah-20261110-141509: the agent's Edit of the absolute Spec path was denied with no hint."""
    main = agent_main(tmp_path, monkeypatch)
    assert G.agent_spelling(payload(str(main / "docs/specs/topic.md"), main), main) == "docs/specs/topic.md"
    assert G.agent_spelling(payload("docs/specs/topic.md", main), main) is None
    monkeypatch.setenv("HERDR_PANE_ID", "other")
    assert G.agent_spelling(payload(str(main / "docs/specs/topic.md"), main), main) is None

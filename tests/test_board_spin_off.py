from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm", "harness/workers/scripts")]
import investigate
import investigation_links
import investigation_states
import investigation_tools


def test_a_spin_off_the_owner_allowed_starts_and_names_its_link(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    parent = root / "_dev/explore/alpha"
    parent.mkdir(parents=True)
    status = dict(agent_state="discussing", inv=investigation_tools.fresh())
    investigation_tools.add(status, "split", "beta")
    (parent / "status.json").write_text(json.dumps(status))
    understanding = tmp_path / "understanding.md"
    understanding.write_text("what the owner said")
    launched = []
    monkeypatch.setattr(investigate, "starting_checks", lambda root, parent=None: None)
    monkeypatch.setattr(investigate, "new_name", lambda root, word: word)
    monkeypatch.setattr(investigate, "free_name", lambda root, name: None)
    monkeypatch.setattr(investigate, "idea_of", lambda root, identity: (dict(id=identity), "idea"))
    monkeypatch.setattr(investigate, "row_failures", lambda root, row: [])
    monkeypatch.setattr(investigate, "launch", lambda root, name, *rest: launched.append(name) or dict(name=name))
    monkeypatch.setattr(investigation_links, "read", lambda root: [])
    monkeypatch.setattr(investigation_links, "names", lambda root: ["alpha"])
    monkeypatch.setattr(investigation_links, "live", lambda root, name: status if name == "alpha" else None)
    monkeypatch.setattr(investigation_states, "origin", lambda root, status: dict(session="s", runtime="claude"))
    args = argparse.Namespace(name="alpha", new="beta", understanding=understanding, words="split it off",
                              idea_row="t-ah-0123456789abcdef0123456789abcdef", summary=None)

    result = investigate.spin_off(args, root)

    assert launched == ["beta"]
    assert "alpha" in result["message"]

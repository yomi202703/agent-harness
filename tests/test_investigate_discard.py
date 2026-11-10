"""Guards for `investigate.py discard`, which trashes an unadopted investigation."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import investigate as I  # noqa: E402


def transcript(tmp_path, args):
    path = tmp_path / "t.jsonl"
    content = f"<command-name>/discard</command-name>\n<command-args>{args}</command-args>"
    path.write_text(json.dumps({"type": "user", "origin": {"kind": "human"},
                                "message": {"content": content}}) + "\n")
    return path


def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "docs/specs").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return root


def test_discard_trashes_each_named_unadopted_spec_and_its_directory(tmp_path, monkeypatch):
    """docs/specs held 14 untracked Specs from investigations nobody adopted, and nothing removed them."""
    root = repo(tmp_path)
    (root / "docs/specs/old.md").write_text("draft\n")
    (root / "_dev/explore/old").mkdir(parents=True)
    (root / "docs/specs/legacy.md").write_text("draft\n")
    trashed = []
    monkeypatch.setattr(I, "trash", trashed.extend)
    args = type("A", (), {"transcript": transcript(tmp_path, "old legacy")})
    result = I.discard(args, root)
    assert trashed == [root / "docs/specs/old.md", root / "_dev/explore/old", root / "docs/specs/legacy.md"]
    assert [entry["name"] for entry in result["discarded"]] == ["old", "legacy"]


def test_discard_refuses_an_adopted_spec_before_trashing_anything(tmp_path, monkeypatch):
    root = repo(tmp_path)
    (root / "docs/specs/kept.md").write_text("adopted\n")
    (root / "docs/specs/old.md").write_text("draft\n")
    subprocess.run(["git", "-C", str(root), "add", "docs/specs/kept.md"], check=True)
    trashed = []
    monkeypatch.setattr(I, "trash", trashed.extend)
    args = type("A", (), {"transcript": transcript(tmp_path, "old kept")})
    with pytest.raises(I.Refused, match="tracked"):
        I.discard(args, root)
    assert trashed == []

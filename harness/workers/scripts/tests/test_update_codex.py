from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import codex_client as client


def homebrew(tmp_path, monkeypatch):
    cask = tmp_path / "Caskroom/codex/1/codex"
    cask.parent.mkdir(parents=True)
    cask.write_text("")
    cask.chmod(0o755)
    (tmp_path / "codex").symlink_to(cask)
    brew = tmp_path / "brew"
    brew.write_text("")
    brew.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setenv("CODEX_OPS_STATE", str(tmp_path / "state"))
    return brew


def test_update_codex_runs_brew_under_no_time_limit(tmp_path, monkeypatch):
    brew = homebrew(tmp_path, monkeypatch)
    limits = {}

    def run(argv, **kwargs):
        if argv[0] == str(brew):
            limits[argv[1]] = kwargs.get("timeout")
            return subprocess.CompletedProcess(argv, 0, '{"casks": [{"name": "codex"}]}', "")
        return subprocess.CompletedProcess(argv, 0, "codex-cli 1.2.3\n", "")
    monkeypatch.setattr(client.subprocess, "run", run)
    assert client.update_codex()["upgraded"] is True
    assert limits == {"outdated": None, "upgrade": None}



import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_fixtures import isolate_git


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch, tmp_path_factory):
    isolate_git(monkeypatch, tmp_path_factory.getbasetemp())


@pytest.fixture(autouse=True)
def no_wait_for_the_machines_load(monkeypatch):
    monkeypatch.setenv("AGENT_HARNESS_LOAD_PASSED", str(os.getpid()))

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_fixtures import isolate_git


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch, tmp_path_factory):
    isolate_git(monkeypatch, tmp_path_factory.getbasetemp())
    # A test run by an agent session writes repositories of its own, which the
    # git guard must not judge (docs/specs/main-guard.md item 4).
    monkeypatch.delenv("AGENT_HARNESS_GIT_GUARD", raising=False)

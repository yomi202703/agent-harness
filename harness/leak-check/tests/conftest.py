import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tests'))
from git_fixtures import isolate_git
from run_guard import private_machine, pytest_configure, pytest_sessionfinish


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch, tmp_path_factory):
    isolate_git(monkeypatch, tmp_path_factory.getbasetemp())

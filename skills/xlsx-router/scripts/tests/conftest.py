"""xlsx-router's suite: synthetic workbooks only.

This skill reads customer workbooks, and the fleet's data directories are
read-only PII that no test may open (TODO row of 2026-10-03). Every fixture
here is built in memory by corpus.py from nothing, so the suite carries no
binary and names no real sheet.
"""
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import corpus as _corpus  # noqa: E402


@pytest.fixture(scope="session")
def corpus(tmp_path_factory):
    """{name: path} of the synthetic workbooks, built once per session."""
    root = tmp_path_factory.mktemp("corpus")
    return _corpus.build(root)

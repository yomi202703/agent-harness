"""Isolate the live herdr pin in guards for unrelated worker state transitions.

The actual mismatch gate is exercised by tests/test_skill_commands.py.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pin_check


@pytest.fixture(autouse=True)
def isolated_herdr_pin(monkeypatch):
    monkeypatch.setattr(pin_check, 'check', lambda *args, **kwargs: {'pin': 'synthetic-test-boundary'})

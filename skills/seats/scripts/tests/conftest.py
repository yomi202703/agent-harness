"""Put the scripts directory on sys.path so tests import the modules by name."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


import pytest

# What the fixture below hands the codex launcher in place of a real
# depth-0 catalogue. Never read: the runners in these tests are fakes.
FAKE_DEPTH0_CATALOG = "/tmp/codex-ops/catalog-depth0-test.json"


@pytest.fixture(autouse=True)
def _no_real_codex_catalogue(monkeypatch):
    """codex.run_codex_worker builds the depth-0 catalogue with
    `codex debug models`. No test here may run that binary, so every test
    gets a fixed path; a test about the catalogue patches it again."""
    import codex
    monkeypatch.setattr(codex, "depth0_catalog",
                        lambda model=codex.MODEL: FAKE_DEPTH0_CATALOG)

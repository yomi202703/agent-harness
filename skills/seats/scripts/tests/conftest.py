"""Put the scripts directory on sys.path so tests import the modules by name."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


import pytest

@pytest.fixture(autouse=True)
def _no_real_codex_binary(monkeypatch):
    """codex-ops' run_exec checks the binary with `codex --version`. No test
    here may run it, so every test passes the check; a test about the refusal
    patches it again."""
    import codex_client
    monkeypatch.setattr(codex_client, "check_version",
                        lambda bin="codex", **_: codex_client.TESTED_VERSION)

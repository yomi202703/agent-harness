"""Answer spawn's pin probes with the pinned 0.9.0 values in the guards.

Only `herdr status --json` and the socket `ping` that pin_check.py makes are
answered here; pin_check.check itself runs, so every spawn guard passes through
the real gate. Every other herdr call reaches whatever the guard installed on
_common. The mismatch case is exercised by tests/test_skill_commands.py.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _common
import pin_check

STATUS = {"client": {"version": "0.9.0", "protocol": 22, "endpoint_protocol_generation": 1},
          "server": {"running": True, "version": "0.9.0", "protocol": 22, "compatible": True,
                     "endpoint_compatible": True, "restart_needed": False}}
PONG = {"result": {"version": "0.9.0", "protocol": 22, "capabilities": {"endpoint_protocol_generation": 1}}}


class PinnedHerdr:
    """_common as pin_check sees it, with the two pin probes answered."""

    def __getattr__(self, name):
        return getattr(_common, name)

    def run_herdr(self, argv, timeout_s):
        if argv == ["status", "--json"]:
            return {"exit": 0, "json": STATUS}
        return _common.run_herdr(argv, timeout_s)

    def socket_call(self, method, params, timeout_s):
        if method == "ping":
            return PONG
        return _common.socket_call(method, params, timeout_s)


@pytest.fixture(autouse=True)
def pinned_herdr_probes(monkeypatch):
    monkeypatch.setattr(pin_check, "C", PinnedHerdr())

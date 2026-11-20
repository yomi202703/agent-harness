"""Answer spawn's pin probes with the pinned 0.9.0 values in the guards.

Only `herdr status --json` and the socket `ping` that pin_check.py makes are
answered here, and only for spawn: spawn gets its own copy of pin_check.py,
so its real gate runs, while a guard that imports pin_check sees the herdr it
installs on _common. Every other herdr call reaches that too.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS.parents[2] / 'tests'))
sys.path.insert(0, str(SCRIPTS))
from git_fixtures import isolate_git
import _common
import spawn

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


def spawn_pin_check():
    """A private pin_check module for spawn whose herdr answers the pin probes."""
    spec = importlib.util.spec_from_file_location("spawn_pin_check", SCRIPTS / "pin_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.C = PinnedHerdr()
    return module


SPAWN_PIN_CHECK = spawn_pin_check()


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch, tmp_path_factory):
    isolate_git(monkeypatch, tmp_path_factory.getbasetemp())


@pytest.fixture(autouse=True)
def pinned_herdr_probes(monkeypatch):
    monkeypatch.setattr(spawn, "pin_check", SPAWN_PIN_CHECK)


@pytest.fixture(autouse=True)
def private_supervisor(monkeypatch, tmp_path_factory):
    """Every worker tool a test starts talks to a Supervisor state directory
    of its own, never the launchd job's, however the suite is run: a worker
    record with a pane no session has never reaches the live registry
    (docs/specs/supervisor-stall.md item 11). A short path: the socket
    address is relative to it, but the inbox lives under it."""
    monkeypatch.setenv("AGENT_SUPERVISOR_STATE_DIR", str(tmp_path_factory.mktemp("sv")))

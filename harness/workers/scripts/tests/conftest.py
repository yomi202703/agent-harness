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
    monkeypatch.setenv("AGENT_SUPERVISOR_STATE_DIR", str(tmp_path_factory.mktemp("sv")))

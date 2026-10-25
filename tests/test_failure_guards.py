"""Guards for failure records fixed by the owner's one-time order of 2026-10-25.

Each test is red on the failure as it happened and green once the premise holds.
"""
import importlib.util
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def load(relative, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def git_repo(path):
    path.mkdir(parents=True)
    subprocess.run(['git', 'init', '-q', str(path)], check=True)
    (path / 'harness/farm').mkdir(parents=True)
    (path / 'harness/farm/controller.py').write_text('')
    return path


def test_a_clone_never_starts_a_controller(tmp_path, monkeypatch, capsys):
    # f-ah-20261021-162334, f-ah-20261025-181913: admit in a clone triggered a real controller.
    controller = load('harness/farm/controller.py', 'controller_home_guard')
    clone = git_repo(tmp_path / 'clone')
    started, popen = [], subprocess.Popen

    def fake_popen(argv, *args, **kwargs):
        if argv[0] == '/bin/sh':  # detach's shell; git and other calls run for real
            return started.append(argv)
        return popen(argv, *args, **kwargs)
    monkeypatch.setattr(controller.subprocess, 'Popen', fake_popen)
    monkeypatch.delenv('FARM_CONTROLLER_ANY_CHECKOUT', raising=False)
    monkeypatch.setenv('FARM_CONTROLLER_HOME', str(tmp_path / 'farm-checkout'))
    controller.trigger(clone)
    controller.detach(clone, 'drive', 'x-1')
    monkeypatch.chdir(clone)
    assert controller.main(['run']) == 2
    assert started == []
    assert 'no controller starts here' in capsys.readouterr().err
    monkeypatch.setenv('FARM_CONTROLLER_HOME', str(clone))
    controller.trigger(clone)
    assert len(started) == 1

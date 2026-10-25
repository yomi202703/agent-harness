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


def test_quoted_owner_words_are_not_a_numeric_claim():
    # f-ah-20261024-192320: a unit quoting the owner's 「1回だけ」 verbatim could not be committed.
    gate = load('harness/metrics/gate_metrics.py', 'gate_metrics_quote_guard')
    assert gate.find_unqualified_claims('- owner_words: 「1回だけ試して」\n') == []
    assert gate.find_unqualified_claims('- owner_words: 『3件まで』\n') == []
    assert gate.find_unqualified_claims('The check ran 1回 and found 3件.\n'), 'unquoted claims are still flagged'


def test_the_repository_check_reads_the_skill_inventory():
    # f-ah-20261025-175120: investigate landed with no inventory record and the route never noticed.
    check = load('scripts/check.py', 'check_route_inventory_guard')
    assert [sys.executable, 'skills/herdr-ops/scripts/non_grill_inventory.py'] in check.route_commands()
    inventory = subprocess.run([sys.executable, str(ROOT / 'skills/herdr-ops/scripts/non_grill_inventory.py')],
                               capture_output=True, text=True)
    assert inventory.returncode == 0, inventory.stderr


def test_investigate_reads_a_transcript_holding_unicode_line_separators(tmp_path):
    # f-ah-20261025-181815: a transcript record containing U+2028 was split mid-record and refused.
    import json
    investigate = load('scripts/investigate.py', 'investigate_separator_guard')
    words = 'fix the ledger'
    command = {'type': 'user', 'origin': {'kind': 'human'}, 'message': {'role': 'user', 'content':
               f'<command-name>/investigate</command-name>\n<command-args>{words}</command-args>'}}
    other = {'type': 'assistant', 'message': {'role': 'assistant', 'content': 'a b c\x0cd\x1ce'}}
    transcript = tmp_path / 'session.jsonl'
    transcript.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in (other, command)) + '\n',
                          encoding='utf-8')
    investigate.check_owner_words(transcript, [words])

"""Guards for docs/specs/skill-commands.md, finished behaviour 1–9."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import skillctl


@pytest.fixture
def demo(tmp_path):
    source = tmp_path / 'skills/demo'
    (source / 'scripts').mkdir(parents=True)
    (tmp_path / 'registry.toml').write_text('[skills.demo]\nsource="skills/demo"\n')
    (source / 'SKILL.md').write_text(
        '---\nname: demo\ndescription: Example\n---\n\n# demo\n\n'
        '| Choice | Selection |\n| --- | --- |\n| When to use | Inspect a sample. |\n\n'
        + skillctl.COMMANDS_START + '\n' + skillctl.COMMANDS_END + '\n')
    (source / 'scripts/script_ownership.json').write_text(json.dumps({'entrypoints': [
        {'path': 'skills/demo/scripts/tool.py', 'display': '$HOME/skills/demo/scripts/tool.py'}]}))
    (source / 'scripts/tool.py').write_text(
        'import argparse\np=argparse.ArgumentParser(description="original help")\n'
        's=p.add_subparsers()\ns.add_parser("inspect", help="inspect data")\np.parse_args()\n')
    manager = skillctl.Manager(tmp_path)
    manager.commands('demo', write=True)
    return manager, source


def test_help_drift_and_caller_table(demo):
    manager, source = demo
    assert manager.validate() == {}
    before = (source / 'SKILL.md').read_text().split(skillctl.COMMANDS_START)[0]
    script = source / 'scripts/tool.py'
    script.write_text(script.read_text().replace('original help', 'changed help'))
    assert 'stale command list' in str(manager.validate())
    manager.commands('demo', write=True)
    assert manager.validate() == {}
    text = (source / 'SKILL.md').read_text()
    assert text.startswith(before) and 'inspect --help' in text and 'changed help' in text
    script.write_text('raise SystemExit(3)\n')
    assert 'exited 3' in str(manager.validate())


@pytest.mark.parametrize(('body', 'message'), [
    ('<!-- d-ah-20261107-123456 -->', 'decision id'),
    ('One repeated passage contains at least eight distinct words.\n\n'
     '**One repeated passage contains at least eight distinct words.**', 'duplicate segment'),
    ('Moved verbatim from elsewhere', 'history phrase'),
    ('SUPERSEDED BY another source', 'history phrase'),
    ('Since 2026-11-07 this holds', 'history phrase'),
    ('old SKILL.md', 'history phrase'),
    ('[missing](missing.md)', 'broken relative path'),
    ('`scripts/missing.py`', 'broken relative path'),
    ('`reference/missing.md`', 'broken relative path'),
    ('1. Ordered instruction', 'ordered list'),
    ('2) Another ordered instruction', 'ordered list'),
])
def test_markdown_diagnostics(demo, body, message):
    manager, source = demo
    path = source / 'SKILL.md'
    path.write_text(path.read_text() + '\n' + body + '\n')
    errors = str(manager.validate())
    assert message in errors and 'SKILL.md:' in errors


def test_extra_files_python_references_and_exclusions(demo):
    manager, source = demo
    (source / 'extra.md').write_text('Extra documentation\n')
    (source / 'scripts/stale.py').write_text('# reference/missing.md\n')
    errors = str(manager.validate())
    assert 'extra.md:1: Markdown file other than SKILL.md' in errors
    assert 'stale.py:1: missing reference' in errors
    (source / 'extra.md').unlink()
    (source / 'scripts/stale.py').unlink()
    text = '1. old SKILL.md d-ah-20261107-123456 `reference/missing.md`'
    (source / '_dev').mkdir()
    (source / '_dev/ignored.md').write_text(text)
    with (source / 'SKILL.md').open('a') as stream:
        stream.write('\n```text\n' + text + '\n```\n')
    assert manager.validate() == {}


def test_duplicate_segments_across_files_and_boundaries(demo):
    manager, source = demo
    sentence = 'These eight separate words form one duplicated text segment'
    with (source / 'SKILL.md').open('a') as stream:
        stream.write(f'\n| {sentence} | Another cell. |\n')
    (source / 'extra.md').write_text(f'- {sentence}! New sentence.\n')
    assert 'duplicate segment' in str(manager.validate())


def test_spawn_pin_mismatch_precedes_allocation(monkeypatch, tmp_path, capsys):
    scripts = ROOT / 'skills/herdr-ops/scripts'
    monkeypatch.syspath_prepend(str(scripts))
    import spawn
    import _common as C
    import _worktree as W
    monkeypatch.setenv('HERDR_ENV', '1')
    monkeypatch.setenv('HERDR_WORKSPACE_ID', 'test-workspace')
    monkeypatch.setenv('HERDR_OPS_TRACE', str(tmp_path / 'trace.jsonl'))
    monkeypatch.setenv('HERDR_OPS_RUNS_ROOT', str(tmp_path / 'runs'))
    calls = []
    def status(argv, timeout):
        calls.append(argv)
        assert argv == ['status', '--json'], 'pin check reached worker allocation'
        return {'exit': 0, 'json': {'client': {'version': 'wrong'}, 'server': {'running': True}}}
    monkeypatch.setattr(C, 'run_herdr', status)
    monkeypatch.setattr(C, 'socket_call', lambda *args: {'result': {}})
    monkeypatch.setattr(W, 'prepare_writer', lambda *args: pytest.fail('writer allocated'))
    with pytest.raises(SystemExit) as stopped:
        spawn.main(['--name', 'test-worker', '--write', '--cwd', str(tmp_path),
                    '--created-file', str(tmp_path / 'ledger.json'), '--'])
    assert stopped.value.code != 0
    assert json.loads(capsys.readouterr().out)['error']['code'] == 'pin_mismatch'
    assert calls == [['status', '--json']] and not (tmp_path / 'ledger.json').exists()


def test_tree_commands_inventory_and_removals():
    for argv in ([sys.executable, 'scripts/skillctl.py', 'validate', '--all'],
                 [sys.executable, 'skills/herdr-ops/scripts/non_grill_inventory.py']):
        result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
    assert not (ROOT / 'skills/herdr-ops/reference').exists()
    assert not (ROOT / 'docs/specs/herdr-ops-md1.md').exists()
    for name in ('adopt', 'investigate', 'herdr-ops'):
        assert list((ROOT / 'skills' / name).rglob('*.md')) == [ROOT / 'skills' / name / 'SKILL.md']
    text = (ROOT / 'skills/investigate/SKILL.md').read_text()
    assert '_run' not in text and '--wait' in text and 'wait --help' in text

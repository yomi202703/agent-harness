import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

spec = importlib.util.spec_from_file_location('deadcode_harness', Path(__file__).parents[1] / 'deadcode.py')
dc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dc)


@pytest.fixture
def tree(tmp_path):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    for path, text in {
        '.gitignore': 'ignored.py\n',
        'orphan.sh': '#!/bin/sh\necho hi\n',
        'referenced.py': 'print(1)\n',
        'test_only.py': 'print(2)\n',
        'test_test_only.py': '# run test_only.py\n',
        'documented.ts': 'export const a = 1;\n',
        'README.md': 'Run documented.ts and referenced.py\n',
        'ignored.py': 'pass\n',
        '_dev/draft.py': 'pass\n',
        'node_modules/tool.js': 'x\n',
    }.items():
        p = tmp_path / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


@pytest.fixture
def canned(monkeypatch):
    a = dc.finding('referenced.py', 1, 'x', 'symbol', 'vulture', 'unused x (60%)', numeric=60)
    b = dc.finding('referenced.py', 1, 'x', 'symbol', 'ruff', 'F841 x', 'high', 'lexical')

    def adapter(name, root, files, confidence):
        return ({'name': name, 'version': 'fixture', 'status': 'not_run' if name == 'knip' else 'ran',
                 'reason': 'not installed' if name == 'knip' else ''},
                [a] if name == 'vulture' else [b] if name == 'ruff' else [])
    monkeypatch.setattr(dc, 'run_adapter', adapter)


def test_references(tree):
    rows = {f['path']: f for f in dc.find_orphans(tree, dc.inventory(tree))}
    assert rows['orphan.sh']['classification'] == 'orphan'
    assert rows['test_only.py']['classification'] == 'test-only'
    assert 'test_test_only.py' in rows['test_only.py']['evidence']
    assert 'referenced.py' not in rows
    assert 'documented.ts' not in rows
    assert not {'ignored.py', '_dev/draft.py', 'node_modules/tool.js'} & rows.keys()


def test_merge_and_not_run(tree, canned):
    report = dc.scan(tree)
    row, = [r for r in report['findings'] if r['unit'] == 'symbol']
    assert row['detectors'] == ['ruff', 'vulture']
    assert row['confidence']['level'] == 'high'
    assert '60%' in row['evidence'] and 'F841' in row['evidence']
    assert report['detectors'][3]['status'] == 'not_run'
    assert report['detectors'][3]['reason'] == 'not installed'
    assert report['counts']['symbol'] == 1


def test_exit_codes_and_filter(tree, canned, capsys):
    out = tree / 'result.json'
    assert dc.main(['scan', str(tree), '--json', str(out)]) == 0
    assert json.loads(out.read_text())['counts']['symbol'] == 1
    assert dc.main(['scan', str(tree), '--fail-on-findings', '--only', 'symbol']) == 1
    assert dc.main(['scan', str(tree), '--fail-on-findings', '--only', 'dependency']) == 0
    assert dc.main(['scan', str(tree / 'missing')]) == 2
    assert dc.main(['scan', str(tree), '--only', 'imaginary']) == 2
    assert 'ERROR:' in capsys.readouterr().err


def test_missing_and_failed_detector(tree, monkeypatch):
    monkeypatch.setitem(dc.TOOLS, 'vulture', tree / 'absent')
    status, rows = dc.run_adapter('vulture', tree, ['referenced.py'], 60)
    assert status['status'] == 'not_run' and not rows and 'not installed' in status['reason']
    fake = tree / 'detector'
    fake.write_text('#!/bin/sh\n')
    fake.chmod(0o755)
    monkeypatch.setitem(dc.TOOLS, 'vulture', fake)
    responses = iter([subprocess.CompletedProcess([], 0, 'vulture 2.16', ''),
                      subprocess.CompletedProcess([], 1, '', 'syntax error')])
    monkeypatch.setattr(dc, 'run_command', lambda *a: next(responses))
    status, rows = dc.run_adapter('vulture', tree, ['referenced.py'], 60)
    assert status['status'] == 'not_run' and 'syntax error' in status['reason'] and not rows


def test_deadcode_well_done_is_successful_empty_result(tree, monkeypatch):
    tool = tree / 'deadcode'
    tool.write_text('#!/bin/sh\n')
    tool.chmod(0o755)
    monkeypatch.setitem(dc.TOOLS, 'deadcode', tool)
    responses = iter([subprocess.CompletedProcess([], 0, 'deadcode 2.4.1\n', ''),
                      subprocess.CompletedProcess([], 0, 'Well done!\n', '')])
    monkeypatch.setattr(dc, 'run_command', lambda *a: next(responses))
    status, rows = dc.run_adapter('deadcode', tree, ['referenced.py'], 60)
    assert status['status'] == 'ran'
    assert rows == []


def test_parsers(tree):
    row, = dc.parse_vulture('referenced.py:4: unused function \'foo\' (60% confidence)', tree)
    assert row['symbol'] == 'foo' and row['confidence']['numeric'] == 60
    row, = dc.parse_deadcode('referenced.py:4:1: DC02 Function `foo` is never used', tree)
    assert row['symbol'] == 'foo'
    row, = dc.parse_ruff(json.dumps([{'code': 'F401', 'message': '`os` imported but unused',
                                    'filename': str(tree / 'referenced.py'), 'location': {'row': 4}}]), tree)
    assert row['unit'] == 'symbol' and row['symbol'] == 'os'
    alias, = dc.parse_ruff(json.dumps([{'code': 'F401', 'message': '`os as renamed` imported but unused',
                                      'filename': str(tree / 'referenced.py'), 'location': {'row': 4}}]), tree)
    assert alias['symbol'] == 'renamed'
    # Captured from installed Knip 6.13.1 on a throwaway package (no installs).
    output = '{"issues":[{"file":"orphan.js","dependencies":[],"devDependencies":[],"exports":[],"files":[{"name":"orphan.js"}],"nsExports":[],"nsTypes":[],"optionalPeerDependencies":[],"types":[]},{"file":"lib.js","dependencies":[],"devDependencies":[],"exports":[{"name":"unused","line":2,"col":14,"pos":36}],"files":[],"nsExports":[],"nsTypes":[],"optionalPeerDependencies":[],"types":[]},{"file":"src/lib.ts","dependencies":[],"devDependencies":[],"exports":[{"name":"unused","line":2,"col":14,"pos":36}],"files":[],"nsExports":[],"nsTypes":[],"optionalPeerDependencies":[],"types":[]}]}'
    rows = dc.parse_knip(output, tree)
    assert [(r['path'], r['unit'], r['symbol'], r['line']) for r in rows] == [
        ('orphan.js', 'file', None, None),
        ('lib.js', 'export', 'unused', 2),
        ('src/lib.ts', 'export', 'unused', 2)]
    with pytest.raises(ValueError):
        dc.parse_vulture('unknown format', tree)
    with pytest.raises(ValueError):
        dc.parse_knip('{}', tree)


def test_adapter_commands_read_only(tree, monkeypatch):
    tool = tree / 'tool'
    tool.write_text('#!/bin/sh\n')
    tool.chmod(0o755)
    for name in dc.TOOLS:
        monkeypatch.setitem(dc.TOOLS, name, tool)
    calls = []
    def run(argv, root):
        calls.append([str(x) for x in argv])
        if '--version' in argv:
            return subprocess.CompletedProcess(argv, 0, 'fixture', '')
        output = '{"issues":[]}' if '--reporter' in argv else '[]' if 'check' in argv else ''
        return subprocess.CompletedProcess(argv, 0, output, '')
    monkeypatch.setattr(dc, 'run_command', run)
    for name in dc.TOOLS:
        status, _ = dc.run_adapter(name, tree, ['referenced.py', 'package.json'], 75)
        assert status['status'] == 'ran'
    assert all('--fix' not in call and '--cache' not in call for call in calls)
    assert any('--min-confidence' in call and '75' in call for call in calls)
    assert any('F401,F841' in call for call in calls)


def test_git_failure_and_output_failure(tmp_path, tree, canned):
    assert dc.main(['scan', str(tmp_path / 'nonrepo')]) == 2
    assert dc.main(['scan', str(tree), '--json', str(tree / 'absent' / 'out.json')]) == 2


def test_reference_boundaries_and_symlinks(tree):
    (tree / 'doc.md').write_text('not-orphan.sh.bak')
    (tree / 'linked.py').symlink_to(tree / 'referenced.py')
    assert 'linked.py' not in dc.inventory(tree)
    assert any(r['path'] == 'orphan.sh' for r in dc.find_orphans(tree, dc.inventory(tree)))


def test_equal_confidence_retains_higher_numeric():
    rows = [dc.finding('a.py', 1, 'x', 'symbol', 'a', 'a', 'medium', numeric=60),
            dc.finding('a.py', 1, 'x', 'symbol', 'b', 'b', 'medium', numeric=80)]
    assert dc.merge(rows)[0]['confidence']['numeric'] == 80


def test_numeric_evidence_retained_and_file_script_merge():
    a = dc.finding('a.py', 1, 'x', 'symbol', 'vulture', 'numeric', numeric=60)
    b = dc.finding('a.py', 1, 'x', 'symbol', 'ruff', 'lexical', 'high')
    assert dc.merge([a, b])[0]['detector_confidence']['vulture']['numeric'] == 60
    a = dc.finding('a.ts', None, None, 'file', 'knip', 'unused file')
    b = dc.finding('a.ts', None, None, 'script', 'references', 'orphan', 'low')
    b['classification'] = 'orphan'
    row, = dc.merge([a, b])
    assert row['classification'] == 'orphan'
    assert row['detectors'] == ['knip', 'references'] and row['unit'] == 'script'


def test_markdown_punctuation_and_hook_inventory(tree):
    (tree / 'README.md').write_text('Use orphan.sh.\n')
    hook = tree / '.githooks' / 'pre-commit'
    hook.parent.mkdir()
    hook.write_text('echo hi\n')
    rows = {r['path']: r for r in dc.find_orphans(tree, dc.inventory(tree))}
    assert 'orphan.sh' not in rows
    assert rows['.githooks/pre-commit']['classification'] == 'orphan'


def test_git_failure_existing_directory(tmp_path, monkeypatch):
    path = tmp_path / 'notrepo'
    path.mkdir()
    monkeypatch.setattr(dc, 'run_command', lambda *a: subprocess.CompletedProcess([], 128, '', 'not a git repository'))
    assert dc.main(['scan', str(path)]) == 2


def test_malformed_and_timeout_not_run(tree, monkeypatch):
    tool = tree / 'fake'
    tool.write_text('x')
    tool.chmod(0o755)
    monkeypatch.setitem(dc.TOOLS, 'ruff', tool)
    responses = iter([subprocess.CompletedProcess([], 0, 'ruff fixture', ''),
                      subprocess.CompletedProcess([], 0, 'not json', '')])
    monkeypatch.setattr(dc, 'run_command', lambda *a: next(responses))
    status, rows = dc.run_adapter('ruff', tree, ['referenced.py'], 60)
    assert status['status'] == 'not_run' and status['reason'] and not rows
    def timeout(*a):
        raise subprocess.TimeoutExpired('fake', 180)
    monkeypatch.setattr(dc, 'run_command', timeout)
    status, rows = dc.run_adapter('ruff', tree, ['referenced.py'], 60)
    assert status['status'] == 'not_run' and 'timed out' in status['reason'] and not rows



def test_self_reference_is_test_only(tree):
    (tree / 'orphan.sh').write_text('# Usage: orphan.sh\necho hi\n')
    row, = [r for r in dc.find_orphans(tree, dc.inventory(tree)) if r['path'] == 'orphan.sh']
    assert row['classification'] == 'test-only'
    assert 'self/own-test' in row['evidence']


def test_knip_nested_package_paths(tree, monkeypatch):
    tool = tree / 'knip'
    tool.write_text('#!/bin/sh\n')
    tool.chmod(0o755)
    monkeypatch.setitem(dc.TOOLS, 'knip', tool)
    responses = iter([subprocess.CompletedProcess([], 0, '6.13.1', ''),
                      subprocess.CompletedProcess([], 1, json.dumps({'issues': [
                          {'file': 'orphan.ts', 'files': [{'name': 'orphan.ts'}]},
                          {'file': 'lib.ts', 'exports': [{'name': 'unused', 'line': 2}]},
                          {'file': 'package.json', 'dependencies': [{'name': 'unused-dep'}]}]}), '')])
    calls = []
    def run(argv, root):
        calls.append(argv)
        return next(responses)
    monkeypatch.setattr(dc, 'run_command', run)
    status, rows = dc.run_adapter('knip', tree,
        ['nested/package.json', 'nested/orphan.ts', 'nested/lib.ts'], 60)
    assert status['status'] == 'ran'
    assert calls[1][2] == str(tree / 'nested')
    assert [(r['path'], r['unit']) for r in rows] == [
        ('nested/orphan.ts', 'file'), ('nested/lib.ts', 'export'),
        ('nested/package.json', 'dependency')]


def test_only_filters_after_file_script_merge(tree, monkeypatch):
    def adapter(name, *args):
        return ({'name': name, 'version': 'fixture', 'status': 'ran', 'reason': ''},
                [dc.finding('orphan.sh', None, None, 'file', 'knip', 'unused file')]
                if name == 'knip' else [])
    monkeypatch.setattr(dc, 'run_adapter', adapter)
    full = dc.scan(tree)
    row, = [r for r in full['findings'] if r['path'] == 'orphan.sh']
    assert row['unit'] == 'script' and row['detectors'] == ['knip', 'references']
    for unit in ('file', 'script'):
        filtered = dc.scan(tree, {unit})
        assert filtered['findings'] == [r for r in full['findings'] if r['unit'] == unit]
        assert filtered['counts'].get(unit, 0) == full['counts'].get(unit, 0)

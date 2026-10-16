"""The adopted guard execution contract: AC-11, AC-13, AC-14 and AC-15."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('sunset_evidence', ROOT / 'scripts/check_test_evidence.py')
E = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = E
spec.loader.exec_module(E)


def _test_execution_witness_requires_collection_and_every_passing_phase(tmp_path):
    """Expected results come from the spec, not pytest's exit status alone."""
    node = 'tests/test_guard.py::test_required'
    expected = [node]
    witness = E.ExecutionWitness()
    assert witness.problems(expected), 'uncollected required guard cannot pass'
    witness.pytest_collection_finish(SimpleNamespace(items=[SimpleNamespace(nodeid=node)]))
    assert witness.problems(expected), 'collected but not executed cannot pass'
    for phase in ('setup', 'call', 'teardown'):
        witness.pytest_runtest_logreport(SimpleNamespace(nodeid=node, when=phase, outcome='passed'))
    assert not witness.problems(expected)
    for outcome in ('skipped', 'failed'):
        witness.pytest_runtest_logreport(SimpleNamespace(nodeid=node, when='call', outcome=outcome))
        assert witness.problems(expected), 'skip/fail is incomplete verification'
    witness.pytest_runtest_logreport(SimpleNamespace(nodeid=node, when='call', outcome='passed', wasxfail='guard'))
    assert witness.problems(expected), 'xfail and xpass cannot discharge a required guard'
    witness.pytest_runtest_logreport(SimpleNamespace(nodeid=node, when='call', outcome='passed'))
    witness.pytest_deselected([SimpleNamespace(nodeid=node)])
    assert witness.problems(expected), 'deselection cannot silently remove a guarantee'


def _test_real_execution_receipt_and_timeout_are_fail_closed(monkeypatch, tmp_path):
    """A real pytest child must run the named guard; timeout is not success."""
    tests = tmp_path / 'tests'
    tests.mkdir()
    test = tests / 'test_guard.py'
    node = 'tests/test_guard.py::test_required'
    test.write_text('def test_required():\n    assert 2 + 2 == 4\n')
    monkeypatch.setattr(E.tempfile, 'tempdir', str(tmp_path))
    assert E.run_guards(tmp_path, [node], 20) == 0
    test.write_text('\n'.join(['import pytest', '@pytest.mark.skip(reason="mandatory")',
                               'def test_required():', '    assert True', '']))
    assert E.run_guards(tmp_path, [node], 20) != 0
    # A sleeping child and its descendants are bounded by one wall-clock budget.
    test.write_text('import time\ndef test_required():\n    time.sleep(10)\n')
    import pytest
    with pytest.raises(subprocess.TimeoutExpired):
        E.run_guards(tmp_path, [node], 0.15)


def _test_unverified_records_fail_only_inside_the_reset(tmp_path):
    """External repositories keep the original static check; the reset requires VERIFIED."""
    env = {'PATH': '/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin', 'HOME': str(tmp_path),
           'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_SYSTEM': '/dev/null'}
    repo = tmp_path / 'external'
    (repo / 'tests').mkdir(parents=True)
    subprocess.run(['git', 'init', '-q', str(repo)], check=True, env=env)
    (repo / 'tests/test_kept.py').write_text('def test_kept():\n    pass\n')
    record = {'guard': 'tests/test_kept.py::test_kept', 'ground': 'contract', 'contract': 'fixture',
              'red': {'rev': 'r', 'assertion': 'a'}, 'green': {'rev': 'g'}, 'status': 'UNVERIFIED'}
    (repo / 'tests/EVIDENCE.jsonl').write_text(
        json.dumps({'base': E.empty_tree(repo)}) + '\n' + json.dumps(record) + '\n')
    assert not E.check_root(repo).violations, 'an external UNVERIFIED line keeps the original static check'
    (repo / '_dev/plan').mkdir(parents=True)
    (repo / '_dev/plan/evidence-driven-review-spec.md').write_text('reset\n')
    assert any('UNVERIFIED' in v for v in E.check_root(repo).violations), 'the reset requires VERIFIED evidence'


class EvidenceGuards(unittest.TestCase):
    """The default unittest route exercises these same admitted guards."""
    def setUp(self):
        import pytest
        temporary = tempfile.TemporaryDirectory(prefix='evidence-guard-')
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.patch = pytest.MonkeyPatch()
        self.addCleanup(self.patch.undo)

    def test_execution_witness_requires_collection_and_every_passing_phase(self):
        _test_execution_witness_requires_collection_and_every_passing_phase(self.work)

    def test_real_execution_receipt_and_timeout_are_fail_closed(self):
        _test_real_execution_receipt_and_timeout_are_fail_closed(self.patch, self.work)

    def test_unverified_records_fail_only_inside_the_reset(self):
        _test_unverified_records_fail_only_inside_the_reset(self.work)

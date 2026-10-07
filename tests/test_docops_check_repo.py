"""Exact wrapper contracts in isolated git repositories."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/docops/scripts/check_repo.py'


def init_repo(root):
    subprocess.run(['git', 'init', '-q', str(root)], check=True, capture_output=True)


def ledger(root, relative='docs/decisions'):
    decisions = root / relative
    (decisions / 'units').mkdir(parents=True)
    (decisions / 'relations').mkdir()
    unit_id = 'd-ah-20260726-001'
    fields = {'id': unit_id, 'question': 'Adopt?', 'choice': 'Yes',
              'rejected': 'UNKNOWN', 'unknown-then': 'UNKNOWN',
              'retrigger': 'UNKNOWN', 'provenance': 'UNKNOWN'}
    (decisions / 'units' / f'{unit_id}.md').write_text(
        '\n'.join(f'- {key}: {value}' for key, value in fields.items()) + '\n')
    return unit_id


class RepoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        init_repo(self.root)

    def run_check(self, *extra, script=SCRIPT, cwd=None):
        result = subprocess.run([sys.executable, str(script), '--root', str(self.root),
                                 *extra], cwd=cwd, capture_output=True, text=True)
        self.assertEqual(result.stderr, '')
        return result

    def test_valid_pointer_passes(self):
        unit_id = ledger(self.root)
        (self.root / 'AGENTS.md').write_text(f'- A fact ({unit_id})\n')
        result = self.run_check('--json')
        self.assertEqual(result.returncode, 0, result.stdout)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['root'], str(self.root))
        self.assertEqual(len(payload['checks']), 4)
        self.assertEqual(payload['checks'][1]['state'], 'skipped')

    def test_frozen_prose_pointer_passes_through_phase_one_grammar(self):
        ledger(self.root)
        decisions = self.root / 'docs/decisions'
        (decisions / 'frozen.md').write_text('## Entry 続7\nFrozen decision\n')
        (decisions / 'README.md').write_text('## Frozen prose\n`frozen.md`\n')
        (self.root / 'AGENTS.md').write_text('- A fact (→decisions 続7)\n')
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout.splitlines()[0], str(self.root))

    def test_pointerless_bullet_fails_at_fixture_path(self):
        ledger(self.root)
        (self.root / 'AGENTS.md').write_text('- A fact\n')
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines()[0], str(self.root))
        self.assertIn(f'{self.root}/AGENTS.md:', result.stdout)
        self.assertNotIn(str(ROOT), result.stdout)

    def test_missing_ledger_is_evaluation_error(self):
        (self.root / 'AGENTS.md').write_text('- A fact\n')
        self.assertEqual(self.run_check().returncode, 2)

    def test_all_skipped_names_root(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(),
                         [str(self.root), f'{self.root}: all checks skipped; nothing to judge'])

    def test_missing_agents_does_not_skip_todo(self):
        (self.root / 'docs').mkdir()
        (self.root / 'docs/TODO.jsonl').write_text('{}\n')
        result = self.run_check('--json')
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['checks'][0]['state'], 'skipped')
        self.assertEqual(payload['checks'][1]['state'], 'failed')

    def test_violation_wins_over_error(self):
        (self.root / 'AGENTS.md').write_text('- A fact\n')
        (self.root / 'docs').mkdir()
        (self.root / 'docs/TODO.jsonl').write_text('{}\n')
        self.assertEqual(self.run_check().returncode, 1)

    def test_decisions_checked_without_agents_and_flag_forwarded(self):
        ledger(self.root, 'report/decisions')
        result = self.run_check('--json', '--no-staged-only')
        self.assertEqual(result.returncode, 0, result.stdout)
        checks = json.loads(result.stdout)['checks']
        self.assertIn('--no-staged-only', checks[2]['argv'])
        self.assertEqual(checks[2]['state'], 'passed')

    def test_default_root_walks_up_and_symlink_resolves(self):
        nested = self.root / 'nested'
        nested.mkdir()
        link = nested / 'check.py'
        link.symlink_to(SCRIPT)
        result = subprocess.run([sys.executable, str(link), '--json'], cwd=nested,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['root'], str(self.root))
        self.assertIn(str(ROOT / 'scripts/check_todo.py'), payload['checks'][1]['argv'])

    def test_parent_ledger_is_not_used(self):
        ledger(self.root)
        child = self.root / 'child'
        child.mkdir()
        init_repo(child)
        (child / 'AGENTS.md').write_text('- A fact\n')
        result = subprocess.run([sys.executable, str(SCRIPT), '--root', str(child)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)

    def test_invalid_root_json_is_one_object(self):
        result = self.run_check('--json', '--root', str(self.root / 'missing'))
        self.assertEqual(result.returncode, 2)
        self.assertIn('checks', json.loads(result.stdout))


class QueueShapeTest(unittest.TestCase):
    setUp = RepoTest.setUp
    run_check = RepoTest.run_check
    def test_legacy_queue_with_no_policy_passes_and_reports_shape(self):
        (self.root / 'docs').mkdir()
        (self.root / 'docs/TODO.jsonl').write_text(json.dumps(
            {'body': 'Work', 'p': 2, 'done': 'test -f result'}) + '\n')
        result = self.run_check('--json')
        self.assertEqual(result.returncode, 0, result.stdout)
        lines = json.loads(result.stdout)['checks'][1]['lines']
        self.assertEqual(lines, [f'{self.root}/docs/TODO.jsonl: TODO-SHAPE legacy'])

    def test_v2_queue_passes_and_reports_shape_in_human_and_json_output(self):
        unit = ledger(self.root)
        (self.root / 'docs/TODO.policy.json').write_text('{"grandfathered": []}')
        (self.root / 'docs/TODO.jsonl').write_text(json.dumps(
            {'id': 't-ah-20261007-120000', 'body': 'Work', 'p': 2,
             'decision': unit, 'status': 'open'}) + '\n')
        for options in ((), ('--json',)):
            result = self.run_check(*options)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn('TODO-SHAPE v2', result.stdout)

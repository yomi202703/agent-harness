"""Conditional completeness changes are checked against temporary trees."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_docops_check_repo import init_repo, ROOT

SCRIPT = ROOT / 'skills/docops/scripts/check_tree.py'


class TreeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        init_repo(self.root)

    def inspect(self):
        result = subprocess.run([sys.executable, str(SCRIPT), '--root', str(self.root), '--json'],
                                capture_output=True, text=True)
        self.assertEqual(result.stderr, '')
        payload = json.loads(result.stdout)
        self.assertEqual(payload['root'], str(self.root))
        return result.returncode, {item['name']: item for item in payload['items']}

    def test_unconditional_items_and_secret_omission(self):
        code, items = self.inspect()
        self.assertEqual(code, 1)
        required = {'README.md', '.gitignore', '.env.example', 'data/', 'docs/',
                    'docs/TODO.jsonl', 'docs/decisions/units/',
                    'docs/decisions/relations/', 'tests/', 'source/'}
        self.assertTrue(required.issubset(items), items)
        self.assertTrue(all(items[name]['state'] == 'absent' for name in required))
        self.assertNotIn('.env', items)

    def test_conditions_false_then_true(self):
        names = ('docs/decisions/README.md', '_dev/plan/', '_dev/archive/', 'docs/sources.md')
        _, items = self.inspect()
        for name in names:
            self.assertEqual(items[name]['state'], 'not-required')
            self.assertIn('False', items[name]['condition'])
        for name in ('docs/decisions/units', '_dev', 'data/raw'):
            (self.root / name).mkdir(parents=True)
        _, items = self.inspect()
        for name in names:
            self.assertEqual(items[name]['state'], 'absent')
            self.assertIn('True', items[name]['condition'])

    def test_complete_tree_passes_then_required_conditional_fails(self):
        for name in ('data/raw', 'docs/decisions/units', 'docs/decisions/relations',
                     '_dev/plan', '_dev/archive', 'tests', 'scripts'):
            (self.root / name).mkdir(parents=True)
        for name in ('README.md', '.gitignore', '.env.example', 'docs/TODO.jsonl',
                     'docs/decisions/README.md', 'docs/sources.md'):
            (self.root / name).write_text('')
        self.assertEqual(self.inspect()[0], 0)
        (self.root / 'docs/sources.md').unlink()
        code, items = self.inspect()
        self.assertEqual(code, 1)
        self.assertEqual(items['docs/sources.md']['state'], 'absent')

    def test_failures_directory_is_asked_for_only_once_filed(self):
        _, items = self.inspect()
        self.assertEqual(items['docs/failures/']['state'], 'not-required')
        (self.root / 'docs/failures').mkdir(parents=True)
        _, items = self.inspect()
        self.assertEqual(items['docs/failures/']['state'], 'present')

    def test_module_directory_and_invalid_root(self):
        module = self.root / 'custom_module'
        module.mkdir()
        (module / '__init__.py').write_text('')
        self.assertEqual(self.inspect()[1]['source/']['state'], 'present')
        with tempfile.TemporaryDirectory() as outside:
            result = subprocess.run([sys.executable, str(SCRIPT), '--root', outside, '--json'],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)['items'], [])

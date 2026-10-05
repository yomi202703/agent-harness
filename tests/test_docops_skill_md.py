"""docops is script-owned: the scripts carry the facts and the moves, SKILL.md the choices.

Every non-zero exit of a docops script ends with a NEXT line, root-prefixed where a
sweep's audit reads it, and SKILL.md restates no exit code or output shape that
`--help` already prints (sweep row of 2026-10-05; d-ah-20261003-092159 pattern).
"""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from tests.test_docops_check_repo import init_repo, ledger, ROOT

SCRIPTS = ROOT / 'skills/docops/scripts'
SKILL = ROOT / 'skills/docops/SKILL.md'


def run(script, *args, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          cwd=cwd, capture_output=True, text=True)


class SkillMdTest(unittest.TestCase):
    def test_skill_md_names_the_scripts_and_no_script_fact(self):
        text = SKILL.read_text(encoding='utf-8')
        self.assertLessEqual(len(text.encode()), 2048)
        for name in ('check_repo.py', 'check_tree.py', 'verify_migration.py', 'sweep_fleet.py'):
            self.assertIn(name, text)
        self.assertIsNone(re.search(r'[Ee]xit\s+\d', text), 'exit codes belong to --help and NEXT')
        self.assertNotIn('"rows"', text)
        self.assertNotIn('NEXT:', text.replace('`NEXT:`', ''), 'the moves live in the scripts')

    def test_help_carries_the_facts(self):
        for script, fact in (('check_repo.py', 'Exit 2'), ('verify_migration.py', '--tracked-only'),
                             ('sweep_fleet.py', '--expect-rows')):
            self.assertIn(fact, run(script, '--help').stdout)


class NextLineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        init_repo(self.root)

    def test_check_repo_violation_and_error_end_with_a_rooted_next(self):
        ledger(self.root)
        (self.root / 'AGENTS.md').write_text('- A fact\n')
        result = run('check_repo.py', '--root', str(self.root))
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout.splitlines()[-1].startswith(f'{self.root}: NEXT: '), result.stdout)
        with tempfile.TemporaryDirectory() as outside:
            result = run('check_repo.py', '--root', outside, '--json')
        self.assertEqual(result.returncode, 2)
        self.assertIn('NEXT: ', json.loads(result.stdout)['next'])

    def test_check_repo_pass_has_no_next(self):
        result = run('check_repo.py', '--root', str(self.root), '--json')
        self.assertEqual(result.returncode, 0)
        self.assertIsNone(json.loads(result.stdout)['next'])

    def test_verify_migration_failure_and_git_error_name_the_move(self):
        (self.root / 'live.md').write_text('x\n')
        result = run('verify_migration.py', '--root', str(self.root), '--absent', 'live.md')
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout.splitlines()[-1].startswith(f'{self.root}: NEXT: '))
        with tempfile.TemporaryDirectory() as outside:
            result = run('verify_migration.py', '--root', outside, '--no-literal', 'x')
        self.assertEqual(result.returncode, 2)
        self.assertNotIn('Traceback', result.stderr)
        self.assertTrue(result.stderr.splitlines()[-1].split(': ', 1)[1].startswith('NEXT: '), result.stderr)

    def test_sweep_check_failure_ends_with_next(self):
        recording = self.root.parent / f'{self.root.name}-rec.json'
        self.addCleanup(lambda: recording.unlink(missing_ok=True))
        recording.write_text(json.dumps(dict(rows=[])))
        result = run('sweep_fleet.py', '--check', str(recording), '--expect-rows', '1')
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout.splitlines()[-1].startswith('NEXT: '))


if __name__ == '__main__':
    unittest.main()

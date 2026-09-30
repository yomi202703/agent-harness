"""Migration assertions must fail rather than silently narrow their scope."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_docops_check_repo import init_repo, ROOT

SCRIPT = ROOT / 'skills/docops/scripts/verify_migration.py'


class MigrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        init_repo(self.root)
        (self.root / '.claude').mkdir()
        (self.root / '.claude/settings.json').write_text('{}')
        (self.root / 'live.md').write_text('report/knowledge.md\n')
        subprocess.run(['git', '-C', str(self.root), 'add', 'live.md', '.claude/settings.json'],
                       check=True, capture_output=True)

    def run_check(self, *arguments):
        return subprocess.run([sys.executable, str(SCRIPT), '--root', str(self.root),
                               *arguments], capture_output=True, text=True)

    def test_two_groups_do_not_share_positive_pathspec(self):
        result = self.run_check('--no-literal', 'report/', '--scope', ':!:_dev/plan',
                                ':!:_dev/archive', '--no-literal', 'decisions_gate.py',
                                '--scope', '.claude/settings.json')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f'{self.root}/live.md:', result.stdout)

    def test_no_scope_means_all_tracked_files(self):
        result = self.run_check('--no-literal', 'report/')
        self.assertEqual(result.returncode, 1)
        self.assertIn('live.md', result.stdout)

    def test_scope_without_literal_is_argument_error(self):
        self.assertEqual(self.run_check('--scope', 'live.md').returncode, 2)

    def test_absence_and_json(self):
        result = self.run_check('--absent', 'missing', 'another-missing',
                                '--json-valid', '.claude/settings.json')
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_check('--absent', 'live.md', '--json-valid', 'live.md')
        self.assertEqual(result.returncode, 1)
        self.assertIn('must be absent', result.stdout)
        self.assertIn('invalid JSON', result.stdout)

    def test_dangling_symlink_is_not_absent(self):
        (self.root / 'link').symlink_to('missing')
        self.assertEqual(self.run_check('--absent', 'link').returncode, 1)

    def test_git_failure_does_not_report_success(self):
        with tempfile.TemporaryDirectory() as outside:
            result = self.run_check('--root', outside, '--no-literal', 'report/')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('git grep failed', result.stderr)

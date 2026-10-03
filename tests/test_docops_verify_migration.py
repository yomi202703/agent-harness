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

    def test_no_scope_means_the_whole_repository(self):
        result = self.run_check('--no-literal', 'report/')
        self.assertEqual(result.returncode, 1)
        self.assertIn('live.md', result.stdout)

    def test_an_untracked_file_is_searched(self):
        """A migration's own output is not staged yet.

        The search was tracked-only, so a forbidden literal in a file the
        migration had just written returned exit 0 and no output, and returned
        exit 1 naming the file the moment it was `git add`ed. Every fixture in
        this class stages its files, which is why the exclusion was never
        visible in a test that passed.
        """
        (self.root / 'fresh.md').write_text('report/knowledge.md\n')
        result = self.run_check('--no-literal', 'report/')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f'{self.root}/fresh.md:', result.stdout)

    def test_tracked_only_restores_the_commit_boundary_reading(self):
        (self.root / 'fresh.md').write_text('report/knowledge.md\n')
        result = self.run_check('--no-literal', 'report/', '--tracked-only')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn('fresh.md', result.stdout)
        self.assertIn('live.md', result.stdout)

    def test_a_gitignored_file_is_not_searched(self):
        """The secret environment file is never inspected (SKILL.md).

        git grep excludes ignored paths unless --no-exclude-standard, which is
        never passed, so .env and data/ stay out while untracked work does not.
        """
        (self.root / '.gitignore').write_text('secret.md\n')
        (self.root / 'secret.md').write_text('report/knowledge.md\n')
        result = self.run_check('--no-literal', 'report/')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn('secret.md', result.stdout)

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

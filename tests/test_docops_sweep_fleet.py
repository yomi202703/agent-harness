"""Recorded fleet judgement checks both streams and the caller's expected count."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_docops_check_repo import init_repo, ROOT

SCRIPT = ROOT / 'skills/docops/scripts/sweep_fleet.py'


class FleetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.roots = [self.base / 'one', self.base / 'two']
        for root in self.roots:
            root.mkdir()
            init_repo(root)
        self.record = self.base / 'record.json'

    def row(self, root, code=0):
        return dict(root=str(root), argv=['python3', 'checker', '--root', str(root)],
                    exit=code, stdout=f'{root}\n{root}/AGENTS.md: diagnostic\n', stderr='')

    def check(self, rows, expected=2):
        self.record.write_text(json.dumps(dict(rows=rows)))
        return subprocess.run([sys.executable, str(SCRIPT), '--check', str(self.record),
                               '--expect-rows', str(expected)], capture_output=True, text=True)

    def test_valid_rows_accept_all_three_exits(self):
        for code in (0, 1, 2):
            with self.subTest(code=code):
                result = self.check([self.row(root, code) for root in self.roots])
                self.assertEqual(result.returncode, 0, result.stdout)

    def test_foreign_root_in_stderr_fails(self):
        rows = [self.row(root) for root in self.roots]
        rows[0]['stderr'] = f'{self.roots[1]}/AGENTS.md: diagnostic\n'
        self.assertEqual(self.check(rows).returncode, 1)

    def test_short_recording_fails_expected_count(self):
        result = self.check([self.row(self.roots[0])])
        self.assertEqual(result.returncode, 1)
        self.assertIn('expected 2 rows; recorded 1', result.stdout)

    def test_root_belonging_to_no_row_fails_both_streams(self):
        for stream in ('stdout', 'stderr'):
            with self.subTest(stream=stream):
                rows = [self.row(root) for root in self.roots]
                rows[0][stream] += f'{ROOT}/AGENTS.md: leaked install path\n'
                self.assertEqual(self.check(rows).returncode, 1)

    def test_traceback_bad_exit_wrong_first_line_and_prefix_collision(self):
        for field, value in (('stderr', 'Traceback\n'), ('exit', 3), ('exit', True),
                             ('stdout', 'wrong\n'),
                             ('stderr', f'{self.roots[0]}-other/AGENTS.md: wrong\n')):
            with self.subTest(field=field, value=value):
                rows = [self.row(root) for root in self.roots]
                rows[0][field] = value
                self.assertEqual(self.check(rows).returncode, 1)

    def test_record_preserves_order_and_writes_no_repository_file(self):
        before = [{str(p.relative_to(root)): p.read_bytes()
                   for p in root.rglob('*') if p.is_file()} for root in self.roots]
        result = subprocess.run([sys.executable, str(SCRIPT), '--repos',
                                 ','.join(str(r) for r in reversed(self.roots)),
                                 '--out', str(self.record)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(self.record.read_text())['rows']
        self.assertEqual([row['root'] for row in rows], [str(r) for r in reversed(self.roots)])
        self.assertTrue(all('--no-staged-only' in row['argv'] for row in rows))
        after = [{str(p.relative_to(root)): p.read_bytes()
                  for p in root.rglob('*') if p.is_file()} for root in self.roots]
        self.assertEqual(before, after)
        self.assertEqual(self.check(rows).returncode, 0)

    def test_out_inside_repository_is_rejected(self):
        result = subprocess.run([sys.executable, str(SCRIPT), '--repos', str(self.roots[0]),
                                 '--out', str(self.roots[0] / 'record.json')],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.roots[0] / 'record.json').exists())

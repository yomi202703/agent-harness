import json
from pathlib import Path
import tempfile
import unittest

import _common as C
from tests import fake_herdr as F

VALID = ('verdict: changes-needed\nchecks: unit=pass lint=fail\n'
         'diffstat: 2 files, +10 -3\n- [blocking] src/a.py:12 Handle empty input.\n'
         '- [minor] src/b.py:2 Clarify the name.\n')


class ReviewSummaryTests(unittest.TestCase):
    def run_report(self, body):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'review.md'
            path.write_bytes(body if isinstance(body, bytes) else body.encode())
            fake = F.FakeHerdr([])
            self.addCleanup(fake.close)
            return F.run('review_summary.py', ['--report', str(path)], fake.env())

    def test_valid(self):
        code, out, stdout, _ = self.run_report(VALID)
        self.assertEqual(code, 0, out)
        self.assertEqual(stdout.count('\n'), 1)
        self.assertEqual(out['result'], {
            'verdict': 'changes-needed', 'checks': 'unit=pass lint=fail',
            'diffstat': '2 files, +10 -3', 'findings': VALID.splitlines()[3:]})

    def test_verdicts_and_no_checks_or_findings(self):
        for verdict in ('ok', 'changes-needed', 'blocking'):
            code, out, _, _ = self.run_report(
                f'verdict: {verdict}\nchecks: none named\ndiffstat: 0 files, +0 -0\n')
            self.assertEqual(code, 0, out)
            self.assertEqual(out['result']['findings'], [])

    def test_malformed(self):
        cases = {
            'verdict': VALID.replace('changes-needed', 'maybe'),
            'checks': VALID.replace('lint=fail', 'lint=unknown'),
            'checks_missing': VALID.replace('checks:', 'tests:'),
            'checks_duplicate_equal': VALID.replace('unit=pass', 'unit=x=pass'),
            'diffstat': VALID.replace('2 files, +10 -3', 'two files'),
            'missing_header': '\n'.join(VALID.splitlines()[1:]),
            'reordered': '\n'.join(reversed(VALID.splitlines())),
            'six_findings': VALID + '- [minor] a:1 Finding.\n' * 4,
            'severity': VALID.replace('[minor]', '[warning]'),
            'line': VALID.replace('src/a.py:12', 'src/a.py:0'),
            'missing_finding': VALID.replace('Handle empty input.', ''),
            'raw_plus': VALID + '+raw secret\n',
            'raw_minus': VALID + '-raw secret\n',
            'hunk': VALID + '-@@ secret\n',
            'raw_hunk': VALID + '@@ secret\n',
            'fence': VALID.replace('Clarify the name.', '```secret```'),
            'extra_blank': VALID + '\n',
            'control': VALID.replace('name.', 'name.\t'),
            'encoding': b'\xff',
        }
        for name, body in cases.items():
            with self.subTest(name=name):
                code, out, stdout, _ = self.run_report(body)
                self.assertEqual(code, 1, out)
                self.assertEqual(out['error']['code'], 'review_malformed')
                self.assertNotIn('Handle empty input', stdout)
                self.assertNotIn('secret', stdout)
                self.assertEqual(out['error']['next'], C.NEXT['review_malformed'])

    def test_oversized_does_not_echo_body(self):
        body = VALID + 'BODY-MUST-NOT-LEAK' * 100
        code, out, stdout, _ = self.run_report(body)
        self.assertEqual(code, 1)
        self.assertEqual(out['error']['code'], 'review_malformed')
        self.assertNotIn('BODY-MUST-NOT-LEAK', stdout)
        self.assertNotIn('Handle empty input', stdout)

    def test_byte_boundary_and_complete_large_envelope(self):
        prefix = 'verdict: ok\nchecks: none named\ndiffstat: 1 files, +1 -0\n- [minor] a:1 '
        body = prefix + '"' * (1500 - len(prefix.encode()))
        code, out, stdout, _ = self.run_report(body)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['result']['findings'], body.splitlines()[3:])
        self.assertLessEqual(len(stdout.encode()), 4096)
        code, out, _, _ = self.run_report(body + 'x')
        self.assertEqual(code, 1)
        self.assertEqual(out['error']['code'], 'review_malformed')
        code, out, _, _ = self.run_report(prefix + '大' * 500)
        self.assertEqual(code, 1)

    def test_unreadable(self):
        fake = F.FakeHerdr([])
        self.addCleanup(fake.close)
        with tempfile.TemporaryDirectory() as directory:
            code, out, _, _ = F.run('review_summary.py', ['--report', directory], fake.env())
        self.assertEqual(code, 1)
        self.assertEqual(out['error']['code'], 'review_malformed')

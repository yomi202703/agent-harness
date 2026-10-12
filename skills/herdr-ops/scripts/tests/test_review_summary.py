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
    def run_report(self, body, run=F.call):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'review.md'
            path.write_bytes(body if isinstance(body, bytes) else body.encode())
            fake = F.FakeHerdr([])
            self.addCleanup(fake.close)
            return run('review_summary.py', ['--report', str(path)], fake.env())

    def test_valid(self):
        # Process: the envelope is exactly one line on the process's stdout.
        code, out, stdout, _ = self.run_report(VALID, F.run)
        self.assertEqual(code, 0, out)
        self.assertEqual(stdout.count('\n'), 1)
        self.assertEqual(out['result'], {
            'verdict': 'changes-needed', 'checks': 'unit=pass lint=fail',
            'diffstat': '2 files, +10 -3', 'findings': [{'finding': line} for line in VALID.splitlines()[3:]],
            'left_behind': False})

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
        # Process: the 4096-byte bound is on the bytes the process writes.
        code, out, stdout, _ = self.run_report(body, F.run)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['result']['findings'], [{'finding': line} for line in body.splitlines()[3:]])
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
            code, out, _, _ = F.call('review_summary.py', ['--report', directory], fake.env())
        self.assertEqual(code, 1)
        self.assertEqual(out['error']['code'], 'review_malformed')


HEADERS = 'verdict: ok\nchecks: alpha=pass beta=pass\ndiffstat: 3 files, +30 -4\n'
FINDING = '- [minor] dir/file.py:7 Placeholder sentence.\n'


class RefusedSampleTests(unittest.TestCase):
    """One case per refused reviewer report, its rejected line kept and its content replaced."""

    run_report = ReviewSummaryTests.run_report

    def assert_refused(self, body, line, *needles):
        code, out, stdout, _ = self.run_report(body)
        self.assertEqual(code, 1, out)
        self.assertEqual(out['error']['code'], 'review_malformed')
        self.assertEqual(out['error'].get('line'), line)
        self.assertIn(f'line {line}:' if line else 'exceeds', out['error']['message'])
        for needle in needles:
            self.assertIn(needle, out['error']['message'])
        self.assertNotIn('Placeholder', stdout)
        self.assertNotIn('qualifier', stdout)
        return out['error']['message']

    def test_checks_with_parenthesised_qualifiers(self):
        body = ('verdict: changes-needed\n'
                'checks: alpha=pass beta=fail(qualifier only) gamma=fail(qualifier) delta=pass(1/2/3)\n'
                'diffstat: 13 files, +530 -311\n' + FINDING * 5)
        self.assert_refused(body, 2, 'token 2', '`<name>=pass|fail` tokens', 'put counts and reasons in a finding')

    def test_checks_with_qualifier_on_first_token(self):
        body = ('verdict: ok\n'
                'checks: alpha=pass(7/7 qualifier; other collection fails, unrelated) beta=pass\n'
                'diffstat: 11 files, +1206 -16\n' + FINDING * 2)
        self.assert_refused(body, 2, 'token 1')

    def test_finding_without_brackets_or_line(self):
        body = HEADERS + '- minor dir/sub: Placeholder sentence.\n- minor other check: Placeholder.\n'
        self.assert_refused(body, 4, 'square brackets', '- [<blocking or minor>] <path>:<line> <sentence>`')

    def test_finding_with_colon_severity(self):
        body = HEADERS + '- minor: dir/file.py:156 Placeholder sentence.\n' + FINDING
        self.assert_refused(body, 4, 'square brackets')

    def test_finding_citing_a_bare_commit(self):
        body = HEADERS + FINDING + '- [minor] 0123abcd Placeholder sentence about the commit message.\n'
        self.assert_refused(body, 5, '<sha>:1')
        code, out, _, _ = self.run_report(body.replace('0123abcd ', '0123abcd:1 '))
        self.assertEqual(code, 0, out)

    def test_writer_report_given_as_review(self):
        body = '# Report: placeholder\n\n## Commits\n' + '- `0123abc` placeholder commit line\n' * 60
        self.assertIn('check --report', self.assert_refused(body, None))

    def test_still_malformed_after_protocol_change(self):
        # The protocol now says the shape plainly; the parser did not relax to meet old mistakes.
        for body in (HEADERS.replace('beta=pass', 'beta=pass(qualifier)'),
                     HEADERS + '- minor dir/file.py:7 Placeholder sentence.\n',
                     HEADERS + '- [minor] dir/file.py Placeholder sentence.\n',
                     HEADERS + '- [minor] dir/file.py:7\n'):
            with self.subTest(body=body):
                code, out, _, _ = self.run_report(body)
                self.assertEqual(code, 1, out)
                self.assertEqual(out['error']['code'], 'review_malformed')

    def test_protocol_example_parses(self):
        import review_summary
        brief = C.compose_reviewer_brief('/r/report.md', 'task', 'base', 'branch', 'a' * 32)
        example = brief.split('Example:\n', 1)[1].split('No diff hunks', 1)[0]
        result = review_summary.parse_report(example.encode())
        self.assertEqual(result['findings'], [{'finding': '- [minor] src/a.py:12 Handle empty input.'}])
        for rule in ('- [<blocking or minor>] <path>:<line>', 'nothing else', 'counts and reasons go in a finding', '<sha>:1'):
            self.assertIn(rule, brief)
        self.assertNotIn('...', brief.split('line 2: ', 1)[1].split('\n', 1)[0])


class ThemeTests(unittest.TestCase):
    def test_valid_link_and_absent_link(self):
        import review_summary as V
        body = HEADERS + FINDING.rstrip() + " same_theme_as: 1:2 moved\n" + FINDING
        parsed = V.parse_report(body.encode(), {"1:2"})
        self.assertEqual(parsed["findings"][0]["same_theme_as"], "1:2")
        self.assertNotIn("same_theme_as", parsed["findings"][1])
        self.assertNotIn("label", parsed["findings"][1])
        self.assertNotIn("same_theme_as", parsed["findings"][0]["finding"])
        self.assertEqual(parsed["findings"][0]["finding"], FINDING.rstrip())

    def test_each_label_is_carried_beside_the_mark(self):
        import review_summary as V
        for label in ("left_behind", "introduced", "moved"):
            with self.subTest(label=label):
                parsed = V.parse_report((HEADERS + FINDING.rstrip() + f" same_theme_as: 1:2 {label}\n"
                                         + FINDING).encode(), {"1:2"})
                self.assertEqual(parsed["findings"][0], {"finding": FINDING.rstrip(),
                                                         "same_theme_as": "1:2", "label": label})
                self.assertEqual(parsed["left_behind"], label == "left_behind")
        parsed = V.parse_report((HEADERS + FINDING).encode(), {"1:2"})
        self.assertIs(parsed["left_behind"], False)

    def test_a_mark_without_a_label_or_with_another_label_is_refused(self):
        import review_summary as V
        for suffix in (" same_theme_as: 1:2", " same_theme_as: 1:2 trailing", " same_theme_as: 1:2 Left_behind",
                       " same_theme_as: 1:2 left-behind", " same_theme_as: 1:2 left_behind moved",
                       " same_theme_as: 1:2  moved", " same_theme_as: 1:2 recurrence"):
            with self.subTest(suffix=suffix), self.assertRaises(V.Malformed) as caught:
                V.parse_report((HEADERS + FINDING.rstrip() + suffix).encode(), {"1:2"})
            self.assertNotIn("trailing", str(caught.exception))

    def test_missing_unknown_malformed_and_duplicate_links_refused(self):
        import review_summary as V
        for suffix in (" same_theme_as: 2:1 moved", " same_theme_as: 0:1 moved", " same_theme_as: 1:0 moved",
                       " same_theme_as: 1:2 moved same_theme_as: 1:2 moved",
                       " same_theme_as: moved", " same_theme_as:"):
            with self.subTest(suffix=suffix), self.assertRaises(V.Malformed):
                V.parse_report((HEADERS + FINDING.rstrip() + suffix).encode(), {"1:2"})
        with self.assertRaises(V.Malformed):
            V.parse_report((HEADERS + FINDING.rstrip() + " same_theme_as: 1:2 moved").encode())

    def test_cli_validates_against_registry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "review.md"
            prior = root / "prior.json"
            report.write_text(HEADERS + FINDING.rstrip() + " same_theme_as: 1:2 left_behind\n")
            prior.write_text(json.dumps([{"id": "1:2", "finding": FINDING.rstrip()}]))
            fake = F.FakeHerdr([])
            self.addCleanup(fake.close)
            code, out, _, _ = F.call("review_summary.py", ["--report", str(report),
                "--prior-findings", str(prior)], fake.env())
            self.assertEqual(code, 0, out)
            self.assertEqual(out["result"]["findings"][0]["same_theme_as"], "1:2")
            self.assertEqual(out["result"]["findings"][0]["label"], "left_behind")
            self.assertIs(out["result"]["left_behind"], True)
            report.write_text(HEADERS + FINDING.rstrip() + " same_theme_as: 1:2\n")
            code, out, _, _ = F.call("review_summary.py", ["--report", str(report),
                "--prior-findings", str(prior)], fake.env())
            self.assertEqual((code, out["error"]["code"]), (1, "review_malformed"))
            self.assertIn("left_behind, introduced or moved", out["error"]["message"])
            report.write_text(HEADERS + FINDING.rstrip() + " same_theme_as: 1:2 left_behind\n")
            prior.write_text("[]")
            code, out, _, _ = F.call("review_summary.py", ["--report", str(report),
                "--prior-findings", str(prior)], fake.env())
            self.assertEqual((code, out["error"]["code"]), (1, "review_malformed"))

"""Invented evidence only: returned coverage, grouped rankings and failure cleanup."""
from contextlib import closing
import json
import sqlite3
from unittest.mock import patch

from tests.test_v11 import V11Tests
from detectors import Policy
from review import run


class CoverageTests(V11Tests):
    def numbered(self, first, last):
        return '\n'.join(f'{n:6}\tfictional' for n in range(first, last + 1))

    def test_truncated_read_then_continuations_and_real_reread(self):
        rows = [self.call(tid='a'), self.result('a', self.numbered(1, 699) + '\nOutput truncated'),
                self.call(args={'file_path': '/file', 'offset': 700, 'limit': 600}, tid='b'),
                self.result('b', [{'type': 'text', 'text': self.numbered(700, 1299)}]),
                self.call(args={'file_path': '/file', 'offset': 1300, 'limit': 630}, tid='c'),
                self.result('c', self.numbered(1300, 1929))]
        self.assertFalse(any(r['category'] == 'reread' for r in self.findings(rows)))
        rows += [self.call(args={'file_path': '/file', 'offset': 700, 'limit': 600}, tid='d'),
                 self.result('d', self.numbered(700, 1299))]
        found = [r for r in self.findings(rows) if r['category'] == 'reread']
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['details']['overlap_lines'], 600)
        run(self.root, self.out, Policy())
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            requested, covered, basis = db.execute('SELECT requested_ranges_json,covered_ranges_json,coverage_basis FROM reads ORDER BY call LIMIT 1').fetchone()
            self.assertEqual(json.loads(requested), [[1, None]])
            self.assertEqual(json.loads(covered), [[1, 699]])
            self.assertEqual(basis, 'result_line_numbers')
            self.assertNotIn('fictional', (self.out / 'agentlog.db').read_bytes().decode('utf8', errors='ignore'))

    def test_explicit_notice_error_and_fallback(self):
        rows = [self.call(tid='a'), self.result('a', 'Output truncated; Showing lines 1-10'),
                self.call(args={'file_path': '/file', 'offset': 11}, tid='b'),
                self.result('b', '11→invented'), self.call(tid='err'),
                self.result('err', '1\tignored', error=True), self.call(tid='plain'),
                self.result('plain', 'unnumbered')]
        self.write(rows)
        run(self.root, self.out, Policy())
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            self.assertEqual(db.execute('SELECT coverage_basis FROM reads ORDER BY call').fetchall(),
                             [('result_notice',), ('result_line_numbers',), ('requested_error',), ('requested_no_line_numbers',)])
        found = [r for r in self.findings(rows[:4]) if r['category'] == 'reread']
        self.assertEqual(found, [])

    def test_failure_removes_private_temporary_database_and_preserves_previous(self):
        self.write(self.reads([{}, {}]))
        run(self.root, self.out, Policy())
        original = (self.out / 'agentlog.db').read_bytes()
        with patch('review.render', side_effect=RuntimeError('injected failure')):
            with self.assertRaises(RuntimeError):
                run(self.root, self.out, Policy())
        self.assertFalse((self.out / 'agentlog.db.tmp').exists())
        self.assertEqual((self.out / 'agentlog.db').read_bytes(), original)

    def test_constructor_failure_removes_temporary_database(self):
        def fail(path):
            path.write_text('private invented input')
            raise RuntimeError('injected constructor failure')
        with patch('review.Database', side_effect=fail):
            with self.assertRaises(RuntimeError):
                run(self.root, self.out, Policy())
        self.assertFalse((self.out / 'agentlog.db.tmp').exists())

    def test_grouping_count_locators_context_and_fixed_top_three(self):
        for session in ('busy', 'other', 'third', 'fourth'):
            records = []
            for signature in range(5):
                for occurrence in range(12 if session == 'busy' else 3):
                    tid = f'{signature}-{occurrence}'
                    records += [self.call('Bash', {'command': f'fictional-{signature}'}, tid),
                                self.result(tid, 'Exit code 1')]
            self.write(records, f'project/{session}.jsonl')
        run(self.root, self.out, Policy())
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            groups = db.execute("SELECT occurrence_count,finding_count,first_locator_json,last_locator_json FROM grouped_calls WHERE category='repeat_call' AND session='busy'").fetchall()
            self.assertEqual(len(groups), 5)
            for count, findings, first, last in groups:
                self.assertEqual((count, findings), (12, 11))
                self.assertLess(json.loads(first)['line'], json.loads(last)['line'])
            self.assertEqual(db.execute("SELECT DISTINCT occurrence_count FROM grouped_calls WHERE category='retry_loop' AND session='busy'").fetchall(), [(11,)])
        report = (self.out / 'report.md').read_text()
        for category in ('repeat_call', 'retry_loop'):
            section = report.split(f'## Top {category} candidates')[1].split('\n## ')[0]
            lines = [line for line in section.splitlines() if line.startswith('- **')]
            self.assertEqual(len(lines), 3)
            self.assertEqual(sum('session project / busy;' in line for line in lines), 3)
            self.assertTrue(all('first ' in line and 'last ' in line and ('occurrences' in line or 'retries after errors' in line) for line in lines))
        self.assertNotIn('per-session cap', report)

    def test_detection_floor_and_fleet_table_limit(self):
        offer = self.record(type='attachment', attachment={'type': 'skill_listing',
                             'content': '\n'.join(f'- skill{i}: invented' for i in range(10))})
        records = [offer]
        for i, size in enumerate((11, 15, 30, 40, 50)):
            records += [self.call('X', {'i': i}, str(i)), self.result(str(i), 'x' * size)]
        self.write(records)
        run(self.root, self.out, Policy(output_bytes=10), report_limit=1)
        report = (self.out / 'report.md').read_text()
        self.assertNotIn('ranking floor', report)
        self.assertNotIn('omitted by row cap', report)
        section = report.split('## Top oversized_output candidates')[1].split('\n## ')[0]
        self.assertEqual(sum(line.startswith('- **') for line in section.splitlines()), 3)
        self.assertLess(section.index('50 bytes'), section.index('40 bytes'))
        self.assertLess(section.index('40 bytes'), section.index('30 bytes'))
        table = report.split('## Fleet offered versus used')[1].split('Only explicit offers')[0]
        self.assertEqual(sum(line.startswith('| skill |') for line in table.splitlines()), 1)
        self.assertIn('fleet_configuration', table)

    def test_same_signature_in_separate_contexts_never_merges(self):
        self.write(self.reads([{}, {}, {}]))
        self.write(self.reads([{}, {}]), 'project/parent/subagents/agent-child.jsonl')
        run(self.root, self.out, Policy())
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            rows = db.execute("SELECT context,occurrence_count FROM grouped_calls WHERE category='repeat_call' ORDER BY occurrence_count").fetchall()
            self.assertEqual([row[1] for row in rows], [2, 3])
            self.assertEqual(len({row[0] for row in rows}), 2)

    def test_sparse_numbered_coverage_preserves_gaps(self):
        records = [self.call(tid='a'), self.result('a', '1\tfirst\n3\tthird'),
                   self.call(args={'file_path': '/file', 'offset': 2, 'limit': 1}, tid='b'),
                   self.result('b', '2\tsecond')]
        self.assertFalse(any(r['category'] == 'reread' for r in self.findings(records)))
        run(self.root, self.out, Policy())
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            self.assertEqual(json.loads(db.execute('SELECT covered_ranges_json FROM reads ORDER BY call LIMIT 1').fetchone()[0]), [[1, 1], [3, 3]])

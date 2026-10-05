"""Synthetic v1.1 regressions: page overlap, evidence joins and bounded reports."""
from contextlib import closing
import json
import sqlite3
from unittest import TestCase

from tests import test_review
from detectors import Policy, read_identity
from review import run, render, REPORT_MAX_BYTES


class V11Tests(TestCase):
    setUp = test_review.ReviewTests.setUp
    record = test_review.ReviewTests.record
    call = test_review.ReviewTests.call
    result = test_review.ReviewTests.result
    write = test_review.ReviewTests.write
    findings = test_review.ReviewTests.findings
    reads = test_review.ReviewTests.reads


class PageTests(V11Tests):
    def test_pdf_ranges_lists_and_opaque_identity(self):
        cases = [(['1-5', '6'], 0), (['1-5', '3'], 1),
                 (['1, 3-5', '2,4-6'], 1), (['1-3,2-5', '5'], 1),
                 (['unknown', 'other'], 0), (['unknown', 'unknown'], 1),
                 (['3-1', '1-3'], 0), (['', ''], 1)]
        for pages, count in cases:
            with self.subTest(pages=pages):
                rows = self.findings(self.reads([{'pages': x} for x in pages]))
                found = [r for r in rows if r['category'] == 'reread']
                self.assertEqual(len(found), count)
                if found:
                    self.assertNotEqual(found[0]['details']['range_basis'], 'lines')
        rows = self.findings(self.reads([{}, {'pages': '1-5'}]))
        self.assertFalse(any(r['category'] == 'reread' for r in rows))
        rows = self.findings(self.reads([{'pages': '1,3-5'}, {'pages': '2,4-6'}]))
        self.assertEqual(next(r for r in rows if r['category'] == 'reread')['details']['overlap_pages'], 2)
        self.assertEqual(read_identity({'pages': '1-3,2-5'}), ('pages', ((1, 5),)))

    def test_pdf_read_invalidations(self):
        r = self.reads([{'pages': '1-5'}, {'pages': '3'}])
        r.insert(2, self.call('Edit', {'file_path': '/file'}))
        self.assertFalse(any(x['category'] == 'reread' for x in self.findings(r)))

    def test_database_joins_configuration_and_rebuild(self):
        offer = self.record(type='attachment', attachment={'type': 'skill_listing', 'content': '- demo: D\n- never: N'})
        self.write([offer] + self.reads([{'pages': '1,3-5'}, {'pages': '4'}]))
        self.write([self.call('Skill', {'skill': 'demo'})], 'project/parent/subagents/agent-c.jsonl')
        run(self.root, self.out, Policy())
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT nested,parent IS NOT NULL FROM sessions ORDER BY nested').fetchall(), [(0, 0), (1, 1)])
            self.assertEqual(db.execute("SELECT offered_sessions,used_sessions,never_used FROM fleet_configuration WHERE name='demo'").fetchone(), (1, 1, 0))
            self.assertEqual(db.execute("SELECT never_used FROM fleet_configuration WHERE name='never'").fetchone(), (1,))
            self.assertEqual(db.execute("SELECT count(*) FROM findings WHERE category='reread' AND call IS NOT NULL").fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM results WHERE call IS NOT NULL').fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT start,end FROM reads ORDER BY call,start').fetchall(), [(1, 1), (3, 5), (4, 4)])
            self.assertEqual(db.execute('SELECT sum(result_bytes) FROM tool_calls').fetchone()[0], 4)
            self.assertEqual(json.loads(db.execute("SELECT input_json FROM tool_calls WHERE tool_name='Read' ORDER BY id LIMIT 1").fetchone()[0])['pages'], '1,3-5')
        metrics = run(self.root, self.out, Policy(), project='absent')
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM tool_calls').fetchone()[0], 0)
        self.assertEqual(metrics['session_count'], 0)

    def test_report_session_caps_signal_priority_and_media(self):
        self.write(self.reads([{}, {}, {}]))
        self.write([self.call('Read', {'file_path': '/a.pdf'}, 'pdf'),
                    self.result('pdf', 'x' * 100), self.call('Read', {'file_path': '/i'}, 'image'),
                    self.result('image', [{'type': 'image', 'source': {'data': 'x' * 100}}])], 'project/noisy.jsonl')
        metrics = run(self.root, self.out, Policy(output_bytes=10), report_limit=1, report_output_bytes=20)
        report = (self.out / 'report.md').read_text()
        self.assertEqual(report.count('\n### '), 1)
        self.assertIn('### project / parent', report)
        self.assertIn('additional findings', report)
        self.assertLess(report.index('#### reread'), report.index('#### oversized_output'))
        self.assertIn('Biggest outputs: pdf', report)
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            self.assertEqual(set(x[0] for x in db.execute('SELECT output_kind FROM results')), {'text_or_other', 'pdf', 'media'})
            # One pathological name cannot make a summary exceed its ceiling.
            db.execute("INSERT INTO offers VALUES('project','parent','skill',?,1,0)", ('z' * REPORT_MAX_BYTES,))
            bounded = render(db, metrics, self.root, 1)
        self.assertLessEqual(len(bounded.encode()), REPORT_MAX_BYTES)
        self.assertIn('byte ceiling reached', bounded)



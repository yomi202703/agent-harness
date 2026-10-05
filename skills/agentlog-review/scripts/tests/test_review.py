"""Only synthetic log fixtures. Each parser contract has an executable regression."""
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import tempfile
import unittest

from detectors import Policy, detect_session, error_result, similar
from parser import ClaudeParser
from review import run, main, safe_output, escaped


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'input'
        self.root.mkdir()
        self.out = Path(self.tmp.name) / 'output'
        self.n = 0

    def record(self, content=None, **kwargs):
        self.n += 1
        return {'type': 'assistant', 'uuid': f'u{self.n}', 'sessionId': 'parent',
                'cwd': '/project/demo', 'timestamp': '2026-10-02T00:00:00Z',
                'message': {'id': f'm{self.n}', 'content': content or []}, **kwargs}

    def call(self, name='Read', args=None, tid=None, **kwargs):
        tid = tid or f't{self.n + 1}'
        return self.record([{'type': 'tool_use', 'id': tid, 'name': name,
                             'input': args if args is not None else {'file_path': '/file'}}], **kwargs)

    def result(self, tid, content='ok', error=False, **kwargs):
        return self.record([{'type': 'tool_result', 'tool_use_id': tid,
                             'content': content, 'is_error': error}], type='user', **kwargs)

    def write(self, records, path='project/parent.jsonl'):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(''.join(json.dumps(r) + '\n' for r in records))
        return ClaudeParser().parse(dest, self.root)

    def findings(self, records, policy=None):
        return detect_session([self.write(records)], policy or Policy())[0]

    def reads(self, ranges):
        records = []
        for i, args in enumerate(ranges):
            records += [self.call(args={'file_path': '/file', **args}, tid=f'r{i}'), self.result(f'r{i}')]
        return records

    def test_workflow_recursion_and_parent_identity(self):
        self.write([self.call(tid='a')])
        child = self.write([self.call(tid='b'), self.result('b'), self.call(tid='c'), self.result('c')],
                           'project/parent/subagents/workflows/w/agent-child.jsonl')
        self.assertTrue(child.child)
        self.assertEqual(child.session_id, 'parent')
        metrics = run(self.root, self.out, Policy())
        self.assertEqual((metrics['main_files'], metrics['subagent_files']), (1, 1))
        self.assertEqual(metrics['findings']['reread'], 1)

    def test_usage_alias_union_and_disjoint_blocks(self):
        a = self.call('Bash', {'command': 'a'}, tid='a', requestId='req')
        a['message'].update(id='same', usage={'output_tokens': 10, 'input_tokens': 20})
        b = self.call('Bash', {'command': 'b'}, tid='b', requestId='req')
        b['message'].update(id='same', usage={'output_tokens': 15, 'input_tokens': 20})
        c = self.record(requestId='req')
        c['message'].update(id='other', usage={'output_tokens': 14})
        t = self.write([a, b, a, c])
        self.assertEqual(t.usage, {'output_tokens': 15, 'input_tokens': 20})
        self.assertEqual([e.data['arguments'] for e in t.events], [{'command': 'a'}, {'command': 'b'}])

    def test_late_usage_alias_merges_groups(self):
        a = self.record(requestId='r'); a['message'].pop('id'); a['message']['usage'] = {'input_tokens': 10}
        b = self.record(); b['message'].update(id='m', usage={'input_tokens': 12})
        c = self.record(requestId='r'); c['message'].update(id='m', usage={'input_tokens': 11})
        self.assertEqual(self.write([a, b, c]).usage['input_tokens'], 12)

    def test_full_tool_names_arguments_structured_join(self):
        t = self.write([self.call('mcp__server__long_name', {'nested': {'x': [1, 2]}}, 'a'),
                        self.result('a', [{'type': 'text', 'text': 'bad'}], True)])
        self.assertEqual(t.events[0].data['name'], 'mcp__server__long_name')
        self.assertEqual(t.events[1].data['content'], [{'type': 'text', 'text': 'bad'}])
        self.assertEqual(t.events[0].locator['tool_use_id'], t.events[1].locator['tool_use_id'])

    def test_sidechain_explicit_and_separate(self):
        r = self.reads([{}, {}])
        r[2]['isSidechain'] = r[3]['isSidechain'] = True
        r[2]['agentId'] = r[3]['agentId'] = 'child'
        t = self.write(r)
        self.assertTrue(t.events[2].sidechain)
        self.assertEqual(t.events[2].agent_id, 'child')
        self.assertEqual(detect_session([t], Policy())[0], [])

    def test_compaction_resets_resident_reads(self):
        r = self.reads([{}, {}])
        compact = self.record(type='system', subtype='compact_boundary', compactMetadata={'trigger': 'auto'})
        r.insert(2, compact)
        self.assertFalse(any(x['category'] == 'reread' for x in self.findings(r)))
        t = self.write(r)
        self.assertEqual(t.events[2].data['metadata'], {'trigger': 'auto'})

    def test_each_edit_invalidates(self):
        for tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
            with self.subTest(tool=tool):
                r = self.reads([{}, {}])
                r.insert(2, self.call(tool, {'notebook_path' if tool == 'NotebookEdit' else 'file_path': '/file'}))
                self.assertFalse(any(x['category'] == 'reread' for x in self.findings(r)))

    def test_offset_zero_is_line_one_resident_and_reread(self):
        for ranges in ([{'offset': 0, 'limit': 2}, {'offset': 1, 'limit': 2}],
                       [{'offset': 1, 'limit': 2}, {'offset': 0, 'limit': 2}],
                       [{'offset': 0}, {}]):
            with self.subTest(ranges=ranges):
                records = self.reads(ranges)
                for record in records[1::2]:
                    record['message']['content'][0]['content'] = '     1\tfirst\n     2\tsecond'
                rows = [r for r in self.findings(records) if r['category'] == 'reread']
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]['details']['range'][0], 1)
                self.assertEqual(rows[0]['details']['previous_range'][0], 1)
        self.assertFalse(any(r['category'] == 'reread' for r in self.findings(
            self.reads([{'offset': 0, 'limit': 2}, {'offset': 3, 'limit': 2}]))))
        self.assertFalse(any(r['category'] == 'reread' for r in self.findings(
            self.reads([{'offset': -1}, {}]))))

    def test_child_mutation_is_known_parent_reread_false_positive(self):
        for tool in ('Write', 'Edit'):
            with self.subTest(tool=tool):
                r = self.reads([{}, {}])
                parent = self.write(r[:2] + [self.call('Agent', {}, 'agent'),
                                            self.result('agent', 'done')] + r[2:])
                child = self.write([self.call(tool, {'file_path': '/file'}, 'edit'),
                                    self.result('edit')], 'project/parent/subagents/agent-c.jsonl')
                for transcripts in ([parent, child], [child, parent]):
                    rows = [r for r in detect_session(transcripts, Policy())[0] if r['category'] == 'reread']
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]['locator']['file'], 'project/parent.jsonl')
                inline = self.write(r[:2] + [self.call(tool, {'file_path': '/file'}, 'inline',
                                                      isSidechain=True, agentId='child')] + r[2:])
                rows = [r for r in detect_session([inline], Policy())[0] if r['category'] == 'reread']
                self.assertEqual(len(rows), 1)

    def test_evaluation_no_pooled_sessions_is_unmeasurable(self):
        from evaluate import evaluate
        offer = self.record(type='attachment', attachment={'type': 'skill_listing', 'content': '- demo: D'})
        self.write([offer] + self.reads([{}, {}]))
        run(self.root, self.out, Policy())
        pool = Path(self.tmp.name) / 'pooled.jsonl'
        pool.write_text(json.dumps({'category': 'unused_config', 'session_id': None, 'locator': {}}) + '\n' +
                        json.dumps({'category': 'reread', 'session_id': 'parent', 'locator': {}}) + '\n')
        result = evaluate(self.root, self.out, pool)
        self.assertEqual(result['breakage'], 0)
        config = result['coverage']['unused_config']
        self.assertEqual(config['coverage_status'], 'unmeasurable')
        self.assertEqual(config['coverage_reason'], 'no pooled sessions to compare with')
        self.assertIsNone(config['session_share'])
        self.assertEqual(config['detected_sessions'], 1)
        self.assertEqual(result['coverage']['reread']['session_share'], 1)
        self.assertEqual(result['coverage']['reread']['coverage_status'], 'measurable')
        self.assertIn('unused_config | unmeasurable: no pooled sessions', (self.out / 'evaluation.md').read_text())
        self.assertIn('coverage is unmeasurable', (self.out / 'report.md').read_text())

    def test_different_disjoint_ranges_not_reread(self):
        rows = self.findings(self.reads([{'offset': 1, 'limit': 10}, {'offset': 11, 'limit': 10}]))
        self.assertFalse(any(x['category'] == 'reread' for x in rows))

    def test_partial_range_overlap_and_threshold(self):
        r = self.reads([{'offset': 1, 'limit': 10}, {'offset': 10, 'limit': 10}])
        rows = self.findings(r)
        self.assertEqual(rows[0]['details']['overlap_lines'], 1)
        self.assertFalse(self.findings(r, Policy(reread_min_overlap=2)))

    def test_actual_mcp_only_and_slash_skill_invocation(self):
        inventory = self.record(type='attachment', attachment={'type': 'deferred_tools_record', 'entries': [{'name': 'mcp__srv__one'}]})
        text = self.record([{'type': 'text', 'text': 'mcp__srv__one'}])
        t = self.write([inventory, text])
        rows, _ = detect_session([t], Policy())
        self.assertEqual(rows[0]['category'], 'unused_config')
        slash = self.record([{'type': 'text', 'text': '<command-name>/demo</command-name>'}], type='user')
        listing = self.record(type='attachment', attachment={'type': 'skill_listing', 'content': '- demo: desc\n- other'})
        t = self.write([inventory, listing, slash, self.call('mcp__srv__one', {}, 'mc')])
        rows, _ = detect_session([t], Policy())
        self.assertEqual([(x['details']['kind'], x['details']['name']) for x in rows], [('skill', 'other')])

    def test_missing_inventory_cannot_see(self):
        _, stats = detect_session([self.write([self.call('Bash', {})])], Policy())
        self.assertIn('cannot-see', stats['visibility']['skill'])
        self.assertIn('cannot-see', stats['visibility']['mcp'])

    def test_invoked_skills_and_skill_tool(self):
        listing = self.record(type='attachment', attachment={'type': 'skill_listing', 'content': '- a: A\n- b: B'})
        invoked = self.record(type='attachment', attachment={'type': 'invoked_skills', 'skills': [{'name': 'a'}]})
        self.assertFalse(self.findings([listing, invoked, self.call('Skill', {'skill': 'b'})]))

    def test_repeat_canonical_arguments_and_threshold(self):
        r = [self.call('X', {'a': 1, 'b': 2}, 'x'), self.call('X', {'b': 2, 'a': 1}, 'y')]
        self.assertEqual(self.findings(r)[0]['category'], 'repeat_call')
        self.assertFalse(self.findings(r, Policy(repeat_min_count=3)))

    def test_error_then_similar_retry(self):
        r = [self.call('Bash', {'command': 'python run.py --old'}, 'a'), self.result('a', 'Exit code 1'),
             self.call('Bash', {'command': 'python run.py --new'}, 'b')]
        self.assertTrue(any(x['category'] == 'retry_loop' for x in self.findings(r)))
        self.assertFalse(any(x['category'] == 'retry_loop' for x in self.findings(r, Policy(retry_similarity=1))))

    def test_retry_window_and_order(self):
        r = [self.call('X', {}, 'a'), self.result('a', error=True), self.call('Y', {}, 'y'), self.call('X', {}, 'b')]
        self.assertFalse(any(x['category'] == 'retry_loop' for x in self.findings(r, Policy(retry_window=1))))
        r = [self.call('X', {}, 'a'), self.call('X', {}, 'b'), self.result('a', error=True)]
        self.assertFalse(any(x['category'] == 'retry_loop' for x in self.findings(r)))

    def test_error_text_is_not_automatically_error(self):
        self.assertFalse(error_result({'content': 'print("error")'}, 'Bash'))
        self.assertTrue(error_result({'content': {'exit_code': 2}}, 'X'))
        self.assertTrue(error_result({'content': [{'type': 'text', 'text': 'Exit code 2'}]}, 'Bash'))
        self.assertEqual(similar({}, {}), 1)

    def test_oversized_structured_bytes_and_parent_share(self):
        main_t = self.write([self.call('X', {}, 'a'), self.result('a', 'éé')])
        child = self.write([self.call('Y', {}, 'b'), self.result('b', {'value': 'long'})], 'project/parent/subagents/agent-c.jsonl')
        rows, stats = detect_session([main_t, child], Policy(output_bytes=3))
        self.assertEqual(rows[0]['details']['bytes'], 4)
        self.assertAlmostEqual(rows[0]['details']['session_output_share'], 4 / stats['tool_result_bytes'])

    def test_failed_or_missing_read_not_resident(self):
        r = self.reads([{}, {}]); r[1]['message']['content'][0]['is_error'] = True
        self.assertFalse(any(x['category'] == 'reread' for x in self.findings(r)))
        self.assertFalse(any(x['category'] == 'reread' for x in self.findings([r[0], r[2], r[3]])))

    def test_inflight_read_before_edit_cannot_restore_old_version(self):
        r = [self.call(tid='a'), self.call('Edit', {'file_path': '/file'}, 'edit'), self.result('a'),
             self.call(tid='b'), self.result('b')]
        self.assertFalse(any(x['category'] == 'reread' for x in self.findings(r)))

    def test_relative_path_and_edited_attachment(self):
        r = [self.call(args={'file_path': 'file'}, tid='a'), self.result('a'),
             self.call(args={'file_path': '/project/demo/file'}, tid='b'), self.result('b')]
        self.assertTrue(any(x['category'] == 'reread' for x in self.findings(r)))
        r.insert(2, self.record(type='attachment', attachment={'type': 'edited_text_file', 'filename': '/project/demo/file'}))
        self.assertFalse(any(x['category'] == 'reread' for x in self.findings(r)))

    def test_bad_json_and_schema_diagnostics(self):
        path = self.root / 'bad.jsonl'
        path.write_text('{bad\n[]\n' + json.dumps({'message': 3}) + '\n')
        t = ClaudeParser().parse(path, self.root)
        self.assertEqual([x['line'] for x in t.errors], [1, 2, 3])

    def test_cli_filters_preserve_full_history(self):
        r = self.reads([{}, {}]); r[0]['timestamp'] = r[1]['timestamp'] = '2026-10-01T00:00:00Z'
        self.write(r)
        metrics = run(self.root, self.out, Policy(), since='2026-10-02', project='demo')
        self.assertEqual(metrics['findings']['reread'], 1)
        metrics = run(self.root, self.out, Policy(), project='absent')
        self.assertEqual(metrics['session_count'], 0)

    def test_output_safety(self):
        with self.assertRaises(ValueError): safe_output(self.root, self.root / 'out')
        (Path(self.tmp.name) / '.git').write_text('gitdir: x')
        with self.assertRaises(ValueError): safe_output(self.root, self.out)

    def test_cli_and_exact_locators_report(self):
        self.write(self.reads([{}, {}]))
        with redirect_stdout(StringIO()):
            self.assertEqual(main(['--root', str(self.root), '--out', str(self.out), '--report-limit', '1']), 0)
        rows = [json.loads(l) for l in (self.out / 'findings.jsonl').read_text().splitlines()]
        for row in rows:
            for loc in [row['locator'], *row['related']]:
                raw = json.loads((self.root / loc['file']).read_text().splitlines()[loc['line'] - 1])
                self.assertEqual(raw['uuid'], loc['uuid'])
        self.assertIn('additional findings', (self.out / 'report.md').read_text())
        self.assertNotIn('|', escaped('a|b'))
        self.assertFalse((self.out / 'report.md.tmp').exists())


    def test_content_union_includes_text_and_thinking(self):
        a = self.record([{'type': 'text', 'text': 'first'}], requestId='req')
        b = self.record([{'type': 'thinking', 'thinking': 'second'}], requestId='req')
        b['message']['id'] = a['message']['id']
        t = self.write([a, b, a])
        self.assertEqual(t.messages[0]['content'], [{'type': 'text', 'text': 'first'}, {'type': 'thinking', 'thinking': 'second'}])

    def test_evaluation_exact_audit_and_aggregate_attribution(self):
        from evaluate import audit, attributed
        rows = self.findings(self.reads([{}, {}]))
        checked, errors = audit(self.root.resolve(), rows, {'parent'})
        self.assertEqual(errors, [])
        self.assertGreater(checked, 0)
        rows[0]['locator'] = {**rows[0]['locator'], 'uuid': 'wrong'}
        self.assertEqual(audit(self.root.resolve(), rows, {'parent'})[1][0]['reason'], 'uuid mismatch')
        self.assertEqual(attributed({'session_id': None, 'locator': {'example_session_ids': ['parent', 'other']}}, {'parent'}), {'parent'})

    def test_child_use_covers_parent_offer(self):
        offer = self.record(type='attachment', attachment={'type': 'skill_listing', 'content': '- demo: D'})
        parent = self.write([offer])
        child = self.write([self.call('Skill', {'skill': 'demo'})], 'project/parent/subagents/agent-c.jsonl')
        self.assertEqual(detect_session([parent, child], Policy())[0], [])



    def test_invalid_identity_and_inventory_schema_are_counted(self):
        rows = [self.record(requestId={}), self.record(type='attachment', attachment={'type': 'skill_listing', 'content': []})]
        self.assertEqual(len(self.write(rows).errors), 2)

    def test_inflight_read_before_compaction_not_resident(self):
        r = [self.call(tid='a'), self.record(type='system', subtype='compact_boundary'),
             self.result('a'), self.call(tid='b'), self.result('b')]
        self.assertFalse(any(x['category'] == 'reread' for x in self.findings(r)))

    def test_invalid_threshold_exits_two(self):
        with redirect_stderr(StringIO()):
            self.assertEqual(main(['--repeat-min-count', '1']), 2)


if __name__ == '__main__':
    unittest.main()

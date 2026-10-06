"""Synthetic hook parity, episode coverage and independent report metric checks."""
from contextlib import closing, redirect_stdout, redirect_stderr
from io import StringIO
import hashlib
import json
import sqlite3
from unittest.mock import patch

from tests.test_v11 import V11Tests
from detectors import Policy, detect_session
from review import main, run
from wait_poll import WaitClassifier, default_classifier_path


class WaitPollTests(V11Tests):
    def waits(self, commands):
        return [self.call('Bash', {'command': command}, f'w{i}',
                          timestamp=f'2026-10-02T00:{i:02d}:00Z')
                for i, command in enumerate(commands)]

    def test_idle_chain_one_episode_with_all_locators_and_wall_span(self):
        self.write(self.waits(['sleep 25; echo .'] * 4))
        metrics = run(self.root, self.out, Policy())
        rows = [json.loads(line) for line in (self.out / 'findings.jsonl').read_text().splitlines()]
        waits = [row for row in rows if row['category'] == 'wait_poll']
        self.assertEqual(len(waits), 1)
        d = waits[0]['details']
        self.assertEqual((d['cycles'], d['foreground_idle_seconds'], d['wall_span_seconds']), (4, 100, 180))
        self.assertEqual(d['rules'], ['rule-1 idle-sleep'])
        self.assertEqual((d['first_locator']['line'], d['last_locator']['line']), (1, 4))
        self.assertEqual(len(waits[0]['related']), 3)
        self.assertEqual(metrics['wait_poll_calls'], 4)
        with closing(sqlite3.connect(self.out / 'agentlog.db')) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM findings WHERE category='wait_poll' AND call IS NOT NULL").fetchone()[0], 1)
            self.assertEqual(json.loads(db.execute("SELECT details_json FROM findings WHERE category='wait_poll'").fetchone()[0]), d)
        self.assertIn(metrics['wait_poll_classifier']['sha256'], (self.out / 'report.md').read_text())

    def test_background_condition_loop_and_work_sleep_are_not_candidates(self):
        calls = self.waits(['until test -f /done; do sleep 30; done; echo ready', 'sleep 2 && make'])
        calls[0]['message']['content'][0]['input']['run_in_background'] = True
        self.write(calls)
        metrics = run(self.root, self.out, Policy())
        self.assertEqual(metrics['findings']['wait_poll'], 0)

    def test_missing_or_incomplete_classifier_succeeds_with_one_unavailable_line(self):
        self.write(self.waits(['sleep 25; echo .']))
        incomplete = self.root / 'incomplete.py'
        incomplete.write_text('x = 1\n')
        for path in (self.root / 'missing.py', incomplete):
            metrics = run(self.root, self.out, Policy(), wait_classifier_path=path)
            self.assertEqual(metrics['findings']['wait_poll'], 0)
            self.assertEqual(metrics['wait_poll_classifier']['status'], 'unavailable')
            report = (self.out / 'report.md').read_text()
            self.assertEqual(sum('wait_poll classifier:' in line and 'unavailable' in line for line in report.splitlines()), 1)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main(['--root', str(self.root), '--out', str(self.out),
                                   '--wait-classifier-path', str(self.root / 'missing.py')]), 0)

    def test_import_exceptions_disable_detector_and_cli_succeeds(self):
        self.write(self.waits(['sleep 25; echo .'] * 2))
        hook = self.root / 'broken.py'
        for exception in ('RuntimeError', 'NameError'):
            with self.subTest(exception=exception):
                hook.write_text(f'raise {exception}("broken import")\n')
                with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                    self.assertEqual(main(['--root', str(self.root), '--out', str(self.out),
                                           '--wait-classifier-path', str(hook)]), 0)
                metrics = json.loads((self.out / 'metrics.json').read_text())
                self.assertEqual(metrics['findings']['wait_poll'], 0)
                self.assertGreater(metrics['findings']['repeat_call'], 0)
                self.assertEqual(metrics['classifier_errors'], 0)
                self.assertEqual(metrics['wait_poll_classifier']['status'], 'unavailable')
                notice = [line for line in (self.out / 'report.md').read_text().splitlines()
                          if line.startswith('wait_poll classifier:')]
                self.assertEqual(len(notice), 1)
                self.assertIn(exception, notice[0])
                self.assertIn('unavailable', notice[0])

    def test_call_exceptions_are_counted_and_later_calls_continue(self):
        hook = self.root / 'raising.py'
        hook.write_text('def find_violation(command, run_in_background):\n'
                        '    if command == "broken":\n'
                        '        raise RuntimeError("broken command")\n'
                        '    return "synthetic-rule"\n')
        self.write(self.waits(['sleep 5; echo .', 'broken', 'broken', 'sleep 10; echo .']))
        metrics = run(self.root, self.out, Policy(), wait_classifier_path=hook)
        self.assertEqual(metrics['classifier_errors'], 2)
        self.assertEqual(metrics['wait_poll_classifier']['status'], 'available')
        self.assertEqual(metrics['wait_poll_calls'], 2)
        self.assertGreater(metrics['findings']['repeat_call'], 0)
        rows = [json.loads(line) for line in (self.out / 'findings.jsonl').read_text().splitlines()]
        episode = next(row for row in rows if row['category'] == 'wait_poll')
        self.assertEqual(episode['details']['foreground_idle_seconds'], 15)
        self.assertEqual(episode['details']['cycles'], 2)
        self.assertEqual([episode['locator']['line'], episode['related'][0]['line']], [1, 4])
        self.assertEqual(json.loads((self.out / 'metrics.json').read_text())['classifier_errors'], 2)
        self.assertIn('classifier_errors=2', (self.out / 'report.md').read_text())

    def test_duration_helper_exceptions_are_counted_and_run_continues(self):
        hook = self.root / 'raising_helpers.py'
        calls = self.waits(['sleep 5', 'broken', 'broken', 'sleep 10'])
        calls[2]['message']['content'][0]['input']['run_in_background'] = True
        self.write(calls + self.reads([{'file_path': '/file'}] * 2))
        for helper in ('_parts', '_sleep'):
            with self.subTest(helper=helper):
                hook.write_text(
                    'def find_violation(command, run_in_background):\n'
                    '    return "synthetic-rule"\n'
                    'def _parts(command):\n'
                    + ('    if command == "broken":\n'
                       '        raise RuntimeError("broken parts")\n' if helper == '_parts' else '')
                    + '    return [command.split()]\n'
                    'def _sleep(part):\n'
                    + ('    if part == ["broken"]:\n'
                       '        raise RuntimeError("broken sleep")\n' if helper == '_sleep' else '')
                    + '    return float(part[1])\n')
                with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                    self.assertEqual(main(['--root', str(self.root), '--out', str(self.out),
                                           '--wait-classifier-path', str(hook)]), 0)
                metrics = json.loads((self.out / 'metrics.json').read_text())
                self.assertEqual(metrics['classifier_errors'], 2)
                self.assertEqual(metrics['wait_poll_classifier']['status'], 'available')
                self.assertEqual(metrics['wait_poll_calls'], 2)
                self.assertGreater(metrics['findings']['repeat_call'], 0)
                self.assertGreater(metrics['findings']['reread'], 0)
                rows = [json.loads(line) for line in (self.out / 'findings.jsonl').read_text().splitlines()]
                episode = next(row for row in rows if row['category'] == 'wait_poll')
                self.assertEqual(episode['details']['cycles'], 2)
                self.assertEqual(episode['details']['foreground_idle_seconds'], 15)
                self.assertEqual(episode['details']['background_timer_seconds'], 0)
                self.assertEqual([episode['locator']['line'], episode['related'][0]['line']], [1, 4])
                self.assertIn('classifier_errors=2', (self.out / 'report.md').read_text())

    def test_background_duration_is_separate_and_never_ranks(self):
        calls = self.waits(['sleep 3599; echo waited', 'sleep 2; echo .'])
        calls[0]['message']['content'][0]['input']['run_in_background'] = True
        self.write(calls, 'project/background.jsonl')
        self.write(self.waits(['sleep 10; echo .']), 'project/foreground.jsonl')
        metrics = run(self.root, self.out, Policy())
        self.assertEqual(metrics['wait_poll_calls'], 3)
        rows = [json.loads(line) for line in (self.out / 'findings.jsonl').read_text().splitlines()]
        episode = next(row for row in rows if row['category'] == 'wait_poll'
                       and row['session_id'] == 'background')
        self.assertEqual(episode['details']['foreground_idle_seconds'], 2)
        self.assertEqual(episode['details']['background_timer_seconds'], 3599)
        report = (self.out / 'report.md').read_text()
        section = report.split('## Top wait_poll candidates')[1].split('\n## ')[0]
        self.assertLess(section.index('10 foreground idle seconds'), section.index('2 foreground idle seconds'))
        self.assertIn('0 background timer seconds', section)
        self.assertIn('3599 background timer seconds', section)

    def test_hook_import_is_quiet_and_does_not_read_stdin(self):
        with patch('sys.stdin.read', side_effect=AssertionError('import read stdin')), redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            classifier = WaitClassifier()
        self.assertEqual(classifier.metadata['status'], 'available')
        self.assertEqual(out.getvalue() + err.getvalue(), '')
        self.assertEqual(classifier.path, default_classifier_path())
        self.assertEqual(classifier.metadata['sha256'], hashlib.sha256(classifier.path.read_bytes()).hexdigest())
        self.assertEqual(classifier.classify({'command': 'sleep 25; echo .'}), ('rule-1 idle-sleep', 25))

    def test_helpers_count_only_accepted_literals_and_loop_once(self):
        classifier = WaitClassifier()
        for command, seconds in [('sleep 1m; sleep "2.5s"; echo .', 62.5),
                                 ('until false; do sleep 2h; sleep 3; done', 7203),
                                 ('sleep 5; echo "sleep 999"', 5),
                                 ('sleep 1 2; sleep .5; sleep -1', 0)]:
            self.assertEqual(classifier.idle_seconds(command), seconds)
        fake = self.root / 'plain.py'
        fake.write_text('def find_violation(command, run_in_background):\n    return "synthetic-rule"\n')
        fallback = WaitClassifier(fake)
        self.assertEqual(fallback.idle_seconds('sleep 1m; echo "sleep 999"; sleep 2s'), 62)
        self.assertEqual(fallback.idle_seconds("echo 'example; sleep 999;'; sleep 2s"), 2)

    def test_episode_gaps_compaction_contexts_and_missing_timestamps(self):
        calls = self.waits(['sleep 25; echo .', 'true', 'true', 'sleep 25; echo .',
                            'true', 'true', 'true', 'sleep 25; echo .'])
        calls += [self.record(type='system', subtype='compact_boundary'),
                  self.call('Bash', {'command': 'sleep 25; echo .'}, timestamp=None),
                  self.call('Bash', {'command': 'sleep 25; echo .'}, isSidechain=True, agentId='child')]
        transcript = self.write(calls)
        child = self.write(self.waits(['sleep 25; echo .']), 'project/parent/subagents/agent-child.jsonl')
        rows = detect_session([transcript, child], Policy())[0]
        episodes = [r for r in rows if r['category'] == 'wait_poll']
        self.assertEqual([r['details']['cycles'] for r in episodes], [2, 1, 1, 1, 1])
        self.assertIsNone(episodes[2]['details']['wall_span_seconds'])

    def test_parser_replays_do_not_count_as_wait_cycles(self):
        call = self.waits(['sleep 25; echo .'])[0]
        self.write([call, call])
        self.assertEqual(run(self.root, self.out, Policy())['wait_poll_calls'], 1)


class ReportTests(V11Tests):
    def test_fixed_lists_ignore_fleet_limit_and_sort_by_natural_metrics(self):
        for i, (duration, cycles) in enumerate([(10, 6), (30, 2), (40, 3), (50, 1)]):
            records = []
            for j in range(cycles):
                tid = f'w{i}-{j}'
                records += [self.call('Bash', {'command': f'sleep {duration}; echo .'}, tid), self.result(tid, 'ok')]
            records += self.reads([{'file_path': f'/file{i}'}] * (i + 2))
            for j in range(i + 2):
                tid = f'err{i}-{j}'
                records += [self.call('X', {'i': i}, tid), self.result(tid, 'x' * (100 + i), error=True)]
            self.write(records, f'project/s{i}.jsonl')
        for limit in (1, 20):
            run(self.root, self.out, Policy(output_bytes=10), report_limit=limit)
            report = (self.out / 'report.md').read_text()
            for category in ('wait_poll', 'retry_loop', 'repeat_call', 'reread', 'oversized_output'):
                section = report.split(f'## Top {category} candidates')[1].split('\n## ')[0]
                self.assertEqual(sum(line.startswith('- **') for line in section.splitlines()), 3)
                if category == 'wait_poll':
                    self.assertLess(section.index('120 foreground'), section.index('60 foreground'))
                    self.assertLess(section.index('6 cycles'), section.index('2 cycles'))
                elif category == 'retry_loop':
                    self.assertLess(section.index('4 retries'), section.index('3 retries'))
                elif category == 'repeat_call':
                    self.assertIn('6 occurrences', section.splitlines()[2])
                elif category == 'reread':
                    self.assertLess(section.index('/file3: 4 rereads'), section.index('/file2: 3 rereads'))
                else:
                    self.assertIn('103 bytes', section.splitlines()[2])
            self.assertNotIn('Top unused_config', report)
            self.assertNotIn('Top sessions', report)

    def test_removed_flag_is_rejected_and_not_in_help(self):
        with redirect_stdout(StringIO()) as out:
            with self.assertRaises(SystemExit) as exc:
                main(['--help'])
        self.assertEqual(exc.exception.code, 0)
        self.assertNotIn('--report-output-bytes', out.getvalue())
        with redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as exc:
                main(['--report-output-bytes', '100'])
        self.assertEqual(exc.exception.code, 2)

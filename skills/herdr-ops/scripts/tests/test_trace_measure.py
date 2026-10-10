import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import _common as C
import measure
from tests import fake_herdr as F
from tests.inproc import process_level


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.trace = self.root / 'trace.jsonl'

    def fake(self, entries):
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        return fake

    def run_fixed(self, name, args, fake, trace=None):
        # Timing fields are part of stdout: identical observations must yield
        # identical bytes, rather than comparing two unrelated real durations.
        launcher = ('import time,runpy,sys; time.monotonic=lambda:1234.0; '
                    'sys.argv=sys.argv[1:]; runpy.run_path(sys.argv[0],run_name="__main__")')
        return subprocess.run([sys.executable, '-c', launcher, str(F.SCRIPTS / name), *args],
                              env=fake.env(HERDR_OPS_TRACE=trace), capture_output=True, check=False)

    @process_level
    def test_spawn_deliver_round_trace(self):
        fake = self.fake([
            {'match': ['tab', 'create'], 'stdout': F.tab_create()},
            {'match': ['agent', 'start'], 'stdout': F.agent_start()},
            {'match': ['agent', 'get'], 'stdout': F.agent_info('idle')},
            {'match': ['agent', 'prompt'], 'stdout': F.agent_info('idle'), 'count': -1},
            {'match': ['agent', 'wait'], 'stderr': F.err('timeout'), 'exit': 1},
            {'match': ['agent', 'get'], 'stdout': F.agent_info('idle')},
            {'match': ['agent', 'wait'], 'stdout': F.agent_info('working')},
        ])
        # The typed brief and its reprompt follow an immediate start (d-ah-20261009-120938).
        spawn = self.run_fixed('spawn.py', ['--kind', 'claude', '--model', 'caller-model', '--name', 'w1',
                               '--created-file', str(self.root / 'created.json'), '--start-now'], fake)
        deliver = self.run_fixed('deliver.py', ['--target', 'w1', '--text', 'hello'], fake, str(self.trace))
        self.assertEqual((spawn.returncode, deliver.returncode), (0, 0))
        rows = measure.read_trace(self.root)
        events = {r['event'] for r in rows}
        self.assertTrue({'begin', 'end', 'tab_create', 'agent_start', 'ledger_write',
                         'prompt_send', 'wait_working', 'reprompt', 'herdr', 'emit_result'} <= events)
        for row in rows:
            self.assertTrue({'t', 'mono', 'pid', 'script', 'event'} <= row.keys())
        result = measure.aggregate([rows])
        self.assertEqual(result['reprompts'], 1)
        self.assertEqual(result['stdout_bytes'], {'spawn': len(spawn.stdout), 'deliver': len(deliver.stdout)})
        self.assertEqual(result['herdr']['agent prompt']['count'], 2)
        self.assertEqual(result['herdr']['agent wait']['count'], 2)

    def test_stdout_bytes_and_exit_unchanged(self):
        for script, args, entries in [
            ('spawn.py', ['--kind', 'claude', '--model', 'caller-model', '--name', 'w1',
                          '--created-file', str(self.root / 'ledger' / 'created.json')],
             [{'match': ['tab', 'create'], 'stdout': F.tab_create()},
              {'match': ['agent', 'start'], 'stdout': F.agent_start()}]),
            ('deliver.py', ['--target', 'w1', '--text', '日本語'],
             [{'match': ['agent', 'get'], 'stdout': F.agent_info('idle')},
            {'match': ['agent', 'prompt'], 'stdout': F.agent_info('idle')},
              {'match': ['agent', 'wait'], 'stdout': F.agent_info('working')}]),
            ('deliver.py', ['--target', 'w1', '--text', 'hello'],
             [{'match': ['agent', 'get'], 'stdout': F.agent_info('idle')},
            {'match': ['agent', 'prompt'], 'stderr': F.err('agent_blocked'), 'exit': 1}]),
        ]:
            with self.subTest(script=script, entries=entries):
                # An explicitly empty override has no writable destination.
                # This disables the ledger-directory fallback for the baseline.
                disabled = self.run_fixed(script, args, self.fake(entries), '')
                traced = self.run_fixed(script, args, self.fake(entries), str(self.trace))
                unwritable = self.run_fixed(script, args, self.fake(entries), str(self.root))
                def comparable(proc):
                    out = json.loads(proc.stdout)
                    # Attempts deliberately allocate new identities even for
                    # identical observations. Tracing must not change other fields.
                    for key in ('attempt_id', 'report', 'status_file'):
                        out.get('result', {}).pop(key, None)
                    return proc.returncode, out, proc.stderr
                self.assertEqual(comparable(disabled), comparable(traced))
                self.assertEqual(comparable(disabled), comparable(unwritable))

    def test_absent_env_and_no_anchor_produce_no_trace(self):
        with patch.dict(os.environ, {}, clear=True):
            C.set_trace_path(None)
            with patch('builtins.open') as opened:
                C.trace('test')
                opened.assert_not_called()

    def test_oserror_is_silent(self):
        with patch.dict(os.environ, {'HERDR_OPS_TRACE': str(self.trace)}):
            with patch('builtins.open', side_effect=OSError('disk full')):
                C.trace('test')

    def test_busy_retry_sleep_and_name_not_found(self):
        for code in ('agent_pane_busy', 'agent_name_not_found'):
            entries = [
                {'match': ['tab', 'create'], 'stdout': F.tab_create()},
                {'match': ['agent', 'start'], 'stderr': F.err(code), 'exit': 1},
                {'match': ['pane', 'process-info'], 'stdout': F.process_info([F.PROC_ZSH])},
                {'match': ['agent', 'start'], 'stdout': F.agent_start()},
            ]
            if code == 'agent_name_not_found':
                entries[2:2] = [
                    {'match': ['tab', 'list'], 'stdout': F.tab_list(['w8T:tR'])},
                    {'match': ['tab', 'close', 'w8T:tR'], 'stdout': F.TAB_CLOSE_OK},
                    {'match': ['tab', 'list'], 'stdout': F.tab_list([])},
                    {'match': ['tab', 'create'], 'stdout': F.tab_create('w8T:tS', 'w8T:pW')},
                ]
                entries[-1]['stdout'] = F.agent_start('w1', 'w8T:tS', 'w8T:pW')
            fake = self.fake(entries)
            trace = self.root / code
            trace.mkdir()
            # spawn.py's own start loop runs only with --start-now.
            proc = self.run_fixed('spawn.py', ['--kind', 'claude', '--model', 'caller-model', '--name', 'w1',
                                  '--created-file', str(trace / 'created.json'), '--start-now'], fake)
            rows = measure.read_trace(trace)
            result = measure.aggregate([rows])
            if code == 'agent_pane_busy':
                self.assertEqual(proc.returncode, 0)
                self.assertEqual(result['retries'], {code: 1})
                self.assertEqual([r['count'] for r in rows if r['event'] == 'sleep'], [1])
            else:
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertEqual(result['agent_name_not_found'], 1)
                self.assertEqual(result['retries'], {})
                self.assertFalse(any(r['event'] == 'sleep' for r in rows))


class MeasureTests(unittest.TestCase):
    def test_percentiles(self):
        self.assertEqual(measure.percentile([], 50), 0)
        self.assertEqual(measure.percentile([7], 95), 7)
        self.assertEqual(measure.percentile([30, 0, 20, 10], 50), 15)
        self.assertEqual(measure.percentile([30, 0, 20, 10], 95), 28.5)
        self.assertEqual(measure.stats([1, 2, 3])['max'], 3)

    @process_level
    def test_large_trace_cap_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / 'one'
            run.mkdir()
            with (run / 'trace.jsonl').open('w') as fh:
                for i in range(1000):
                    for event, fields in [('herdr', {'verb': f'agent verb{i}', 'duration_ms': i}),
                                          (f'stage{i}', {'duration_ms': i}),
                                          ('emit_result', {'stdout_bytes': i})]:
                        fh.write(json.dumps({'t': '2026-10-05T00:00:00+00:00', 'script': f'script{i}',
                                             'event': event, **fields}) + '\n')
            for args in (['run', '--run', str(run)], ['runs', '--root', str(root)], ['skill']):
                proc = subprocess.run([sys.executable, str(F.SCRIPTS / 'measure.py'), *args],
                                      capture_output=True, env={'PATH': os.environ['PATH']}, check=False)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertLessEqual(len(proc.stdout), 1024)
                self.assertEqual(proc.stdout.count(b'\n'), 1)
                result = json.loads(proc.stdout)
                if args[0] != 'skill':
                    self.assertTrue(result['truncated'])

    def test_aggregation_distributions(self):
        rows = lambda n: [{'event': 'emit_result', 'script': 'spawn', 'stdout_bytes': n},
                          {'event': 'agent_start', 'script': 'spawn', 'duration_ms': n}]
        result = measure.aggregate([rows(10), rows(30)], True)
        self.assertEqual(result['n'], 2)
        self.assertEqual(result['stdout_bytes']['spawn']['p50'], 20)
        self.assertEqual(result['stages_ms']['spawn.agent_start']['p95'], 29)

    def test_runs_since_and_default_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, date, size in [('old', '2026-10-01', 10), ('new', '2026-10-05', 30)]:
                path = root / name
                path.mkdir()
                (path / 'trace.jsonl').write_text(json.dumps({
                    't': date + 'T00:00:00+00:00', 'event': 'emit_result',
                    'script': 'spawn', 'stdout_bytes': size}) + '\n')
            env = dict(os.environ, HERDR_OPS_RUNS_ROOT=directory)
            proc = subprocess.run([sys.executable, str(F.SCRIPTS / 'measure.py'), 'runs',
                                   '--since', '2026-10-03T00:00:00Z'],
                                  env=env, capture_output=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads(proc.stdout)
            self.assertEqual(result['n'], 1)
            self.assertEqual(result['stdout_bytes']['spawn']['total'], 30)

    def test_skill_size(self):
        result = measure.skill()
        size = (F.SCRIPTS.parent / 'SKILL.md').stat().st_size
        self.assertEqual(result['invocation'], {'bytes': size, 'est': size / 4})

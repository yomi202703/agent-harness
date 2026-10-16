"""Claude policy hooks stop stale sessions and cover first-use projects."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from contextlib import redirect_stdout

from tests.test_harnessctl import HarnessctlTest, SCRIPTS


class ClaudeSkillGuardTests(unittest.TestCase):
    def setUp(self):
        fixture = HarnessctlTest()
        with redirect_stdout(io.StringIO()):
            fixture.setUp()
            fixture.manager.install(replace=True, retire_legacy=True, dry_run=False)
        self.addCleanup(fixture.tearDown)
        self.fixture = fixture
        self.project = fixture.root / 'unvisited'
        self.local = self.project / '.claude/settings.local.json'
        self.local.parent.mkdir(parents=True)

    def hook(self, event, session='first'):
        f = self.fixture
        result = subprocess.run([sys.executable, str(SCRIPTS / 'claude_skill_guard.py'),
                                 '--repo', str(f.repo), '--home', str(f.home), '--state-root', str(f.state)],
                                input=json.dumps({'hook_event_name': event, 'session_id': session, 'cwd': str(self.project)}),
                                capture_output=True, text=True, timeout=8)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout else {}

    def test_first_use_repairs_then_blocks_stale_session_until_new_start(self):
        self.local.write_text('{"skillOverrides":{"demo":"off","foreign":"off"}}')
        start = self.hook('SessionStart')
        self.assertFalse(start['continue'])
        self.assertEqual(json.loads(self.local.read_text()), {'skillOverrides': {'foreign': 'off'}})
        for event in ('UserPromptSubmit', 'UserPromptExpansion'):
            self.assertEqual(self.hook(event)['decision'], 'block')
        self.assertEqual(self.hook('PreToolUse')['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertNotIn('continue', self.hook('SessionStart', 'fresh-process'))
        self.assertEqual(self.hook('UserPromptSubmit', 'fresh-process'), {})
        self.local.write_text('{"skillOverrides":{"demo":"off"}}')
        self.assertEqual(self.hook('ConfigChange', 'fresh-process')['decision'], 'block')
        self.assertEqual(json.loads(self.local.read_text())['skillOverrides']['demo'], 'off')

    def test_invalid_project_settings_fail_closed(self):
        self.local.write_text('{invalid')
        self.assertFalse(self.hook('SessionStart')['continue'])
        self.assertEqual(self.hook('UserPromptSubmit')['decision'], 'block')

    def test_lock_contention_returns_a_block_before_hook_timeout(self):
        from mutation_guard import mutation_lock
        with mutation_lock(self.fixture.state):
            result = self.hook('UserPromptSubmit')
        self.assertEqual(result['decision'], 'block')

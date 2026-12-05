"""Exercise shared switches and reject incomplete publication on real files."""

import importlib.util
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from git_fixtures import MARK, configure, git_environment, unmarked

# The evidence runner collects registered guards only; this fixture module has
# no guards of its own and is therefore loaded explicitly by path.
fixture_spec = importlib.util.spec_from_file_location(
    'sunset_harness_fixture', Path(__file__).with_name('test_harnessctl.py'))
fixtures = importlib.util.module_from_spec(fixture_spec)
sys.modules[fixture_spec.name] = fixtures
fixture_spec.loader.exec_module(fixtures)

import check_skill_lifecycle as lifecycle
from skillctl import SkillError


class SkillLifecycleTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.HarnessctlTest()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        self.repo, self.home, self.state = fixture.repo, fixture.home, fixture.state
        # harnessctl.py removes the mark as it starts; `audit` puts it back.
        env = unmarked(git_environment(fixture.root.parent))
        env['GIT_CONFIG_GLOBAL'] = os.environ['GIT_CONFIG_GLOBAL']
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        registry = self.repo / "registry.toml"
        text = registry.read_text().replace('targets = ["claude", "codex"]\n', '')
        text = text.replace('[inventory_roots]',
                            f'[targets.pi]\nroot = "{self.home}/.pi/agent/skills"\n'
                            '[inventory_roots]')
        registry.write_text(text)
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True, env=unmarked())
        configure(self.repo)
        for name in ('skillctl.py', 'skill_policy.py', 'skill_identity.py', 'check_skill_policy.py', 'check_skill_lifecycle.py', 'harnessctl.py'):
            shutil.copy(fixtures.SCRIPTS / name, self.repo / 'scripts' / name)
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)

    def install(self):
        return self.manager.install(replace=True, retire_legacy=True, dry_run=False)

    def audit(self):
        # check_skill_lifecycle.py keeps the mark.
        with mock.patch.dict(os.environ, {MARK: '1'}):
            return lifecycle.check(self.manager.skills, live=True)

    def create(self, name):
        path = self.repo / 'skills' / name
        path.mkdir()
        (path / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: Test skill.\n---\n')

    def test_committed_install_leaves_no_journal(self):
        self.install()
        self.manager.set_skill_enabled('demo', False)
        state = self.manager.state_root
        self.assertEqual(list((state / 'groups').glob('*.json')), [])
        self.assertEqual(list((state / 'transactions').glob('*')), [])

    def test_install_replace_keeps_foreign_directory_without_disable_record(self):
        self.install()
        registry = self.repo / 'registry.toml'
        on = registry.read_text()
        self.manager.set_skill_enabled('demo', False)
        # No committed manifest records the disable: history pruned, or written
        # before actions carried a kind, or the skill was registered OFF.
        shutil.rmtree(self.state / 'skills' / 'transactions', ignore_errors=True)
        shutil.rmtree(self.manager.skills.state_root / 'transactions', ignore_errors=True)
        foreign = self.manager.skills.targets['claude'] / 'demo'
        foreign.mkdir()
        notes = foreign / 'owner-notes.txt'
        notes.write_bytes(b'foreign owner content')
        registry.write_text(on)
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        with self.assertRaisesRegex(SkillError, 'collision') as raised:
            self.install()
        self.assertIn('owner-notes.txt', str(raised.exception))
        self.assertFalse(foreign.is_symlink())
        self.assertEqual(notes.read_bytes(), b'foreign owner content')
        shutil.rmtree(foreign)
        self.install()
        self.assertEqual(self.audit(), [])

    def test_empty_foreign_entry_of_another_skill_does_not_block_a_switch(self):
        self.install()
        self.create('new-skill')
        self.manager.register_skill('new-skill', [])
        other = self.manager.skills.targets['claude'] / 'new-skill'
        other.unlink()
        other.mkdir()
        self.manager.set_skill_enabled('demo', False)
        self.manager.set_skill_enabled('demo', True)
        self.assertEqual(self.audit(), [])


if __name__ == "__main__":
    unittest.main()

"""Exercise shared switches and reject incomplete publication on real files."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from tests import test_harnessctl as fixtures

import check_skill_lifecycle as lifecycle
import skill_policy
from skillctl import Manager, SkillError


class SkillLifecycleTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.HarnessctlTest()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        self.repo, self.home, self.state = fixture.repo, fixture.home, fixture.state
        registry = self.repo / "registry.toml"
        text = registry.read_text().replace('targets = ["claude", "codex"]\n', '')
        text = text.replace('[inventory_roots]',
                            f'[targets.pi]\nroot = "{self.home}/.pi/agent/skills"\n'
                            '[inventory_roots]')
        registry.write_text(text)
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        for name in ('skillctl.py', 'skill_policy.py', 'skill_identity.py', 'check_skill_policy.py', 'check_skill_lifecycle.py', 'harnessctl.py', 'claude_skill_guard.py'):
            shutil.copy(fixtures.SCRIPTS / name, self.repo / 'scripts' / name)
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)

    def install(self):
        return self.manager.install(replace=True, retire_legacy=True, dry_run=False)

    def create(self, name):
        path = self.repo / 'skills' / name
        path.mkdir()
        (path / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: Test skill.\n---\n')

    def test_registration_completes_every_target_and_detects_untracked_source(self):
        self.install()
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
        self.create('new-skill')
        self.assertTrue(any('unregistered' in row for row in lifecycle.check(self.manager.skills)))
        self.manager.register_skill('new-skill', ['demo'])
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
        skill = self.manager.skills.skills['new-skill']
        self.assertEqual(set(skill.targets), {'claude', 'codex', 'pi'})
        for root in self.manager.skills.targets.values():
            self.assertEqual((root / skill.name).resolve(), skill.source)

    def test_shared_off_on_and_foreign_native_settings_survive(self):
        claude = self.home / '.claude/settings.json'
        settings = json.loads(claude.read_text())
        settings.update({'theme': 'dark', 'skillOverrides': {'foreign': 'off', 'demo': 'off'}})
        claude.write_text(json.dumps(settings))
        codex = self.home / '.codex/config.toml'
        codex.parent.mkdir()
        codex.write_text('model = "foreign-model"\n\n[[skills.config]]\n'
                         f'path = "{self.home}/foreign/SKILL.md"\nenabled = false\n')
        pi = self.home / '.pi/agent/settings.json'
        pi.parent.mkdir(parents=True)
        pi.write_text(json.dumps({'skills': ['!**', '-'+str(self.home / '.agents/skills/demo/SKILL.md')], 'theme': 'foreign'}))
        self.install()
        for enabled in (False, True):
            self.manager.set_skill_enabled('demo', enabled)
            self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
            for root in self.manager.skills.targets.values():
                self.assertEqual((root / 'demo').is_symlink(), enabled)
            config = tomllib.loads(codex.read_text())
            self.assertEqual(config['model'], 'foreign-model')
            self.assertFalse(config['skills']['config'][0]['enabled'])
            settings = json.loads(claude.read_text())
            self.assertEqual(settings['theme'], 'dark')
            self.assertEqual(settings['skillOverrides']['foreign'], 'off')
            settings = json.loads(pi.read_text())
            self.assertEqual(settings['theme'], 'foreign')
            self.assertIn('!**', settings['skills'])
            self.assertIn(skill_policy.pi_switch(self.manager.skills.identity_context().identities['demo'], self.manager.skills.identity_context()), settings['skills'])

    def test_on_refuses_foreign_directory_created_while_off(self):
        self.install()
        for target, root in self.manager.skills.targets.items():
            with self.subTest(target=target):
                self.manager.set_skill_enabled('demo', False)
                registry = self.repo / 'registry.toml'
                before = registry.read_bytes()
                foreign = root / 'demo'
                foreign.mkdir(parents=True)
                notes = foreign / 'owner-notes.txt'
                notes.write_bytes(b'foreign owner content')
                with self.assertRaisesRegex(SkillError, 'collision') as raised:
                    self.manager.set_skill_enabled('demo', True)
                # The skill command has no --replace, so the advice must not offer it.
                self.assertIn('move or remove it, then rerun python3 ', str(raised.exception))
                self.assertTrue(str(raised.exception).endswith(' skill demo on'))
                self.assertNotIn('--replace', str(raised.exception))
                self.assertFalse(foreign.is_symlink())
                self.assertEqual(notes.read_bytes(), b'foreign owner content')
                self.assertEqual(registry.read_bytes(), before)
                self.assertFalse(self.manager.skills.skills['demo'].enabled)
                shutil.rmtree(foreign)
                self.manager.set_skill_enabled('demo', True)
                self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_register_refuses_foreign_directory_and_names_register(self):
        self.install()
        self.create('new-skill')
        foreign = self.manager.skills.targets['claude'] / 'new-skill'
        foreign.mkdir(parents=True)
        (foreign / 'owner-notes.txt').write_bytes(b'foreign owner content')
        with self.assertRaisesRegex(SkillError, 'collision') as raised:
            self.manager.register_skill('new-skill', ['demo'])
        self.assertIn('/scripts/harnessctl.py --repo', str(raised.exception))
        self.assertTrue(str(raised.exception).endswith(' register new-skill --requires demo'))
        self.assertNotIn('skill command', str(raised.exception))
        self.assertEqual((foreign / 'owner-notes.txt').read_bytes(), b'foreign owner content')

    def test_collision_advice_keeps_the_global_options(self):
        self.install()
        self.manager.set_skill_enabled('demo', False)
        (self.manager.skills.targets['claude'] / 'demo').mkdir(parents=True)
        with self.assertRaisesRegex(SkillError, 'collision') as raised:
            self.manager.set_skill_enabled('demo', True)
        rerun = str(raised.exception).split('then rerun ', 1)[1]
        self.assertEqual(shlex.split(rerun), [
            'python3', str(self.manager.repo / 'scripts/harnessctl.py'), '--repo', str(self.manager.repo), '--home', str(self.manager.home),
            '--state-root', str(self.manager.state_root), '--machine', self.manager.machine,
            'skill', 'demo', 'on',
        ])

    def test_install_replace_keeps_foreign_directory_created_while_off(self):
        self.install()
        registry = self.repo / 'registry.toml'
        on = registry.read_text()
        self.manager.set_skill_enabled('demo', False)
        foreign = self.manager.skills.targets['claude'] / 'demo'
        foreign.mkdir()
        notes = foreign / 'owner-notes.txt'
        notes.write_bytes(b'foreign owner content')
        # ON by a registry edit outside the skill command, then the documented install.
        registry.write_text(on)
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        with self.assertRaisesRegex(SkillError, 'collision') as raised:
            self.install()
        self.assertIn('created after this harness turned demo off', str(raised.exception))
        self.assertFalse(foreign.is_symlink())
        self.assertEqual(notes.read_bytes(), b'foreign owner content')
        shutil.rmtree(foreign)
        self.install()
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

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
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_install_replace_keeps_foreign_git_directory_without_disable_record(self):
        self.install()
        registry = self.repo / 'registry.toml'
        on = registry.read_text()
        self.manager.set_skill_enabled('demo', False)
        shutil.rmtree(self.manager.skills.state_root / 'transactions', ignore_errors=True)
        foreign = self.manager.skills.targets['claude'] / 'demo'
        foreign.mkdir()
        # The owner's clone: its only content beyond canonical names is .git.
        (foreign / '.git').mkdir()
        head = foreign / '.git' / 'HEAD'
        head.write_bytes(b'ref: refs/heads/main\n')
        registry.write_text(on)
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        with self.assertRaisesRegex(SkillError, r'collision: .*\.git/HEAD'):
            self.install()
        self.assertFalse(foreign.is_symlink())
        self.assertEqual(head.read_bytes(), b'ref: refs/heads/main\n')

    def test_install_replace_keeps_foreign_directory_after_a_disable_recorded_without_kind(self):
        self.install()
        registry = self.repo / 'registry.toml'
        on = registry.read_text()
        self.manager.set_skill_enabled('demo', False)
        # Manifests written before actions carried a kind still record the disable.
        for manifest_path in (self.manager.skills.state_root / 'transactions').glob('*/manifest.json'):
            manifest = json.loads(manifest_path.read_text())
            for action in manifest.get('actions', []):
                action.pop('kind', None)
            manifest_path.write_text(json.dumps(manifest))
        foreign = self.manager.skills.targets['claude'] / 'demo'
        foreign.mkdir()
        # Every file has a canonical counterpart, so only the record protects it.
        (foreign / 'SKILL.md').write_bytes(b'foreign owner text')
        registry.write_text(on)
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        with self.assertRaisesRegex(SkillError, 'created after this harness turned demo off'):
            self.install()
        self.assertFalse(foreign.is_symlink())
        self.assertEqual((foreign / 'SKILL.md').read_bytes(), b'foreign owner text')

    def test_foreign_entry_of_another_skill_is_kept_when_it_holds_owner_files(self):
        self.install()
        self.create('new-skill')
        self.manager.register_skill('new-skill', [])
        other = self.manager.skills.targets['claude'] / 'new-skill'
        other.unlink()
        other.mkdir()
        (other / 'owner-notes.txt').write_bytes(b'foreign owner content')
        registry = self.repo / 'registry.toml'
        before = registry.read_bytes()
        # Only an entry the canonical source fully covers is claimed; owner
        # files refuse the switch rather than leave for a backup.
        with self.assertRaisesRegex(SkillError, 'collision: .*new-skill.*owner-notes.txt'):
            self.manager.set_skill_enabled('demo', False)
        self.assertFalse(other.is_symlink())
        self.assertEqual((other / 'owner-notes.txt').read_bytes(), b'foreign owner content')
        self.assertEqual(registry.read_bytes(), before)

    def test_empty_foreign_entry_of_another_skill_does_not_block_a_switch(self):
        self.install()
        self.create('new-skill')
        self.manager.register_skill('new-skill', [])
        other = self.manager.skills.targets['claude'] / 'new-skill'
        other.unlink()
        other.mkdir()
        self.manager.set_skill_enabled('demo', False)
        self.manager.set_skill_enabled('demo', True)
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_ui_switch_drift_is_reported_and_reconciled(self):
        self.install()
        claude = self.home / '.claude/settings.json'
        data = json.loads(claude.read_text())
        data['skillOverrides'] = {'demo': 'off', 'foreign': 'name-only'}
        claude.write_text(json.dumps(data))
        codex = self.home / '.codex/config.toml'
        codex.write_text(codex.read_text().replace('enabled = true', 'enabled = false'))
        findings = lifecycle.check(self.manager.skills, live=True)
        self.assertTrue(any('claude-switch/demo: drift' in row for row in findings))
        self.assertTrue(any('codex-switch/demo: drift' in row for row in findings))
        self.install()
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
        self.assertEqual(json.loads(claude.read_text())['skillOverrides']['foreign'], 'name-only')

    def test_partial_targets_and_scripts_before_skill_md_are_incomplete(self):
        registry = self.repo / 'registry.toml'
        registry.write_text(registry.read_text() + 'targets = ["claude"]\n')
        manager = Manager(self.repo, home=self.home)
        self.assertTrue(any('every declared target' in row for row in lifecycle.check(manager)))
        scripts = self.repo / 'skills' / 'unfinished' / 'scripts'
        scripts.mkdir(parents=True)
        (scripts / 'tool.py').write_text('pass\n')
        self.assertTrue(any('skills/unfinished' in row for row in lifecycle.check(manager)))

    def test_missing_and_duplicate_codex_switches_are_drift_and_repaired(self):
        self.install()
        path = self.home / '.codex/config.toml'
        original = path.read_text()
        block = original[original.index('[[skills.config]]'):]
        indented = block.replace('[[skills.config]]', '  [[skills.config]]').replace('enabled = true', 'enabled = false')
        for changed in ('', original + '\n' + block, indented, original + '\n' + indented):
            with self.subTest(config=changed):
                path.write_text(changed)
                self.assertTrue(any('codex-switch/demo: drift' in row
                                    for row in lifecycle.check(self.manager.skills, live=True)))
                self.install()
                self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_codex_unlocated_managed_table_is_refused_without_writing(self):
        path = self.home / '.codex/config.toml'
        path.parent.mkdir()
        source = self.repo / 'skills/demo/SKILL.md'
        original = f'model = "foreign"\n[[ "skills" . "config" ]]\npath = "{source}"\nenabled = false\n'
        tomllib.loads(original)
        path.write_text(original)
        with self.assertRaisesRegex(ValueError, 'cannot safely remove every managed Codex'):
            self.install()
        self.assertEqual(path.read_text(), original)
        for root in self.manager.skills.targets.values():
            self.assertFalse((root / 'demo').is_symlink())

    def test_pi_contradictions_duplicates_and_aliases_are_drift_and_repaired(self):
        self.install()
        path = self.home / '.pi/agent/settings.json'
        source = self.repo / 'skills/demo'
        alias = self.home / '.agents/skills/demo'
        for enabled in (False, True):
            self.manager.set_skill_enabled('demo', enabled)
            expected = skill_policy.pi_switch(self.manager.skills.identity_context().identities['demo'], self.manager.skills.identity_context())
            opposite = ('-' if enabled else '+')
            for extra in (opposite + str(alias / 'SKILL.md'), expected,
                          opposite + str(source / 'SKILL.md'), opposite + str(source), opposite + str(alias)):
                with self.subTest(enabled=enabled, extra=extra):
                    foreign = ['!**', '-'+str(self.home / 'foreign/SKILL.md')]
                    path.write_text(json.dumps({'skills': foreign + [expected, extra], 'theme': 'keep'}))
                    self.assertTrue(any('pi-switch/demo: drift' in row
                                        for row in lifecycle.check(self.manager.skills, live=True)))
                    self.install()
                    self.assertEqual(json.loads(path.read_text()), {'skills': foreign + [expected], 'theme': 'keep'})
                    self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_failed_registration_restores_registry_and_all_installations(self):
        self.install()
        self.create('new-skill')
        registry = self.repo / 'registry.toml'
        original = registry.read_text()
        with mock.patch.object(self.manager, 'install_surfaces', side_effect=SkillError('collision')):
            with self.assertRaises(SkillError):
                self.manager.register_skill('new-skill', [])
        self.assertEqual(registry.read_text(), original)
        for root in self.manager.skills.targets.values():
            self.assertFalse((root / 'new-skill').is_symlink())
            self.assertTrue((root / 'demo').is_symlink())

    def test_native_projection_is_idempotent_and_retains_name_only(self):
        context = self.manager.skills.identity_context({'managed_skills': {'retired': str(self.repo / 'skills/retired')}})
        data = {'skillOverrides': {'demo': 'name-only', 'retired': 'off', 'foreign': 'off'}}
        merged = skill_policy.merge_claude(data, context)
        self.assertEqual(merged['skillOverrides'], {'demo': 'name-only', 'foreign': 'off'})
        text = '# comment\nmodel = "test"\n'
        merged = skill_policy.merge_codex(text, context)
        self.assertEqual(merged, skill_policy.merge_codex(merged, context))

    def test_claude_presentation_survives_off_on_and_local_off_is_cleared(self):
        path = self.home / '.claude/settings.json'
        data = json.loads(path.read_text())
        data['skillOverrides'] = {'demo': 'name-only'}
        path.write_text(json.dumps(data))
        local = self.home / '.claude/settings.local.json'
        local.write_text(json.dumps({'skillOverrides': {'demo': 'off', 'foreign': 'name-only'}, 'theme': 'keep'}))
        self.install()
        self.assertEqual(json.loads(local.read_text()), {'skillOverrides': {'foreign': 'name-only'}, 'theme': 'keep'})
        self.manager.set_skill_enabled('demo', False)
        self.manager.set_skill_enabled('demo', True)
        self.assertEqual(json.loads(path.read_text())['skillOverrides']['demo'], 'name-only')

    def test_local_presentation_cannot_override_common_off(self):
        local = self.home / '.claude/settings.local.json'
        local.write_text(json.dumps({'skillOverrides': {'demo': 'name-only', 'foreign': 'name-only'}, 'theme': 'keep'}))
        self.install()
        self.manager.set_skill_enabled('demo', False)
        self.assertEqual(json.loads(local.read_text()), {'skillOverrides': {'foreign': 'name-only'}, 'theme': 'keep'})
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_enabled_consumer_refuses_disabled_dependency_without_mutation(self):
        self.create('consumer')
        self.manager.register_skill('consumer', ['demo'])
        original = (self.repo / 'registry.toml').read_bytes()
        with self.assertRaisesRegex(SkillError, 'requires disabled skill'):
            self.manager.set_skill_enabled('demo', False)
        self.assertEqual((self.repo / 'registry.toml').read_bytes(), original)
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
        self.manager.set_skill_enabled('consumer', False)
        self.manager.set_skill_enabled('demo', False)
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
        with self.assertRaisesRegex(SkillError, 'requires disabled skill'):
            self.manager.set_skill_enabled('consumer', True)

    def test_disposable_home_does_not_read_ancestor_claude_settings(self):
        outside = self.repo.parent / '.claude/settings.json'
        outside.parent.mkdir()
        outside.write_text('{"skillOverrides":{"demo":"off"}}')
        project = self.repo / '.claude/settings.local.json'
        project.parent.mkdir()
        project.write_text('{"skillOverrides":{"demo":"off"}}')
        nested = self.repo / 'nested'
        nested.mkdir()
        paths = skill_policy.local_override_paths(skill_policy.client('claude'), self.home, nested)
        self.assertIn(project.resolve(), paths)
        self.assertNotIn(outside.resolve(), paths)
        before = outside.read_bytes()
        with mock.patch.object(skill_policy.Path, 'cwd', return_value=nested):
            self.install()
        self.assertEqual(outside.read_bytes(), before)
        self.assertEqual(json.loads(project.read_text()), {})

    def test_policy_only_staged_change_runs_boundary_check(self):
        subprocess.run(['git', '-C', str(self.repo), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.repo), '-c', 'core.hooksPath=/dev/null',
                        '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'Fixture baseline'], check=True)
        path = self.repo / 'scripts/skill_policy.py'
        path.write_text(path.read_text() + '\ndef bypass():\n    return "~/.agents/skills/demo"\n')
        subprocess.run(['git', '-C', str(self.repo), 'add', 'scripts/skill_policy.py'], check=True)
        command = [sys.executable, str(fixtures.SCRIPTS / 'check_skill_lifecycle.py'),
                   '--repo', str(self.repo), '--home', str(self.home), '--staged']
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('native/discovery paths belong', result.stderr)
        path.write_text(path.read_text().replace('\ndef bypass():\n    return "~/.agents/skills/demo"\n', ''))
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('stage the checked policy source', result.stderr)

    def test_retired_skillctl_commands_refuse_before_loading_state(self):
        for command in ('install', 'audit', 'doctor', 'rollback', 'adopt', 'adopt-state'):
            with self.subTest(command=command):
                result = subprocess.run([sys.executable, str(fixtures.SCRIPTS / 'skillctl.py'),
                                         '--repo', str(self.repo / 'absent'), command],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('invalid choice', result.stderr)

    def test_staged_gate_and_stop_hook_fail_then_pass_after_install(self):
        for name in ('skillctl.py', 'skill_identity.py', 'skill_policy.py', 'check_skill_policy.py', 'check_skill_lifecycle.py', 'mutation_guard.py'):
            shutil.copy(fixtures.SCRIPTS / name, self.repo / 'scripts' / name)
        subprocess.run(['git', '-C', str(self.repo), 'add', 'registry.toml', 'skills/demo/SKILL.md'], check=True)
        command = [sys.executable, str(fixtures.SCRIPTS / 'check_skill_lifecycle.py'),
                   '--repo', str(self.repo), '--home', str(self.home), '--staged']
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        hook = fixtures.SCRIPTS.parent / 'harness/hooks/skill_lifecycle_guard.py'
        # The hook uses Path.home(); isolate it from the actual machine.
        import yaml
        environment = {**os.environ, 'HOME': str(self.home), 'PYTHONPATH': str(Path(yaml.__file__).parent.parent)}
        def stop():
            return subprocess.run([sys.executable, str(hook)],
                                  input=json.dumps({'cwd': str(self.repo)}),
                                  capture_output=True, text=True, env=environment)
        self.assertEqual(json.loads(stop().stdout)['decision'], 'block')
        self.install()
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = stop()
        self.assertEqual((result.returncode, result.stdout), (0, ''), result.stderr)

    def test_staged_skill_cannot_use_an_unstaged_registry_entry(self):
        subprocess.run(['git', '-C', str(self.repo), 'add', 'registry.toml', 'skills/demo/SKILL.md'], check=True)
        self.create('new-skill')
        self.manager.register_skill('new-skill', [])
        subprocess.run(['git', '-C', str(self.repo), 'add', 'skills/new-skill/SKILL.md'], check=True)
        self.assertTrue(any('registry.toml' in row for row in lifecycle.staged_findings(self.manager.skills)))
        subprocess.run(['git', '-C', str(self.repo), 'add', 'registry.toml'], check=True)
        self.assertEqual(lifecycle.staged_findings(self.manager.skills), [])

    def test_staged_publication_does_not_claim_another_unstaged_draft(self):
        self.install()
        subprocess.run(['git', '-C', str(self.repo), 'add', 'registry.toml', 'skills/demo/SKILL.md'], check=True)
        self.create('another-draft')
        self.assertTrue(any('unregistered' in row for row in lifecycle.check(self.manager.skills)))
        command = [sys.executable, str(fixtures.SCRIPTS / 'check_skill_lifecycle.py'),
                   '--repo', str(self.repo), '--home', str(self.home), '--staged']
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        subprocess.run(['git', '-C', str(self.repo), 'add', 'skills/another-draft/SKILL.md'], check=True)
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('unregistered skill source', result.stderr)

    def test_switch_rollback_restores_common_declaration_and_runtime(self):
        self.install()
        original = (self.repo / 'registry.toml').read_text()
        transaction, _ = self.manager.set_skill_enabled('demo', False)
        self.manager.rollback(transaction)
        self.assertEqual((self.repo / 'registry.toml').read_text(), original)
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_switch_failure_after_native_writes_restores_all_state(self):
        self.install()
        original = (self.repo / 'registry.toml').read_text()
        with mock.patch.object(self.manager, '_install_global_hooks', side_effect=SkillError('git config failed')):
            with self.assertRaises(SkillError):
                self.manager.set_skill_enabled('demo', False)
        self.assertEqual((self.repo / 'registry.toml').read_text(), original)
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_process_death_at_registry_boundaries_is_recovered_for_both_commands(self):
        self.install()
        original = (self.repo / 'registry.toml').read_text()
        for operation in ('switch', 'register'):
            if operation == 'register':
                self.create('new-skill')
            for boundary in ('before-write', 'after-write', 'before-validation'):
                with self.subTest(operation=operation, boundary=boundary):
                    patch = {
                        'before-write': "mock.patch.object(harnessctl, 'atomic_write_text', side_effect=lambda *a, **k: os._exit(77))",
                        'after-write': "mock.patch.object(harnessctl, 'Manager', side_effect=lambda *a, **k: real_manager(*a, **k) if 'registry_text' in k else os._exit(77))",
                        'before-validation': "mock.patch.object(manager, 'install', side_effect=lambda *a, **k: os._exit(77))",
                    }[boundary]
                    action = "manager.set_skill_enabled('demo', False)" if operation == 'switch' else "manager.register_skill('new-skill', [])"
                    code = f"""import sys, os
from pathlib import Path
from unittest import mock
sys.path.insert(0, {str(fixtures.SCRIPTS)!r})
import harnessctl
real_manager = harnessctl.Manager
manager = harnessctl.HarnessManager(Path({str(self.repo)!r}), Path({str(self.home)!r}), Path({str(self.state)!r}))
with {patch}:
    {action}
"""
                    result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 77, result.stderr)
                    self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
                    self.assertTrue(self.manager.recover_incomplete_groups())
                    self.assertEqual((self.repo / 'registry.toml').read_text(), original)
                    for root in self.manager.skills.targets.values():
                        self.assertTrue((root / 'demo').is_symlink())
                        self.assertFalse((root / 'new-skill').is_symlink())

    def test_disabled_skill_retirement_clears_every_native_switch(self):
        self.install()
        self.manager.set_skill_enabled('demo', False)
        registry = self.repo / 'registry.toml'
        registry.write_text(registry.read_text().split('[skills.demo]')[0])
        shutil.rmtree(self.repo / 'skills/demo')
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        self.assertTrue(any('retirement: demo' in row for row in lifecycle.check(self.manager.skills, live=True)))
        self.install()
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
        self.assertNotIn('demo', json.loads((self.home / '.claude/settings.json').read_text()).get('skillOverrides', {}))
        self.assertFalse(tomllib.loads((self.home / '.codex/config.toml').read_text()).get('skills', {}).get('config'))
        self.assertEqual(json.loads((self.home / '.pi/agent/settings.json').read_text())['skills'], [])

    def test_retired_source_and_old_discovery_aliases_are_removed_before_history_is_forgotten(self):
        self.install()
        source = self.repo / 'skills/demo'
        pi = self.home / '.pi/agent/settings.json'
        aliases = [source, source / 'SKILL.md', self.home / '.agents/skills/demo',
                   self.home / '.agents/skills/demo/SKILL.md']
        pi.write_text(json.dumps({'skills': ['!**', '-/foreign/SKILL.md'] + ['-' + str(p) for p in aliases]}))
        registry = self.repo / 'registry.toml'
        registry.write_text(registry.read_text().split('[skills.demo]')[0])
        shutil.rmtree(source)
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        self.assertTrue(any('pi-switch/demo: drift' in row for row in lifecycle.check(self.manager.skills, live=True)))
        self.install()
        self.assertEqual(json.loads(pi.read_text())['skills'], ['!**', '-/foreign/SKILL.md'])
        self.assertEqual(json.loads(self.manager.managed_state_path.read_text())['managed_skills'], {})
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_source_move_removes_previous_aliases_from_codex_and_pi(self):
        self.install()
        old = self.repo / 'skills/demo'
        pi = self.home / '.pi/agent/settings.json'
        pi.write_text(json.dumps({'skills': ['!**', '-' + str(old), '-' + str(old / 'SKILL.md')]}))
        destination = self.repo / 'packages/demo'
        destination.parent.mkdir()
        shutil.move(str(old), destination)
        registry = self.repo / 'registry.toml'
        registry.write_text(registry.read_text().replace('skills/demo', 'packages/demo'))
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        self.install()
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
        destination = destination.resolve()
        rows = tomllib.loads((self.home / '.codex/config.toml').read_text())['skills']['config']
        self.assertEqual(rows, [{'path': str(destination / 'SKILL.md'), 'enabled': True}])
        self.assertEqual(json.loads(pi.read_text())['skills'],
                         ['!**', '+' + str(self.manager.home / '.agents/skills/demo/SKILL.md')])
        self.assertEqual(json.loads(self.manager.managed_state_path.read_text())['managed_skills'],
                         {'demo': str(destination)})

    def test_discovery_root_change_while_off_removes_old_native_aliases(self):
        self.install()
        self.manager.set_skill_enabled('demo', False)
        new_root = self.manager.home / 'custom/shared-skills'
        registry = self.repo / 'registry.toml'
        text = registry.read_text()
        declared_root = tomllib.loads(text)['targets']['codex']['root']
        registry.write_text(text.replace(declared_root, str(new_root)))
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        self.assertEqual(self.manager.skills.targets['codex'], new_root)
        self.install()
        pi = json.loads((self.home / '.pi/agent/settings.json').read_text())
        self.assertEqual(pi['skills'], ['-' + str(new_root / 'demo/SKILL.md')])
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])
        self.assertEqual(json.loads(self.manager.managed_state_path.read_text())['skill_discovery']['demo']['codex'],
                         str(new_root / 'demo'))

    def test_post_write_audit_keeps_history_and_rolls_back_on_residue(self):
        self.install()
        before = self.manager.managed_state_path.read_text()
        pi = self.home / '.pi/agent/settings.json'
        original = pi.read_text()
        real_audit = skill_policy.audit_native
        def failed_check(context):
            self.assertIn('demo', context.identities)
            return [*real_audit(context), {'target': 'pi-switch', 'name': 'demo', 'status': 'drift'}]
        with mock.patch.object(skill_policy, 'audit_native', side_effect=failed_check):
            with self.assertRaisesRegex(SkillError, 'did not converge'):
                self.manager.set_skill_enabled('demo', False)
        self.assertEqual(self.manager.managed_state_path.read_text(), before)
        self.assertEqual(pi.read_text(), original)
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_registry_deletion_and_rename_block_stop_and_staged_boundary(self):
        for name in ('skillctl.py', 'skill_identity.py', 'skill_policy.py', 'check_skill_policy.py', 'check_skill_lifecycle.py', 'mutation_guard.py'):
            shutil.copy(fixtures.SCRIPTS / name, self.repo / 'scripts' / name)
        subprocess.run(['git', '-C', str(self.repo), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.repo), '-c', 'core.hooksPath=/dev/null',
                        '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'fixture'], check=True)
        hook = fixtures.SCRIPTS.parent / 'harness/hooks/skill_lifecycle_guard.py'
        text = (fixtures.SCRIPTS / 'git-hooks/pre-commit').read_text()
        boundary = text[text.index('# Skill publication'):]
        script = 'top='+shlex.quote(str(self.repo))+'\nquiet() { "$@"; }\n'+boundary
        for change in (['rm', '-q', 'registry.toml'], ['mv', 'registry.toml', 'renamed.toml']):
            with self.subTest(change=change):
                subprocess.run(['git', '-C', str(self.repo), 'reset', '--hard', '-q', 'HEAD'], check=True)
                subprocess.run(['git', '-C', str(self.repo), *change], check=True)
                result = subprocess.run([sys.executable, str(hook)], input=json.dumps({'cwd': str(self.repo)}),
                                        capture_output=True, text=True, env={**os.environ, 'HOME': str(self.home)})
                self.assertEqual(json.loads(result.stdout)['decision'], 'block')
                self.assertIn('registry.toml', result.stdout)
                result = subprocess.run(['sh', '-c', script], cwd=self.repo, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('skill-lifecycle', result.stdout + result.stderr)



    def test_dry_run_refuses_the_same_dependency_and_manifest_errors_without_writes(self):
        self.install()
        self.create('consumer')
        self.manager.register_skill('consumer', ['demo'])
        registry = self.repo / 'registry.toml'
        before = registry.read_bytes()
        for dry in (True, False):
            with self.assertRaisesRegex(SkillError, 'requires disabled'):
                self.manager.set_skill_enabled('demo', False, dry_run=dry)
            self.assertEqual(registry.read_bytes(), before)
        self.create('broken')
        (self.repo / 'skills/broken/SKILL.md').write_text('---\ndescription: Test.\n---\nname: broken\n')
        for dry in (True, False):
            with self.assertRaisesRegex(SkillError, 'frontmatter'):
                self.manager.register_skill('broken', [], dry_run=dry)
            self.assertEqual(registry.read_bytes(), before)

    def test_valid_old_owned_link_moves_without_replace_and_can_be_disabled(self):
        self.install()
        old = self.repo / 'skills/demo'
        new = self.repo / 'packages/demo'
        new.parent.mkdir()
        shutil.copytree(old, new)
        registry = self.repo / 'registry.toml'
        registry.write_text(registry.read_text().replace('skills/demo', 'packages/demo'))
        shutil.rmtree(old)
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        self.manager.install(replace=False, retire_legacy=True, dry_run=False)
        self.assertEqual((self.home / '.agents/skills/demo').resolve(), new.resolve())
        # Install the old fixture again as a managed history link; OFF must own it.
        link = self.home / '.agents/skills/demo'
        link.unlink()
        link.symlink_to(old)
        self.manager.set_skill_enabled('demo', False)
        self.assertFalse(link.is_symlink())
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_public_adopt_state_preserves_data_and_rolls_back_through_facade(self):
        runtime = self.home / '.claude/skills/demo'
        (runtime / '_dev').mkdir(parents=True)
        (runtime / '_dev/notes.md').write_text('preserve')
        with self.assertRaisesRegex(SkillError, 'protected runtime'):
            self.install()
        txid, _ = self.manager.adopt_skill_state(['demo'])
        dest = self.repo / 'skills/demo/_dev/notes.md'
        self.assertEqual(dest.read_text(), 'preserve')
        install_tx, _ = self.install()
        self.assertEqual(dest.read_text(), 'preserve')
        self.manager.rollback(install_tx)
        self.manager.rollback(txid)
        self.assertFalse(dest.exists())
        self.assertEqual((runtime / '_dev/notes.md').read_text(), 'preserve')

    def test_unvisited_project_first_use_and_retirement_recreation(self):
        self.install()
        project = self.root_project = self.home.parent / 'unvisited-project'
        local = project / '.claude/settings.local.json'
        local.parent.mkdir(parents=True)
        local.write_text('{"theme":"keep","skillOverrides":{"demo":"off","foreign":"off"}}')
        self.manager.reconcile_claude_project(project)
        data = json.loads(local.read_text())
        self.assertEqual(data, {'theme': 'keep', 'skillOverrides': {'foreign': 'off'}})
        self.manager.set_skill_enabled('demo', False)
        local.write_text('{"skillOverrides":{"demo":"name-only","foreign":"off"}}')
        self.assertTrue(self.manager.claude_project_drift(project))
        self.install()  # Invoked from another cwd; inventory still repairs this project.
        self.assertNotIn('demo', json.loads(local.read_text())['skillOverrides'])
        registry = self.repo / 'registry.toml'
        registry.write_text(registry.read_text().split('[skills.demo]')[0])
        shutil.rmtree(self.repo / 'skills/demo')
        self.manager = fixtures.harnessctl.HarnessManager(self.repo, self.home, self.state)
        self.install()
        unseen = self.home.parent / 'new-project/.claude/settings.json'
        unseen.parent.mkdir(parents=True)
        unseen.write_text('{"skillOverrides":{"demo":"off","foreign":"name-only"}}')
        self.manager.reconcile_claude_project(unseen.parent.parent)
        self.assertEqual(json.loads(unseen.read_text()), {'skillOverrides': {'foreign': 'name-only'}})
        self.create('demo')
        self.manager.register_skill('demo', [])
        self.assertEqual(lifecycle.check(self.manager.skills, live=True), [])

    def test_staged_registry_retirement_still_checks_its_former_source(self):
        subprocess.run(['git', '-C', str(self.repo), 'add', 'registry.toml', 'skills/demo/SKILL.md'], check=True)
        # A synthetic HEAD fixture avoids running repository commit hooks.
        env = {**os.environ, 'GIT_AUTHOR_NAME': 'Fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
               'GIT_COMMITTER_NAME': 'Fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid'}
        tree = subprocess.check_output(['git', '-C', str(self.repo), 'write-tree'], text=True).strip()
        commit = subprocess.check_output(['git', '-C', str(self.repo), 'commit-tree', tree], input='fixture\n', text=True, env=env).strip()
        subprocess.run(['git', '-C', str(self.repo), 'update-ref', 'HEAD', commit], check=True)
        registry = self.repo / 'registry.toml'
        registry.write_text(registry.read_text().split('[skills.demo]')[0])
        subprocess.run(['git', '-C', str(self.repo), 'add', 'registry.toml'], check=True)
        manager = Manager(self.repo, home=self.home)
        self.assertTrue(any('skills/demo: unregistered' in row for row in lifecycle.source_findings(manager, source_paths={'registry.toml'})))


if __name__ == "__main__":
    unittest.main()

"""Ownership stays available after links and source files disappear."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from skill_identity import SkillContext, SkillIdentity


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.home = self.root / 'home'
        self.repo = self.root / 'repo'
        self.roots = {'claude': self.home / '.claude/skills', 'codex': self.home / '.agents/skills'}

    def manager(self, skills):
        return SimpleNamespace(skills=skills, targets=self.roots, home=self.home,
                               repo=self.repo, state_root=self.root / 'state')

    def test_history_survives_source_and_discovery_removal(self):
        old = self.repo / 'skills/demo'
        discovery = self.home / 'old-root/demo'
        previous = {'managed_skills': {'demo': str(old)},
                    'paths': {str(discovery): {'kind': 'symlink', 'target': str(old)}}}
        context = SkillContext.build(self.manager({}), previous)
        self.assertEqual(context.retired_names, {'demo'})
        for directory in (old, discovery, self.roots['codex'] / 'demo'):
            self.assertEqual(context.path_owner(directory, directories=True), 'demo')
            self.assertEqual(context.path_owner(directory / 'SKILL.md'), 'demo')
        self.assertEqual(context.path_owner(self.home / 'foreign/demo/SKILL.md'), None)
        self.assertEqual(context.path_owner('~/.agents/skills/demo/SKILL.md'), 'demo')

    def test_moved_source_and_root_share_one_identity_even_if_disabled(self):
        current, old = self.repo / 'packages/new-demo', self.repo / 'skills/demo'
        old_root = self.home / 'old-root/demo'
        previous = {'managed_skills': {'demo': str(old)},
                    'paths': {str(old_root): {'kind': 'symlink', 'target': str(old)}}}
        skill = SimpleNamespace(source=current, enabled=False)
        context = SkillContext.build(self.manager({'demo': skill}), previous)
        self.assertEqual(context.ledger(), {'demo': str(current)})
        for directory in (current, old, old_root, self.roots['codex'] / 'demo'):
            self.assertEqual(context.path_owner(directory / 'SKILL.md'), 'demo')
        self.assertFalse(context.identities['demo'].enabled)

    def test_current_owner_wins_over_history_and_stale_link_resolution(self):
        old, new = self.repo / 'skills/old', self.repo / 'skills/new'
        old.mkdir(parents=True)
        new.mkdir()
        link = self.roots['codex'] / 'demo'
        link.parent.mkdir(parents=True)
        link.symlink_to(old)
        skills = {'demo': SimpleNamespace(source=new, enabled=True),
                  'replacement': SimpleNamespace(source=old, enabled=True)}
        context = SkillContext.build(self.manager(skills), {'managed_skills': {'demo': str(old)}})
        self.assertEqual(context.path_owner(old / 'SKILL.md'), 'replacement')
        self.assertEqual(context.path_owner(link / 'SKILL.md'), 'demo')

    def test_ambiguous_history_fails_closed(self):
        shared = self.repo / 'old/shared'
        identities = [SkillIdentity(name, None, (shared,), None, (), ()) for name in ('one', 'two')]
        context = SkillContext(identities, self.roots, self.home)
        with self.assertRaisesRegex(ValueError, 'ambiguous managed skill path'):
            context.path_owner(shared / 'SKILL.md')

    def test_legacy_ledger_does_not_claim_unrelated_surface(self):
        previous = {'paths': {
            str(self.roots['codex'] / 'demo'): {'kind': 'symlink', 'target': str(self.repo / 'skills/demo')},
            str(self.home / '.claude/agents/foreign'): {'kind': 'symlink', 'target': str(self.repo / 'harness/agents/foreign')},
        }}
        context = SkillContext.build(self.manager({}), previous)
        self.assertEqual(set(context.identities), {'demo'})

    def test_off_discovery_history_is_independent_of_installed_paths(self):
        old_link = self.home / 'previous-root/demo'
        skill = SimpleNamespace(source=self.repo / 'skills/demo', enabled=False)
        previous = {'managed_skills': {'demo': str(skill.source)}, 'paths': {},
                    'skill_discovery': {'demo': {'codex': str(old_link)}}}
        context = SkillContext.build(self.manager({'demo': skill}), previous)
        self.assertEqual(context.path_owner(old_link / 'SKILL.md'), 'demo')
        self.assertEqual(context.discovery_ledger()['demo']['codex'], str(self.roots['codex'] / 'demo'))

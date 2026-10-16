"""Each registered adapter runs the same lifecycle and audit contract."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from skill_identity import SkillContext
import skill_policy as policy


class AdapterContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.home = self.root / 'home'
        self.repo = self.root / 'repo'
        self.source = self.repo / 'skills/demo'
        self.old = self.repo / 'previous/demo'
        self.old_link = self.home / 'previous-root/demo'
        self.roots = {'claude': self.home / '.claude/skills', 'codex': self.home / '.agents/skills'}

    def context(self, state):
        skills = {} if state == 'retired' else {'demo': SimpleNamespace(source=self.source, enabled=state != 'off')}
        manager = SimpleNamespace(skills=skills, targets=self.roots, home=self.home, repo=self.repo, state_root=self.root / "state")
        previous = {'managed_skills': {'demo': str(self.old)},
                    'paths': {str(self.old_link): {'kind': 'symlink', 'target': str(self.old)}}}
        return SkillContext.build(manager, previous)

    def document(self, name, alias):
        # Syntax fixtures; ownership and expected state come from SkillContext.
        return {
            'claude': {'theme': 'keep', 'skillOverrides': {'foreign': 'off', 'demo': 'off'}},
            'codex': 'model = "keep"\n[[skills.config]]\npath = "/foreign/SKILL.md"\nenabled = false\n'
                     + '[[skills.config]]\npath = ' + json.dumps(str(alias)) + '\nenabled = false\n',
            'gemini': {'theme': 'keep', 'skills': {'disabled': ['foreign', 'DEMO']}},
            'grok': '[skills] # keep\npaths = ["foreign"]\ndisabled = ["foreign", "demo"]\n',
            'pi': {'theme': 'keep', 'skills': ['!**', '-/foreign/SKILL.md', '-' + str(alias)]},
        }[name]

    def foreign(self, spec, document, context):
        parsed = copy.deepcopy(spec.parse(document))
        if spec.name == 'claude':
            parsed.get('skillOverrides', {}).pop('demo', None)
        elif spec.name in ('gemini', 'grok'):
            values = parsed.get('skills', {}).get('disabled', [])
            parsed['skills']['disabled'] = [v for v in values if context.name_owner(v, casefold=spec.name == 'gemini') is None]
        elif spec.name == 'codex':
            parsed['skills']['config'] = [v for v in parsed['skills']['config'] if policy.codex_owner(v, context) is None]
        elif spec.name == 'pi':
            parsed['skills'] = [v for v in parsed['skills'] if policy.pi_owner(v, context) is None]
        return parsed

    def test_all_adapters_lifecycle_aliases_foreign_preservation_and_audit(self):
        self.assertEqual({s.name for s in policy.CLIENTS}, {'claude', 'codex', 'gemini', 'grok', 'pi', 'opencode'})
        covered = set()
        for spec in policy.CLIENTS:
            if spec.merge is None:
                self.assertIsNone(spec.relative)  # Discovery-only clients have no separate switch.
                continue
            covered.add(spec.name)
            for state in ('on', 'off', 'retired', 'moved'):
                context = self.context(state)
                aliases = [directory / 'SKILL.md' for directory in
                           (self.source, self.old, self.old_link, self.roots[spec.target] / 'demo')]
                if spec.name == 'pi':
                    aliases += [self.source, self.old, self.old_link, self.roots[spec.target] / 'demo']
                for alias in aliases:
                    with self.subTest(client=spec.name, state=state, alias=alias):
                        document = self.document(spec.name, alias)
                        before = copy.deepcopy(document)
                        plan = spec.prepare(document, context)
                        self.assertEqual(document, before)
                        self.assertEqual(self.foreign(spec, document, context), self.foreign(spec, plan.after, context))
                        owned = spec.owned(spec.parse(plan.after), context)
                        if state == 'retired':
                            self.assertEqual(owned, {})
                        elif spec.name in ('claude', 'gemini', 'grok'):
                            self.assertEqual(bool(owned.get('demo')), state == 'off')
                        else:
                            self.assertEqual(len(owned['demo']), 1)
                            if spec.name == 'codex':
                                self.assertEqual(owned['demo'][0]['enabled'], state != 'off')
                            else:
                                self.assertEqual(owned['demo'][0]['entry'][0], '-' if state == 'off' else '+')
                        repeat = spec.prepare(plan.after, context)
                        self.assertEqual(repeat.after, plan.after)
                        self.assertEqual(repeat.changes, frozenset())
                        path = spec.path(self.home)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(spec.serialize(document))
                        audit = [r for r in policy.audit_native(context) if r['target'] == spec.name + '-switch']
                        self.assertEqual(audit[0]['status'] == 'drift', 'demo' in plan.changes)
                        path.write_text(spec.serialize(plan.after))
                        audit = [r for r in policy.audit_native(context) if r['target'] == spec.name + '-switch']
                        self.assertEqual(audit[0]['status'], 'ok-policy')
        self.assertEqual(covered, {'claude', 'codex', 'gemini', 'grok', 'pi'})

    def test_local_policy_uses_same_projection_for_off_and_retirement(self):
        spec = policy.client('claude')
        for state in ('on', 'off', 'retired', 'moved'):
            context = self.context(state)
            original = {'theme': 'keep', 'skillOverrides': {'demo': 'off', 'foreign': 'off'}}
            plan = spec.prepare(original, context, local=True)
            self.assertEqual(plan.after, {'theme': 'keep', 'skillOverrides': {'foreign': 'off'}})
            self.assertEqual(plan.changes, {'demo'})
            self.assertFalse(spec.prepare(plan.after, context, local=True).changes)

    def test_target_root_is_not_reconstructed_by_pi(self):
        self.roots['codex'] = self.home / 'custom/shared-skills'
        context = self.context('off')
        projected = policy.client('pi').prepare({}, context).after
        self.assertEqual(projected['skills'], ['-' + str(self.roots['codex'] / 'demo/SKILL.md')])

    def test_pi_audit_observes_switch_position_after_foreign_glob(self):
        context = self.context('on')
        spec = policy.client('pi')
        canonical = policy.pi_switch(context.identities['demo'], context)
        observed = {'skills': [canonical, '!**']}
        plan = spec.prepare(observed, context)
        self.assertEqual(plan.changes, {'demo'})
        self.assertEqual(plan.after, {'skills': ['!**', canonical]})
        self.assertFalse(spec.prepare(plan.after, context).changes)

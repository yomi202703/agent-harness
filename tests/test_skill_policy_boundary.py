"""The boundary checker rejects concrete catalog and identity bypasses."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_skill_policy

ROOT = Path(__file__).resolve().parents[1]


class BoundaryTests(unittest.TestCase):
    def check(self, edit):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / 'scripts').mkdir()
            (root / 'registry.toml').write_text((ROOT / 'registry.toml').read_text())
            for path in check_skill_policy.POLICY_SOURCES:
                (root / path).write_text((ROOT / path).read_text())
            source = (ROOT / 'scripts/skill_policy.py').read_text()
            (root / 'scripts/skill_policy.py').write_text(edit(source))
            return check_skill_policy.findings(root)

    def test_current_boundaries(self):
        self.assertEqual(self.check(lambda text: text), [])

    def test_rejects_duplicate_client_missing_callback_and_unregistered_target(self):
        edits = (
            lambda text: text.replace("NativeClient('pi'", "NativeClient('codex'"),
            lambda text: text.replace('merge_pi, owned_pi)', 'missing_callback, owned_pi)'),
            lambda text: text.replace("'pi', 'codex'", "'pi', 'unknown'"),
            lambda text: text.replace("'.pi/agent/settings.json'", "'.codex/config.toml'"),
        )
        for edit in edits:
            with self.subTest(edit=edit):
                self.assertTrue(self.check(edit))

    def test_rejects_rebuilt_identity_and_independent_audit_matching(self):
        edits = (
            lambda text: text + '\ndef bypass(skill):\n    return skill.source.resolve()\n',
            lambda text: text + '\ndef bypass():\n    return "~/.agents/skills/demo"\n',
            lambda text: text.replace('def audit_native(context: SkillContext)', 'def audit_native(context: SkillContext)', 1).replace('    rows = []\n    for spec in active_clients(context):', '    rows = []\n    state = context.enabled\n    for spec in active_clients(context):'),
        )
        for edit in edits:
            with self.subTest(edit=edit):
                self.assertTrue(self.check(edit))

    def test_each_declared_source_has_a_concrete_negative_contract(self):
        edits = {
            'harnessctl': lambda s: s.replace('context = self.skills.identity_context()', 'context = None', 1),
            'skillctl': lambda s: s.replace('dest = context.identities[skill.name].discovery_dir(target_name)', 'dest = self.targets[target_name] / skill.name'),
            'skill_identity': lambda s: s + '\nHARD_CODED_ROOT = "~/.agents/skills"\n',
            'skill_policy': lambda s: s + '\ndef bypass(skill):\n    return skill.source.resolve()\n',
            'check_skill_policy': lambda s: s.replace('errors = boundary_findings(repo)', 'errors = []', 1),
            'check_skill_lifecycle': lambda s: s.replace('else policy_findings(manager.repo)', 'else []', 1).replace('*policy_findings(manager.repo)', '*[]', 1),
            'claude_skill_guard': lambda s: s.replace('manager.reconcile_claude_project(directory)', 'pass'),
        }
        self.assertEqual({f'scripts/{name}.py' for name in edits}, check_skill_policy.POLICY_SOURCES)
        for name, edit in edits.items():
            with self.subTest(source=name), tempfile.TemporaryDirectory() as raw:
                root = Path(raw)
                (root / 'scripts').mkdir()
                (root / 'registry.toml').write_text((ROOT / 'registry.toml').read_text())
                for path in check_skill_policy.POLICY_SOURCES:
                    text = (ROOT / path).read_text()
                    (root / path).write_text(edit(text) if path == f'scripts/{name}.py' else text)
                self.assertTrue(check_skill_policy.findings(root), name)

    def test_facade_cli_cannot_invoke_the_physical_manager_directly(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / 'scripts').mkdir()
            (root / 'registry.toml').write_text((ROOT / 'registry.toml').read_text())
            for path in check_skill_policy.POLICY_SOURCES:
                text = (ROOT / path).read_text()
                if path == 'scripts/harnessctl.py':
                    text = text.replace('txid, messages = manager.install(', 'txid, messages = manager.skills.install(', 1)
                (root / path).write_text(text)
            self.assertTrue(any('physical install belongs' in row for row in check_skill_policy.findings(root)))

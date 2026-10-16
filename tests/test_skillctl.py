import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "skillctl.py"
SPEC = importlib.util.spec_from_file_location("skillctl", MODULE_PATH)
skillctl = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = skillctl
SPEC.loader.exec_module(skillctl)


class SkillctlTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.claude = self.root / "claude"
        self.codex = self.root / "agents"
        self.legacy = self.root / "legacy"
        self.state = self.root / "state"
        skill = self.repo / "skills" / "demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: demo\ndescription: Demo skill for tests.\n---\n\n# Demo\n",
            encoding="utf-8",
        )
        (self.repo / "registry.toml").write_text(
            f'''version = 1
protected_runtime_paths = ["_dev"]
[targets.claude]
root = "{self.claude}"
[targets.codex]
root = "{self.codex}"
[inventory_roots]
claude = "{self.claude}"
codex = "{self.codex}"
codex_legacy = "{self.legacy}"
[skills.demo]
source = "skills/demo"
targets = ["claude", "codex"]
''',
            encoding="utf-8",
        )
        self.manager = skillctl.Manager(self.repo, self.state)

    def tearDown(self):
        self.temp.cleanup()


    def test_regular_file_hash_tracks_bytes(self):
        runtime = self.root / 'runtime'
        canonical = self.root / 'canonical'
        runtime.write_bytes(b'owner runtime notes')
        canonical.write_bytes(b'canonical notes')
        self.assertNotEqual(skillctl.tree_hash(runtime), skillctl.tree_hash(canonical))
        canonical.write_bytes(runtime.read_bytes())
        self.assertEqual(skillctl.tree_hash(runtime), skillctl.tree_hash(canonical))

    def test_adopt_state_refuses_conflicting_protected_file(self):
        runtime = self.claude / 'demo/_dev'
        runtime.parent.mkdir(parents=True)
        runtime.write_bytes(b'owner runtime notes')
        canonical = self.repo / 'skills/demo/_dev'
        canonical.write_bytes(b'canonical notes')
        with self.assertRaisesRegex(skillctl.SkillError, 'protected state collision'):
            self.manager.adopt_state(['demo'])
        self.assertEqual(runtime.read_bytes(), b'owner runtime notes')
        self.assertEqual(canonical.read_bytes(), b'canonical notes')

    def test_install_refuses_conflicting_protected_file(self):
        runtime = self.claude / 'demo/_dev'
        runtime.parent.mkdir(parents=True)
        runtime.write_bytes(b'owner runtime notes')
        canonical = self.repo / 'skills/demo/_dev'
        canonical.write_bytes(b'canonical notes')
        with self.assertRaisesRegex(skillctl.SkillError, 'protected runtime state'):
            self.manager.install(replace=True)
        self.assertFalse(runtime.parent.is_symlink())
        self.assertEqual(runtime.read_bytes(), b'owner runtime notes')
        self.assertEqual(canonical.read_bytes(), b'canonical notes')


if __name__ == "__main__":
    unittest.main()

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
MODULE_PATH = SCRIPTS / "harnessctl.py"
SPEC = importlib.util.spec_from_file_location("harnessctl", MODULE_PATH)
harnessctl = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = harnessctl
SPEC.loader.exec_module(harnessctl)


class HarnessctlTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.home = self.root / "home"
        self.state = self.root / "state"
        (self.repo / "skills" / "demo").mkdir(parents=True)
        (self.repo / "skills" / "demo" / "SKILL.md").write_text(
            "---\nname: demo\ndescription: Demo skill.\n---\n", encoding="utf-8"
        )
        (self.repo / "registry.toml").write_text(
            f'''version = 1
protected_runtime_paths = ["_dev"]
[targets.claude]
root = "{self.home / '.claude' / 'skills'}"
[targets.codex]
root = "{self.home / '.agents' / 'skills'}"
[inventory_roots]
claude = "{self.home / '.claude' / 'skills'}"
codex = "{self.home / '.agents' / 'skills'}"
codex_legacy = "{self.home / '.codex' / 'skills'}"
[skills.demo]
source = "skills/demo"
targets = ["claude", "codex"]
''',
            encoding="utf-8",
        )
        files = {
            "harness/global/CLAUDE.md": "# Global\n",
            "harness/generated/AGENTS.md": "# Global\n# Codex adapter\n",
            "harness/hooks/codex/hooks.json": '{"hooks": {}}\n',
            "harness/agents/claude/demo.md": "---\nname: demo\n---\n",
            "harness/agents/codex/demo.toml": 'name = "demo"\n',
            "scripts/render_harness.py": "raise SystemExit(0)\n",
        }
        for relative, text in files.items():
            path = self.repo / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        global_file = self.home / ".claude" / "CLAUDE.md"
        global_file.parent.mkdir(parents=True)
        global_file.write_text("old global\n", encoding="utf-8")
        self.manager = harnessctl.HarnessManager(self.repo, self.home, self.state)

    def tearDown(self):
        self.temp.cleanup()

    def test_group_install_and_rollback(self):
        transaction, _ = self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        self.assertTrue((self.home / ".claude" / "CLAUDE.md").is_symlink())
        self.assertTrue((self.home / ".codex" / "AGENTS.md").is_symlink())
        self.assertTrue((self.home / ".agents" / "skills" / "demo").is_symlink())
        self.manager.rollback(transaction)
        self.assertFalse((self.home / ".claude" / "CLAUDE.md").is_symlink())
        self.assertEqual((self.home / ".claude" / "CLAUDE.md").read_text(), "old global\n")
        self.assertFalse((self.home / ".agents" / "skills" / "demo").exists())


if __name__ == "__main__":
    unittest.main()

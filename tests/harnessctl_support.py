import importlib.util
import sys
import tempfile
import unittest
import os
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
root = "{self.home / ".claude" / "skills"}"
[targets.codex]
root = "{self.home / ".agents" / "skills"}"
[inventory_roots]
claude = "{self.home / ".claude" / "skills"}"
codex = "{self.home / ".agents" / "skills"}"
codex_legacy = "{self.home / ".codex" / "skills"}"
[skills.demo]
source = "skills/demo"
targets = ["claude", "codex"]
''',
            encoding="utf-8",
        )
        files = {
            "harness/global/CLAUDE.md": "# Global\n",
            "harness/generated/AGENTS.md": "# Global\n# Codex adapter\n",
            "harness/agents/claude/demo.md": "---\nname: demo\n---\n",
            "harness/agents/codex/demo.toml": 'name = "demo"\n',
            "harness/quota/quota_common.py": "CLAUDE_PCT_FIELD = 'used_percentage'\n",
            "harness/git-guard/git": "raise SystemExit(0)\n",
            "harness/quota/statusline.py": "raise SystemExit(0)\n",
            "harness/quota/agent-quota.py": "raise SystemExit(0)\n",
            "harness/quota/governor.py": "raise SystemExit(0)\n",
            "harness/machines/default.toml": """version = 1
device = "test-device"
python = "python3"
personal_ops_home = "{home}/personal-ops"
telemetry_home = "{home}/telemetry"
""",
            "harness/config/claude-settings.json": """{"hooks": {"Stop": [{"hooks": [
  {"type": "command", "command": "AGENT_HARNESS_HOOK=test {python} {root}/hook.py", "timeout": 5}]}]}}
""",
            "harness/config/codex-hooks.json": """{"hooks": {"PreToolUse": [{"matcher": "Bash|apply_patch", "hooks": [
  {"type": "command", "command": "AGENT_HARNESS_HOOK=test-guard {python} {root}/hook.py --codex", "timeout": 5}]}]}}
""",
            "harness/config/herdr-hooks.json": """{"claude": {"hooks": {}}, "codex": {"hooks": {"Stop": [{"hooks": [
  {"type": "command", "command": "AGENT_HARNESS_HOOK=test {python} {root}/hook.py codex", "timeout": 5}]}]}}}
""",
            "harness/config/mcp.toml": "version = 1\nservers = []\n",
            "harness/config/surfaces.toml": "version = 1\n",
            "hook.py": "raise SystemExit(0)\n",
            "scripts/render_harness.py": "raise SystemExit(0)\n",
        }
        for relative, text in files.items():
            path = self.repo / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        global_file = self.home / ".claude" / "CLAUDE.md"
        global_file.parent.mkdir(parents=True)
        global_file.write_text("old global\n", encoding="utf-8")
        (self.home / ".claude" / "settings.json").write_text(
            '{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"keep-me"}]}]}}\n',
            encoding="utf-8",
        )
        self._prev_git_config_global = os.environ.get("GIT_CONFIG_GLOBAL")
        self._gitconfig_file = self.root / "gitconfig-global"
        self._gitconfig_file.write_text("", encoding="utf-8")
        os.environ["GIT_CONFIG_GLOBAL"] = str(self._gitconfig_file)
        self.manager = harnessctl.HarnessManager(self.repo, self.home, self.state)

    def tearDown(self):
        if self._prev_git_config_global is None:
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
        else:
            os.environ["GIT_CONFIG_GLOBAL"] = self._prev_git_config_global
        self.temp.cleanup()


if __name__ == "__main__":
    unittest.main()

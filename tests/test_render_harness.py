import importlib.util
import sys
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "render_harness.py"
SPEC = importlib.util.spec_from_file_location("render_harness", MODULE_PATH)
render_harness = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = render_harness
SPEC.loader.exec_module(render_harness)


class RenderHarnessTest(unittest.TestCase):
    def test_global_contains_exact_claude_guidance_and_adapter(self):
        rendered = render_harness.render_global()
        self.assertIn(render_harness.CLAUDE_GLOBAL.read_text(encoding="utf-8").strip(), rendered)
        self.assertIn("# Codex surface adapter", rendered)

    def test_claude_agent_converts_to_codex_toml(self):
        source = render_harness.CLAUDE_AGENTS / "implementer.md"
        name, rendered = render_harness.render_agent(source)
        self.assertEqual(name, "implementer")
        self.assertIn('name = "implementer"', rendered)
        self.assertIn("developer_instructions = ", rendered)
        self.assertIn('model = "gpt-5.6-terra"', rendered)


if __name__ == "__main__":
    unittest.main()

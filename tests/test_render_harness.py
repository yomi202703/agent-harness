import importlib.util
import sys
import tempfile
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

    def test_runtime_render_uses_machine_overlay_and_isolated_home(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            out = Path(temporary) / "out"
            context = render_harness.machine_context("mac-main", home=home)
            values = render_harness.runtime_expected(out, context)
            hooks = values[out / "codex-hooks.json"]
            self.assertIn("--device mac-main", hooks)
            self.assertIn(str(home / "personal-ops"), hooks)
            self.assertIn(str(render_harness.ROOT), hooks)

    def test_external_hook_keeps_home_form_and_carries_its_matcher(self):
        context = render_harness.machine_context("mac-main")
        claude, codex = render_harness.render_hooks(context)
        stop = [
            group
            for group in claude["hooks"]["Stop"]
            if any("tabby-claude-hook" in hook["command"] for hook in group["hooks"])
        ]
        self.assertEqual(len(stop), 1)
        command = stop[0]["hooks"][0]["command"]
        # $HOME must survive rendering: probe only inspects tokens that name
        # $HOME or carry a script suffix, and this script has no suffix, so a
        # resolved absolute path would escape the missing-dependency check.
        self.assertIn('"$HOME/.local/bin/tabby-claude-hook" attention', command)
        self.assertIn("AGENT_HARNESS_HOOK=tabby-claude-status", command)
        notification = [
            group
            for group in claude["hooks"]["Notification"]
            if any("tabby-claude-hook" in hook["command"] for hook in group["hooks"])
        ]
        self.assertEqual(notification[0]["matcher"], "permission_prompt")
        self.assertNotIn("tabby", str(codex["hooks"]))

    def test_event_args_pick_the_mode_per_event(self):
        context = render_harness.machine_context("mac-main")
        claude, _ = render_harness.render_hooks(context)
        modes = {
            event: hook["command"].rsplit(" ", 1)[-1]
            for event in ("Stop", "UserPromptSubmit")
            for group in claude["hooks"][event]
            for hook in group["hooks"]
            if "tabby-claude-hook" in hook["command"]
        }
        self.assertEqual(modes, {"Stop": "attention", "UserPromptSubmit": "clear"})

    def test_event_args_must_cover_every_declared_event(self):
        spec = {
            "id": "demo",
            "claude_events": ["Stop", "Notification"],
            "event_args": {"Stop": ["attention"]},
        }
        with self.assertRaises(ValueError) as caught:
            render_harness.hook_event_args(spec, "Stop")
        self.assertIn("Notification", str(caught.exception))

    def test_hook_needs_exactly_one_script_kind(self):
        context = render_harness.machine_context("mac-main")
        with self.assertRaises(ValueError):
            render_harness.hook_invocation({"id": "demo"}, context)
        with self.assertRaises(ValueError):
            render_harness.hook_invocation(
                {"id": "demo", "script": "hook.py", "external_script": "$HOME/x"},
                context,
            )

    def test_external_script_absence_is_left_for_probe(self):
        # A machine may render for a project it does not have installed, so the
        # path is not checked here; probe reports it against the live HOME.
        context = render_harness.machine_context("mac-main")
        tokens = render_harness.hook_invocation(
            {"id": "demo", "external_script": "$HOME/nope/absent-script"}, context
        )
        self.assertEqual(tokens, ['"$HOME/nope/absent-script"'])

    def test_secret_scanner_rejects_known_token_shapes(self):
        self.assertTrue(render_harness.contains_secret("sk-FAKE"))  # leak-ok: synthetic detector fixture
        self.assertTrue(render_harness.contains_secret({"api_key": "plain-value"}))
        self.assertFalse(render_harness.contains_secret("{env:OPENAI_API_KEY}"))
        self.assertFalse(render_harness.contains_secret({"api_key": "{env:OPENAI_API_KEY}"}))


if __name__ == "__main__":
    unittest.main()

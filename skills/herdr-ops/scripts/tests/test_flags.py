import unittest
from unittest import mock

import codex_client
import flags


class FlagsTests(unittest.TestCase):
    def setUp(self):
        # No test runs the real `codex --version`; a refusal test patches again.
        patcher = mock.patch.object(codex_client, "check_version", return_value=codex_client.TESTED_VERSION)
        self.check = patcher.start()
        self.addCleanup(patcher.stop)

    def test_flags_codex_rejects_model_or_effort_changes(self):
        # codex's model is codex-ops' pin: restating it is fine, changing it is refused.
        self.assertEqual(flags.codex_args(codex_client.MODEL, codex_client.TUI_EFFORT), flags.codex_args())
        with self.assertRaises(flags.CodexOpsError):
            flags.codex_args("other-model")
        with self.assertRaises(flags.CodexOpsError):
            flags.codex_args(effort="low")

    def test_flags_codex_tui_effort_refuses_other_levels(self):
        self.assertEqual(codex_client.TUI_EFFORT, "high")
        for effort in (codex_client.EFFORT, "low", "xhigh", "max", ""):
            with self.subTest(effort=effort):
                with self.assertRaises(flags.CodexOpsError):
                    flags.codex_args(effort=effort)
        self.assertEqual(flags.codex_args(effort=codex_client.TUI_EFFORT),
                         flags.codex_args())

    def test_flags_claude_args_empty(self):
        self.assertEqual(flags.args_for("claude"), [])
        self.assertEqual(flags.claude_args(), [])
        self.assertEqual(flags.claude_args("caller-model"), ["--model", "caller-model"])
        self.assertEqual(flags.args_for("claude", model="caller-model"), ["--model", "caller-model"])
        with self.assertRaises(ValueError):
            flags.args_for("claude", effort="high")

    def test_flags_codex_tui_effort_pinned(self):
        # The argv is codex-ops' tui_args, byte for byte; nothing is added here.
        a = flags.codex_args()
        self.assertEqual(a, codex_client.tui_args())
        self.assertEqual(a[a.index("-m") + 1], codex_client.MODEL)
        self.assertIn(f"model_reasoning_effort={codex_client.TUI_EFFORT}", a)
        self.assertEqual(flags.args_for("codex"), a)
        # Omitted effort is the codex pin.
        self.assertEqual(flags.args_for("codex", model=codex_client.MODEL), a)

    def test_flags_codex_args_depth0_and_bypass(self):
        a = flags.codex_args()
        at = a.index("agents.enabled=false") - 1
        self.assertEqual(a[at:at + 6], list(codex_client.DEPTH0_ARGS))
        # Full bypass (d-ah-20260930-034248), and no deny flag: codex has none.
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", a)
        self.assertNotIn("--deny", a)
        self.assertNotIn("--sandbox", a)
        self.check.assert_called()

    def test_flags_codex_refusal_propagates(self):
        with mock.patch.object(codex_client, "check_version",
                               side_effect=codex_client.CodexOpsError("version", "found codex 0.158.0")):
            with self.assertRaises(flags.CodexOpsError):
                flags.args_for("codex")

    def test_flags_other_kind(self):
        self.assertEqual(flags.args_for("custom"), [])
        for kwargs in ({"model": "m"}, {"effort": "low"}):
            with self.assertRaisesRegex(ValueError, "kind"):
                flags.args_for("custom", **kwargs)

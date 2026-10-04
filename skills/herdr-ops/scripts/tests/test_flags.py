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

    def test_flags_grok_args_depth0(self):
        a = flags.grok_args("caller-model")
        for pair in (("-m", "caller-model"), ("--effort", "high"), ("--disallowed-tools", "Agent")):
            i = a.index(pair[0])
            self.assertEqual(a[i + 1], pair[1])
        self.assertIn("--always-approve", a)
        rules = flags.MEASURED_DENIES + flags.HOUSE_DENIES
        # Derived, not hardcoded: a literal here drifts from the lists beside it.
        self.assertEqual(a.count("--deny"), len(rules))
        self.assertEqual(len(set(rules)), len(rules))
        for rule in rules:
            self.assertIn(rule, a)
        self.assertNotIn("--permission-mode", a)
        self.assertNotIn("--tools", a)

    def test_flags_grok_args_takes_no_depth_switch(self):
        # Depth 0 has no off switch: the argv builder takes nothing that could open the Agent tool.
        with self.assertRaises(TypeError):
            flags.grok_args("caller-model", allow_depth=True)  # type: ignore[call-arg]
        self.assertEqual(flags.args_for("grok", model="caller-model"), flags.grok_args("caller-model"))

    def test_flags_model_is_the_callers(self):
        self.assertEqual(flags.grok_args("other-model", effort="low")[0:4], ["-m", "other-model", "--effort", "low"])
        # codex's model is codex-ops' pin: restating it is fine, changing it is refused.
        self.assertEqual(flags.codex_args(codex_client.MODEL, codex_client.EFFORT), flags.codex_args())
        with self.assertRaises(flags.CodexOpsError):
            flags.codex_args("other-model")
        with self.assertRaises(flags.CodexOpsError):
            flags.codex_args(effort="low")
        with self.assertRaises(ValueError):
            flags.args_for("grok")

    def test_flags_claude_args_empty(self):
        self.assertEqual(flags.claude_args(), [])
        self.assertEqual(flags.claude_args("caller-model"), ["--model", "caller-model"])
        self.assertEqual(flags.args_for("claude", model="caller-model"), ["--model", "caller-model"])
        with self.assertRaises(ValueError):
            flags.args_for("claude", effort="high")

    def test_flags_codex_args_pinned(self):
        # The argv is codex-ops' tui_args, byte for byte; nothing is added here.
        a = flags.codex_args()
        self.assertEqual(a, codex_client.tui_args())
        self.assertEqual(a[a.index("-m") + 1], codex_client.MODEL)
        self.assertIn(f"model_reasoning_effort={codex_client.EFFORT}", a)
        self.assertEqual(flags.args_for("codex"), a)
        # Omitted effort is the codex pin, not grok's DEFAULT_EFFORT.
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

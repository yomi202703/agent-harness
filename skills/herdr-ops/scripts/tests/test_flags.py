import unittest

import flags


class FlagsTests(unittest.TestCase):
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
        self.assertEqual(
            flags.codex_args("other-model", effort="low"),
            ["-m", "other-model", "-c", "model_reasoning_effort=low"],
        )
        with self.assertRaises(ValueError):
            flags.args_for("grok")
        with self.assertRaises(ValueError):
            flags.args_for("codex")

    def test_flags_claude_args_empty(self):
        self.assertEqual(flags.claude_args(), [])
        self.assertEqual(flags.claude_args("caller-model"), ["--model", "caller-model"])
        self.assertEqual(flags.args_for("claude", model="caller-model"), ["--model", "caller-model"])
        with self.assertRaises(ValueError):
            flags.args_for("claude", effort="high")

    def test_flags_codex_args_pinned(self):
        a = flags.codex_args("caller-model")
        self.assertEqual(a, ["-m", "caller-model", "-c", "model_reasoning_effort=high"])
        self.assertEqual(flags.args_for("codex", model="caller-model"), a)

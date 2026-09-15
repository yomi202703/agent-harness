import unittest

import flags


class FlagsTests(unittest.TestCase):
    def test_flags_grok_args_depth0(self):
        a = flags.grok_args(False)
        for pair in (("-m", "grok-4.6"), ("--effort", "high"), ("--disallowed-tools", "Agent")):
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

    def test_flags_grok_args_allow_subagents(self):
        a = flags.grok_args(True)
        self.assertNotIn("--disallowed-tools", a)
        self.assertEqual(a.count("--deny"), len(flags.MEASURED_DENIES + flags.HOUSE_DENIES))
        self.assertEqual([x for x in flags.grok_args(False) if x != "Agent" and x != "--disallowed-tools"], a)

    def test_flags_claude_args_empty(self):
        self.assertEqual(flags.claude_args(), [])

    def test_flags_codex_args_pinned(self):
        a = flags.codex_args()
        self.assertEqual(a, ["-m", "gpt-5.6-sol", "-c", "model_reasoning_effort=high"])
        self.assertEqual(flags.args_for("codex", False), a)
        self.assertEqual(flags.args_for("codex", True), a)

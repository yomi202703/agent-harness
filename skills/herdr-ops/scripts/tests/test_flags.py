import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import codex_client
import flags

CATALOG = "/tmp/fake-depth0-catalog.json"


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
            flags.codex_args("other-model", effort="low", catalog=CATALOG)[0:4],
            ["-m", "other-model", "-c", "model_reasoning_effort=low"],
        )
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
        a = flags.codex_args(catalog=CATALOG)
        self.assertEqual(a, codex_client.tui_args(CATALOG, codex_client.MODEL, codex_client.EFFORT))
        self.assertEqual(a[a.index("-m") + 1], codex_client.MODEL)
        self.assertIn(f"model_reasoning_effort={codex_client.EFFORT}", a)
        self.assertEqual(flags.args_for("codex", catalog=CATALOG), a)
        # Omitted effort is the codex pin, not grok's DEFAULT_EFFORT.
        self.assertEqual(flags.args_for("codex", model="caller-model", catalog=CATALOG),
                         flags.codex_args("caller-model", codex_client.EFFORT, CATALOG))

    def test_flags_codex_args_depth0_and_bypass(self):
        a = flags.codex_args(catalog=CATALOG)
        # Depth 0: the stripped catalogue and the multi_agent switch.
        i = a.index(f"model_catalog_json={json.dumps(CATALOG)}")
        self.assertEqual(a[i - 1], "-c")
        self.assertEqual(a[a.index("--disable") + 1], "multi_agent")
        # Full bypass (d-ah-20260930-034248), and no deny flag: codex has none.
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", a)
        self.assertNotIn("--deny", a)
        self.assertNotIn("--sandbox", a)

    def test_flags_codex_builds_catalog_for_the_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = {"models": [{"slug": "caller-model", "multi_agent_version": "v2",
                                   "multi_agent_reasoning_effort": "low"}]}
            real = codex_client.depth0_catalog

            def fake(model=codex_client.MODEL, **_):
                return real(model=model, catalog=catalog, out_dir=tmp)

            with mock.patch.object(codex_client, "depth0_catalog", side_effect=fake) as dc:
                a = flags.codex_args("caller-model")
            dc.assert_called_once_with(model="caller-model")
            path = json.loads(a[a.index("--disable") - 1].split("=", 1)[1])
            stripped = json.loads(Path(path).read_text(encoding="utf-8"))
            self.assertNotIn("multi_agent_version", stripped["models"][0])

    def test_flags_codex_refusal_propagates(self):
        with mock.patch.object(codex_client, "depth0_catalog",
                               side_effect=codex_client.CodexOpsError("model 'x' is not in the catalogue")):
            with self.assertRaises(flags.CodexOpsError):
                flags.args_for("codex", model="x")

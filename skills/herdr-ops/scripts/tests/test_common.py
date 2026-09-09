import unittest

from tests import fake_herdr as F

CLI = {
    "pin_check.py": [],
    "spawn.py": ["--kind", "grok", "--name", "w1", "--created-file", "/tmp/ho-none/ledger.json"],
    "deliver.py": ["--target", "w1", "--text", "hi"],
    "wait_report.py": ["--target", "w1", "--report", "/tmp/ho-none/report.md"],
    "cleanup.py": ["--created-file", "/tmp/ho-none/ledger.json"],
    "budget.py": ["--created-file", "/tmp/ho-none/ledger.json"],
}


class CommonTests(unittest.TestCase):
    def setUp(self):
        self.fake = F.FakeHerdr([])
        self.addCleanup(self.fake.close)

    def test_common_not_in_herdr(self):
        env = self.fake.env(HERDR_ENV=None)
        for script, args in CLI.items():
            code, out, _, _ = F.run(script, args, env)
            self.assertEqual(code, 1, script)
            self.assertEqual(out["error"]["code"], "not_in_herdr", script)
        self.assertEqual(self.fake.calls(), [])

    def test_common_help_without_env(self):
        env = self.fake.env(HERDR_ENV=None)
        for script in CLI:
            code, _, stdout, _ = F.run(script, ["--help"], env)
            self.assertEqual(code, 0, script)
            self.assertIn("usage:", stdout, script)

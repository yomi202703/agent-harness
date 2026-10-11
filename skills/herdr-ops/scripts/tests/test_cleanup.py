import json
import os
import shutil
import tempfile
import unittest

from tests import fake_herdr as F


_scratch: list[str] = []


def tearDownModule():
    for d in _scratch:
        shutil.rmtree(d, ignore_errors=True)


def ledger(tab_ids: list[str]) -> str:
    d = tempfile.mkdtemp(prefix="ho-cleanup-")
    _scratch.append(d)
    path = os.path.join(d, "ledger.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"run_id": "r", "started_at": "2026-09-09T00:00:00+00:00", "orchestrator_pane": "w8T:p1",
                   "orchestrator_tab": "w8T:t1", "workspace": "w8T",
                   "created": [{"tab_id": t, "pane_id": t.replace(":t", ":p"), "name": f"w{i}", "kind": "claude",
                                "started": True, "created_at": "2026-09-09T00:00:00+00:00"}
                               for i, t in enumerate(tab_ids)]}, fh)
    return path


class CleanupTests(unittest.TestCase):
    def _fake(self, entries):
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        return fake

    def test_cleanup_one_gone_one_closed(self):
        fake = self._fake([
            {"match": ["tab", "list", "--workspace", "w8T"], "stdout": F.tab_list(["w8T:t1", "w8T:tA"])},
            {"match": ["tab", "close", "w8T:tA"], "stdout": F.TAB_CLOSE_OK},
            {"match": ["tab", "list", "--workspace", "w8T"], "stdout": F.tab_list(["w8T:t1"])},
        ])
        code, out, _, _ = F.call("cleanup.py", ["--created-file", ledger(["w8T:tA", "w8T:tB"])], fake.env())
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"], {"closed": ["w8T:tA"], "already_gone": ["w8T:tB"], "refused_self": [], "leftover": [], "writers": [], "reader_wrote": []})

    def test_cleanup_refuses_self_tab(self):
        fake = self._fake([
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t1"]), "count": -1},
        ])
        code, out, _, _ = F.call("cleanup.py", ["--created-file", ledger(["w8T:t1"])], fake.env(HERDR_TAB_ID="w8T:t1"))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["refused_self"], ["w8T:t1"])
        self.assertEqual(out["result"]["leftover"], [])
        self.assertEqual([c for c in fake.calls() if c[:2] == ["tab", "close"]], [])

    def test_cleanup_dry_run_closes_nothing(self):
        fake = self._fake([
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t1", "w8T:tA"]), "count": -1},
        ])
        code, out, _, _ = F.call("cleanup.py", ["--created-file", ledger(["w8T:tA"]), "--dry-run"], fake.env())
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["closed"], ["w8T:tA"])
        self.assertEqual([c for c in fake.calls() if c[:2] == ["tab", "close"]], [])

    def test_cleanup_close_failed(self):
        fake = self._fake([
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t1", "w8T:tA"]), "count": -1},
            {"match": ["tab", "close", "w8T:tA"], "stdout": "", "stderr": F.err("tab_not_found", "", "cli:tab:close"), "exit": 1},
        ])
        code, out, _, _ = F.call("cleanup.py", ["--created-file", ledger(["w8T:tA"])], fake.env())
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "close_failed")
        self.assertIn("w8T:tA", out["error"]["message"])

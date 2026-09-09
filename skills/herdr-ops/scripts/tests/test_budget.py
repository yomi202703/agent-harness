import datetime as dt
import json
import os
import tempfile
import unittest

from tests import fake_herdr as F


def ledger(created: int, started_ago_s: float) -> str:
    d = tempfile.mkdtemp(prefix="ho-budget-")
    started = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=started_ago_s)).isoformat(timespec="seconds")
    path = os.path.join(d, "ledger.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"run_id": "r", "started_at": started, "orchestrator_pane": "w8T:p1", "orchestrator_tab": "w8T:t1",
                   "workspace": "w8T",
                   "created": [{"tab_id": f"w8T:t{i}", "pane_id": f"w8T:p{i}", "name": f"w{i}", "kind": "grok",
                                "subagents": False, "started": True, "created_at": started} for i in range(created)]}, fh)
    return path


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.fake = F.FakeHerdr([])
        self.addCleanup(self.fake.close)

    def test_budget_max_panes(self):
        code, out, _, _ = F.run("budget.py", ["--created-file", ledger(6, 10), "--max-panes", "6"], self.fake.env())
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "budget_exceeded")

    def test_budget_max_wall(self):
        code, out, _, _ = F.run("budget.py", ["--created-file", ledger(1, 901)], self.fake.env())
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "budget_exceeded")

    def test_budget_ledger_absent(self):
        code, out, _, _ = F.run("budget.py", ["--created-file", "/tmp/ho-none/none.json"], self.fake.env())
        self.assertEqual(code, 0)
        self.assertEqual(out["result"], {"created": 0, "elapsed_s": 0.0, "ledger": "absent"})
        self.assertEqual(self.fake.calls(), [])

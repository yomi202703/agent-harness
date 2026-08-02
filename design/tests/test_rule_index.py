import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from rule_index import gate_ids

SLOP = """# Slop test - 59 gates + pre-emit self-critique

1. Is the hero a purple gradient? If yes, fail.
32. Retired. Within-archetype variation knobs enforced diversification
across a deleted catalogue. The gate goes with that rule.
38a. Is any heading or display type italic? If yes, fail.
57. Retired. Catalog-theme enforcement belonged to a deleted stage.
59. Does any surface that needs identification fail 3:1? If yes, fail.
"""


class TestGateIds(unittest.TestCase):
    def test_numbered_lines_become_ids(self):
        ids = gate_ids(SLOP)
        self.assertIn("gate-1", ids)
        self.assertIn("gate-59", ids)

    def test_sub_numbered_gate_is_counted(self):
        self.assertIn("gate-38a", gate_ids(SLOP))

    def test_retired_gates_get_no_id(self):
        ids = gate_ids(SLOP)
        self.assertNotIn("gate-32", ids)
        self.assertNotIn("gate-57", ids)

    def test_id_carries_its_line_number(self):
        self.assertEqual(gate_ids(SLOP)["gate-1"], 3)


if __name__ == "__main__":
    unittest.main()

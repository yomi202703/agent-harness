"""Regression replays for reviewer-fixes round 2, using only sacrificial lanes."""
from unittest.mock import patch

import round as Q
from tests.test_round import RoundFixture


class CleanCommitTests(RoundFixture):
    def test_absent_acceptance_still_requires_clean_worktree(self):
        self.row.pop("acceptance")
        self.write_queue(self.row)
        (self.lane / "stray.txt").write_text("uncommitted")
        code, result = self.run_round(self.fake())
        self.assertEqual(code, 10, result)
        record = self.record(1)
        self.assertFalse(record["done"])
        self.assertFalse(record["clean"])
        self.assertEqual(record["open_items"][0]["source"], "worktree")

    def test_absent_acceptance_still_checks_head(self):
        self.row.pop("acceptance")
        self.write_queue(self.row)
        def moved(*args, **kwargs):
            self.commit("Concurrent change", "moved.txt", "moved")
            return self.row
        with patch.object(Q, "row_of", side_effect=moved):
            code, result = self.run_round(self.fake())
        self.assertEqual((code, result["error"]["code"]), (2, "round_commit_moved"))


class FailureOutputTests(RoundFixture):
    def test_each_failed_test_keeps_its_whole_traceback(self):
        output = ("================ FAILURES ================\n"
                  "________________ test_first ________________\n"
                  "FIRST-TRACEBACK\n" + "first detail\n" * 600 +
                  "________________ test_second[empty] ________________\n"
                  "SECOND-TRACEBACK\n" + "second detail\n" * 600 +
                  "================ short test summary info ================\n"
                  "FAILED tests/test_x.py::test_first - first error\n"
                  "FAILED tests/test_x.py::test_second[empty] - second error\n")
        with patch.object(Q, "run_acceptance", return_value=(1, output)):
            code, result = self.run_round(self.fake())
        self.assertEqual(code, 11)
        items = self.record(1)["open_items"]
        self.assertEqual(len(items), 2)
        self.assertIn("FIRST-TRACEBACK", items[0]["output"])
        self.assertEqual(items[0]["output"].count("first detail"), 600)
        self.assertNotIn("SECOND-TRACEBACK", items[0]["output"])
        self.assertIn("SECOND-TRACEBACK", items[1]["output"])
        self.assertEqual(items[1]["output"].count("second detail"), 600)
        self.assertNotIn("FIRST-TRACEBACK", items[1]["output"])

    def test_unrecognized_failure_format_keeps_all_output(self):
        output = "EARLY ERROR\n" + "detail\n" * 900
        with patch.object(Q, "run_acceptance", return_value=(1, output)):
            code, _ = self.run_round(self.fake())
        self.assertEqual(code, 11)
        self.assertEqual(self.record(1)["open_items"][0]["output"], output)

    def test_unittest_failures_keep_separate_blocks(self):
        output = ("FAIL: test_a (suite.Case.test_a)\n----------------\nA-TRACE\n"
                  "======================================================================\n"
                  "ERROR: test_b (suite.Case.test_b)\n----------------\nB-TRACE\n"
                  "----------------------------------------------------------------------\nRan 2 tests\nFAILED (failures=1, errors=1)\n")
        with patch.object(Q, "run_acceptance", return_value=(1, output)):
            code, _ = self.run_round(self.fake())
        self.assertEqual(code, 11)
        first, second = self.record(1)["open_items"]
        self.assertIn("A-TRACE", first["output"])
        self.assertNotIn("B-TRACE", first["output"])
        self.assertIn("B-TRACE", second["output"])
        self.assertNotIn("A-TRACE", second["output"])


class RelatedMaterialTests(RoundFixture):
    def test_related_files_are_delivered_whole_without_a_cap(self):
        self.base = self.commit("Callee", "src/callee.py", "#" + "related material " * 40000 + "\nEND_OF_CALLEE = True\n")
        self.commit("Caller", "src/caller.py", "import callee\nprint(callee.END_OF_CALLEE)\n")
        fake = self.fake()
        code, _ = self.run_round(fake)
        self.assertEqual(code, 0)
        outside = self.record(1)["outside"]
        self.assertEqual(outside["omitted"], [])
        self.assertIn("src/callee.py", outside["related"])
        material = __import__('pathlib').Path(outside["material"]).read_text()
        self.assertIn("END_OF_CALLEE = True", material)
        self.assertEqual(material.count("related material "), 40000)
        self.assertIn(material, fake.outside_calls()[0]["stdin"])


class BareContextTests(RoundFixture):
    def test_opus_disables_claude_md_discovery_explicitly(self):
        fake = self.fake()
        code, _ = self.run_round(fake)
        self.assertEqual(code, 0)
        argv = fake.outside_calls()[0]["argv"]
        self.assertIn("--safe-mode", argv)
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "")
        self.assertIn("--disable-slash-commands", argv)
        self.assertIn("--strict-mcp-config", argv)

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

from problem_set_diff import compare  # noqa: E402
from problem_set_validate import validate  # noqa: E402


class StudyProblemToolsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "tree.md"
        self.source.write_text("## ROOT\n[?] Why is a comparison needed?\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def make_set(self, name="set", profile="foundation", question_profile="foundation", operations=None, anchors=None):
        folder = self.root / name
        folder.mkdir()
        (folder / "PROBLEMS.md").write_text(
            "# Problems\n\n## Q1. Why this step?\n\nExplain the obstacle and the first failed equality.\n",
            encoding="utf-8",
        )
        (folder / "ANSWERS.md").write_text(
            "# Answers\n\n## Q1. Why this step?\n\n### Expected answer\n\n"
            "The comparison supplies the missing counterfactual.\n\n### Rubric\n\n"
            "- Identifies the missing object.\n- Names the first failed equality.\n",
            encoding="utf-8",
        )
        manifest = {
            "schema_version": 1,
            "title": "Test set",
            "profile": profile,
            "problem_file": "PROBLEMS.md",
            "answer_file": "ANSWERS.md",
            "sources": [{"id": "tree", "path": str(self.source), "role": "tree"}],
            "questions": [{
                "id": "Q1",
                "profile": question_profile,
                "anchors": anchors or ["tree#ROOT"],
                "operations": operations or ["necessity", "assumption-failure"],
                "difficulty": 3,
            }],
        }
        (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return folder

    def test_valid_foundation_set(self):
        result = validate(self.make_set())
        self.assertTrue(result["valid"])
        self.assertEqual(result["stats"]["questions"], 1)
        self.assertFalse(result["warnings"])

    def test_answer_leakage_and_missing_answer_id_are_errors(self):
        folder = self.make_set()
        (folder / "PROBLEMS.md").write_text(
            "# Problems\n\n## Q1. Prompt\n\n### Expected answer\nLeaked.\n",
            encoding="utf-8",
        )
        (folder / "ANSWERS.md").write_text("# Answers\n", encoding="utf-8")
        result = validate(folder)
        self.assertFalse(result["valid"])
        self.assertIn("leakage:answer-markers-in-problem-file", result["errors"])
        self.assertTrue(any(error.startswith("mismatch:answer-ids") for error in result["errors"]))

    def test_application_without_mapping_or_integration_warns(self):
        folder = self.make_set(
            profile="application",
            question_profile="application",
            operations=["necessity"],
        )
        result = validate(folder)
        self.assertTrue(result["valid"])
        self.assertIn("application-without-application-operation:Q1", result["warnings"])

    def test_diff_metrics_detects_preservation_and_question_delta(self):
        before = self.make_set("before")
        after = self.root / "after"
        after.mkdir()
        for source in before.iterdir():
            (after / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        problems = (after / "PROBLEMS.md").read_text(encoding="utf-8")
        (after / "PROBLEMS.md").write_text(problems.replace("first failed equality", "first invalid step"), encoding="utf-8")
        result, diff = compare(before, after)
        self.assertGreater(result["line_retention"], 0.8)
        self.assertEqual(result["questions_before"], 1)
        self.assertEqual(result["question_delta"], 0)
        self.assertIn("first invalid step", diff)


if __name__ == "__main__":
    unittest.main()

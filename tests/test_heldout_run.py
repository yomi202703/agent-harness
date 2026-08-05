"""heldout-run ── 質問配布と採点の分離。uid 遷移なしで logic だけ検査する。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "verify" / "heldout_run.py"


def load():
    spec = importlib.util.spec_from_file_location("heldout_run", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "v"
    vault.mkdir()
    with (vault / "questions.jsonl").open("w") as fh:
        for i in range(3):
            fh.write(json.dumps({"qid": f"q{i}", "question": f"ask {i}",
                                 "answer": f"ans {i}"}) + "\n")
    return vault


class HeldoutRunTest(unittest.TestCase):
    def test_emit_questions_hides_answers(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            vault = build_vault(Path(tmp))
            out = mod.emit_questions(vault, "r1")
            self.assertEqual(out, ["ask 0", "ask 1", "ask 2"])
            self.assertTrue(not any("ans" in q for q in out))

    def test_emit_questions_is_logged(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            vault = build_vault(Path(tmp))
            mod.emit_questions(vault, "r1")
            lines = (vault / "runs.jsonl").read_text(encoding="utf-8").strip().split("\n")
            entry = json.loads(lines[0])
            self.assertEqual(entry["run_id"], "r1")
            self.assertEqual(entry["phase"], "emit")

    def test_score_returns_aggregate_only(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            vault = build_vault(Path(tmp))
            mod.emit_questions(vault, "r1")
            answers = [{"qid": "q0", "answer": "ans 0"},
                       {"qid": "q1", "answer": "wrong"},
                       {"qid": "q2", "answer": "ans 2"}]
            result = mod.score(vault, "r1", answers)
            self.assertEqual(result["n"], 3)
            self.assertEqual(result["correct"], 2)
            self.assertAlmostEqual(result["accuracy"], 2 / 3)
            self.assertNotIn("per_item", result)
            self.assertTrue(not any("q1" in str(v) for v in result.values()))

    def test_score_counts_previous_runs(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            vault = build_vault(Path(tmp))
            for run in ("r1", "r2"):
                mod.emit_questions(vault, run)
                mod.score(vault, run, [{"qid": "q0", "answer": "ans 0"}])
            mod.emit_questions(vault, "r3")
            result = mod.score(vault, "r3", [{"qid": "q0", "answer": "ans 0"}])
            self.assertEqual(result["runs_so_far"], 3)

    def test_score_without_emit_is_refused(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            vault = build_vault(Path(tmp))
            with self.assertRaises(mod.RunOrderError):
                mod.score(vault, "never-emitted", [{"qid": "q0", "answer": "ans 0"}])


if __name__ == "__main__":
    unittest.main()

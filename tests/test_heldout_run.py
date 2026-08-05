"""heldout-run ── 質問配布と採点の分離。uid 遷移なしで logic だけ検査する。"""
from __future__ import annotations

import importlib.util
import io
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


class IngestTest(unittest.TestCase):
    """drop dir から vault への取り込み。名前は呼び出し側が握るので、経路の検査が本体。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.vault = root / "v"
        self.vault.mkdir()
        self.drop = root / "d"
        self.drop.mkdir()
        self.mod = load()

    def write_drop(self, name: str, rows: list[dict]) -> None:
        with (self.drop / name).open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row) + "\n")

    def test_ingest_adds_rows_and_removes_the_drop_file(self):
        self.write_drop("q.jsonl", [{"qid": "a", "question": "ask", "answer": "yes"}])
        result = self.mod.ingest(self.vault, self.drop, "q.jsonl")
        self.assertEqual(result["added"], 1)
        self.assertFalse((self.drop / "q.jsonl").exists())
        items = self.mod._read_questions(self.vault)
        self.assertEqual([i["qid"] for i in items], ["a"])

    def test_ingest_skips_qids_already_in_the_vault(self):
        self.write_drop("one.jsonl", [{"qid": "a", "question": "ask", "answer": "yes"}])
        self.mod.ingest(self.vault, self.drop, "one.jsonl")
        self.write_drop("two.jsonl", [
            {"qid": "a", "question": "ask again", "answer": "no"},
            {"qid": "b", "question": "other", "answer": "maybe"},
        ])
        result = self.mod.ingest(self.vault, self.drop, "two.jsonl")
        self.assertEqual((result["added"], result["skipped_existing"]), (1, 1))
        truth = {i["qid"]: i["answer"] for i in self.mod._read_questions(self.vault)}
        self.assertEqual(truth["a"], "yes")

    def test_ingest_refuses_a_path_instead_of_a_name(self):
        with self.assertRaises(self.mod.DropError):
            self.mod.ingest(self.vault, self.drop, "../secret.jsonl")

    def test_ingest_refuses_a_symlink(self):
        target = Path(self.tmp.name) / "elsewhere.jsonl"
        target.write_text(json.dumps({"qid": "x", "question": "q", "answer": "a"}) + "\n")
        (self.drop / "link.jsonl").symlink_to(target)
        with self.assertRaises(self.mod.DropError):
            self.mod.ingest(self.vault, self.drop, "link.jsonl")

    def test_ingest_refuses_a_row_without_an_answer(self):
        self.write_drop("bad.jsonl", [{"qid": "a", "question": "ask"}])
        with self.assertRaises(self.mod.DropError):
            self.mod.ingest(self.vault, self.drop, "bad.jsonl")

    def test_ingest_is_logged(self):
        self.write_drop("q.jsonl", [{"qid": "a", "question": "ask", "answer": "yes"}])
        self.mod.ingest(self.vault, self.drop, "q.jsonl")
        entries = self.mod._read_runs(self.vault)
        self.assertEqual([e["phase"] for e in entries], ["ingest"])

    def test_cli_ingest_without_file_exits_2(self):
        rc = self.mod.main(["ingest", "--project", "p", "--vault", str(self.vault.parent)])
        self.assertEqual(rc, 2)


class AnswerChannelTest(unittest.TestCase):
    """答案は path ではなく stdin で渡す。特権側に呼び出し側の名前を開かせないため。"""

    def setUp(self):
        self.mod = load()

    def test_read_answers_takes_an_open_stream(self):
        stream = io.StringIO(
            json.dumps({"qid": "a", "answer": "yes"}) + "\n\n"
            + json.dumps({"qid": "b", "answer": "no"}) + "\n")
        self.assertEqual(self.mod.read_answers(stream),
                         [{"qid": "a", "answer": "yes"}, {"qid": "b", "answer": "no"}])

    def test_score_has_no_answers_path_option(self):
        """--answers <path> が残っていると特権 wrapper が任意 path を開ける。"""
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn('"--answers"', source)
        self.assertNotIn("Path(args.answers)", source)

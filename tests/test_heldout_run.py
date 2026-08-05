"""heldout-run ── 質問配布と採点の分離。uid 遷移なしで logic だけ検査する。"""
from __future__ import annotations

import importlib.util
import json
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


def test_emit_questions_hides_answers(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    out = mod.emit_questions(vault, "r1")
    assert out == ["ask 0", "ask 1", "ask 2"]
    assert not any("ans" in q for q in out)


def test_emit_questions_is_logged(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    mod.emit_questions(vault, "r1")
    lines = (vault / "runs.jsonl").read_text(encoding="utf-8").strip().split("\n")
    entry = json.loads(lines[0])
    assert entry["run_id"] == "r1"
    assert entry["phase"] == "emit"


def test_score_returns_aggregate_only(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    mod.emit_questions(vault, "r1")
    answers = [{"qid": "q0", "answer": "ans 0"},
               {"qid": "q1", "answer": "wrong"},
               {"qid": "q2", "answer": "ans 2"}]
    result = mod.score(vault, "r1", answers)
    assert result["n"] == 3
    assert result["correct"] == 2
    assert abs(result["accuracy"] - 2 / 3) < 1e-9
    assert "per_item" not in result
    assert not any("q1" in str(v) for v in result.values())


def test_score_counts_previous_runs(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    for run in ("r1", "r2"):
        mod.emit_questions(vault, run)
        mod.score(vault, run, [{"qid": "q0", "answer": "ans 0"}])
    mod.emit_questions(vault, "r3")
    result = mod.score(vault, "r3", [{"qid": "q0", "answer": "ans 0"}])
    assert result["runs_so_far"] == 3


def test_score_without_emit_is_refused(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    try:
        mod.score(vault, "never-emitted", [{"qid": "q0", "answer": "ans 0"}])
    except mod.RunOrderError:
        return
    raise AssertionError("scoring a run that was never emitted must be refused")

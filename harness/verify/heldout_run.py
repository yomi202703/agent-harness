#!/usr/bin/env python3
"""The only executable that reads the held-out vault.

Two phases because one process cannot do both halves: reading the vault needs
the vault uid, and running the candidate needs the ordinary uid, and the vault
uid cannot drop to the ordinary one. So phase one hands out questions, the
caller answers them as itself, and phase two scores.

What this protects: the answers, the rubric, the per-item grades, and silent
repetition. What it cannot protect: the question texts, which have to be shown
to evaluate anything. Every handout is logged, and the score carries how many
runs have happened, so repetition is visible instead of free.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


class RunOrderError(RuntimeError):
    """Scoring was attempted for a run that was never handed out."""


def _read_questions(vault: Path) -> list[dict]:
    items = []
    with (vault / "questions.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def _read_runs(vault: Path) -> list[dict]:
    path = vault / "runs.jsonl"
    if not path.is_file():
        return []
    out = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def append_run_log(vault: Path, entry: dict) -> None:
    with (vault / "runs.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")


def emit_questions(vault: Path, run_id: str) -> list[str]:
    items = _read_questions(vault)
    append_run_log(vault, {"run_id": run_id, "phase": "emit", "n": len(items)})
    return [item["question"] for item in items]


def score(vault: Path, run_id: str, answers: list[dict]) -> dict:
    emitted = {e["run_id"] for e in _read_runs(vault) if e.get("phase") == "emit"}
    if run_id not in emitted:
        raise RunOrderError(
            f"run {run_id} was never handed out; score after emit-questions")
    truth = {item["qid"]: item["answer"] for item in _read_questions(vault)}
    given = {a["qid"]: a["answer"] for a in answers}
    graded = [qid for qid in given if qid in truth]
    correct = sum(1 for qid in graded if given[qid] == truth[qid])
    runs = len({e["run_id"] for e in _read_runs(vault) if e.get("phase") == "score"})
    result = {
        "run_id": run_id,
        "n": len(graded),
        "correct": correct,
        "accuracy": (correct / len(graded)) if graded else 0.0,
        "runs_so_far": runs + 1,
    }
    append_run_log(vault, {"run_id": run_id, "phase": "score",
                           "n": result["n"], "correct": correct})
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("emit-questions", "score"))
    parser.add_argument("--vault", default="/opt/heldout")
    parser.add_argument("--project", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--answers", help="jsonl of {qid, answer}, score phase only")
    args = parser.parse_args(argv)
    vault = Path(args.vault) / args.project
    if args.phase == "emit-questions":
        for question in emit_questions(vault, args.run_id):
            print(question)
        return 0
    if not args.answers:
        print("heldout-run: score needs --answers", file=sys.stderr)
        return 2
    answers = []
    with Path(args.answers).open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                answers.append(json.loads(line))
    try:
        result = score(vault, args.run_id, answers)
    except RunOrderError as exc:
        print(f"heldout-run: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

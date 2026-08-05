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


class DropError(RuntimeError):
    """A file offered through the drop dir cannot be taken as it stands."""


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


REQUIRED_FIELDS = ("qid", "question", "answer")


def ingest(vault: Path, drop: Path, name: str) -> dict:
    """Take one file out of the drop dir and into the vault.

    The drop dir is the only way in: an ordinary uid can write a file there by
    name but cannot list, read or overwrite what is already inside. That means
    the caller controls the name, so this refuses anything that could point the
    vault uid at a file outside the drop dir ── a path separator, a parent
    reference, or a symlink standing where the file should be. Without those
    checks the drop dir becomes a read primitive for any file the vault can
    reach, which is the whole thing being protected.
    """
    if name in ("", ".", "..") or "/" in name or "\\" in name:
        raise DropError(f"refusing name {name!r}: must be a plain file name")
    path = drop / name
    if path.is_symlink():
        raise DropError(f"refusing {name!r}: it is a symlink")
    if not path.is_file():
        raise DropError(f"no such file in the drop dir: {name}")

    rows = []
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise DropError(f"{name}:{lineno}: not json: {exc}") from exc
            missing = [f for f in REQUIRED_FIELDS if f not in row]
            if missing:
                raise DropError(f"{name}:{lineno}: missing {', '.join(missing)}")
            rows.append({f: row[f] for f in REQUIRED_FIELDS})
    if not rows:
        raise DropError(f"{name}: no rows")

    seen = {item["qid"] for item in _read_questions(vault)} if (
        vault / "questions.jsonl").is_file() else set()
    fresh = [row for row in rows if row["qid"] not in seen]
    with (vault / "questions.jsonl").open("a", encoding="utf-8") as fh:
        for row in fresh:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
    path.unlink()
    result = {"file": name, "offered": len(rows), "added": len(fresh),
              "skipped_existing": len(rows) - len(fresh),
              "total": len(seen) + len(fresh)}
    append_run_log(vault, {"run_id": f"ingest:{name}", "phase": "ingest",
                           "n": result["added"]})
    return result


def read_answers(stream) -> list[dict]:
    """Answers arrive on stdin, never as a path this process opens.

    This process runs as the vault uid. If it opened a path the caller named,
    the caller would be handing work to a more privileged process and choosing
    the target ── the wrapper becomes a read primitive for anything the vault
    uid can reach, including the vault. Taking an already-open descriptor
    instead means the caller's own uid did the opening, which is the check we
    want and get for free.
    """
    out = []
    for line in stream:
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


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
    parser.add_argument("phase", choices=("ingest", "emit-questions", "score"))
    parser.add_argument("--vault", default="/opt/heldout")
    parser.add_argument("--drop", default="/opt/heldout-drop")
    parser.add_argument("--project", required=True)
    parser.add_argument("--run-id", help="required for emit-questions and score")
    parser.add_argument("--file", help="plain file name inside the drop dir, ingest only")
    args = parser.parse_args(argv)
    vault = Path(args.vault) / args.project
    if args.phase == "ingest":
        if not args.file:
            print("heldout-run: ingest needs --file", file=sys.stderr)
            return 2
        try:
            result = ingest(vault, Path(args.drop), args.file)
        except DropError as exc:
            print(f"heldout-run: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, sort_keys=True))
        return 0
    if not args.run_id:
        print(f"heldout-run: {args.phase} needs --run-id", file=sys.stderr)
        return 2
    if args.phase == "emit-questions":
        for question in emit_questions(vault, args.run_id):
            print(question)
        return 0
    if sys.stdin.isatty():
        print("heldout-run: score reads answers as jsonl on stdin", file=sys.stderr)
        return 2
    answers = read_answers(sys.stdin)
    try:
        result = score(vault, args.run_id, answers)
    except RunOrderError as exc:
        print(f"heldout-run: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

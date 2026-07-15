#!/usr/bin/env python3
"""Report preservation metrics for an ai-wiki problem-set revision."""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path


TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml"}
QUESTION_RE = re.compile(r"^##+\s+(?:Q[0-9]|大問|問題|問\s*[0-9０-９])", re.MULTILINE)


def text_files(path: Path) -> dict[str, Path]:
    if path.is_file():
        return {path.name: path}
    return {
        str(item.relative_to(path)): item
        for item in sorted(path.rglob("*"))
        if item.is_file() and item.suffix.lower() in TEXT_SUFFIXES
    }


def question_text(files: dict[str, Path]) -> str:
    if len(files) == 1:
        return next(iter(files.values())).read_text(encoding="utf-8")
    learner_files = {
        name: path for name, path in files.items()
        if re.search(r"problem|question|exercise|問題", name, re.IGNORECASE)
        and not re.search(r"answer|solution|解答|回答", name, re.IGNORECASE)
    }
    if not learner_files:
        learner_files = {
            name: path for name, path in files.items()
            if not re.search(r"answer|solution|解答|回答", name, re.IGNORECASE)
        }
    return "\n".join(path.read_text(encoding="utf-8") for path in learner_files.values())


def compare(original: Path, revised: Path) -> tuple[dict[str, object], str]:
    old_files = text_files(original)
    new_files = text_files(revised)
    old_question_text = question_text(old_files)
    new_question_text = question_text(new_files)
    common = sorted(set(old_files) & set(new_files))
    old_text = ""
    new_text = ""
    diff_parts: list[str] = []
    for name in common:
        before = old_files[name].read_text(encoding="utf-8")
        after = new_files[name].read_text(encoding="utf-8")
        old_text += f"\n@@FILE:{name}@@\n{before}"
        new_text += f"\n@@FILE:{name}@@\n{after}"
        diff_parts.extend(difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"original/{name}",
            tofile=f"revised/{name}",
        ))
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    preserved = sum(block.size for block in matcher.get_matching_blocks())
    line_retention = preserved / len(old_lines) if old_lines else 1.0
    char_similarity = difflib.SequenceMatcher(a=old_text, b=new_text, autojunk=False).ratio()
    old_questions = len(QUESTION_RE.findall(old_question_text))
    new_questions = len(QUESTION_RE.findall(new_question_text))
    result: dict[str, object] = {
        "original": str(original),
        "revised": str(revised),
        "common_files": common,
        "added_files": sorted(set(new_files) - set(old_files)),
        "deleted_files": sorted(set(old_files) - set(new_files)),
        "original_lines": len(old_lines),
        "revised_lines": len(new_lines),
        "preserved_lines": preserved,
        "line_retention": round(line_retention, 6),
        "char_similarity": round(char_similarity, 6),
        "questions_before": old_questions,
        "questions_after": new_questions,
        "question_delta": new_questions - old_questions,
        "diff_hunks": sum(1 for line in diff_parts if line.startswith("@@ ")),
    }
    return result, "".join(diff_parts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("revised", type=Path)
    parser.add_argument("--min-line-retention", type=float, default=0.0)
    parser.add_argument("--max-abs-question-delta", type=int)
    parser.add_argument("--diff-output", type=Path)
    args = parser.parse_args()
    original = args.original.expanduser().resolve()
    revised = args.revised.expanduser().resolve()
    if not original.exists() or not revised.exists():
        print(json.dumps({"error": "both paths must exist"}, ensure_ascii=False, indent=2))
        return 2
    result, diff = compare(original, revised)
    failures: list[str] = []
    if float(result["line_retention"]) < args.min_line_retention:
        failures.append("line-retention-below-threshold")
    if args.max_abs_question_delta is not None and abs(int(result["question_delta"])) > args.max_abs_question_delta:
        failures.append("question-delta-above-threshold")
    result["failures"] = failures
    if args.diff_output:
        args.diff_output.expanduser().write_text(diff, encoding="utf-8")
        result["diff_output"] = str(args.diff_output.expanduser().resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not failures else 2


if __name__ == "__main__":
    sys.exit(main())

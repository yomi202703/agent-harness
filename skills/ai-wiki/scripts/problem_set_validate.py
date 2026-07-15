#!/usr/bin/env python3
"""Validate the deterministic structure of an ai-wiki problem-set artifact."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PROFILES = {"foundation", "application", "mixed"}
QUESTION_PROFILES = {"foundation", "application"}
SOURCE_ROLES = {"tree", "source", "derivation", "homework", "exam", "existing-set"}
OPERATIONS = {
    "necessity",
    "mechanism",
    "target-meaning",
    "assumption-use",
    "assumption-failure",
    "contrast",
    "reverse-reconstruction",
    "error-diagnosis",
    "boundary-example",
    "derivation",
    "interpretation",
    "mapping",
    "method-selection",
    "integration",
    "assumption-translation",
    "design-critique",
    "result-interpretation",
    "robust-alternative",
    "external-validity",
}
APPLICATION_SIGNAL = {
    "mapping",
    "method-selection",
    "integration",
    "assumption-translation",
    "design-critique",
    "result-interpretation",
    "robust-alternative",
    "external-validity",
}
HEADING_RE = re.compile(r"^##\s+([A-Za-z][A-Za-z0-9_-]*(?:\.[0-9]+)?)\b", re.MULTILINE)


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("manifest root must be an object")
    return value


def heading_ids(text: str) -> list[str]:
    return HEADING_RE.findall(text)


def answer_sections(text: str) -> dict[str, str]:
    matches = list(HEADING_RE.finditer(text))
    return {
        match.group(1): text[match.end(): matches[index + 1].start() if index + 1 < len(matches) else len(text)]
        for index, match in enumerate(matches)
    }


def validate(set_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    manifest_path = set_dir / "manifest.json"
    if not manifest_path.exists():
        return {"valid": False, "errors": ["missing:manifest.json"], "warnings": [], "stats": {}}
    try:
        manifest = load_json(manifest_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return {"valid": False, "errors": [f"invalid:manifest:{exc}"], "warnings": [], "stats": {}}

    if manifest.get("schema_version") != 1:
        errors.append("invalid:schema_version")
    if not str(manifest.get("title", "")).strip():
        errors.append("missing:title")
    if manifest.get("profile") not in PROFILES:
        errors.append("invalid:profile")

    problem_path = set_dir / str(manifest.get("problem_file", "PROBLEMS.md"))
    answer_path = set_dir / str(manifest.get("answer_file", "ANSWERS.md"))
    if not problem_path.is_file():
        errors.append(f"missing:problem_file:{problem_path.name}")
    if not answer_path.is_file():
        errors.append(f"missing:answer_file:{answer_path.name}")
    problems = problem_path.read_text(encoding="utf-8") if problem_path.is_file() else ""
    answers = answer_path.read_text(encoding="utf-8") if answer_path.is_file() else ""
    if "### Expected answer" in problems or "### Rubric" in problems:
        errors.append("leakage:answer-markers-in-problem-file")

    sources = manifest.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("missing:sources")
        sources = []
    source_ids: list[str] = []
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            errors.append(f"invalid:source:{index}")
            continue
        source_id = str(source.get("id", "")).strip()
        source_ids.append(source_id)
        if not source_id:
            errors.append(f"missing:source-id:{index}")
        if source.get("role") not in SOURCE_ROLES:
            errors.append(f"invalid:source-role:{source_id or index}")
        raw_path = str(source.get("path", "")).strip()
        if not raw_path:
            errors.append(f"missing:source-path:{source_id or index}")
        elif not re.match(r"^[a-z]+://", raw_path):
            resolved = Path(raw_path).expanduser()
            if not resolved.is_absolute():
                resolved = (set_dir / resolved).resolve()
            if not resolved.exists():
                errors.append(f"missing:source-file:{source_id}:{resolved}")
    if len(source_ids) != len(set(source_ids)):
        errors.append("duplicate:source-id")

    questions = manifest.get("questions")
    if not isinstance(questions, list) or not questions:
        errors.append("missing:questions")
        questions = []
    question_ids: list[str] = []
    operation_counts: Counter[str] = Counter()
    anchor_counts: Counter[str] = Counter()
    for index, question in enumerate(questions):
        if not isinstance(question, dict):
            errors.append(f"invalid:question:{index}")
            continue
        qid = str(question.get("id", "")).strip()
        question_ids.append(qid)
        if not qid:
            errors.append(f"missing:question-id:{index}")
        qprofile = question.get("profile")
        if qprofile not in QUESTION_PROFILES:
            errors.append(f"invalid:question-profile:{qid or index}")
        difficulty = question.get("difficulty")
        if not isinstance(difficulty, int) or not 1 <= difficulty <= 5:
            errors.append(f"invalid:difficulty:{qid or index}")
        anchors = question.get("anchors")
        if not isinstance(anchors, list) or not anchors or not all(isinstance(a, str) and a.strip() for a in anchors):
            errors.append(f"invalid:anchors:{qid or index}")
            anchors = []
        for anchor in anchors:
            source_id = anchor.split("#", 1)[0]
            if source_id not in source_ids:
                errors.append(f"unknown:anchor-source:{qid}:{source_id}")
            anchor_counts[anchor] += 1
        operations = question.get("operations")
        if not isinstance(operations, list) or not operations:
            errors.append(f"invalid:operations:{qid or index}")
            operations = []
        for operation in operations:
            if operation not in OPERATIONS:
                errors.append(f"invalid:operation:{qid}:{operation}")
            operation_counts[str(operation)] += 1
        if qprofile == "application" and not (set(operations) & APPLICATION_SIGNAL):
            warnings.append(f"application-without-application-operation:{qid}")
        if qprofile == "application" and len(anchors) < 2 and "mapping" not in operations:
            warnings.append(f"application-has-single-anchor-without-mapping:{qid}")
    if len(question_ids) != len(set(question_ids)):
        errors.append("duplicate:question-id")

    problem_ids = heading_ids(problems)
    answer_ids = heading_ids(answers)
    if len(problem_ids) != len(set(problem_ids)):
        errors.append("duplicate:problem-heading-id")
    if len(answer_ids) != len(set(answer_ids)):
        errors.append("duplicate:answer-heading-id")
    expected = set(question_ids)
    if set(problem_ids) != expected:
        errors.append(f"mismatch:problem-ids:expected={sorted(expected)}:actual={sorted(set(problem_ids))}")
    if set(answer_ids) != expected:
        errors.append(f"mismatch:answer-ids:expected={sorted(expected)}:actual={sorted(set(answer_ids))}")
    sections = answer_sections(answers)
    for qid in question_ids:
        section = sections.get(qid, "")
        if "### Expected answer" not in section:
            errors.append(f"missing:expected-answer-section:{qid}")
        if "### Rubric" not in section:
            errors.append(f"missing:rubric-section:{qid}")
        elif not re.search(r"^\s*[-*]\s+\S", section.split("### Rubric", 1)[1], re.MULTILINE):
            errors.append(f"missing:rubric-item:{qid}")

    stats = {
        "profile": manifest.get("profile"),
        "questions": len(question_ids),
        "foundation_questions": sum(1 for q in questions if isinstance(q, dict) and q.get("profile") == "foundation"),
        "application_questions": sum(1 for q in questions if isinstance(q, dict) and q.get("profile") == "application"),
        "sources": len(source_ids),
        "unique_anchors": len(anchor_counts),
        "operations": dict(operation_counts),
    }
    return {"valid": not errors, "errors": errors, "warnings": warnings, "stats": stats}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("set_dir", type=Path)
    parser.add_argument("--strict-warnings", action="store_true")
    args = parser.parse_args()
    result = validate(args.set_dir.expanduser().resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] and not (args.strict_warnings and result["warnings"]) else 2


if __name__ == "__main__":
    sys.exit(main())

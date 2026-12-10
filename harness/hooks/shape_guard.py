#!/usr/bin/env python3
"""PostToolUse Edit|Write guard ── surface skill-shape violations at the write.

Runs the structural gate (`scripts/skill_shape/`) on the skill the written file
belongs to and reports what is anchored on that file. Catching it here means
the violation never survives to be explored. This hook is where the gate acts;
no later pass re-derives the structural facts.

stdlib only, and it never blocks. Exit 2 is what puts the message in front of
the model on PostToolUse; the write has already happened, so nothing is undone.
Codex gets the same words another way (codex_patch.py).

Every structural rule this surfaces decides on a fact rather than a reading, so
there is no false-positive rate to measure before it counts. Promotion to a
PreToolUse block, which refuses the write outright, is still a separate step and
takes a decisions entry.

The second half is the house-form detector table, run over the lines THIS write
introduced. Fifteen recorded recurrences of the same scar say the rule "run the
detectors on a doc you just authored" does not survive being written down: the
author and the checker are nominally the same session, and the check is skipped
precisely when the writing felt finished. The write is the only moment that is
reliably present, so the check happens here. Only the lines being written are
scanned, which is also the line the scar itself draws ── a pre-existing em-dash
on a neighbouring line is not this write's to fix.

Detector hits are candidates, never violations: the table cannot tell a use from
a mention, so a doc that quotes a violation as an example matches. Markdown only.
A date in a script's docstring is the documented right place for it.
"""
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
GATE_DIR = REPO / "scripts" / "skill_shape"
sys.path.insert(0, str(GATE_DIR))
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import codex_patch  # noqa: E402

# A whole-tree rule is not anchored on one file, so it is reported when the
# write lands inside the directory the rule names.
TREE_RULES = frozenset({"S5", "S6"})


def containing_skill(path: pathlib.Path) -> pathlib.Path | None:
    """The skill directory owning this path, or None when it owns no skill."""
    for parent in [path] + list(path.parents):
        if (parent / "SKILL.md").is_file():
            return parent
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    return codex_patch.warn(payload, judge)


def judge(tool_input: dict) -> int:
    raw = tool_input.get("file_path") or ""
    if not raw:
        return 0

    try:
        written = pathlib.Path(raw).resolve()
    except OSError:
        return 0

    if written.name != "SKILL.md" and "reference" not in written.parts:
        return 0

    skill = containing_skill(written)
    if skill is None:
        return 0

    notes: list[str] = []
    if written.suffix in (".md", ".markdown"):
        body = tool_input.get("new_string")
        if body is None:
            body = tool_input.get("content")
        if isinstance(body, str) and body.strip():
            try:
                from detector_rules import (READING_ONLY, audit_lines,
                                             report)
                a = audit_lines(body.splitlines(), exclude=READING_ONLY)
                notes = report(a["hits"], audit=a)
            except Exception as exc:
                print(f"detector_rules could not be run on this write: {exc}",
                      file=sys.stderr)

    try:
        from shape_gate import check_skill
    except Exception as exc:
        # A guard that cannot load must not pretend the file is clean, and must
        # not break the session either. Say so and pass.
        print(f"shape_gate could not be loaded, so the structural check did not "
              f"run: {exc}", file=sys.stderr)
        return 2

    try:
        found = check_skill(skill)
    except Exception as exc:
        print(f"shape_gate raised on {skill.name}: {type(exc).__name__}: {exc}",
              file=sys.stderr)
        return 2

    mine = []
    for f in found:
        if f.kind != "violation":
            continue
        where = f.where.split(":")[0]
        if where == str(written):
            mine.append(f)
        elif f.rule in TREE_RULES and where.startswith(str(written.parent)):
            mine.append(f)

    if not mine and not notes:
        return 0

    rel = written.relative_to(skill) if written.is_relative_to(skill) else written
    if mine:
        print(f"skill shape: {len(mine)} violations in {rel}", file=sys.stderr)
        for f in mine:
            print(f"  [{f.rule}] {f.message}", file=sys.stderr)
        print(f"Rules: {GATE_DIR / 'shape_gate.py'}", file=sys.stderr)
    if notes:
        print(f"house form, in the lines just written to {rel}:", file=sys.stderr)
        for line in notes:
            print(line, file=sys.stderr)
        print(f"Table: {GATE_DIR / 'detectors.md'}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

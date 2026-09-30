#!/usr/bin/env python3
"""Keep scripted governance rules in their enforcers, with runtime registration."""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLOBAL_DOC = Path("harness/global/CLAUDE.md")
DETAIL_DOC = Path("harness/global/reference/doc-governance-detail.md")


@dataclass(frozen=True)
class Result:
    violations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def returncode(self) -> int:
        if self.errors:
            return 2
        if self.violations:
            return 1
        return 0


@dataclass(frozen=True)
class ScriptRule:
    enforcer: str
    forbidden: tuple[re.Pattern[str], ...] = ()


SCRIPT_RULES = (
    ScriptRule("scripts/check_always_loaded.py", (
        re.compile(r"(?<![\w,])(?:32768|32,768|32_768|1200|1,200|1_200)(?![\w,])"),
        re.compile(re.escape("d-<repo>-<8 digits>-<digits>")),
    )),
    ScriptRule("scripts/check_todo.py", (
        re.compile(r"^(?=.*`body`)(?=.*`p`)(?=.*`done`).*$"),
        re.compile(r"\b1 through 3\b"),
    )),
    ScriptRule("scripts/check_doc_roles.py"),
    ScriptRule("scripts/check_doc_script_gate.py"),
)
PROSE_RULES = (
    ("- A reader takes the lower `p` first.",
     re.compile(r"\b(?:checker|check)\b[^.!?]*\bcannot enforce which item a reader takes\b", re.I)),
    ("- Items with the same `p` stay in file order.",
     re.compile(r"\b(?:checker|check)\b[^.!?]*\bcannot observe the order in "
                r"which a reader reads equal-priority items\b", re.I)),
    ("- A finished item is deleted rather than marked complete.",
     re.compile(r"\b(?:checker|check)\b[^.!?]*\bcannot\b[^.!?]*\bknow when an item has finished\b", re.I)),
)


def check_docs(global_doc: Path, detail_doc: Path, list_output: str) -> Result:
    """Validate only the supplied document pair and the route's printed argv."""
    contents: dict[Path, list[str]] = {}
    errors = []
    for path in (global_doc, detail_doc):
        try:
            contents[path] = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as error:
            errors.append(f"{path}: could not read file: {error}")
    if errors:
        return Result(errors=tuple(errors))

    registered = {
        argument
        for line in list_output.splitlines() if line.startswith("CHECK ")
        for argument in line[len("CHECK "):].split(" ")
    }
    violations = []
    for rule in SCRIPT_RULES:
        named = False
        for path, lines in contents.items():
            references = []
            for number, line in enumerate(lines, 1):
                if rule.enforcer in line:
                    references.append(number)
                if any(pattern.search(line) for pattern in rule.forbidden):
                    violations.append(
                        f"{path}:{number}: rule content enforced by {rule.enforcer} must not appear here"
                    )
            named |= bool(references)
            # A second reference is another line where the scripted rule lives.
            for number in references[1:]:
                violations.append(
                    f"{path}:{number}: rule content enforced by {rule.enforcer} must not appear here"
                )
        if not named:
            violations.append(f"{global_doc}:0: {rule.enforcer} is named in no document in scope")
        if rule.enforcer not in registered:
            violations.append(f"{global_doc}:0: {rule.enforcer} is not registered in the route")

    for rule_line, explanation in PROSE_RULES:
        present = False
        for path, lines in contents.items():
            for number, line in enumerate(lines, 1):
                if line == rule_line:
                    present = True
                    if not explanation.search("\n".join(lines)):
                        violations.append(
                            f"{path}:{number}: {rule_line} has no sentence saying no check observes it"
                        )
        if not present:
            violations.append(
                f"{detail_doc}:0: {rule_line} has no sentence saying no check observes it"
            )
    return Result(violations=tuple(violations))


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments:
        print("check_doc_script_gate.py: this command takes no arguments", file=sys.stderr)
        return 2
    try:
        route = subprocess.run(
            [sys.executable, "scripts/check.py", "--list"], cwd=ROOT,
            capture_output=True, text=True, check=False,
        )
    except (OSError, UnicodeError) as error:
        print(f"check_doc_script_gate.py: could not run route --list: {error}", file=sys.stderr)
        return 2
    if route.returncode:
        print(f"check_doc_script_gate.py: route --list exited {route.returncode}: {route.stderr.strip()}", file=sys.stderr)
        return 2
    result = check_docs(GLOBAL_DOC, DETAIL_DOC, route.stdout)
    for message in (*result.violations, *result.errors):
        print(message, file=sys.stderr)
    if result.returncode == 0:
        print("DOC-SCRIPT-GATE-OK")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

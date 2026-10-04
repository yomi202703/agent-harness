#!/usr/bin/env python3
"""Keep scripted governance rules in their enforcers, with runtime registration."""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import governance_docs

ROOT = governance_docs.ROOT
# Which documents are in scope is governance_docs' single answer, so splitting
# the layer is one edit there rather than one per checker.
GOVERNANCE_DOCS = governance_docs.GOVERNANCE_DOCS
INDEX_DOC = governance_docs.ALWAYS_LOADED

# Any enforcer a governance document names must be one of these, so a rule
# extracted into a new script cannot escape the gate by being named in prose.
ENFORCER_RE = re.compile(r"scripts/check_[a-z_]+\.py")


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
    ScriptRule("scripts/check_doc_pointers.py"),
    # The record validator was the one governance enforcer the gate omitted, so
    # the field list, the relation types and the confirmation syntax were all
    # restated in prose with nothing stopping a second copy.
    ScriptRule("scripts/check_decision_records.py"),
    # The failure record's form (fields, id shape, provenance keys, the refused
    # fields, append-only) is this validator's; the reference shows the body a
    # filer writes, as the decisions reference shows the unit, and says why.
    ScriptRule("scripts/check_failure_records.py"),
    # No forbidden pattern, and the reason is particular to this one. The rules
    # it enforces are read off the repository shape the always-loaded layer
    # draws, and that drawing has to stay: a reader creating a repository needs
    # the shape, while the script can only measure one that exists. So the
    # prose and the script state the same seven rules on purpose, which is the
    # one case this gate must not treat as a duplicate (d-ah-20261001-234802, superseded in part by d-ah-20261002-001045).
    ScriptRule("scripts/check_repo_shape.py"),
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


def check_docs(
    docs: tuple[Path, ...],
    list_output: str,
    index: Path | None = None,
    root: Path = Path("."),
) -> Result:
    """Validate only the supplied documents and the route's printed argv.

    `docs` are reported as given and read against `root`, so the violations name
    the repository-relative path a reader has to open rather than wherever the
    tree happens to sit.
    """
    index = index if index is not None else docs[0]
    contents: dict[Path, list[str]] = {}
    errors = []
    for path in docs:
        try:
            contents[path] = (root / path).read_text(encoding="utf-8").splitlines()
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
        for path, lines in contents.items():
            references = []
            for number, line in enumerate(lines, 1):
                if rule.enforcer in line:
                    references.append(number)
                if any(pattern.search(line) for pattern in rule.forbidden):
                    violations.append(
                        f"{path}:{number}: rule content enforced by {rule.enforcer} must not appear here"
                    )
            # A second reference is another line where the scripted rule lives.
            for number in references[1:]:
                violations.append(
                    f"{path}:{number}: rule content enforced by {rule.enforcer} must not appear here"
                )
        # An enforcer named in no governance document used to be a violation.  It
        # is not one now (d-ah-20261001-223631).  This gate exists so a rule extracted
        # into a script cannot also be written as prose, which makes zero prose
        # mentions the ideal state for a scripted rule -- and that was the one
        # state the requirement forbade.  It forced prose whose content is the
        # route listing, and the prose then needed a file, a pointer and a
        # trigger of its own.  What the gate still enforces is the direction that
        # carries the purpose: an enforcer named in a document owns a rule here
        # (below) and is registered in the route (next).
        if rule.enforcer not in registered:
            violations.append(f"{index}:0: {rule.enforcer} is not registered in the route")

    owned = {rule.enforcer for rule in SCRIPT_RULES}
    for path, lines in contents.items():
        for number, line in enumerate(lines, 1):
            for enforcer in ENFORCER_RE.findall(line):
                if enforcer not in owned:
                    violations.append(
                        f"{path}:{number}: {enforcer} is named here but owns no "
                        "rule in this gate; add a ScriptRule for it so its rule "
                        "cannot also be written as prose"
                    )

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
                f"{index}:0: {rule_line} is in no document in scope"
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
    result = check_docs(
        tuple(GOVERNANCE_DOCS), route.stdout, index=INDEX_DOC, root=ROOT
    )
    for message in (*result.violations, *result.errors):
        print(message, file=sys.stderr)
    if result.returncode == 0:
        print("DOC-SCRIPT-GATE-OK")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

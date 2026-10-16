"""Observe both governance gate outcomes through real commits in probe clones."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import governance_docs

UNOBSERVABLE = (
    "The checker cannot enforce which item a reader takes, cannot observe the "
    "order in which a reader reads equal-priority items, and cannot know when "
    "an item has finished."
)


def _units_cited_by_the_index() -> list[str]:
    """Every decision unit the index's bullets point at.

    The pointer check in `check_always_loaded.py` resolves these against the
    tree, so a unit written in the same commit as the pointer that cites it has
    to reach the clone too. Derived from the index rather than listed, so a new
    pointer needs no edit here.
    """
    text = (governance_docs.ROOT / governance_docs.ALWAYS_LOADED).read_text(
        encoding="utf-8")
    return [
        f"docs/decisions/units/{unit_id}.md"
        for unit_id in sorted(set(re.findall(r"d-[a-z]+-\d{8}-\d+", text)))
        if (governance_docs.ROOT / "docs/decisions/units" / f"{unit_id}.md").is_file()
    ]


# The probe clones HEAD, so a governance change made in the same commit is
# invisible to it unless the file is handed over with --stage. These are the
# documents and the scripts the gates read: without them the clone runs HEAD's
# gate against HEAD's documents, and the probe reports a pass about code that is
# not the code under test.
PROBE_STAGE = tuple(
    [str(relative) for relative in governance_docs.GOVERNANCE_DOCS]
    + [
        "scripts/governance_docs.py",
        "scripts/check_doc_pointers.py",
        "scripts/check_doc_roles.py",
        "scripts/check_doc_script_gate.py",
        "scripts/check_always_loaded.py",
        "scripts/check_todo.py",
        "scripts/check_decision_records.py",
        "scripts/check.py",
        "scripts/check_skill_lifecycle.py",
        "scripts/skill_policy.py",
        "scripts/skill_identity.py",
        "scripts/check_skill_policy.py",
        "scripts/claude_skill_guard.py",
        "scripts/harnessctl.py",
        "scripts/skillctl.py",
    ]
    + _units_cited_by_the_index()
)


def stage_arguments(replaced: str | None = None) -> list[str]:
    """--stage pairs for every probe file except the one being replaced."""
    arguments = []
    for relative in PROBE_STAGE:
        if replaced is not None and str(relative) == str(replaced):
            continue
        arguments.extend(["--stage", str(relative)])
    return arguments


def doc_holding(needle: str) -> Path:
    """The one governance document containing `needle`.

    Named rather than hard-coded so that splitting the layer again moves this
    test with it: before the 2026-10-01 split the needle used below lived in
    `doc-governance-detail.md`, which is now `governance-decisions.md`, and the
    needle itself has moved to `governance-todo.md`.
    """
    holders = [
        relative for relative in governance_docs.GOVERNANCE_DOCS
        if needle in (governance_docs.ROOT / relative).read_text(encoding="utf-8")
    ]
    assert len(holders) == 1, f"{needle!r} is in {len(holders)} documents"
    return holders[0]


class PreCommitGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = Path(tempfile.mkdtemp(prefix="pre-commit-gate-"))
        self.addCleanup(shutil.rmtree, self.temporary)

    def read(self, relative: Path) -> str:
        return (ROOT / relative).read_text(encoding="utf-8")

    def probe(self, relative: Path | None = None, replacement: str | None = None) -> tuple[int, str]:
        command = [sys.executable, "scripts/hook_probe.py"]
        if replacement is not None:
            fixture = self.temporary / relative.name
            fixture.write_text(replacement, encoding="utf-8")
            command.extend(["--replace", f"{relative}={fixture}"])
        command.extend(stage_arguments(relative))
        result = subprocess.run(
            command, cwd=ROOT, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, check=False,
        )
        output = result.stdout
        clones = re.findall(r"^HOOK-CLONE (.+)$", output, re.MULTILINE)
        self.assertEqual(len(clones), 1, output)
        clone = Path(clones[0])
        self.assertTrue(clone.is_absolute(), output)
        self.assertFalse(clone.exists(), f"Probe leaked clone {clone}:\n{output}")
        self.assertEqual(result.returncode, 0, output)
        exits = re.findall(r"^HOOK-EXIT (\d+)$", output, re.MULTILINE)
        self.assertEqual(len(exits), 1, output)
        return int(exits[0]), output

    def assert_gate_blocked(self, exit_code: int, output: str) -> None:
        self.assertNotEqual(exit_code, 0, output)
        self.assertRegex(output, r"(?m)^doc-script-gate:")
        self.assertNotRegex(
            output, r"(?m)^(?:leak-check|render|decisions|always-loaded|todo|roles):",
        )

    def test_clean_commit_passes(self) -> None:
        exit_code, output = self.probe()
        self.assertEqual(exit_code, 0, output)

    def test_reinserted_scripted_rule_blocks_commit(self) -> None:
        # Any document in scope will do: the forbidden pattern is forbidden
        # everywhere, and since d-ah-20261001-223631 no document names this
        # enforcer at all.
        relative = governance_docs.ALWAYS_LOADED
        replacement = self.read(relative) + (
            "\nThe always-loaded file must not exceed 32768 bytes (d-ah-20261001-214241).\n"
        )
        exit_code, output = self.probe(relative, replacement)
        self.assert_gate_blocked(exit_code, output)
        self.assertRegex(
            output,
            rf"(?m)^{re.escape(str(relative))}:\d+: rule content enforced by "
            r"scripts/check_always_loaded\.py must not appear here$",
        )

    def test_removed_prose_explanation_blocks_commit(self) -> None:
        relative = doc_holding(UNOBSERVABLE)
        text = self.read(relative)
        self.assertEqual(text.count(UNOBSERVABLE), 1)
        exit_code, output = self.probe(relative, text.replace(UNOBSERVABLE, "", 1))
        self.assert_gate_blocked(exit_code, output)
        self.assertIn("has no sentence saying no check observes it", output)


if __name__ == "__main__":
    unittest.main()

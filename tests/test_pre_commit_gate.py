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
DETAIL = Path("harness/global/reference/doc-governance-detail.md")
UNOBSERVABLE = (
    "The checker cannot enforce which item a reader takes, cannot observe the "
    "order in which a reader reads equal-priority items, and cannot know when "
    "an item has finished, so the three reader-and-writer rules above bind the "
    "writer and reader directly."
)


class PreCommitGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = Path(tempfile.mkdtemp(prefix="pre-commit-gate-"))
        self.addCleanup(shutil.rmtree, self.temporary)
        self.detail = (ROOT / DETAIL).read_text(encoding="utf-8")

    def probe(self, replacement: str | None = None) -> tuple[int, str]:
        command = [sys.executable, "scripts/hook_probe.py"]
        if replacement is not None:
            fixture = self.temporary / "doc-governance-detail.md"
            fixture.write_text(replacement, encoding="utf-8")
            command.extend(["--replace", f"{DETAIL}={fixture}"])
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
        replacement = self.detail + (
            "\nThe always-loaded file must not exceed 32768 bytes.\n"
        )
        exit_code, output = self.probe(replacement)
        self.assert_gate_blocked(exit_code, output)
        self.assertRegex(
            output,
            rf"(?m)^{re.escape(str(DETAIL))}:\d+: rule content enforced by "
            r"scripts/check_always_loaded\.py must not appear here$",
        )

    def test_removed_prose_explanation_blocks_commit(self) -> None:
        self.assertEqual(self.detail.count(UNOBSERVABLE), 1)
        replacement = self.detail.replace(UNOBSERVABLE, "", 1)
        exit_code, output = self.probe(replacement)
        self.assert_gate_blocked(exit_code, output)
        self.assertIn("has no sentence saying no check observes it", output)


if __name__ == "__main__":
    unittest.main()

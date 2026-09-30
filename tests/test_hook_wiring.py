"""Prove each new hook section blocks a real commit in a disposable clone."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLOBAL = "harness/global/CLAUDE.md"
DETAIL = "harness/global/reference/doc-governance-detail.md"


class HookWiringTests(unittest.TestCase):
    def probe_violation(self, relative: str, text: str, tag: str) -> None:
        directory = Path(tempfile.mkdtemp(prefix="hook-wiring-"))
        self.addCleanup(shutil.rmtree, directory)
        fixture = directory / "fixture"
        fixture.write_text(text, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "scripts/hook_probe.py", "--replace", f"{relative}={fixture}"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        exits = re.findall(r"^HOOK-EXIT (\d+)$", output, re.MULTILINE)
        self.assertEqual(len(exits), 1, output)
        self.assertNotEqual(int(exits[0]), 0, output)
        tags = re.findall(r"^(always-loaded|todo|roles|doc-script-gate):", output, re.MULTILINE)
        self.assertEqual(tags, [tag], output)
        clones = re.findall(r"^HOOK-CLONE (.+)$", output, re.MULTILINE)
        self.assertEqual(len(clones), 1, output)
        self.assertTrue(Path(clones[0]).is_absolute(), output)
        self.assertFalse(Path(clones[0]).exists(), output)

    def test_always_loaded_blocks_commit(self) -> None:
        text = (ROOT / GLOBAL).read_text(encoding="utf-8")
        self.probe_violation(GLOBAL, text + "\n- A fixture without a decision pointer.\n", "always-loaded")

    def test_todo_blocks_commit(self) -> None:
        relative = "docs/TODO.jsonl"
        text = (ROOT / relative).read_text(encoding="utf-8")
        if text and not text.endswith("\n"):
            text += "\n"
        row = {"body": "Hook fixture", "p": "2", "done": "test -f README.md"}
        self.probe_violation(relative, text + json.dumps(row) + "\n", "todo")

    def test_roles_blocks_commit(self) -> None:
        text = (ROOT / GLOBAL).read_text(encoding="utf-8")
        # An existing, valid pointer lets this reach section 6 after section 4.
        pointer = re.search(r"d-ah-\d{8}-\d+", text)
        self.assertIsNotNone(pointer)
        text += f"\n- STATUS = fixture role ({pointer.group()})\n"
        self.probe_violation(GLOBAL, text, "roles")

    def test_doc_script_gate_blocks_commit(self) -> None:
        text = (ROOT / DETAIL).read_text(encoding="utf-8")
        lines = text.splitlines(keepends=True)
        removed = [line for line in lines if "scripts/check_always_loaded.py" in line]
        self.assertEqual(len(removed), 1)
        self.probe_violation(DETAIL, "".join(line for line in lines if line not in removed), "doc-script-gate")


if __name__ == "__main__":
    unittest.main()

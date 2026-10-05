"""shape_gate S1 and S5 against the skill shape this repository settled.

herdr-ops carries a `hooks:` frontmatter key (d-ah-20261003-095547) and
one-section reference files under reference/ops/ (settled 2026-10-03). The
old reading of S1 (exactly name + description) and S5 (reference/ one level
deep) reported 12 violations on it before and after any edit, so the
shape-guard hook decided nothing for that skill (f-ah-20261005-121312).
"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "skills/rika-chan/reference/shape_gate.py"
_spec = importlib.util.spec_from_file_location("shape_gate", GATE)
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


def rules(skill: Path) -> list[str]:
    return [f.rule for f in gate.check_skill(skill) if f.kind == "violation"]


class SettledShape(unittest.TestCase):
    def test_herdr_ops_has_no_s1_or_s5(self):
        got = rules(ROOT / "skills/herdr-ops")
        self.assertNotIn("S1", got)
        self.assertNotIn("S5", got)

    def _skill(self, root: Path, front: str, ref_file: str) -> Path:
        d = root / "s-kill"
        f = d / "reference" / ref_file
        f.parent.mkdir(parents=True)
        f.write_text("# r\n", encoding="utf-8")
        (d / "SKILL.md").write_text(f"---\nname: s-kill\ndescription: d\n{front}---\nBody\n",
                                    encoding="utf-8")
        return d

    def test_hooks_key_is_admitted_and_others_are_not(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertNotIn("S1", rules(self._skill(Path(td), "hooks: x\n", "r.md")))
        with tempfile.TemporaryDirectory() as td:
            self.assertIn("S1", rules(self._skill(Path(td), "version: 3\n", "r.md")))

    def test_one_subdirectory_is_admitted_two_are_not(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertNotIn("S5", rules(self._skill(Path(td), "", "ops/a.md")))
        with tempfile.TemporaryDirectory() as td:
            self.assertIn("S5", rules(self._skill(Path(td), "", "ops/deep/a.md")))


if __name__ == "__main__":
    unittest.main()

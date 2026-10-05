"""render-guard and shape-guard: the PostToolUse pair that fires on every write.

Both ran on this machine with no test at all until 2026-09-20, because neither
was named in hooks.toml and an undeclared hook is one no test goes looking for
(tests/test_hook_declaration_closure.py now refuses that state). They fire on
Edit and Write, which is the hottest path an agent has, so what matters most is
not what they report but what they leave alone: a guard that is noisy or that
raises on an unexpected payload taxes every edit in every session.

So the cases here are mostly the skip conditions, driven through the real entry
point with a real payload on stdin. The one reporting path that is exercised is
render-guard's stale branch, reached by pointing its RENDER at a stub that
fails, because reaching it for real would mean desynchronising the working tree
of a repository other sessions are writing to.
"""
from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
RENDER_GUARD = REPO / "harness" / "hooks" / "render_guard.py"
SHAPE_GUARD = REPO / "harness" / "hooks" / "shape_guard.py"


def run_guard(script: Path, payload) -> subprocess.CompletedProcess:
    """Drive a guard through its real entry point with stdin as the host gives it."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run(
        [sys.executable, str(script)],
        input=text,
        capture_output=True,
        text=True,
        timeout=60,
    )


def load_module(script: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, script)
    if spec is None or spec.loader is None:
        raise AssertionError(f"{script} is not importable as a module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GuardsAreQuietOnPayloadsTheyDoNotOwn(unittest.TestCase):
    """Neither guard blocks, and neither raises on a payload it cannot read."""

    def test_unreadable_stdin_is_not_an_error(self):
        for script in (RENDER_GUARD, SHAPE_GUARD):
            with self.subTest(guard=script.name):
                proc = run_guard(script, "not json at all")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stderr, "")

    def test_a_payload_with_no_file_path_is_skipped(self):
        for script in (RENDER_GUARD, SHAPE_GUARD):
            with self.subTest(guard=script.name):
                proc = run_guard(script, {"tool_input": {}})
                self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_a_write_outside_the_watched_tree_is_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            elsewhere = Path(td) / "notes.md"
            elsewhere.write_text("ordinary prose\n", encoding="utf-8")
            payload = {"tool_input": {"file_path": str(elsewhere)}}
            for script in (RENDER_GUARD, SHAPE_GUARD):
                with self.subTest(guard=script.name):
                    proc = run_guard(script, payload)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertEqual(proc.stderr, "")


class RenderGuardTest(unittest.TestCase):
    def test_it_watches_the_global_harness_and_nothing_else(self):
        module = load_module(RENDER_GUARD, "render_guard_under_test")
        self.assertEqual(module.WATCHED, REPO / "harness" / "global")
        self.assertEqual(module.RENDER, REPO / "scripts" / "render_harness.py")

    def test_a_write_under_harness_global_passes_while_the_render_matches(self):
        # The committed tree is expected to be in sync; if it is not, that is a
        # real finding and this assertion is the one that should say so.
        target = REPO / "harness" / "global" / "CLAUDE.md"
        self.assertTrue(target.is_file(), "harness/global/CLAUDE.md is missing")
        proc = run_guard(RENDER_GUARD, {"tool_input": {"file_path": str(target)}})
        self.assertEqual(
            proc.returncode,
            0,
            "the working tree's render is stale; run scripts/render_harness.py\n"
            + proc.stderr,
        )

    def test_a_stale_render_is_reported_and_never_blocks(self):
        module = load_module(RENDER_GUARD, "render_guard_stale")
        target = REPO / "harness" / "global" / "CLAUDE.md"
        payload = json.dumps({"tool_input": {"file_path": str(target)}})
        with tempfile.TemporaryDirectory() as td:
            stub = Path(td) / "always_stale.py"
            stub.write_text(
                "import sys\nprint('generated/AGENTS.md differs')\nsys.exit(1)\n",
                encoding="utf-8",
            )
            stderr = io.StringIO()
            with mock.patch.object(module, "RENDER", stub), \
                 mock.patch.object(sys, "stdin", io.StringIO(payload)), \
                 mock.patch.object(sys, "stderr", stderr):
                code = module.main()
        # Exit 2 is how PostToolUse puts the message in front of the model. The
        # write has already landed, so this reports and undoes nothing.
        self.assertEqual(code, 2)
        self.assertIn("render_harness.py", stderr.getvalue())

    def test_a_render_that_cannot_run_is_not_reported_as_in_sync(self):
        module = load_module(RENDER_GUARD, "render_guard_broken")
        target = REPO / "harness" / "global" / "CLAUDE.md"
        payload = json.dumps({"tool_input": {"file_path": str(target)}})
        stderr = io.StringIO()
        with mock.patch.object(module.subprocess, "run", side_effect=OSError("boom")), \
             mock.patch.object(sys, "stdin", io.StringIO(payload)), \
             mock.patch.object(sys, "stderr", stderr):
            code = module.main()
        self.assertEqual(code, 2)
        self.assertIn("unverified", stderr.getvalue())


class ShapeGuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_module(SHAPE_GUARD, "shape_guard_under_test")

    def test_containing_skill_finds_the_owning_directory(self):
        anchor = REPO / "skills" / "leak-check"
        self.assertTrue((anchor / "SKILL.md").is_file(), "leak-check moved")
        found = self.module.containing_skill(anchor / "reference" / "operating-notes.md")
        self.assertEqual(found, anchor)

    def test_containing_skill_is_none_outside_any_skill(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertIsNone(self.module.containing_skill(Path(td) / "a" / "b.md"))

    def test_a_file_that_is_neither_skill_md_nor_reference_is_skipped(self):
        target = REPO / "scripts" / "render_harness.py"
        proc = run_guard(SHAPE_GUARD, {"tool_input": {"file_path": str(target)}})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")

    def test_tree_rules_are_named_rather_than_inferred(self):
        # S5/S6 are whole-tree rules, reported by directory rather than anchored
        # on one file. Pinned so a rename in the detector table shows up here.
        self.assertEqual(self.module.TREE_RULES, frozenset({"S5", "S6"}))


if __name__ == "__main__":
    unittest.main()

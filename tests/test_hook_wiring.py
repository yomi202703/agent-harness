"""Prove each new hook section blocks a real commit in a disposable clone."""

from __future__ import annotations

import json
import os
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


class GlobalDispatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="global-hook-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.dispatcher = ROOT / "scripts/git-hooks-global/pre-commit"
        self.git("init", "-q")
        self.git("config", "core.hooksPath", str(self.dispatcher.parent))
        self.git("config", "user.name", "Hook Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        (self.repo / ".gitignore").write_text("/*\n!.gitignore\n!AGENTS.md\n!docs/\n!scripts/\n")
        self.git("add", "--", ".gitignore")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=self.repo,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def commit(self, *, env=None):
        result = subprocess.run(["git", "commit", "--allow-empty", "-m", "hook fixture"],
                                cwd=self.repo, capture_output=True, text=True, env=env)
        output = result.stdout + result.stderr
        (self.base / "commit-output.txt").write_text(output)
        return result.returncode, (self.base / "commit-output.txt").read_text()

    def governance(self):
        from tests.test_docops_check_repo import ledger
        unit_id = ledger(self.repo)
        (self.repo / "AGENTS.md").write_text("- A fixture fact without a pointer.\n")
        paths = ["AGENTS.md", f"docs/decisions/units/{unit_id}.md"]
        self.git("add", "--", *paths)
        return unit_id

    def test_pointerless_commit_blocks_then_fixed_commit_passes(self):
        unit_id = self.governance()
        code, output = self.commit()
        self.assertNotEqual(code, 0, output)
        self.assertIn(f"{self.repo}/AGENTS.md:", output)
        self.assertIn("has 0 decision unit pointers", output)
        (self.repo / "AGENTS.md").write_text(f"- A fixture fact ({unit_id})\n")
        self.git("add", "--", "AGENTS.md")
        code, output = self.commit()
        self.assertEqual(code, 0, output)

    def test_no_opt_in_is_silent(self):
        code, output = self.commit()
        self.assertEqual(code, 0, output)
        self.assertNotIn("docops", output)
        self.assertNotIn(str(self.repo), output)

    def test_evaluation_error_blocks(self):
        self.governance()
        (self.repo / "AGENTS.md").write_bytes(b"\xff")
        self.git("add", "--", "AGENTS.md")
        code, output = self.commit()
        self.assertNotEqual(code, 0, output)
        self.assertIn("check could not be evaluated (exit 2)", output)

    def test_missing_checker_fails_closed_only_for_opt_in(self):
        hooks = self.base / "install/scripts/git-hooks-global"
        hooks.mkdir(parents=True)
        shutil.copy2(self.dispatcher, hooks / "pre-commit")
        self.git("config", "core.hooksPath", str(hooks))
        leak = self.repo / "skills/leak-check/hooks/pre-commit"
        leak.parent.mkdir(parents=True)
        leak.write_text("#!/bin/sh\nexit 0\n")
        env = dict(os.environ, HOME=str(self.base / "empty-home"))
        (self.repo / "docs").mkdir()
        (self.repo / "docs/TODO.jsonl").write_text("")
        code, output = self.commit(env=env)
        self.assertNotEqual(code, 0, output)
        self.assertIn("check_repo.py not found", output)
        (self.repo / "docs/TODO.jsonl").unlink()
        code, output = self.commit(env=env)
        self.assertEqual(code, 0, output)
        self.assertNotIn("docops", output)

    def hooks(self, tracked_exit=0):
        tracked = self.repo / "scripts/git-hooks/pre-commit"
        tracked.parent.mkdir(parents=True)
        tracked.write_text(f'#!/bin/sh\necho "TRACKED:$*"\nexit {tracked_exit}\n')
        tracked.chmod(0o755)
        local = self.repo / ".git/hooks/pre-commit"
        local.write_text('#!/bin/sh\necho "LOCAL:$*"\nexit 0\n')
        local.chmod(0o755)
        return local

    def test_chain_order_and_arguments(self):
        self.hooks()
        result = subprocess.run([str(self.dispatcher), "fixture-arg"], cwd=self.repo,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["TRACKED:fixture-arg", "LOCAL:fixture-arg"])
        code, output = self.commit()
        self.assertEqual(code, 0, output)
        self.assertLess(output.index("TRACKED:"), output.index("LOCAL:"))

    def test_tracked_failure_stops_local_hook(self):
        self.hooks(tracked_exit=7)
        code, output = self.commit()
        self.assertNotEqual(code, 0, output)
        self.assertIn("TRACKED:", output)
        self.assertNotIn("LOCAL:", output)

    def test_last_candidate_and_untracked_only(self):
        local = self.hooks()
        local.unlink()
        code, output = self.commit()
        self.assertEqual(code, 0, output)
        self.assertIn("TRACKED:", output)
        (self.repo / "scripts/git-hooks/pre-commit").unlink()
        local.write_text("#!/bin/sh\necho LOCAL-ONLY\n")
        local.chmod(0o755)
        code, output = self.commit()
        self.assertEqual(code, 0, output)
        self.assertIn("LOCAL-ONLY", output)


if __name__ == "__main__":
    unittest.main()

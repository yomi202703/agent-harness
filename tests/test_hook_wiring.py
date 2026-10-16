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
sys.path.insert(0, str(ROOT / "scripts"))
import governance_docs

GLOBAL = str(governance_docs.ALWAYS_LOADED)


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


def doc_holding(needle: str) -> str:
    """The one governance document containing `needle`.

    Named rather than hard-coded so that splitting the layer again moves this
    test with it: before the 2026-10-01 split both needles below lived in
    `doc-governance-detail.md`, and they now live in two different role files.
    """
    holders = [
        relative for relative in governance_docs.GOVERNANCE_DOCS
        if needle in (governance_docs.ROOT / relative).read_text(encoding="utf-8")
    ]
    assert len(holders) == 1, f"{needle!r} is in {len(holders)} documents"
    return str(holders[0])


class HookWiringTests(unittest.TestCase):
    def probe_violation(self, relative: str, text: str, tag: str) -> None:
        directory = Path(tempfile.mkdtemp(prefix="hook-wiring-"))
        self.addCleanup(shutil.rmtree, directory)
        fixture = directory / "fixture"
        fixture.write_text(text, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "scripts/hook_probe.py", "--replace", f"{relative}={fixture}",
             *stage_arguments(relative)],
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
        """Reinstating a scripted rule as prose is what this gate blocks.

        Until d-ah-20261001-223631 this test deleted the enforcer's name from the
        document holding it, because an enforcer named nowhere was a violation.
        That requirement is gone -- zero prose mentions is the state the gate
        exists to make reachable -- so the probe now does the thing the gate is
        actually for, and writes one of ``check_always_loaded.py``'s own numbers
        back into prose.
        """
        text = (ROOT / GLOBAL).read_text(encoding="utf-8")
        self.probe_violation(
            GLOBAL,
        # The pointer is there so the line clears check_always_loaded's
        # block rule (d-ah-20261001-231540) and the probe reaches the gate
        # it is testing; without it the first check fires instead.
            text + "\nThe always-loaded file must not exceed 32768 bytes (d-ah-20261001-214241).\n",
            "doc-script-gate",
        )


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
        from tests.test_governance_gate import ledger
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

    def test_a_relocated_ledger_still_opts_the_repository_in(self):
        """The gate named `docs/decisions` alone until 2026-10-02.

        `report/decisions` is in check_repo.py's LEDGER_DIRS and has its own
        test there, so the one name the gate omitted was a name the system
        already knew. A ledger moved there passed every commit at exit 0 while
        the checker, run by hand on the same tree, reported the violation.

        Measured after the fact: MSprimary held its ledger there from 2026-09-06
        to 2026-10-01 with no `docs/` directory, so both halves of the gate were
        false and this branch never ran on it for 25 days.
        """
        from tests.test_governance_gate import ledger
        unit_id = ledger(self.repo, "report/decisions")
        shutil.rmtree(self.repo / "report/decisions/relations")
        self.git("add", "-f", "--", f"report/decisions/units/{unit_id}.md")
        code, output = self.commit()
        self.assertNotEqual(code, 0, output)
        self.assertIn("report/decisions", output)

    def test_the_gate_names_every_ledger_directory_the_checker_knows(self):
        """The shell gate repeats LEDGER_DIRS on purpose; drift is the defect.

        A gate that shelled out to python to learn the list would pay the
        interpreter startup it exists to avoid, so the duplication stays and this
        test is what decides it. Adding a name to LEDGER_DIRS and not to the gate
        makes that layout silently unchecked, which is the bug this pair replaced.
        """
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import governance_gate as check_repo
        finally:
            sys.path.pop(0)
        gate = self.dispatcher.read_text(encoding="utf-8")
        for name in check_repo.LEDGER_DIRS:
            with self.subTest(name=name):
                self.assertIn(f'[ -d "$top/{name}" ]', gate)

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
        self.assertIn("governance_gate.py not found", output)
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

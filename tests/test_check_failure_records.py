"""Tests for the failure record validator and the `failure` kind of new_decision.py."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_failure_records as checker  # noqa: E402  # pyright: ignore[reportMissingImports]

GOOD = """# {id}

- id: {id}
- premise: `codex exec resume` runs in the cwd the session was opened in.
- source: UNKNOWN
- broke: remeasure.py wrote ok.txt into the launching directory.
- decision: d-ah-20260930-134221
- provenance: date=2026-10-05; actor=t; model=t; observed=2026-10-03; git=abc1234
"""


def write(directory: Path, record_id: str, text: str | None = None) -> Path:
    path = directory / f"{record_id}.md"
    path.write_text((text or GOOD).format(id=record_id), encoding="utf-8")
    return path


class FormTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "docs" / "failures"
        self.dir.mkdir(parents=True)

    def issues(self):
        issues, _ = checker.validate_dir(self.dir, staged_only=False)
        return [issue.message for issue in issues]

    def test_good_record_passes_and_is_counted(self) -> None:
        write(self.dir, "f-ah-20261005-012844")
        issues, count = checker.validate_dir(self.dir, staged_only=False)
        self.assertEqual(issues, [])
        self.assertEqual(count, 1)

    def test_empty_directory_cannot_report_a_pass(self) -> None:
        self.assertTrue(any("holds no record" in m for m in self.issues()))

    def test_premise_cannot_be_unknown(self) -> None:
        write(self.dir, "f-ah-20261005-000001", GOOD.replace(
            "- premise: `codex exec resume` runs in the cwd the session was opened in.",
            "- premise: UNKNOWN"))
        self.assertTrue(any("'premise' cannot be UNKNOWN" in m for m in self.issues()))

    def test_cause_and_fix_are_refused(self) -> None:
        write(self.dir, "f-ah-20261005-000001", GOOD + "- fix: resolve cwd\n- cause: codex\n")
        messages = self.issues()
        self.assertTrue(any("'cause' is not part" in m for m in messages))
        self.assertTrue(any("'fix' is not part" in m for m in messages))

    def test_decision_takes_a_unit_id_unknown_or_none_only(self) -> None:
        write(self.dir, "f-ah-20261005-000001", GOOD.replace("d-ah-20260930-134221", "none"))
        self.assertTrue(any("decision 'none' is neither" in m for m in self.issues()))
        write(self.dir, "f-ah-20261005-000002", GOOD.replace("d-ah-20260930-134221", "NONE"))
        self.assertFalse(any("f-ah-20261005-000002" in m for m in self.issues()))

    def test_tool_captured_provenance_keys_are_required(self) -> None:
        write(self.dir, "f-ah-20261005-000001", GOOD.replace("; observed=2026-10-03; git=abc1234", ""))
        messages = self.issues()
        self.assertTrue(any("missing 'observed='" in m for m in messages))
        self.assertTrue(any("missing 'git='" in m for m in messages))

    def test_id_must_match_stem_and_namespace(self) -> None:
        path = self.dir / "f-ah-20261005-000001.md"
        path.write_text(GOOD.format(id="f-ah-20261005-000002"), encoding="utf-8")
        self.assertTrue(any("does not match id" in m for m in self.issues()))
        write(self.dir, "d-ah-20261005-000003")
        self.assertTrue(any("outside the pattern" in m for m in self.issues()))

    def test_log_events_are_checked(self) -> None:
        write(self.dir, "f-ah-20261005-012844")
        base = dict(repo="/r", id="f-ah-20261005-012844", at="t", sha256="s", scanner="v", denylist="d")
        good = [
            dict(base, state="collected", fields=dict(premise="p", source="s", broke="b", decision="UNKNOWN", provenance="x")),
            dict(base, state="withheld", fingerprint=["[EMAIL] f:2 ja***@x"]),
            dict(base, state="reviewed", became="check=scripts/x.py"),
            dict(base, state="rejected", reason="a fix in epistemic language"),
        ]
        bad = [
            dict(base, state="lost"),
            dict(base, state="reviewed", became="lesson: be careful"),
            dict(base, state="collected", fields=dict(premise="p")),
            dict(base, state="withheld", fingerprint=[], text="the record"),
        ]
        log = self.dir / checker.LOG_NAME
        log.write_text("".join(json.dumps(e) + "\n" for e in good), encoding="utf-8")
        self.assertEqual(self.issues(), [])
        log.write_text("".join(json.dumps(e) + "\n" for e in good + bad), encoding="utf-8")
        messages = self.issues()
        self.assertTrue(any("state 'lost'" in m for m in messages))
        self.assertTrue(any("became 'lesson: be careful'" in m for m in messages))
        self.assertTrue(any("'fields' must hold exactly" in m for m in messages))
        self.assertTrue(any("must not carry the record text" in m for m in messages))

    def test_main_passes_a_repository_without_the_directory(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            out = io.StringIO()
            with redirect_stdout(out):
                code = checker.main(["--root", other])
        self.assertEqual(code, 0)
        self.assertIn("FAILURES-OK 0", out.getvalue())

    def test_main_reports_the_directory_by_dir(self) -> None:
        write(self.dir, "f-ah-20261005-012844")
        out = io.StringIO()
        with redirect_stdout(out):
            code = checker.main(["--dir", str(self.dir), "--no-staged-only"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), "FAILURES-OK 1")


def git(root: Path, *args: str) -> str:
    return subprocess.run(("git", "-C", str(root), *args), capture_output=True, text=True, check=True).stdout


class AppendOnlyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        git(self.root, "init", "-q")
        git(self.root, "config", "user.email", "t@example.com")
        git(self.root, "config", "user.name", "t")
        self.dir = self.root / "docs" / "failures"
        self.dir.mkdir(parents=True)
        self.record = write(self.dir, "f-ah-20261005-012844")
        self.log = self.dir / checker.LOG_NAME
        self.log.write_text('{"a": 1}\n', encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--no-verify", "-m", "one")

    def test_staged_rewrite_of_a_record_is_refused(self) -> None:
        self.record.write_text(self.record.read_text().replace("UNKNOWN", "NONE"), encoding="utf-8")
        git(self.root, "add", "-A")
        issues = checker.staged_rewrites(self.dir)
        self.assertTrue(any("rewrites a committed failure record" in i.message for i in issues))

    def test_staged_log_must_extend_the_committed_one(self) -> None:
        self.log.write_text('{"a": 1}\n{"b": 2}\n', encoding="utf-8")
        git(self.root, "add", "-A")
        self.assertEqual(checker.staged_rewrites(self.dir), [])
        self.log.write_text('{"b": 2}\n', encoding="utf-8")
        git(self.root, "add", "-A")
        issues = checker.staged_rewrites(self.dir)
        self.assertTrue(any("does not extend the committed one" in i.message for i in issues))


    def test_a_linked_worktree_hook_sees_only_its_own_records(self) -> None:
        # In a linked worktree git hands hooks GIT_DIR and no GIT_WORK_TREE, so
        # `git -C docs/failures` took that directory as the top level and a
        # staged WINDOWS.md at the root read as a rewritten failure record.
        tree = self.root / "lane"
        git(self.root, "worktree", "add", "-q", str(tree))
        notes = tree / "WINDOWS.md"
        notes.write_text("one\n", encoding="utf-8")
        git(tree, "add", "WINDOWS.md")
        git(tree, "commit", "-q", "--no-verify", "-m", "notes")
        notes.write_text("two\n", encoding="utf-8")
        git(tree, "add", "WINDOWS.md")
        gitdir = git(tree, "rev-parse", "--absolute-git-dir").strip()
        lane_dir = tree / "docs" / "failures"
        with mock.patch.dict(os.environ, {"GIT_DIR": gitdir,
                                          "GIT_INDEX_FILE": gitdir + "/index"}):
            self.assertEqual(checker.staged_rewrites(lane_dir), [])
            record = lane_dir / "f-ah-20261005-012844.md"
            record.write_text(record.read_text().replace("UNKNOWN", "NONE"), encoding="utf-8")
            git(tree, "add", "-A")
            issues = checker.staged_rewrites(lane_dir)
        self.assertTrue(any("rewrites a committed failure record" in i.message for i in issues))

class NewDecisionFailureTests(unittest.TestCase):
    """`new_decision.py failure` files beside the ledger with the captured keys."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        git(self.root, "init", "-q")
        git(self.root, "config", "user.email", "t@example.com")
        git(self.root, "config", "user.name", "t")
        units = self.root / "docs" / "decisions" / "units"
        units.mkdir(parents=True)
        (self.root / "docs" / "decisions" / "relations").mkdir()
        (units / "d-ms-20261001-000001.md").write_text("# d-ms-20261001-000001\n\n- id: d-ms-20261001-000001\n", encoding="utf-8")
        (self.root / "README.md").write_text("x\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--no-verify", "-m", "one")

    def run_tool(self, body: str, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "new_decision.py"), "failure", *extra],
            input=body, capture_output=True, text=True, cwd=self.root, check=False)

    def test_files_in_the_ledgers_namespace_with_observed_git_and_run(self) -> None:
        body = ("- premise: p\n- source: UNKNOWN\n- broke: b\n- decision: UNKNOWN\n"
                "- provenance: date=2026-10-05; actor=t; model=t\n")
        done = self.run_tool(body, "--observed", "2026-10-03", "--run", "suite 7")
        self.assertEqual(done.returncode, 0, done.stderr)
        path = Path(done.stdout.strip())
        self.assertEqual(path.parent.resolve(), (self.root / "docs" / "failures").resolve())
        self.assertTrue(path.name.startswith("f-ms-"), path.name)
        text = path.read_text(encoding="utf-8")
        self.assertIn("observed=2026-10-03", text)
        self.assertIn("run=suite 7", text)
        head = git(self.root, "rev-parse", "--short", "HEAD").strip()
        self.assertIn(f"git={head}", text)
        issues, count = checker.validate_dir(path.parent, staged_only=False)
        self.assertEqual((issues, count), ([], 1))

    def test_a_body_with_a_fix_field_takes_no_id(self) -> None:
        body = ("- premise: p\n- source: UNKNOWN\n- broke: b\n- decision: UNKNOWN\n- fix: f\n"
                "- provenance: date=2026-10-05; actor=t; model=t\n")
        done = self.run_tool(body)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("'fix' is not part", done.stderr)
        self.assertFalse((self.root / "docs" / "failures").exists() and any((self.root / "docs" / "failures").glob("*.md")))


if __name__ == "__main__":
    unittest.main()

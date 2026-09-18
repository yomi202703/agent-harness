#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(SCRIPTS))

import frame_doubt  # noqa: E402
import slots  # noqa: E402


class SlotEnv(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.state_root = root / "state"
        self.cwd = root / "tree"
        self.cwd.mkdir()
        self._env = mock.patch.dict(
            os.environ, {"GRILL_STATE_ROOT": str(self.state_root)})
        self._env.start()
        self._old_cwd = os.getcwd()
        os.chdir(self.cwd)

    def tearDown(self) -> None:
        os.chdir(self._old_cwd)
        self._env.stop()
        self._tmp.cleanup()

    def run_slots(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = slots.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def run_fd(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = frame_doubt.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def write_result(self, findings: list[dict], name: str = "seat.json") -> str:
        path = Path(self._tmp.name) / name
        row = {
            "seat": "coldread#0",
            "runtime": "grok",
            "permission": "read",
            "ok": True,
            "error": None,
            "payload": {"findings": findings},
            "path": str(path),
            "written": True,
        }
        path.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
        return str(path)

    def finding(self, kind: str, value: str) -> dict:
        return {
            "assertion": None,
            "significance": value,
            "kind": kind,
            "confidence": 3,
        }


class BriefTests(SlotEnv):
    SAID = "工程は製品の業務の流れ。受領資料だけから逆算する。"
    PATHS = "skills/grill/SKILL.md,docs/STATUS.md"

    def open_with_said(self) -> None:
        self.assertEqual(self.run_slots("open")[0], 0)
        self.assertEqual(self.run_slots("said", self.SAID)[0], 0)

    def test_brief_includes_said_text_and_paths(self) -> None:
        self.open_with_said()
        code, out, err = self.run_fd("brief", "--paths", self.PATHS)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[0], "seat: coldread")
        self.assertIn(self.SAID, out)
        self.assertIn("skills/grill/SKILL.md", out)
        self.assertIn("docs/STATUS.md", out)
        self.assertIn('"findings"', out)
        self.assertIn("`assertion` is required and may be `null`", out)

    def test_brief_excludes_slot_values(self) -> None:
        self.open_with_said()
        marker = "PINNED_OUTCOME_VALUE_XYZ"
        qtext = "LEDGER_QUESTION_UNIQUE_XYZ"
        self.assertEqual(
            self.run_slots("set", "outcome", f"{marker} 例: first row")[0], 0)
        self.assertEqual(
            self.run_slots("q", "add", "outcome", qtext)[0], 0)
        out_path = Path(self._tmp.name) / "brief.txt"
        code, out, err = self.run_fd(
            "brief", "--paths", self.PATHS, "--out", str(out_path))
        self.assertEqual(code, 0, err)
        self.assertNotIn(marker, out)
        self.assertNotIn(qtext, out)
        self.assertNotIn("filled:", out)
        self.assertEqual(out_path.read_text(encoding="utf-8"), out)

    def test_brief_exits_1_without_said(self) -> None:
        self.assertEqual(self.run_slots("open")[0], 0)
        code, out, err = self.run_fd("brief", "--paths", "a.py")
        self.assertEqual(code, 1)
        self.assertIn("no said entry", err)
        self.assertEqual(out, "")

    def test_brief_exits_1_without_live_table(self) -> None:
        code, _, err = self.run_fd("brief", "--paths", "a.py")
        self.assertEqual(code, 1)
        self.assertIn("no live slot table", err)


class DiffTests(SlotEnv):
    def fill(self, outcome: str, **others: str) -> None:
        self.assertEqual(self.run_slots("open")[0], 0)
        self.assertEqual(
            self.run_slots("said", "owner named notes.md and extra.md")[0], 0)
        values = {
            "outcome": outcome,
            "constraint": "from received material only",
            "out_of_scope": "copying the schedule",
            "done_criteria": "owner says the first row is right 例: first row",
        }
        values.update(others)
        for name, value in values.items():
            code, out, err = self.run_slots("set", name, value)
            self.assertEqual(code, 0, out + err)

    def all_findings(self, **values: str) -> list[dict]:
        merged = {
            "outcome": values.get("outcome", "a surface 例: first row"),
            "constraint": values.get(
                "constraint", "from received material only"),
            "out_of_scope": values.get(
                "out_of_scope", "copying the schedule"),
            "done_criteria": values.get(
                "done_criteria",
                "owner says the first row is right 例: first row"),
        }
        return [self.finding(k, v) for k, v in merged.items()]

    def test_diff_exit_1_on_live_only_proper_noun(self) -> None:
        self.fill("a surface from notes.md 例: first row")
        path = self.write_result(self.all_findings(
            outcome="a surface from the source 例: first row"))
        code, out, err = self.run_fd("diff", path)
        self.assertEqual(code, 1, out + err)
        self.assertIn("outcome: live-only 「notes.md」", out)
        self.assertNotIn("frame-doubt: no live-only names", out)

    def test_diff_exit_0_when_names_match(self) -> None:
        self.fill("a surface from notes.md 例: first row")
        path = self.write_result(self.all_findings(
            outcome="a surface from notes.md 例: first row"))
        code, out, err = self.run_fd("diff", path)
        self.assertEqual(code, 0, out + err)
        self.assertTrue(out.splitlines()[-1].endswith(
            "frame-doubt: no live-only names"))
        self.assertIn("outcome: live-only 「」 seat-only 「」", out)

    def test_diff_exit_1_when_a_slot_is_missing(self) -> None:
        self.fill("a surface 例: first row")
        findings = [f for f in self.all_findings() if f["kind"] != "constraint"]
        path = self.write_result(findings)
        code, out, err = self.run_fd("diff", path)
        self.assertEqual(code, 1, out + err)
        self.assertIn("constraint: missing from seat", out)

    def test_diff_lists_readings_taken(self) -> None:
        self.fill("a surface 例: first row")
        slots.record_readings(
            slots.state_path(str(self.cwd)), "outcome",
            [{"reading": "資料が背骨", "instance": "予定表の行を工程の行にする"},
             {"reading": "逆算して再構成", "instance": "業務フローの行を起こす"}],
            1)
        path = self.write_result(self.all_findings())
        code, out, err = self.run_fd("diff", path)
        self.assertEqual(code, 0, out + err)
        self.assertIn("readings taken [outcome]: 資料が背骨(said#1)", out)
        self.assertNotIn("逆算して再構成", out)
        self.assertTrue(out.splitlines()[-1].endswith(
            "frame-doubt: no live-only names"))

    def test_seat_only_name_printed_but_exit_0(self) -> None:
        self.fill("a surface 例: first row")
        path = self.write_result(self.all_findings(
            outcome="a surface extra.md 例: first row"))
        code, out, err = self.run_fd("diff", path)
        self.assertEqual(code, 0, out + err)
        self.assertIn("seat-only 「extra.md」", out)
        self.assertTrue(out.splitlines()[-1].endswith(
            "frame-doubt: no live-only names"))


if __name__ == "__main__":
    unittest.main()

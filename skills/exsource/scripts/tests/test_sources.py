#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

import sys

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import brief  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SOURCES_PATH = ROOT / "reference" / "sources.json"
PLACEHOLDER_RE = re.compile(r"\{([a-z_]+)\}")
DATE_PLACEHOLDERS = set(brief.DATE_PLACEHOLDERS)
DATE_KEYS = {"operator", "result-field", "note"}


class SourcesDateTests(unittest.TestCase):
    def test_date_shape_and_placeholders(self) -> None:
        rows = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 22)
        for row in rows:
            sid = row["id"]
            status = row.get("status")
            date = row.get("date")
            if status in ("active", "partner"):
                self.assertIsInstance(date, dict, sid)
                self.assertEqual(set(date.keys()), DATE_KEYS, sid)
                operator = date["operator"]
                result_field = date["result-field"]
                self.assertTrue(operator is None or isinstance(operator, str), sid)
                self.assertTrue(
                    result_field is None or isinstance(result_field, str), sid
                )
                self.assertIsInstance(date["note"], str, sid)
                self.assertTrue(date["note"], sid)
                if isinstance(operator, str):
                    for name in PLACEHOLDER_RE.findall(operator):
                        self.assertIn(
                            name,
                            DATE_PLACEHOLDERS,
                            f"{sid} unknown placeholder {{{name}}}",
                        )
            elif status == "stub":
                self.assertIsNone(date, sid)
            else:
                self.fail(f"{sid} unexpected status {status!r}")


if __name__ == "__main__":
    unittest.main()

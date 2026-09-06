#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0, str(SCRIPTS))

import brief  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = brief.main(argv)
    return code, out.getvalue(), err.getvalue()


class RenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_literature_fills_slots(self) -> None:
        out = self.dir / "literature.md"
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "literature",
                "--question",
                "who shipped silhouette lighting",
                "--focus",
                "horror creature pipeline",
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        self.assertIn("literature", text)
        self.assertIn("Do not invent JSTOR", text)
        self.assertIn("who shipped silhouette lighting", text)
        self.assertIn("horror creature pipeline", text)
        self.assertIn("arxiv API", text)
        self.assertIn("en", text)
        self.assertIn("who is the master in this class for this topic and what did they actually ship", text)
        self.assertIn("List every tool you can call, whether or not you used it.", text)
        self.assertIn("Do not pass other classes' results", text)
        self.assertEqual(text.count("OUTPUT CONTRACT"), 1)
        self.assertIn('"source"', text)
        self.assertIn('"tools_count"', text)
        self.assertNotIn("**", text)
        self.assertFalse(out.with_name(out.name + ".tmp").exists())

    def test_stub_exits_3(self) -> None:
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "forums",
                "--question",
                "q",
                "--out",
                str(self.dir / "x.md"),
            ]
        )
        self.assertEqual(code, 3)
        self.assertIn("STUB", err)
        self.assertFalse((self.dir / "x.md").exists())

    def test_partner_requires_pointers(self) -> None:
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "community-x-chase",
                "--question",
                "q",
                "--out",
                str(self.dir / "x.md"),
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("POINTERS-REQUIRED", err)

    def test_partner_renders_pointers_and_fixed_template(self) -> None:
        pointers = self.dir / "pointers.json"
        pointers.write_text(
            json.dumps(
                [
                    {
                        "url": "https://github.com/ex/repo",
                        "from-post": "https://x.com/a/status/1",
                        "why": "named repo",
                    }
                ]
            ),
            encoding="utf-8",
        )
        out = self.dir / "chase.md"
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "community-x-chase",
                "--question",
                "q",
                "--pointers",
                str(pointers),
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        self.assertIn("https://github.com/ex/repo", text)
        self.assertIn("https://x.com/a/status/1", text)
        self.assertIn("do not search X again", text)
        self.assertIn("en", text)

    def test_empty_langs_become_en(self) -> None:
        out = self.dir / "shelf.md"
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "shelf",
                "--question",
                "q",
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("en", out.read_text(encoding="utf-8"))

    def test_queries_append_after_template(self) -> None:
        queries = self.dir / "queries.json"
        queries.write_text(
            json.dumps(
                {"queries": [{"text": "silhouette lighting", "lang": "en"}]}
            ),
            encoding="utf-8",
        )
        out = self.dir / "lit.md"
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "literature",
                "--question",
                "q",
                "--queries",
                str(queries),
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        template = "arxiv API search_query=all:<terms> via web_fetch + vendor-docs via web_search"
        self.assertLess(text.find(template), text.find("silhouette lighting (en)"))

    def test_unknown_source(self) -> None:
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "no-such-source",
                "--question",
                "q",
                "--out",
                str(self.dir / "x.md"),
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("SOURCE-UNKNOWN", err)

    def test_dev_null_skips_write(self) -> None:
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "literature",
                "--question",
                "q",
                "--out",
                "/dev/null",
            ]
        )
        self.assertEqual(code, 0, err)


if __name__ == "__main__":
    unittest.main()


class CredentialsTests(unittest.TestCase):
    def test_names_listed_values_absent(self) -> None:
        foo = "x" * 16
        bar = "y" * 16
        env = {"PATH": "/nonexistent", "HOME": "/tmp"}
        env["FOO_API_KEY"] = foo
        env["BAR_TOKEN"] = bar
        with patch.dict(os.environ, env, clear=True):
            names = brief.credential_names()
            text = brief.format_credentials()
        self.assertEqual(names, ["BAR_TOKEN", "FOO_API_KEY"])
        self.assertIn("BAR_TOKEN, FOO_API_KEY", text)
        self.assertNotIn(foo, text)
        self.assertNotIn(bar, text)

    def test_none_when_empty(self) -> None:
        with patch.dict(os.environ, {"PATH": "/nonexistent", "HOME": "/tmp"}, clear=True):
            self.assertEqual(brief.format_credentials(), "none")

    def test_template_has_slot(self) -> None:
        self.assertIn("{{credentials}}", brief.TEMPLATE_PATH.read_text(encoding="utf-8"))

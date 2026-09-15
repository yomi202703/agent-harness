#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
import datetime as dt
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

    def test_primary_source_section_before_withhold(self) -> None:
        out = self.dir / "literature.md"
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "literature",
                "--question",
                "q",
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        self.assertIn("## Primary source", text)
        self.assertLess(text.find("## Primary source"), text.find("## Withhold"))
        self.assertIn("Never write the document's own URL into `terminal-url`.", text)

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

    def test_web_chase_requires_pointers(self) -> None:
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "web-chase",
                "--question",
                "q",
                "--out",
                str(self.dir / "x.md"),
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("POINTERS-REQUIRED", err)

    def test_web_chase_renders_with_pointers(self) -> None:
        pointers = self.dir / "pointers.json"
        pointers.write_text(
            json.dumps(
                [
                    {
                        "url": "https://github.com/ex/repo",
                        "from-post": "https://huggingface.co/ex/model",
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
                "web-chase",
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
        self.assertIn("do not re-run the originating search", text)
        self.assertIn("## Primary source", text)
        self.assertLess(text.find("## Primary source"), text.find("## Withhold"))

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

    def test_template_has_date_window_slot(self) -> None:
        text = brief.TEMPLATE_PATH.read_text(encoding="utf-8")
        self.assertIn("{{date_window}}", text)
        self.assertLess(text.find("{{focus}}"), text.find("{{date_window}}"))
        self.assertLess(text.find("{{date_window}}"), text.find("{{langs}}"))


class DateWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.now = dt.datetime(2026, 9, 9, 12, 0, 0, tzinfo=dt.timezone.utc)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_window_map_unix_and_csdn_tm(self) -> None:
        values = brief.window_map("2026-04-01", self.now)
        since_unix = int(
            dt.datetime(2026, 4, 1, tzinfo=dt.timezone.utc).timestamp()
        )
        self.assertEqual(values["since_unix"], since_unix)
        self.assertEqual(values["since_arxiv"], "202604010000")
        self.assertEqual(values["today_arxiv"], "202609092359")
        self.assertEqual(values["days"], 161)
        self.assertEqual(values["csdn_tm"], 0)
        self.assertEqual(values["juejin_search_type"], 0)
        self.assertEqual(brief.window_map("2026-09-08", self.now)["csdn_tm"], 1)
        self.assertEqual(brief.window_map("2026-09-02", self.now)["csdn_tm"], 7)
        self.assertEqual(brief.window_map("2026-08-10", self.now)["csdn_tm"], 30)
        self.assertEqual(brief.window_map("2026-08-10", self.now)["juejin_search_type"], 3)

    def test_render_since_operator_row(self) -> None:
        out = self.dir / "csdn.md"
        with patch.object(brief, "utc_now", return_value=self.now):
            code, _stdout, err = _run(
                [
                    "render",
                    "--source",
                    "chinese-csdn",
                    "--question",
                    "q",
                    "--since",
                    "2026-04-01",
                    "--out",
                    str(out),
                ]
            )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        self.assertIn("## Date window", text)
        self.assertIn("since 2026-04-01: &tm=0", text)
        since_unix = str(
            int(dt.datetime(2026, 4, 1, tzinfo=dt.timezone.utc).timestamp())
        )
        # video-bilibili is a stub since d-ah-20260915-010; its operator is the
        # only one carrying {since_unix}/{now_unix}, so cover the placeholders
        # on a synthetic row instead of rendering the retired source.
        bili_row = {
            "date": {
                "operator": "&order=pubdate&pubtime_begin_s={since_unix}&pubtime_end_s={now_unix}",
                "result-field": "pubdate",
                "note": "synthetic",
            }
        }
        bili_text = brief.format_date_window(bili_row, "2026-04-01", self.now)
        self.assertIn(f"pubtime_begin_s={since_unix}", bili_text)
        self.assertIn(f"pubtime_end_s={int(self.now.timestamp())}", bili_text)
        self.assertIn("result-field: pubdate", bili_text)
        self.assertIn(
            'Return no document whose publish date is before 2026-04-01; reject it with reason "before since <date>".',
            bili_text,
        )

    def test_render_since_null_operator_row(self) -> None:
        out = self.dir / "reddit.md"
        with patch.object(brief, "utc_now", return_value=self.now):
            code, _stdout, err = _run(
                [
                    "render",
                    "--source",
                    "community-reddit",
                    "--question",
                    "q",
                    "--since",
                    "2026-04-01",
                    "--out",
                    str(out),
                ]
            )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        self.assertIn(
            "since 2026-04-01: no query-side operator on this source; apply the window on created_utc after fetch",
            text,
        )
        self.assertIn("result-field: created_utc", text)
        itch = self.dir / "itch.md"
        with patch.object(brief, "utc_now", return_value=self.now):
            code, _stdout, err = _run(
                [
                    "render",
                    "--source",
                    "itch-io",
                    "--question",
                    "q",
                    "--since",
                    "2026-04-01",
                    "--out",
                    str(itch),
                ]
            )
        self.assertEqual(code, 0, err)
        self.assertIn(
            "apply the window on the page date after fetch",
            itch.read_text(encoding="utf-8"),
        )

    def test_render_without_since_says_none(self) -> None:
        out = self.dir / "lit.md"
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "literature",
                "--question",
                "q",
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        self.assertIn(brief.NONE_WINDOW, text)

    def test_hf_since_rewrites_sort_downloads(self) -> None:
        out = self.dir / "hf.md"
        with patch.object(brief, "utc_now", return_value=self.now):
            code, _stdout, err = _run(
                [
                    "render",
                    "--source",
                    "hf",
                    "--question",
                    "q",
                    "--since",
                    "2026-01-01",
                    "--out",
                    str(out),
                ]
            )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        self.assertIn("sort=createdAt&direction=-1", text)
        self.assertNotIn("sort=downloads", text)

    def test_hf_without_since_keeps_sort_downloads(self) -> None:
        out = self.dir / "hf.md"
        code, _stdout, err = _run(
            [
                "render",
                "--source",
                "hf",
                "--question",
                "q",
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0, err)
        text = out.read_text(encoding="utf-8")
        self.assertIn("sort=downloads", text)


class ChatgptOutputRuleTests(unittest.TestCase):
    def test_chatgpt_brief_asks_for_a_fence_and_lists_no_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cg.md"
            code, _stdout, err = _run(
                ["render", "--source", "web-chatgpt", "--question", "q", "--out", str(out)]
            )
            self.assertEqual(code, 0, err)
            text = out.read_text(encoding="utf-8")
            self.assertEqual(text.count("OUTPUT CONTRACT"), 1)
            self.assertIn("fenced code block", text)
            self.assertNotIn("no code fence", text)
            self.assertIn("none. This prompt leaves the machine", text)
            self.assertNotIn("_API_KEY", text)
            out2 = Path(tmp) / "wg.md"
            code, _stdout, err = _run(
                ["render", "--source", "web-general", "--question", "q", "--out", str(out2)]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("no code fence", out2.read_text(encoding="utf-8"))

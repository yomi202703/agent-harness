#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0, str(SCRIPTS))

import canon  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class CanonKeyTests(unittest.TestCase):
    def test_github_blob_and_raw_same(self) -> None:
        a = canon.key(
            "https://www.github.com/foo/bar/blob/main/x.js?utm_source=a"
        )
        b = canon.key("https://raw.githubusercontent.com/foo/bar/main/x.js")
        self.assertEqual(a, "gh:foo/bar/x.js")
        self.assertEqual(b, "gh:foo/bar/x.js")

    def test_drops_scheme_www_utm_fragment_slash(self) -> None:
        self.assertEqual(
            canon.key("https://www.example.com/foo/?utm_source=a&fbclid=1#x"),
            "example.com/foo",
        )

    def test_arxiv_strips_version(self) -> None:
        self.assertEqual(
            canon.key("https://arxiv.org/abs/2301.12345v2"),
            "arxiv:2301.12345",
        )
        self.assertEqual(
            canon.key("https://arxiv.org/pdf/2301.12345.pdf"),
            "arxiv:2301.12345",
        )

    def test_youtube_bilibili_x_hf(self) -> None:
        self.assertEqual(
            canon.key("https://www.youtube.com/watch?v=AAAAAAAAAAA"),
            "yt:AAAAAAAAAAA",
        )
        self.assertEqual(
            canon.key("https://youtu.be/AAAAAAAAAAA"),
            "yt:AAAAAAAAAAA",
        )
        self.assertEqual(
            canon.key("https://www.bilibili.com/video/BV1xx411c7mD"),
            "bili:BV1xx411c7mD",
        )
        self.assertEqual(
            canon.key("https://x.com/user/status/12345"),
            "x:12345",
        )
        self.assertEqual(
            canon.key("https://huggingface.co/org/name/tree/main"),
            "hf:org/name",
        )

    def test_cli_key(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = canon.main(
                [
                    "key",
                    "https://www.github.com/foo/bar/blob/main/x.js?utm_source=a",
                ]
            )
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), "gh:foo/bar/x.js")

    def test_distinct_pairs_stay_distinct(self) -> None:
        pairs = json.loads(
            (FIXTURES / "canon-distinct.json").read_text(encoding="utf-8")
        )
        self.assertGreaterEqual(len(pairs), 5)
        for a, b in pairs:
            ka, kb = canon.key(a), canon.key(b)
            self.assertNotEqual(ka, kb, f"{a} and {b} collapsed to {ka}")


if __name__ == "__main__":
    unittest.main()

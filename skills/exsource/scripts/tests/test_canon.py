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

    def test_hf_docs_pages_are_distinct_generic_keys(self) -> None:
        urls = [
            "https://huggingface.co/docs/hub/en/search",
            "https://huggingface.co/docs/hub/api",
            "https://huggingface.co/docs/huggingface_hub/en/guides/search",
            "https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api",
            "https://huggingface.co/docs/huggingface_hub/en/package_reference/cli",
        ]
        keys = [canon.key(u) for u in urls]
        self.assertEqual(len(keys), len(set(keys)))
        for k in keys:
            self.assertFalse(k.startswith("hf:"), k)

    def test_hf_model_file_keeps_tail(self) -> None:
        self.assertEqual(
            canon.key(
                "https://huggingface.co/org/name/blob/main/config.json"
            ),
            "hf:org/name/config.json",
        )
        self.assertEqual(
            canon.key(
                "https://huggingface.co/org/name/resolve/main/src/config.json"
            ),
            "hf:org/name/src/config.json",
        )

    def test_hf_spaces_url_is_repo_key(self) -> None:
        self.assertEqual(
            canon.key("https://huggingface.co/spaces/org/name"),
            "hf:org/name",
        )

    def test_hf_existing_repo_urls_unchanged(self) -> None:
        self.assertEqual(
            canon.key("https://huggingface.co/enzostvs/hub-api-playground"),
            "hf:enzostvs/hub-api-playground",
        )
        self.assertEqual(
            canon.key(
                "https://huggingface.co/davanstrien/hub-semantic-search-mcp"
            ),
            "hf:davanstrien/hub-semantic-search-mcp",
        )

    def test_hf_docs_trailing_md_same_key(self) -> None:
        bare = "https://huggingface.co/docs/huggingface_hub/en/guides/search"
        md = "https://huggingface.co/docs/huggingface_hub/en/guides/search.md"
        self.assertEqual(canon.key(bare), canon.key(md))
        self.assertEqual(
            canon.key(bare),
            "huggingface.co/docs/huggingface_hub/en/guides/search",
        )
        self.assertEqual(
            canon.key("https://huggingface.co/docs/hub/en/api.md"),
            canon.key("https://huggingface.co/docs/hub/en/api"),
        )
        self.assertEqual(
            canon.key("https://huggingface.co/org/name/blob/main/README.md"),
            "hf:org/name/README.md",
        )
        self.assertEqual(
            canon.key("https://example.com/guides/search.md"),
            "example.com/guides/search.md",
        )


class WaybackAndProjectKeyTests(unittest.TestCase):
    """F12: Wayback unwraps to the original; project_key folds a document to its project."""

    def test_f12_wayback_github_keys_as_live(self) -> None:
        live = "https://github.com/x/y"
        wrapped = "https://web.archive.org/web/20240101120000/https://github.com/x/y"
        self.assertEqual(canon.key(live), "gh:x/y")
        self.assertEqual(canon.key(wrapped), "gh:x/y")
        self.assertEqual(
            canon.key("http://web.archive.org/web/20240101120000/https://github.com/x/y"),
            "gh:x/y",
        )
        self.assertEqual(
            canon.key("https://web.archive.org/web/20240101120000id_/https://github.com/x/y"),
            "gh:x/y",
        )
        self.assertEqual(
            canon.key("https://web.archive.org/web/20240101120000im_/https://github.com/x/y"),
            "gh:x/y",
        )
        self.assertEqual(
            canon.key("https://web.archive.org/web/20240101120000/github.com/x/y"),
            "gh:x/y",
        )
        self.assertEqual(
            canon.key("web.archive.org/web/20240101120000/https://github.com/x/y"),
            "gh:x/y",
        )

    def test_f12_wayback_of_wayback_unwraps_until_stable(self) -> None:
        nested = (
            "https://web.archive.org/web/20240101120000/"
            "https://web.archive.org/web/20230101000000id_/"
            "https://github.com/x/y"
        )
        self.assertEqual(canon.key(nested), "gh:x/y")

    def test_f12_wayback_arxiv_html_same_as_live(self) -> None:
        live = "https://arxiv.org/html/2603.05413v2"
        wrapped = "https://web.archive.org/web/20240101120000/" + live
        self.assertEqual(canon.key(live), "arxiv:2603.05413")
        self.assertEqual(canon.key(wrapped), "arxiv:2603.05413")

    def test_f12_project_key_github(self) -> None:
        self.assertEqual(canon.project_key("gh:x/y"), "gh:x/y")
        self.assertEqual(canon.project_key("gh:x/y/README.md"), "gh:x/y")
        self.assertEqual(
            canon.project_key("gh:huggingface/speech-to-speech/README.md"),
            "gh:huggingface/speech-to-speech",
        )
        self.assertEqual(
            canon.project_key("https://github.com/x/y/blob/main/README.md"),
            "gh:x/y",
        )
        self.assertEqual(canon.project_key("https://github.com/x/y"), "gh:x/y")

    def test_f12_project_key_hf_and_arxiv(self) -> None:
        self.assertEqual(canon.project_key("hf:org/name"), "hf:org/name")
        self.assertEqual(canon.project_key("hf:org/name/tree/main"), "hf:org/name")
        self.assertEqual(canon.project_key("hf:org/name/config.json"), "hf:org/name")
        self.assertEqual(
            canon.project_key("https://huggingface.co/org/name/blob/main/README.md"),
            "hf:org/name",
        )
        self.assertEqual(canon.project_key("arxiv:2603.05413v2"), "arxiv:2603.05413")
        self.assertEqual(canon.project_key("arxiv:2603.05413"), "arxiv:2603.05413")
        self.assertEqual(
            canon.project_key("https://arxiv.org/abs/2603.05413v2"),
            "arxiv:2603.05413",
        )

    def test_f12_project_key_other_unchanged(self) -> None:
        self.assertEqual(canon.project_key("x:123"), "x:123")
        self.assertEqual(canon.project_key("yt:AAAAAAAAAAA"), "yt:AAAAAAAAAAA")
        self.assertEqual(canon.project_key("example.com/foo"), "example.com/foo")
        self.assertEqual(
            canon.project_key("https://example.com/foo"),
            "example.com/foo",
        )

    def test_r1_wayback_in_query_does_not_unwrap(self) -> None:
        url = (
            "https://example.com/cite?u=https://web.archive.org/web/"
            "20240101120000/https://github.com/x/y"
        )
        key = canon.key(url)
        self.assertTrue(key.startswith("example.com"), key)
        self.assertNotEqual(key, "gh:x/y")


if __name__ == "__main__":
    unittest.main()

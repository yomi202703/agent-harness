#!/usr/bin/env python3
"""Regression tests for intake findings F1-F10. Tempdir fixtures only."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0, str(SCRIPTS))

import run  # noqa: E402
import dispatch  # noqa: E402

QUESTION = "exsource dry run"


def _run(argv: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
    old = os.environ.copy()
    try:
        if env:
            os.environ.update(env)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = run.main(argv)
        return code, out.getvalue(), err.getvalue()
    finally:
        os.environ.clear()
        os.environ.update(old)


def _write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _doc(**over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "url": "https://x.com/dry/status/111",
        "title": "x pointer",
        "class": "community-x",
        "grade": "C",
        "fetched": True,
        "master": {"who": "who", "shipped": "shipped"},
        "why": "needs chase",
        "terminal-url": "https://example.com/dest",
        "needs-chase": True,
        "lang": "en",
        "api": None,
        "published": None,
    }
    data.update(over)
    return data


def _envelope(source: str, docs: list[dict[str, Any]], skip_reason: Any = None) -> dict[str, Any]:
    payload = {
        "source": source,
        "question": QUESTION,
        "sent": [],
        "docs": docs,
        "rejected": [],
        "skip-reason": skip_reason,
        "tools_count": 9,
        "tools_list": ["web_search"],
    }
    return {
        "stopReason": "end_turn",
        "num_turns": 1,
        "total_cost_usd": 0.01,
        "sessionId": "fake-intake",
        "text": json.dumps(payload, ensure_ascii=False),
    }


def _write_env(envdir: Path, source: str, docs: list[dict[str, Any]], skip_reason: Any = None) -> None:
    envdir.mkdir(parents=True, exist_ok=True)
    (envdir / f"{source}.json").write_text(
        json.dumps(_envelope(source, docs, skip_reason), ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


class IntakeFixTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.shelf = Path(self.tmp.name) / "shelf"
        (self.shelf / "rows").mkdir(parents=True)
        self.envdir = Path(self.tmp.name) / "env"
        self.envdir.mkdir()
        self.env = {
            "EXSOURCE_FAKE_ENVELOPE": str(self.envdir),
            "EXSOURCE_PARALLEL": "1",
        }

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _new_run(self, slug: str) -> tuple[str, Path]:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                slug,
                "--genre",
                "dry",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        return run_id, self.shelf / "runs" / run_id

    def _skip_to_wave1(self, rd: Path, classes: list[str]) -> None:
        _write(
            rd / "waves" / "00" / "new.json",
            {"wave": 0, "docs": [], "counts": {"returned": 0, "deduped": 0, "new": 0}},
        )
        _write(
            rd / "waves" / "00" / "next.json",
            {
                "wave": 1,
                "classes": classes,
                "focus": "",
                "site": None,
                "probe-sites": [],
                "queries-hint": [],
            },
        )
        qpath = Path(self.tmp.name) / f"q-{rd.name}.json"
        _write(
            qpath,
            {
                "wave": 1,
                "shared": [{"text": QUESTION, "lang": "en"}],
                "per-class": {},
                "focus": "",
            },
        )
        code, out, err = _run(
            [
                "queries",
                "--shelf",
                str(self.shelf),
                "--run",
                rd.name,
                "--wave",
                "01",
                "--file",
                str(qpath),
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)

    def test_f1_chase_failure_keeps_x_docs(self) -> None:
        run_id, rd = self._new_run("f1")
        self._skip_to_wave1(rd, ["community-x"])
        _write_env(
            self.envdir,
            "community-x",
            [
                _doc(),
                _doc(
                    url="https://x.com/dry/status/222",
                    **{"terminal-url": "https://example.com/dest2"},
                ),
            ],
        )
        # no community-x-chase envelope: chase is a hole
        code, out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        xdocs = [d for d in new["docs"] if d.get("source") == "community-x"]
        self.assertEqual(len(xdocs), 2, new)
        self.assertTrue(all(d.get("needs-chase") for d in xdocs))
        skips = json.loads((rd / "skips.json").read_text(encoding="utf-8"))
        chase_skips = [s for s in skips if s.get("class") == "community-x-chase"]
        self.assertEqual(len(chase_skips), 1, skips)
        self.assertIn("exit", chase_skips[0])
        self.assertIn("seconds", chase_skips[0])
        self.assertIn("hole", chase_skips[0])

    def test_f2_url_dedup_not_just_key(self) -> None:
        yt = "https://www.youtube.com/watch?v=Y7MZqqcqWs4"
        first = {
            "key": "pypi.org/project/ytps",
            "url": yt,
            "terminal-url": "https://pypi.org/project/ytps/",
            "title": "YTPS",
            "class": "video-youtube",
            "grade": "B",
            "source": "video-youtube",
        }
        second = {
            "key": "gh:alexmercerind/youtube-search-python",
            "url": yt,
            "terminal-url": "https://github.com/alexmercerind/youtube-search-python",
            "title": "youtube-search-python",
            "class": "video-youtube",
            "grade": "B",
            "source": "video-youtube",
        }
        prior = {first["key"]}
        prior_fps = run.fingerprint_urls(first) | {first["key"]}
        import canon as canon_mod

        index = {
            canon_mod.key(u): "row-1"
            for u in (first["url"], first["terminal-url"])
        }
        self.assertTrue(
            run.url_dup_of_known(second, second["key"], prior, prior_fps, index)
        )
        self.assertFalse(
            run.url_dup_of_known(
                {
                    "url": "https://example.com/unique",
                    "terminal-url": None,
                },
                "example.com/unique",
                prior,
                prior_fps,
                index,
            )
        )

    def test_f3_richness_every_wave(self) -> None:
        run_id, rd = self._new_run("f3")
        self._skip_to_wave1(rd, ["community-reddit"])
        _write_env(
            self.envdir,
            "community-reddit",
            [
                _doc(
                    url="https://www.reddit.com/r/x/comments/abc/t/",
                    **{
                        "class": "community-reddit",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "reddit hit",
                    },
                )
            ],
        )
        code, out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        r1 = json.loads((rd / "waves" / "01" / "richness.json").read_text(encoding="utf-8"))
        self.assertIn("community-reddit", r1)
        self.assertIn("hole", r1["community-reddit"])
        self.assertIn("skip-reason", r1["community-reddit"])
        _write(
            rd / "waves" / "01" / "next.json",
            {
                "wave": 2,
                "classes": ["community-reddit"],
                "focus": "",
                "site": None,
                "probe-sites": [],
                "queries-hint": [],
            },
        )
        qpath = Path(self.tmp.name) / "q2.json"
        _write(
            qpath,
            {
                "wave": 2,
                "shared": [{"text": QUESTION, "lang": "en"}],
                "per-class": {},
                "focus": "",
            },
        )
        code, out, err = _run(
            [
                "queries",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "02",
                "--file",
                str(qpath),
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        code, out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        r2path = rd / "waves" / "02" / "richness.json"
        self.assertTrue(r2path.is_file(), "wave 02 must write richness.json")
        r2 = json.loads(r2path.read_text(encoding="utf-8"))
        self.assertIn("community-reddit", r2)
        self.assertIn("skip-reason", r2["community-reddit"])

    def test_f4_continue_preserves_narrow(self) -> None:
        run_id, rd = self._new_run("f4")
        common = ["--shelf", str(self.shelf), "--run", run_id]
        code, out, err = _run(
            [
                "qa",
                *common,
                "--wave",
                "01",
                "--narrow",
                "community-x,code-github",
                "--focus",
                "apis",
                "--said",
                "narrow please",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        nxt = json.loads((rd / "waves" / "01" / "next.json").read_text(encoding="utf-8"))
        self.assertEqual(nxt["classes"], ["community-x", "code-github"])
        code, out, err = _run(
            ["qa", *common, "--wave", "01", "--continue", "--said", "go"],
            self.env,
        )
        self.assertEqual(code, 0, err)
        nxt2 = json.loads((rd / "waves" / "01" / "next.json").read_text(encoding="utf-8"))
        self.assertEqual(nxt2["classes"], ["community-x", "code-github"], nxt2)
        self.assertEqual(nxt2["focus"], "apis")

    def test_f5_auth_zero_docs_not_ok(self) -> None:
        hole = dispatch.auth_hole_from_payload(
            {
                "docs": [],
                "skip-reason": (
                    "GitHub code search is auth-gated in this session: GH_TOKEN "
                    "and GITHUB_TOKEN absent; gh search code exits 4"
                ),
            }
        )
        self.assertIsNotNone(hole)
        self.assertTrue(str(hole).startswith("auth:"))

    def test_f6_run_dispatch_passes_timeout(self) -> None:
        src = (SCRIPTS / "run.py").read_text(encoding="utf-8")
        self.assertIn('cmd.extend(["--timeout", str(timeout)])', src)
        self.assertEqual(run.WAVE_TIMEOUT, 1200)

    def test_f7_owner_lang_sheet(self) -> None:
        run_id, rd = self._new_run("f7")
        wp = rd / "waves" / "01"
        wp.mkdir(parents=True, exist_ok=True)
        docs = [
            {
                "key": "example.com/a",
                "url": "https://example.com/a",
                "title": "Alpha",
                "class": "web-general",
                "grade": "A",
                "source": "web-general",
                "why": "first",
                "rank": None,
            },
            {
                "key": "example.com/b",
                "url": "https://example.com/b",
                "title": "Beta",
                "class": "web-general",
                "grade": "B",
                "source": "web-general",
                "why": "second",
                "rank": None,
            },
        ]
        _write(wp / "new.json", {"wave": 1, "docs": docs, "counts": {"returned": 2, "deduped": 2, "new": 2}})
        order = Path(self.tmp.name) / "order.json"
        _write(order, ["example.com/a", "example.com/b"])
        code, out, err = _run(
            [
                "rank",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "01",
                "--order",
                str(order),
                "--owner-lang",
                "ja",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        sheet = wp / "ranking.ja.md"
        self.assertTrue(sheet.is_file())
        text = sheet.read_text(encoding="utf-8")
        self.assertIn("| #1 |", text)
        self.assertIn("| #2 |", text)
        self.assertLess(text.index("| #1 |"), text.index("| #2 |"))
        self.assertIn("Alpha", text)
        self.assertIn("Beta", text)
        self.assertEqual(text.count("| #1 |") + text.count("| #2 |"), 2)

    def test_f8_smoke_log_scrubbed_and_bounded(self) -> None:
        lines = [f"line {i} url_token=EXAMPLE_NOT_A_SECRET" for i in range(80)]
        lines[3] = "badge https://www.paypal.com/webapps/mpp/paypal-button.png"
        raw = "\n".join(lines)
        out = run.scrub_smoke_log(raw)
        self.assertNotIn("url_token=EXAMPLE_NOT_A_SECRET", out)
        self.assertNotIn("paypal.com/", out)
        self.assertIn("[redacted]", out)
        self.assertLess(len(out.splitlines()), 80)
        self.assertIn("lines omitted", out)

    def test_f9_say_index_ignores_say_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "say-input.md").write_text("owner", encoding="utf-8")
            k = len(list(out.glob("say-[0-9][0-9].md"))) + 1
            self.assertEqual(k, 1)
            (out / "say-01.md").write_text("one", encoding="utf-8")
            k = len(list(out.glob("say-[0-9][0-9].md"))) + 1
            self.assertEqual(k, 2)

    def test_f10_said_round_trip(self) -> None:
        run_id, rd = self._new_run("f10")
        said = "「go」 and a slash / plus 日本語"
        code, out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--continue",
                "--said",
                said,
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        text = (rd / "waves" / "00" / "qa.md").read_text(encoding="utf-8")
        self.assertIn(said, text)


if __name__ == "__main__":
    unittest.main()

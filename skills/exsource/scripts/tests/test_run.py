#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0, str(SCRIPTS))

import run  # noqa: E402
import gate  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DRY = FIXTURES / "dry"
_dry = os.environ.get("EXSOURCE_DRY_SHELF")
SHELF = Path(_dry).expanduser() if _dry else None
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


def _fake_env() -> dict[str, str]:
    return {
        "EXSOURCE_FAKE_ENVELOPE": str(DRY),
        "EXSOURCE_PARALLEL": "1",
    }


def _order_file(rd: Path, wave: int, tmp: Path) -> Path:
    new = json.loads((rd / "waves" / f"{wave:02d}" / "new.json").read_text(encoding="utf-8"))
    keys = [d["key"] for d in new.get("docs") or []]
    path = tmp / f"order-{wave:02d}.json"
    _write(path, keys)
    return path


def _queries_file(wave: int, tmp: Path) -> Path:
    path = tmp / f"queries-{wave:02d}.json"
    _write(
        path,
        {
            "wave": wave,
            "shared": [{"text": QUESTION, "lang": "en"}],
            "per-class": {},
            "focus": "dry",
        },
    )
    return path


def _reset_dry_shelf() -> None:
    if SHELF is None or not SHELF.is_dir():
        return
    import subprocess

    for path in SHELF.glob("runs/r-*-dry"):
        if path.is_dir():
            import shutil

            shutil.rmtree(path)
    for path in (SHELF / "rows").glob("*.json"):
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        run_id = row.get("run") or ""
        if isinstance(run_id, str) and run_id.endswith("-dry"):
            path.unlink()
    subprocess.run(
        [sys.executable, str(SCRIPTS / "shelf.py"), "reindex", "--shelf", str(SHELF)],
        check=False,
        capture_output=True,
    )
    # Stage only tracked shelf state. Never `git add -A`: a concurrent run
    # under runs/ may carry HOMEPATH hits that leak-check must refuse.
    subprocess.run(
        ["git", "-C", str(SHELF), "add", "-u", "--", "rows", "index.md"],
        check=False,
        capture_output=True,
    )
    diff = subprocess.run(
        ["git", "-C", str(SHELF), "diff", "--cached", "--quiet"],
        check=False,
    )
    if diff.returncode == 1:
        subprocess.run(
            ["git", "-C", str(SHELF), "commit", "-q", "-m", "exsource: remove dry run"],
            check=False,
        )


class CliErrorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.shelf = Path(self.tmp.name) / "shelf"
        (self.shelf / "rows").mkdir(parents=True)
        self.env = _fake_env()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_narrow_at_wave_0(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "cli",
                "--genre",
                "dry",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        code, out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--narrow",
                "web-general",
                "--focus",
                "x",
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("NARROW-AT-WAVE-0", err)

    def test_reject_without_reason(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "cli2",
                "--genre",
                "dry",
            ],
            self.env,
        )
        run_id = out.strip()
        code, out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--drop",
                "some-key",
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("REASON-REQUIRED", err)

    def test_site_from_next(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "cli3",
                "--genre",
                "dry",
            ],
            self.env,
        )
        run_id = out.strip()
        qpath = Path(self.tmp.name) / "q.json"
        _write(
            qpath,
            {
                "wave": 1,
                "shared": [{"text": QUESTION, "lang": "en"}],
                "per-class": {},
                "focus": "",
                "site": "example.org",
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
                "01",
                "--file",
                str(qpath),
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("SITE-FROM-NEXT", err)

    def test_new_since_writes_and_rejects_bad_date(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "since-ok",
                "--genre",
                "dry",
                "--since",
                "2026-04-01",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        rd = self.shelf / "runs" / run_id
        question = json.loads((rd / "question.json").read_text(encoding="utf-8"))
        self.assertEqual(question["since"], "2026-04-01")
        q0 = json.loads((rd / "waves" / "00" / "queries.json").read_text(encoding="utf-8"))
        self.assertEqual(q0["since"], "2026-04-01")
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "since-null",
                "--genre",
                "dry",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        rd_null = self.shelf / "runs" / out.strip()
        question_null = json.loads((rd_null / "question.json").read_text(encoding="utf-8"))
        self.assertIsNone(question_null["since"])
        q0_null = json.loads(
            (rd_null / "waves" / "00" / "queries.json").read_text(encoding="utf-8")
        )
        self.assertIsNone(q0_null["since"])
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "since-bad",
                "--genre",
                "dry",
                "--since",
                "2026-13-01",
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("SINCE-INVALID 2026-13-01", err)
        self.assertFalse(
            any(p.name.endswith("-since-bad") for p in (self.shelf / "runs").iterdir())
        )

    def test_queries_copies_since_and_refuses_file_carrying_it(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "since-q",
                "--genre",
                "dry",
                "--since",
                "2026-04-01",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        rd = self.shelf / "runs" / run_id
        _write(
            rd / "waves" / "00" / "new.json",
            {"wave": 0, "docs": [], "counts": {"returned": 0, "deduped": 0, "new": 0}},
        )
        _write(
            rd / "waves" / "00" / "next.json",
            {
                "wave": 1,
                "classes": ["literature"],
                "focus": "",
                "site": None,
                "probe-sites": [],
                "queries-hint": [],
            },
        )
        qpath = Path(self.tmp.name) / "since-q.json"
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
                run_id,
                "--wave",
                "01",
                "--file",
                str(qpath),
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        placed = json.loads((rd / "waves" / "01" / "queries.json").read_text(encoding="utf-8"))
        self.assertEqual(placed["since"], "2026-04-01")
        qpath_bad = Path(self.tmp.name) / "since-q-bad.json"
        _write(
            qpath_bad,
            {
                "wave": 1,
                "shared": [{"text": QUESTION, "lang": "en"}],
                "per-class": {},
                "focus": "",
                "since": "2026-04-01",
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
                "01",
                "--file",
                str(qpath_bad),
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("SINCE-FROM-QUESTION", err)

    def test_queries_missing_since_key_behaves_as_null(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "since-old",
                "--genre",
                "dry",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        rd = self.shelf / "runs" / run_id
        question = json.loads((rd / "question.json").read_text(encoding="utf-8"))
        question.pop("since", None)
        _write(rd / "question.json", question)
        _write(
            rd / "waves" / "00" / "new.json",
            {"wave": 0, "docs": [], "counts": {"returned": 0, "deduped": 0, "new": 0}},
        )
        _write(
            rd / "waves" / "00" / "next.json",
            {
                "wave": 1,
                "classes": ["literature"],
                "focus": "",
                "site": None,
                "probe-sites": [],
                "queries-hint": [],
            },
        )
        qpath = Path(self.tmp.name) / "since-old.json"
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
                run_id,
                "--wave",
                "01",
                "--file",
                str(qpath),
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        placed = json.loads((rd / "waves" / "01" / "queries.json").read_text(encoding="utf-8"))
        self.assertIsNone(placed["since"])

    def test_status_prints_since_and_undated(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "stat",
                "--genre",
                "dry",
                "--since",
                "2026-04-01",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        code, out, err = _run(
            ["status", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        self.assertIn(f"run={run_id}", out)
        self.assertIn("since=2026-04-01", out)
        self.assertIn("undated=0", out)
        rows = self.shelf / "rows"
        dated = {
            "id": f"{run_id}-literature-001",
            "shelf": "knowledge",
            "target": "dry",
            "genre": ["dry"],
            "class": "literature",
            "grade": "A",
            "claim": "dated row",
            "master": None,
            "source-urls": ["https://example.com/dated"],
            "run": run_id,
            "wave": 0,
            "explanation": "dated",
            "published": "2026-05-01",
        }
        undated = dict(dated)
        undated["id"] = f"{run_id}-literature-002"
        undated["claim"] = "undated row"
        undated["source-urls"] = ["https://example.com/undated"]
        undated["explanation"] = "undated"
        undated["published"] = None
        malformed = dict(dated)
        malformed["id"] = f"{run_id}-literature-003"
        malformed["claim"] = "malformed row"
        malformed["source-urls"] = ["https://example.com/bad"]
        malformed["explanation"] = "bad"
        malformed["published"] = "not-a-date"
        for row in (dated, undated, malformed):
            (rows / f"{row['id']}.json").write_text(
                json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        code, out, err = _run(
            ["status", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("since=2026-04-01", out)
        self.assertIn("undated=2", out)
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "stat-none",
                "--genre",
                "dry",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        none_id = out.strip()
        code, out, err = _run(
            ["status", "--shelf", str(self.shelf), "--run", none_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("since=none", out)
        self.assertIn("undated=0", out)

    def test_adopt_copies_published(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "adopub",
                "--genre",
                "dry",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        rd = self.shelf / "runs" / run_id
        wp = rd / "waves" / "00"
        _write(
            wp / "new.json",
            {
                "wave": 0,
                "docs": [
                    {
                        "key": "example.com/dated",
                        "url": "https://example.com/dated",
                        "title": "dated",
                        "class": "literature",
                        "grade": "A",
                        "published": "2026-05-01",
                        "master": {"who": "w", "shipped": "s"},
                        "why": "because",
                        "rank": 1,
                    },
                    {
                        "key": "example.com/undated",
                        "url": "https://example.com/undated",
                        "title": "undated",
                        "class": "literature",
                        "grade": "B",
                        "published": None,
                        "updated": None,
                        "master": {"who": "w", "shipped": "s"},
                        "why": "because",
                        "rank": 2,
                    },
                ],
            },
        )
        _write(
            rd / "ranking.json",
            {
                "updated": "2026-09-09T00:00:00Z",
                "wave": 0,
                "entries": [
                    {"key": "example.com/dated", "status": "live", "rank": 1},
                    {"key": "example.com/undated", "status": "live", "rank": 2},
                ],
            },
        )
        (wp / "explain.md").write_text(
            "## 1. dated\n\nclaim: dated claim\n\nbody\n\n"
            "## 2. undated\n\nclaim: undated claim\n\nbody\n",
            encoding="utf-8",
        )
        code, out, err = _run(
            ["adopt", "--shelf", str(self.shelf), "--run", run_id, "--wave", "00"],
            self.env,
        )
        self.assertEqual(code, 0, err)
        by_id = {}
        for path in (self.shelf / "rows").glob("*.json"):
            row = json.loads(path.read_text(encoding="utf-8"))
            by_id[row["id"]] = row
        self.assertEqual(len(by_id), 2, by_id)
        pubs = {row.get("published") for row in by_id.values()}
        self.assertEqual(pubs, {"2026-05-01", None})

    def test_adopt_normalises_iso_published(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "adoiso",
                "--genre",
                "dry",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        rd = self.shelf / "runs" / run_id
        wp = rd / "waves" / "00"
        _write(
            wp / "new.json",
            {
                "wave": 0,
                "docs": [
                    {
                        "key": "example.com/iso",
                        "url": "https://example.com/iso",
                        "title": "iso",
                        "class": "literature",
                        "grade": "A",
                        "published": "2026-07-18T10:26:09.000Z",
                        "updated": "2026-08-02",
                        "master": {"who": "w", "shipped": "s"},
                        "why": "because",
                        "rank": 1,
                    },
                    {
                        "key": "example.com/null",
                        "url": "https://example.com/null",
                        "title": "null",
                        "class": "literature",
                        "grade": "B",
                        "published": None,
                        "updated": None,
                        "master": {"who": "w", "shipped": "s"},
                        "why": "because",
                        "rank": 2,
                    },
                    {
                        "key": "example.com/bad",
                        "url": "https://example.com/bad",
                        "title": "bad",
                        "class": "literature",
                        "grade": "A",
                        "published": "not-a-date",
                        "updated": "also-bad",
                        "master": {"who": "w", "shipped": "s"},
                        "why": "because",
                        "rank": 3,
                    },
                ],
            },
        )
        _write(
            rd / "ranking.json",
            {
                "updated": "2026-09-09T00:00:00Z",
                "wave": 0,
                "entries": [
                    {"key": "example.com/iso", "status": "live", "rank": 1},
                    {"key": "example.com/null", "status": "live", "rank": 2},
                    {"key": "example.com/bad", "status": "live", "rank": 3},
                ],
            },
        )
        (wp / "explain.md").write_text(
            "## 1. iso\n\nclaim: iso claim\n\nbody\n\n"
            "## 2. null\n\nclaim: null claim\n\nbody\n\n"
            "## 3. bad\n\nclaim: bad claim\n\nbody\n",
            encoding="utf-8",
        )
        code, out, err = _run(
            ["adopt", "--shelf", str(self.shelf), "--run", run_id, "--wave", "00"],
            self.env,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("PUBLISHED-UNPARSEABLE literature example.com/bad not-a-date", err)
        by_key = {}
        for path in (self.shelf / "rows").glob("*.json"):
            row = json.loads(path.read_text(encoding="utf-8"))
            by_key[row["source-urls"][0]] = row
        self.assertEqual(len(by_key), 3, by_key)
        self.assertEqual(by_key["https://example.com/iso"]["published"], "2026-07-18")
        self.assertIsNone(by_key["https://example.com/null"]["published"])
        self.assertIsNone(by_key["https://example.com/bad"]["published"])
        self.assertEqual(by_key["https://example.com/iso"]["updated"], "2026-08-02")
        self.assertIsNone(by_key["https://example.com/null"]["updated"])
        self.assertIsNone(by_key["https://example.com/bad"]["updated"])
        self.assertIn("UPDATED-UNPARSEABLE literature example.com/bad also-bad", err)

    def test_queries_missing(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "cli4",
                "--genre",
                "dry",
            ],
            self.env,
        )
        run_id = out.strip()
        rd = self.shelf / "runs" / run_id
        (rd / "waves" / "00" / "new.json").write_text(
            json.dumps({"wave": 0, "docs": [], "counts": {"returned": 0, "deduped": 0, "new": 0}})
            + "\n",
            encoding="utf-8",
        )
        code, out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("QUERIES-MISSING waves/01/queries.json", err)

    def test_site_needs_web_general(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "cli5",
                "--genre",
                "dry",
            ],
            self.env,
        )
        run_id = out.strip()
        code, out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "01",
                "--narrow",
                "community-reddit,literature",
                "--focus",
                "x",
                "--site",
                "example.org",
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("SITE-NEEDS-WEB-GENERAL", err)


@unittest.skipUnless(SHELF is not None and SHELF.is_dir(), "set EXSOURCE_DRY_SHELF to a throwaway clone of the shelf")
class DryRunTests(unittest.TestCase):
    def test_full_sequence(self) -> None:
        _reset_dry_shelf()
        env = _fake_env()
        tmp = Path(tempfile.mkdtemp(prefix="exsource-dry-"))
        try:
            code, out, err = _run(
                [
                    "new",
                    "--shelf",
                    str(SHELF),
                    "--question",
                    QUESTION,
                    "--target",
                    "dry",
                    "--genre",
                    "dry",
                ],
                env,
            )
            self.assertEqual(code, 0, err)
            run_id = out.strip()
            self.assertTrue(run_id.endswith("-dry"), run_id)
            rd = SHELF / "runs" / run_id
            common = ["--shelf", str(SHELF), "--run", run_id]

            code, out, err = _run(["wave", *common], env)
            self.assertEqual(code, 0, err)
            code, out, err = _run(
                ["rank", *common, "--wave", "00", "--order", str(_order_file(rd, 0, tmp))],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(
                ["qa", *common, "--wave", "00", "--continue", "--said", "go on"],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(["adopt", *common, "--wave", "00"], env)
            self.assertEqual(code, 0, err)

            code, out, err = _run(
                ["queries", *common, "--wave", "01", "--file", str(_queries_file(1, tmp))],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(["wave", *common], env)
            self.assertEqual(code, 0, err)
            code, out, err = _run(
                ["rank", *common, "--wave", "01", "--order", str(_order_file(rd, 1, tmp))],
                env,
            )
            self.assertEqual(code, 0, err)
            new1 = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
            for doc in new1["docs"]:
                self.assertIn("updated", doc)
                self.assertIn("fresh", doc)
            drop_key = None
            for doc in new1["docs"]:
                if doc.get("source") == "literature":
                    drop_key = doc["key"]
                    break
            self.assertIsNotNone(drop_key)
            code, out, err = _run(
                [
                    "qa",
                    *common,
                    "--wave",
                    "01",
                    "--drop",
                    drop_key,
                    "--reason",
                    "not relevant to the dry run",
                    "--said",
                    "drop the literature hit and narrow",
                    "--narrow",
                    "web-general,community-reddit,literature",
                    "--focus",
                    "dry narrow",
                    "--site",
                    "example.org",
                ],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(["adopt", *common, "--wave", "01"], env)
            self.assertEqual(code, 0, err)

            code, out, err = _run(
                ["queries", *common, "--wave", "02", "--file", str(_queries_file(2, tmp))],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(["wave", *common], env)
            self.assertEqual(code, 0, err)
            code, out, err = _run(
                ["rank", *common, "--wave", "02", "--order", str(_order_file(rd, 2, tmp))],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(
                ["qa", *common, "--wave", "02", "--continue", "--said", "continue"],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(["adopt", *common, "--wave", "02"], env)
            self.assertEqual(code, 0, err)

            code, out, err = _run(
                ["queries", *common, "--wave", "03", "--file", str(_queries_file(3, tmp))],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(["wave", *common], env)
            self.assertEqual(code, 0, err)
            code, out, err = _run(
                ["qa", *common, "--wave", "03", "--continue", "--said", "continue"],
                env,
            )
            self.assertEqual(code, 0, err)

            code, out, err = _run(
                ["queries", *common, "--wave", "04", "--file", str(_queries_file(4, tmp))],
                env,
            )
            self.assertEqual(code, 0, err)
            code, out, err = _run(["wave", *common], env)
            self.assertEqual(code, 0, err)

            self.assertEqual(
                sorted(p.name for p in (rd / "waves").iterdir() if p.is_dir()),
                ["00", "01", "02", "03", "04"],
            )
            stop = json.loads((rd / "stop.json").read_text(encoding="utf-8"))
            self.assertEqual(stop.get("by"), "skill")
            # Shared shelf: every record must be committable by whoever wrote
            # it, and the shelf's leak-check rejects absolute home paths.
            home = str(Path.home())
            leaked = sorted(
                str(f.relative_to(rd))
                for f in rd.rglob("*")
                if f.is_file() and home in f.read_text(encoding="utf-8", errors="replace")
            )
            self.assertEqual(leaked, [], "absolute home paths in run records")
        finally:
            pass

    def test_tildify(self) -> None:
        home = str(Path.home())
        self.assertEqual(run.tildify_text(f"{home}/x/y"), "~/x/y")
        self.assertEqual(run.tildify_text(home), "~")
        self.assertEqual(run.tildify_text("/opt/x"), "/opt/x")
        self.assertEqual(
            run.tildify({"a": [f"--cwd", f"{home}/s"], "b": {"c": f"{home}"}, "n": 1}),
            {"a": ["--cwd", "~/s"], "b": {"c": "~"}, "n": 1},
        )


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
        "sessionId": "fake-seat",
        "text": json.dumps(payload, ensure_ascii=False),
    }


def _write_env(envdir: Path, source: str, docs: list[dict[str, Any]], skip_reason: Any = None) -> None:
    envdir.mkdir(parents=True, exist_ok=True)
    (envdir / f"{source}.json").write_text(
        json.dumps(_envelope(source, docs, skip_reason), ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _payload_doc(**over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "url": "https://example.com/doc",
        "title": "a document",
        "class": "community-reddit",
        "grade": "B",
        "fetched": True,
        "master": {"who": "who", "shipped": "shipped"},
        "why": "hits: tool, LLM",
        "terminal-url": None,
        "needs-chase": False,
        "lang": "en",
        "api": None,
        "published": None,
        "updated": None,
    }
    data.update(over)
    return data


class ClassAndWordOnlyAndStopTests(unittest.TestCase):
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

    def _new_run(self, slug: str, **new_kw: str) -> tuple[str, Path]:
        argv = [
            "new",
            "--shelf",
            str(self.shelf),
            "--question",
            new_kw.get("question", QUESTION),
            "--target",
            slug,
            "--genre",
            new_kw.get("genre", "dry"),
        ]
        if "classes" in new_kw:
            argv.extend(["--classes", new_kw["classes"]])
        code, out, err = _run(argv, self.env)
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
        code, _out, err = _run(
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

    def test_f16_wave_rewrites_free_text_class(self) -> None:
        run_id, rd = self._new_run("f16blog")
        self._skip_to_wave1(rd, ["community-reddit"])
        _write_env(
            self.envdir,
            "community-reddit",
            [
                _payload_doc(
                    url="https://example.com/blog-hit",
                    **{"class": "blog", "title": "a blog"},
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        self.assertEqual(len(new["docs"]), 1, new)
        doc = new["docs"][0]
        self.assertEqual(doc["class"], "community-reddit")
        self.assertEqual(doc["worker-class"], "blog")
        self.assertEqual(doc["source"], "community-reddit")

    def test_f16_wave0_shelf_free_text_class(self) -> None:
        run_id, rd = self._new_run("f16shelf")
        _write_env(
            self.envdir,
            "shelf",
            [
                _payload_doc(
                    url="shelf:fleet-blog-01",
                    **{
                        "class": "blog",
                        "title": "shelf blog",
                        "terminal-url": "https://example.com/shelf-blog",
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "00" / "new.json").read_text(encoding="utf-8"))
        self.assertEqual(len(new["docs"]), 1, new)
        doc = new["docs"][0]
        self.assertEqual(doc["class"], "shelf")
        self.assertEqual(doc["worker-class"], "blog")
        self.assertEqual(doc["source"], "shelf")

    def test_f16_chase_keeps_active_class(self) -> None:
        run_id, rd = self._new_run("f16chase")
        self._skip_to_wave1(rd, ["community-x"])
        dest = "https://example.com/chased-repo"
        _write_env(
            self.envdir,
            "community-x",
            [
                _payload_doc(
                    url="https://x.com/dry/status/111",
                    **{
                        "class": "community-x",
                        "needs-chase": True,
                        "terminal-url": dest,
                        "title": "x pointer",
                    },
                )
            ],
        )
        _write_env(
            self.envdir,
            "community-x-chase",
            [
                _payload_doc(
                    url=dest,
                    **{
                        "class": "code-github",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "chased repo",
                        "grade": "B",
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        docs = [d for d in new["docs"] if d.get("source") == "community-x"]
        self.assertEqual(len(docs), 1, new)
        doc = docs[0]
        self.assertEqual(doc["class"], "code-github")
        self.assertNotIn("worker-class", doc)

    def test_f15_wave_sets_word_only_flag(self) -> None:
        run_id, rd = self._new_run("f15flag")
        _write_env(
            self.envdir,
            "shelf",
            [
                _payload_doc(
                    url="shelf:fleet-word-01",
                    **{
                        "class": "shelf",
                        "match": "word-only",
                        "genre": ["horror"],
                        "why": "hits: tool, LLM",
                        "title": "word only hit",
                        "terminal-url": "https://example.com/word",
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "00" / "new.json").read_text(encoding="utf-8"))
        self.assertEqual(len(new["docs"]), 1, new)
        doc = new["docs"][0]
        self.assertEqual(doc.get("seen-in-shelf-word-only"), True)
        self.assertEqual(doc.get("seen-in-shelf"), "fleet-word-01")
        self.assertNotEqual(doc.get("seen-in-shelf"), True)

    def test_f15_explain_word_only_summary_parse_roundtrip(self) -> None:
        run_id, rd = self._new_run("f15exp")
        wp = rd / "waves" / "00"
        full = {
            "key": "example.com/full",
            "url": "https://example.com/full",
            "title": "Full section",
            "class": "web-general",
            "grade": "A",
            "source": "web-general",
            "why": "a real hit",
            "rank": 1,
            "seen-in-shelf": None,
            "master": {"who": "who", "shipped": "shipped"},
        }
        word = {
            "key": "example.com/word",
            "url": "shelf:fleet-word-01",
            "title": "Word only",
            "class": "shelf",
            "grade": "B",
            "source": "shelf",
            "why": "hits: tool, LLM",
            "rank": 2,
            "seen-in-shelf": "fleet-word-01",
            "seen-in-shelf-word-only": True,
            "genre": ["horror", "game-lighting"],
            "master": {"who": "who", "shipped": "shipped"},
        }
        run.write_explain(wp, 0, [full, word], "なし", "なし")
        text = (wp / "explain.md").read_text(encoding="utf-8")
        self.assertIn("## word-only, no precedent", text)
        heading_at = text.index("## word-only, no precedent")
        self.assertLess(text.index("## 1. Full section"), heading_at)
        self.assertNotIn("## 2.", text)
        self.assertIn(
            "- example.com/word id=fleet-word-01 genre=horror, game-lighting tokens=tool, LLM",
            text,
        )
        parsed = run.parse_explain(text)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["rank"], 1)
        self.assertEqual(parsed[0]["title"], "Full section")
        self.assertIn("claim:", parsed[0]["body"])

    def _seed_word_only_wave(self, rd: Path, keys: list[str]) -> None:
        docs = [
            {
                "key": key,
                "url": f"shelf:{key}",
                "title": key,
                "class": "shelf",
                "grade": "B",
                "source": "shelf",
                "why": "hits: tool, LLM",
                "rank": i,
                "seen-in-shelf": key,
                "seen-in-shelf-word-only": True,
            }
            for i, key in enumerate(keys, 1)
        ]
        _write(
            rd / "waves" / "00" / "new.json",
            {
                "wave": 0,
                "docs": docs,
                "counts": {"returned": len(docs), "deduped": len(docs), "new": len(docs)},
            },
        )
        _write(
            rd / "ranking.json",
            {
                "updated": "2026-09-06T00:00:00Z",
                "wave": 0,
                "entries": [
                    {
                        "key": key,
                        "rank": i,
                        "prev-rank": None,
                        "first-wave": 0,
                        "grade": "B",
                        "class": "shelf",
                        "status": "live",
                        "row": None,
                    }
                    for i, key in enumerate(keys, 1)
                ],
            },
        )

    def test_f15_qa_drop_word_only_writes_rejects_and_tag(self) -> None:
        run_id, rd = self._new_run("f15drop")
        keys = ["fleet-word-01", "fleet-word-02"]
        self._seed_word_only_wave(rd, keys)
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--drop-word-only",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        rejects = json.loads((rd / "rejects.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rejects), 2, rejects)
        self.assertEqual({r["key"] for r in rejects}, set(keys))
        for item in rejects:
            self.assertEqual(item["reason"], "word-only, no precedent")
            self.assertEqual(item["wave"], 0)
            self.assertIn("url", item)
            self.assertIn("said", item)
        qa = (rd / "waves" / "00" / "qa.md").read_text(encoding="utf-8")
        self.assertIn("[drop-word-only 2]", qa)
        ranking = json.loads((rd / "ranking.json").read_text(encoding="utf-8"))
        self.assertTrue(all(e["status"] == "rejected" for e in ranking["entries"]))

    def test_f15_qa_drop_word_only_exits_when_none(self) -> None:
        run_id, rd = self._new_run("f15none")
        _write(
            rd / "waves" / "00" / "new.json",
            {
                "wave": 0,
                "docs": [
                    {
                        "key": "example.com/full",
                        "url": "https://example.com/full",
                        "class": "web-general",
                        "grade": "A",
                    }
                ],
                "counts": {"returned": 1, "deduped": 1, "new": 1},
            },
        )
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--drop-word-only",
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("NO-WORD-ONLY", err)

    def test_r12_drop_word_only_not_live_without_ranking(self) -> None:
        run_id, rd = self._new_run("r12nl")
        _write(
            rd / "waves" / "00" / "new.json",
            {
                "wave": 0,
                "docs": [
                    {
                        "key": "fleet-word-01",
                        "url": "shelf:fleet-word-01",
                        "class": "shelf",
                        "grade": "B",
                        "seen-in-shelf-word-only": True,
                    }
                ],
                "counts": {"returned": 1, "deduped": 1, "new": 1},
            },
        )
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--drop-word-only",
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("NOT-LIVE", err)

    def test_f18_stop_by_planner_writes_and_gate_passes(self) -> None:
        run_id, rd = self._new_run("f18stop")
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--stop",
                "--reason",
                "planner halt",
                "--by",
                "planner",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        stop = json.loads((rd / "stop.json").read_text(encoding="utf-8"))
        wave_stop = json.loads((rd / "waves" / "00" / "stop.json").read_text(encoding="utf-8"))
        self.assertEqual(stop["by"], "planner")
        self.assertEqual(wave_stop["by"], "planner")
        qa = (rd / "waves" / "00" / "qa.md").read_text(encoding="utf-8")
        self.assertIn("[planner]", qa)
        self.assertIn("[stop by planner]", qa)
        self.assertNotIn("[stop]\n", qa + "\n")
        status, detail = gate.check_stop_recorded(self.shelf, run_id)
        self.assertEqual(status, "PASS", detail)
        self.assertIn("planner", detail)

    def test_f18_note_without_said_is_planner(self) -> None:
        run_id, rd = self._new_run("f18note")
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--note",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        qa = (rd / "waves" / "00" / "qa.md").read_text(encoding="utf-8")
        self.assertIn("\n[planner]\n[note]\n", qa)
        self.assertNotIn("\n[owner]\n", qa)

    def test_f18_said_block_is_owner(self) -> None:
        run_id, rd = self._new_run("f18said")
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--note",
                "--said",
                "keep going",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        qa = (rd / "waves" / "00" / "qa.md").read_text(encoding="utf-8")
        self.assertIn("keep going", qa)
        self.assertIn("\n[owner]\n[note]\n", qa)
        self.assertNotIn("\n[planner]\n", qa)

    def _advance_to_wave1(self, rd: Path) -> None:
        _write(
            rd / "waves" / "00" / "new.json",
            {"wave": 0, "docs": [], "counts": {"returned": 0, "deduped": 0, "new": 0}},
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
        code, _out, err = _run(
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

    def test_question_classes_narrow_wave_01(self) -> None:
        run_id, rd = self._new_run("qcls", classes="hf,shelf")
        self._advance_to_wave1(rd)
        _write_env(self.envdir, "hf", [])
        _write_env(self.envdir, "shelf", [])
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        disp = rd / "waves" / "01" / "dispatch"
        self.assertTrue((disp / "hf.json").is_file(), "hf was not dispatched")
        self.assertTrue((disp / "shelf.json").is_file(), "shelf was not dispatched")
        active = set(run.active_ids())
        for sid in active:
            path = disp / f"{sid}.json"
            if sid in ("hf", "shelf"):
                self.assertTrue(path.is_file(), sid)
            else:
                self.assertFalse(path.is_file(), sid)
        skips = json.loads((rd / "skips.json").read_text(encoding="utf-8"))
        wave1 = [s for s in skips if s.get("wave") == 1]
        by_class = {s["class"]: s["reason"] for s in wave1}
        for sid in active - {"hf", "shelf"}:
            self.assertEqual(by_class.get(sid), "not-in-question-classes", sid)
        self.assertNotIn("hf", by_class)
        self.assertNotIn("shelf", by_class)

    def test_qa_continue_writes_question_classes(self) -> None:
        run_id, rd = self._new_run("qcont", classes="hf,shelf")
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--continue",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        nxt = json.loads((rd / "waves" / "00" / "next.json").read_text(encoding="utf-8"))
        self.assertEqual(nxt["classes"], ["hf", "shelf"])

    def test_question_without_classes_dispatches_all_active(self) -> None:
        run_id, rd = self._new_run("qall")
        question = json.loads((rd / "question.json").read_text(encoding="utf-8"))
        question.pop("classes", None)
        _write(rd / "question.json", question)
        self._advance_to_wave1(rd)
        for sid in run.active_ids():
            _write_env(self.envdir, sid, [])
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        disp = rd / "waves" / "01" / "dispatch"
        for sid in run.active_ids():
            self.assertTrue((disp / f"{sid}.json").is_file(), sid)
        skips = json.loads((rd / "skips.json").read_text(encoding="utf-8"))
        wave1 = [s for s in skips if s.get("wave") == 1]
        reasons = {s["class"]: s["reason"] for s in wave1}
        for sid in run.active_ids():
            self.assertNotEqual(reasons.get(sid), "not-in-question-classes", sid)


class ProjectDedupeAndChaseTests(unittest.TestCase):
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
        code, _out, err = _run(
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

    def _write_row(self, row_id: str, urls: list[str], **over: Any) -> None:
        row = {
            "id": row_id,
            "source-urls": urls,
        }
        row.update(over)
        (self.shelf / "rows" / f"{row_id}.json").write_text(
            json.dumps(row, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def test_f13_readme_row_marks_repo_doc_seen_and_vice_versa(self) -> None:
        self._write_row(
            "fleet-readme-01",
            ["https://github.com/x/y/blob/main/README.md"],
        )
        index = run.shelf_url_index(self.shelf)
        repo_doc = _payload_doc(
            url="https://github.com/x/y",
            **{"class": "code-github", "title": "repo"},
        )
        key, seen = run.doc_key_seen(repo_doc, index)
        self.assertEqual(key, "gh:x/y")
        self.assertEqual(seen, "fleet-readme-01")

        for path in (self.shelf / "rows").glob("*.json"):
            path.unlink()
        self._write_row("fleet-repo-01", ["https://github.com/x/y"])
        index = run.shelf_url_index(self.shelf)
        readme_doc = _payload_doc(
            url="https://github.com/x/y/blob/main/README.md",
            **{"class": "code-github", "title": "readme"},
        )
        key, seen = run.doc_key_seen(readme_doc, index)
        self.assertEqual(key, "gh:x/y/README.md")
        self.assertEqual(seen, "fleet-repo-01")

    def test_f13_wayback_doc_url_of_indexed_row_is_seen(self) -> None:
        self._write_row("fleet-repo-01", ["https://github.com/x/y"])
        index = run.shelf_url_index(self.shelf)
        doc = _payload_doc(
            url="https://web.archive.org/web/20240101120000/https://github.com/x/y",
            **{"class": "code-github", "title": "wayback repo"},
        )
        key, seen = run.doc_key_seen(doc, index)
        self.assertEqual(key, "gh:x/y")
        self.assertEqual(seen, "fleet-repo-01")

    def test_f13_master_is_not_a_matching_field(self) -> None:
        self._write_row(
            "fleet-prose-01",
            ["https://example.com/unrelated"],
            master={"who": "https://github.com/x/y", "shipped": "https://github.com/x/y"},
        )
        index = run.shelf_url_index(self.shelf)
        doc = _payload_doc(url="https://github.com/x/y", **{"class": "code-github"})
        _key, seen = run.doc_key_seen(doc, index)
        self.assertNotEqual(seen, "fleet-prose-01")
        self.assertIsNone(seen)

    def test_f13_same_project_wave_keeps_both_and_marks_later(self) -> None:
        run_id, rd = self._new_run("f13same")
        self._skip_to_wave1(rd, ["code-github"])
        _write_env(
            self.envdir,
            "code-github",
            [
                _payload_doc(
                    url="https://github.com/x/y",
                    **{"class": "code-github", "title": "repo root", "grade": "B"},
                ),
                _payload_doc(
                    url="https://github.com/x/y/blob/main/README.md",
                    **{"class": "code-github", "title": "readme", "grade": "B"},
                ),
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        docs = new["docs"]
        self.assertEqual(len(docs), 2, docs)
        keys = {d["key"] for d in docs}
        self.assertEqual(keys, {"gh:x/y", "gh:x/y/README.md"})
        marked = [d for d in docs if d.get("same-project")]
        unmarked = [d for d in docs if not d.get("same-project")]
        self.assertEqual(len(marked), 1, docs)
        self.assertEqual(len(unmarked), 1, docs)
        self.assertEqual(marked[0]["same-project"], unmarked[0]["key"])

    def _prepare_wave(self, rd: Path, wave: int, classes: list[str]) -> None:
        prev = wave - 1
        prev_new = rd / "waves" / f"{prev:02d}" / "new.json"
        if not prev_new.is_file():
            _write(
                prev_new,
                {
                    "wave": prev,
                    "docs": [],
                    "counts": {"returned": 0, "deduped": 0, "new": 0},
                },
            )
        _write(
            rd / "waves" / f"{prev:02d}" / "next.json",
            {
                "wave": wave,
                "classes": classes,
                "focus": "",
                "site": None,
                "probe-sites": [],
                "queries-hint": [],
            },
        )
        qpath = Path(self.tmp.name) / f"q-{rd.name}-{wave:02d}.json"
        _write(
            qpath,
            {
                "wave": wave,
                "shared": [{"text": QUESTION, "lang": "en"}],
                "per-class": {},
                "focus": "",
            },
        )
        code, _out, err = _run(
            [
                "queries",
                "--shelf",
                str(self.shelf),
                "--run",
                rd.name,
                "--wave",
                f"{wave:02d}",
                "--file",
                str(qpath),
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)

    def test_r2_later_wave_file_stays_with_same_project(self) -> None:
        run_id, rd = self._new_run("r2proj")
        self._skip_to_wave1(rd, ["code-github"])
        _write_env(
            self.envdir,
            "code-github",
            [
                _payload_doc(
                    url="https://github.com/x/y",
                    **{"class": "code-github", "title": "repo root", "grade": "B"},
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        self._prepare_wave(rd, 2, ["code-github"])
        _write_env(
            self.envdir,
            "code-github",
            [
                _payload_doc(
                    url="https://github.com/x/y/blob/main/README.md",
                    **{"class": "code-github", "title": "readme", "grade": "B"},
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "02" / "new.json").read_text(encoding="utf-8"))
        docs = new["docs"]
        self.assertEqual(len(docs), 1, docs)
        self.assertEqual(docs[0]["key"], "gh:x/y/README.md")
        self.assertEqual(docs[0]["same-project"], "gh:x/y")

    def test_r2_url_dup_of_known_ignores_project_key(self) -> None:
        doc = {
            "key": "gh:x/y/README.md",
            "url": "https://github.com/x/y/blob/main/README.md",
            "terminal-url": None,
        }
        prior = {"gh:x/y"}
        prior_fps = {"gh:x/y"}
        self.assertFalse(
            run.url_dup_of_known(doc, "gh:x/y/README.md", prior, prior_fps, {})
        )

    def test_r3_chase_merges_wayback_copy_by_key(self) -> None:
        run_id, rd = self._new_run("r3wb")
        self._skip_to_wave1(rd, ["community-reddit"])
        dest = "https://github.com/ex/repo"
        pointer = "https://www.reddit.com/r/x/comments/abc/t/"
        wrapped = (
            "https://web.archive.org/web/20240101120000/https://github.com/ex/repo"
        )
        _write_env(
            self.envdir,
            "community-reddit",
            [
                _payload_doc(
                    url=pointer,
                    **{
                        "class": "community-reddit",
                        "needs-chase": True,
                        "terminal-url": dest,
                        "title": "reddit pointer",
                        "grade": "C",
                    },
                )
            ],
        )
        _write_env(
            self.envdir,
            "community-reddit-chase",
            [
                _payload_doc(
                    url=wrapped,
                    **{
                        "class": "code-github",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "chased repo",
                        "grade": "B",
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        docs = [d for d in new["docs"] if d.get("source") == "community-reddit"]
        self.assertEqual(len(docs), 1, new)
        doc = docs[0]
        self.assertEqual(doc["class"], "code-github")
        self.assertEqual(doc["origin-class"], "community-reddit")
        self.assertEqual(doc["origin-key"], run.canon.key(pointer))
        self.assertEqual(doc["key"], "gh:ex/repo")

    def test_r4_only_pointers_are_chased(self) -> None:
        run_id, rd = self._new_run("r4ptr")
        self._skip_to_wave1(rd, ["community-reddit"])
        dest = "https://github.com/ex/missing"
        thread = "https://www.reddit.com/r/x/comments/thread/t/"
        pointer = "https://www.reddit.com/r/x/comments/ptr/t/"
        _write_env(
            self.envdir,
            "community-reddit",
            [
                _payload_doc(
                    url=thread,
                    **{
                        "class": "community-reddit",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "a thread",
                        "grade": "B",
                    },
                ),
                _payload_doc(
                    url=pointer,
                    **{
                        "class": "community-reddit",
                        "needs-chase": True,
                        "terminal-url": dest,
                        "title": "reddit pointer",
                        "grade": "B",
                    },
                ),
            ],
        )
        _write_env(self.envdir, "community-reddit-chase", [])
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        by_url = {d["url"]: d for d in new["docs"]}
        self.assertIn(thread, by_url)
        self.assertIn(pointer, by_url)
        kept = by_url[thread]
        self.assertEqual(kept["grade"], "B")
        self.assertNotIn("needs-chase", kept)
        capped = by_url[pointer]
        self.assertEqual(capped["grade"], "C")
        self.assertTrue(capped.get("needs-chase"))

    def test_r5_chase_loop_has_no_used_set(self) -> None:
        text = Path(run.__file__).read_text(encoding="utf-8")
        self.assertNotIn("used = set()", text)

    def test_f19_reddit_chase_keeps_origin_and_adopt_writes_origin_key(self) -> None:
        run_id, rd = self._new_run("f19reddit")
        self._skip_to_wave1(rd, ["community-reddit"])
        dest = "https://github.com/ex/repo"
        pointer = "https://www.reddit.com/r/x/comments/abc/t/"
        _write_env(
            self.envdir,
            "community-reddit",
            [
                _payload_doc(
                    url=pointer,
                    **{
                        "class": "community-reddit",
                        "needs-chase": True,
                        "terminal-url": dest,
                        "title": "reddit pointer",
                        "grade": "C",
                    },
                )
            ],
        )
        _write_env(
            self.envdir,
            "community-reddit-chase",
            [
                _payload_doc(
                    url=dest,
                    **{
                        "class": "code-github",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "chased repo",
                        "grade": "B",
                        "master": {"who": "who", "shipped": ""},
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        chase_out = rd / "waves" / "01" / "dispatch" / "community-reddit-chase.json"
        self.assertTrue(chase_out.is_file(), "reddit chase was not dispatched")
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        docs = [d for d in new["docs"] if d.get("source") == "community-reddit"]
        self.assertEqual(len(docs), 1, new)
        doc = docs[0]
        self.assertEqual(doc["class"], "code-github")
        self.assertEqual(doc["origin-class"], "community-reddit")
        self.assertEqual(doc["origin-key"], run.canon.key(pointer))
        self.assertTrue(str(doc["origin-key"]).startswith("reddit.com/"))
        order = Path(self.tmp.name) / "order.json"
        _write(order, [doc["key"]])
        code, _out, err = _run(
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
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        code, _out, err = _run(
            ["adopt", "--shelf", str(self.shelf), "--run", run_id, "--wave", "01"],
            self.env,
        )
        self.assertEqual(code, 0, err)
        rows = list((self.shelf / "rows").glob("*.json"))
        self.assertEqual(len(rows), 1, rows)
        row = json.loads(rows[0].read_text(encoding="utf-8"))
        self.assertEqual(row["origin-key"], doc["origin-key"])
        import shelf as shelf_mod

        self.assertEqual(shelf_mod.schema_errors(row), [])
        extra = shelf_mod.extra_lint_errors(row, rows[0], self.shelf)
        self.assertEqual(extra, [], extra)

    def test_f19_source_without_chase_is_not_chased(self) -> None:
        run_id, rd = self._new_run("f19nochase")
        self._skip_to_wave1(rd, ["literature"])
        dest = "https://github.com/ex/unrelated"
        _write_env(
            self.envdir,
            "literature",
            [
                _payload_doc(
                    url="https://arxiv.org/abs/2301.12345",
                    **{
                        "class": "literature",
                        "needs-chase": True,
                        "terminal-url": dest,
                        "title": "paper pointer",
                        "grade": "B",
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        disp = rd / "waves" / "01" / "dispatch"
        self.assertFalse((disp / "literature-chase.json").is_file())
        partners = list(disp.glob("*-chase.json"))
        self.assertEqual(partners, [], partners)
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        self.assertEqual(len(new["docs"]), 1, new)
        doc = new["docs"][0]
        self.assertEqual(doc["source"], "literature")
        self.assertNotIn("origin-key", doc)
        self.assertNotIn("origin-class", doc)
        self.assertEqual(doc["url"], "https://arxiv.org/abs/2301.12345")

    def test_web_chase_hf_pointer_keeps_origin_class(self) -> None:
        run_id, rd = self._new_run("webchasehf")
        self._skip_to_wave1(rd, ["hf"])
        dest = "https://github.com/ex/hf-repo"
        pointer = "https://huggingface.co/ex/model"
        _write_env(
            self.envdir,
            "hf",
            [
                _payload_doc(
                    url=pointer,
                    **{
                        "class": "hf",
                        "needs-chase": True,
                        "terminal-url": dest,
                        "title": "hf pointer",
                        "grade": "C",
                    },
                )
            ],
        )
        _write_env(
            self.envdir,
            "web-chase.hf",
            [
                _payload_doc(
                    url=dest,
                    **{
                        "class": "code-github",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "chased repo",
                        "grade": "B",
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        chase_out = rd / "waves" / "01" / "dispatch" / "web-chase.hf.json"
        self.assertTrue(chase_out.is_file(), "shared chase was not dispatched per source")
        self.assertFalse((rd / "waves" / "01" / "dispatch" / "web-chase.json").is_file())
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        docs = [d for d in new["docs"] if d.get("source") == "hf"]
        self.assertEqual(len(docs), 1, new)
        doc = docs[0]
        self.assertEqual(doc["class"], "code-github")
        self.assertEqual(doc["origin-class"], "hf")
        self.assertEqual(doc["origin-key"], run.canon.key(pointer))
        self.assertEqual(doc["grade"], "B")
        self.assertNotIn("pointer-only", doc)

    def test_web_chase_two_sources_get_separate_records(self) -> None:
        run_id, rd = self._new_run("webchasetwo")
        self._skip_to_wave1(rd, ["hf", "literature"])
        _write_env(
            self.envdir,
            "hf",
            [
                _payload_doc(
                    url="https://huggingface.co/ex/a",
                    **{
                        "class": "hf",
                        "needs-chase": True,
                        "terminal-url": "https://github.com/ex/a",
                        "title": "hf pointer",
                    },
                )
            ],
        )
        _write_env(
            self.envdir,
            "literature",
            [
                _payload_doc(
                    url="https://arxiv.org/abs/2301.1",
                    **{
                        "class": "literature",
                        "needs-chase": True,
                        "terminal-url": "https://github.com/ex/b",
                        "title": "paper pointer",
                    },
                )
            ],
        )
        _write_env(self.envdir, "web-chase.hf", [])
        _write_env(self.envdir, "web-chase.literature", [])
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        disp = rd / "waves" / "01" / "dispatch"
        self.assertTrue((disp / "web-chase.hf.json").is_file())
        self.assertTrue((disp / "web-chase.literature.json").is_file())
        self.assertFalse((disp / "web-chase.json").is_file())

    def test_same_terminal_url_is_not_chased(self) -> None:
        run_id, rd = self._new_run("noterm")
        self._skip_to_wave1(rd, ["hf"])
        url = "https://huggingface.co/ex/self"
        _write_env(
            self.envdir,
            "hf",
            [
                _payload_doc(
                    url=url,
                    **{
                        "class": "hf",
                        "needs-chase": True,
                        "terminal-url": url,
                        "title": "self pointer",
                        "grade": "B",
                    },
                )
            ],
        )
        _write_env(self.envdir, "web-chase.hf", [])
        _write_env(self.envdir, "web-chase", [])
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        disp = rd / "waves" / "01" / "dispatch"
        self.assertFalse((disp / "web-chase.hf.json").is_file())
        self.assertFalse((disp / "web-chase.json").is_file())
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        self.assertEqual(len(new["docs"]), 1, new)
        doc = new["docs"][0]
        self.assertEqual(doc["grade"], "C")
        self.assertTrue(doc.get("needs-chase"))
        self.assertIsNone(doc.get("terminal-url"))
        skips = json.loads((rd / "skips.json").read_text(encoding="utf-8"))
        reasons = [s.get("reason") for s in skips if s.get("wave") == 1]
        self.assertTrue(
            any(isinstance(r, str) and r.startswith(f"no-terminal: {url}") for r in reasons),
            reasons,
        )

    def test_pointer_only_video_without_terminal_stays_c(self) -> None:
        run_id, rd = self._new_run("ytptr")
        self._skip_to_wave1(rd, ["video-youtube"])
        url = "https://www.youtube.com/watch?v=abc123"
        _write_env(
            self.envdir,
            "video-youtube",
            [
                _payload_doc(
                    url=url,
                    **{
                        "class": "video-youtube",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "a video",
                        "grade": "B",
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        disp = rd / "waves" / "01" / "dispatch"
        self.assertFalse((disp / "web-chase.video-youtube.json").is_file())
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        self.assertEqual(len(new["docs"]), 1, new)
        doc = new["docs"][0]
        self.assertEqual(doc["grade"], "C")
        self.assertTrue(doc.get("needs-chase"))
        self.assertTrue(doc.get("pointer-only"))
        skips = json.loads((rd / "skips.json").read_text(encoding="utf-8"))
        reasons = [s.get("reason") for s in skips if s.get("wave") == 1]
        self.assertTrue(
            any(isinstance(r, str) and r.startswith("no-terminal:") for r in reasons),
            reasons,
        )

    def test_pointer_only_video_replaced_by_chased_artefact(self) -> None:
        run_id, rd = self._new_run("ytchase")
        self._skip_to_wave1(rd, ["video-youtube"])
        dest = "https://github.com/ex/from-video"
        pointer = "https://www.youtube.com/watch?v=xyz789"
        _write_env(
            self.envdir,
            "video-youtube",
            [
                _payload_doc(
                    url=pointer,
                    **{
                        "class": "video-youtube",
                        "needs-chase": False,
                        "terminal-url": dest,
                        "title": "a video pointer",
                        "grade": "B",
                    },
                )
            ],
        )
        _write_env(
            self.envdir,
            "web-chase.video-youtube",
            [
                _payload_doc(
                    url=dest,
                    **{
                        "class": "code-github",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "repo from video",
                        "grade": "A",
                    },
                )
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        chase_out = rd / "waves" / "01" / "dispatch" / "web-chase.video-youtube.json"
        self.assertTrue(chase_out.is_file())
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        docs = [d for d in new["docs"] if d.get("source") == "video-youtube"]
        self.assertEqual(len(docs), 1, new)
        doc = docs[0]
        self.assertEqual(doc["class"], "code-github")
        self.assertEqual(doc["grade"], "A")
        self.assertEqual(doc["origin-class"], "video-youtube")
        self.assertNotIn("pointer-only", doc)

    def _seed_two_chase_partners(self, rd: Path) -> None:
        self._skip_to_wave1(rd, ["community-reddit", "community-x"])
        reddit_ptr = "https://www.reddit.com/r/x/comments/ptr/t/"
        reddit_self = "https://www.reddit.com/r/x/comments/self/t/"
        x_ptr = "https://x.com/dry/status/111"
        x_self = "https://x.com/dry/status/222"
        _write_env(
            self.envdir,
            "community-reddit",
            [
                _payload_doc(
                    url=reddit_ptr,
                    **{
                        "class": "community-reddit",
                        "needs-chase": True,
                        "terminal-url": "https://github.com/ex/reddit-dest",
                        "title": "reddit pointer",
                        "grade": "C",
                    },
                ),
                _payload_doc(
                    url=reddit_self,
                    **{
                        "class": "community-reddit",
                        "needs-chase": True,
                        "terminal-url": reddit_self,
                        "title": "reddit self pointer",
                        "grade": "B",
                    },
                ),
            ],
        )
        _write_env(
            self.envdir,
            "community-x",
            [
                _payload_doc(
                    url=x_ptr,
                    **{
                        "class": "community-x",
                        "needs-chase": True,
                        "terminal-url": "https://github.com/ex/x-dest",
                        "title": "x pointer",
                    },
                ),
                _payload_doc(
                    url=x_self,
                    **{
                        "class": "community-x",
                        "needs-chase": True,
                        "terminal-url": x_self,
                        "title": "x self pointer",
                        "grade": "B",
                    },
                ),
            ],
        )
        _write_env(self.envdir, "community-reddit-chase", [])
        _write_env(
            self.envdir,
            "community-x-chase",
            [
                _payload_doc(
                    url="https://github.com/ex/x-dest",
                    **{
                        "class": "code-github",
                        "needs-chase": False,
                        "terminal-url": None,
                        "title": "chased x dest",
                        "grade": "B",
                    },
                )
            ],
        )

    def _wave_two_chase_partners(
        self, slug: str, parallel: int
    ) -> tuple[list[Any], list[Any]]:
        run_id, rd = self._new_run(slug)
        self._seed_two_chase_partners(rd)
        env = dict(self.env)
        env["EXSOURCE_PARALLEL"] = str(parallel)
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            env,
        )
        self.assertEqual(code, 0, err)
        skips = json.loads((rd / "skips.json").read_text(encoding="utf-8"))
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        keys = [d["key"] for d in new.get("docs") or []]
        return skips, keys

    def test_chase_dispatches_run_concurrently(self) -> None:
        run_id, rd = self._new_run("chasepar")
        self._seed_two_chase_partners(rd)
        barrier = threading.Barrier(2)
        barrier_ok = threading.Event()
        real = run.run_dispatch

        def fake(
            source_id: str,
            brief: Path,
            out: Path,
            cwd: Path,
            shelf: Path,
            classes_csv: str,
            genre_csv: str,
            question: str,
            inspect_out: Path | None,
            substitute: str | None = None,
        ) -> dict[str, Any]:
            if source_id.endswith("-chase") or source_id == "web-chase":
                try:
                    barrier.wait(timeout=8)
                    barrier_ok.set()
                except threading.BrokenBarrierError:
                    pass
            return real(
                source_id,
                brief,
                out,
                cwd,
                shelf,
                classes_csv,
                genre_csv,
                question,
                inspect_out,
                substitute,
            )

        env = dict(self.env)
        env["EXSOURCE_PARALLEL"] = "2"
        try:
            run.run_dispatch = fake
            code, _out, err = _run(
                ["wave", "--shelf", str(self.shelf), "--run", run_id],
                env,
            )
        finally:
            run.run_dispatch = real
        self.assertEqual(code, 0, err)
        self.assertTrue(barrier_ok.is_set(), "chase barrier was not reached")
        self.assertFalse(barrier.broken)

    def test_chase_parallel_preserves_skips_and_new_order(self) -> None:
        serial_skips, serial_keys = self._wave_two_chase_partners("chaseord1", 1)
        parallel_skips, parallel_keys = self._wave_two_chase_partners("chaseord2", 2)
        self.assertEqual(serial_skips, parallel_skips)
        self.assertEqual(serial_keys, parallel_keys)


class StudyGuideTests(unittest.TestCase):
    """F17: rank writes study.<lang>.md; qa records [Qn]."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.shelf = Path(self.tmp.name) / "shelf"
        (self.shelf / "rows").mkdir(parents=True)
        self.env = _fake_env()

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
        return out.strip(), self.shelf / "runs" / out.strip()

    def _seed_study_wave(
        self, rd: Path, wave: int = 1, docs: list[dict[str, Any]] | None = None
    ) -> list[str]:
        if docs is None:
            docs = [
                {
                    "key": "gh:x/y",
                    "url": "https://github.com/x/y",
                    "title": "repo",
                    "class": "code-github",
                    "grade": "B",
                    "source": "code-github",
                    "rank": None,
                },
                {
                    "key": "gh:x/y/README.md",
                    "url": "https://github.com/x/y/blob/main/README.md",
                    "title": "readme",
                    "class": "code-github",
                    "grade": "B",
                    "source": "code-github",
                    "same-project": "gh:x/y",
                    "rank": None,
                },
                {
                    "key": "hf:a/b",
                    "url": "https://huggingface.co/a/b",
                    "title": "model",
                    "class": "hf",
                    "grade": "A",
                    "source": "hf",
                    "rank": None,
                },
                {
                    "key": "x:123",
                    "url": "https://x.com/u/status/123",
                    "title": "x post",
                    "class": "community-x",
                    "origin-class": "community-x",
                    "origin-key": "x:123",
                    "grade": "C",
                    "source": "community-x",
                    "rank": None,
                },
            ]
        wp = rd / "waves" / f"{wave:02d}"
        _write(
            wp / "new.json",
            {
                "wave": wave,
                "docs": docs,
                "counts": {
                    "returned": len(docs),
                    "deduped": len(docs),
                    "new": len(docs),
                },
            },
        )
        for sid in {str(d.get("source") or "") for d in docs if d.get("source")}:
            _write(
                wp / "dispatch" / f"{sid}.json",
                {"source": sid, "ok": True, "payload": {"docs": []}},
            )
        return [d["key"] for d in docs]

    def _rank(
        self,
        run_id: str,
        rd: Path,
        keys: list[str],
        extra: list[str] | None = None,
        wave: int = 1,
    ) -> tuple[int, str, str]:
        order = Path(self.tmp.name) / "order.json"
        _write(order, keys)
        argv = [
            "rank",
            "--shelf",
            str(self.shelf),
            "--run",
            run_id,
            "--wave",
            f"{wave:02d}",
            "--order",
            str(order),
        ]
        if extra:
            argv.extend(extra)
        return _run(argv, self.env)

    def test_f17_rank_writes_study_skeleton(self) -> None:
        run_id, rd = self._new_run("f17skel")
        keys = self._seed_study_wave(rd)
        code, _out, err = self._rank(run_id, rd, keys)
        self.assertEqual(code, 0, err)
        study = rd / "waves" / "01" / "study.en.md"
        self.assertTrue(study.is_file(), study)
        text = study.read_text(encoding="utf-8")
        self.assertIn("# 第 01 波 ── study guide(新規 4 件を project 単位で)", text)
        self.assertIn("何を調べたか: exsource dry run", text)
        self.assertIn("この波で聞いた source: code-github,community-x,hf", text)
        self.assertIn("判断基準(平文で): {{criteria}}", text)
        self.assertIn("## 節 1: gh:x/y(2 件、grade B)", text)
        self.assertIn("含まれる文書: gh:x/y, gh:x/y/README.md", text)
        self.assertIn("## 節 2: hf:a/b(1 件、grade A)", text)
        self.assertIn("含まれる文書: hf:a/b", text)
        self.assertIn("## 節 3: x:123(1 件、grade C)", text)
        self.assertNotIn("## 節 4:", text)
        self.assertIn("何を出したか: {{shipped}}", text)
        self.assertIn("数字: {{numbers}}", text)
        self.assertIn("planner 案: {{proposal}}", text)
        self.assertIn("- x:123 (community-x, grade C): {{disposition}}", text)
        self.assertIn("{{off_axis}}", text)
        self.assertIn("Q1: {{q1}}", text)
        self.assertIn("Q2: {{q2}}", text)
        self.assertIn("Q3: {{q3}}", text)
        self.assertIn("Q4: {{q4}}", text)
        self.assertIn("--question", text)

    def test_f17_rank_study_exists_leaves_file(self) -> None:
        run_id, rd = self._new_run("f17exists")
        keys = self._seed_study_wave(rd)
        code, _out, err = self._rank(run_id, rd, keys)
        self.assertEqual(code, 0, err)
        study = rd / "waves" / "01" / "study.en.md"
        study.write_text(study.read_text(encoding="utf-8") + "\nPLANNER-FILL\n", encoding="utf-8")
        code, _out, err = self._rank(run_id, rd, keys)
        self.assertEqual(code, 0, err)
        self.assertIn("STUDY-EXISTS", err)
        self.assertIn(str(study), err)
        self.assertIn("PLANNER-FILL", study.read_text(encoding="utf-8"))

    def test_f17_rank_restudy_overwrites(self) -> None:
        run_id, rd = self._new_run("f17restudy")
        keys = self._seed_study_wave(rd)
        code, _out, err = self._rank(run_id, rd, keys)
        self.assertEqual(code, 0, err)
        study = rd / "waves" / "01" / "study.en.md"
        study.write_text(study.read_text(encoding="utf-8") + "\nPLANNER-FILL\n", encoding="utf-8")
        code, _out, err = self._rank(run_id, rd, keys, extra=["--restudy"])
        self.assertEqual(code, 0, err)
        self.assertNotIn("STUDY-EXISTS", err)
        text = study.read_text(encoding="utf-8")
        self.assertNotIn("PLANNER-FILL", text)
        self.assertIn("## 節 1: gh:x/y(2 件、grade B)", text)
        self.assertIn("Q1: {{q1}}", text)

    def test_f17_rank_zero_new_writes_no_study(self) -> None:
        run_id, rd = self._new_run("f17zero")
        wp = rd / "waves" / "00"
        _write(wp / "new.json", {"wave": 0, "docs": [], "counts": {"new": 0}})
        code, _out, err = self._rank(run_id, rd, [], wave=0)
        self.assertEqual(code, 0, err)
        self.assertFalse((wp / "study.en.md").is_file())

    def test_r7_chased_doc_in_project_not_sns(self) -> None:
        run_id, rd = self._new_run("r7sns")
        docs = [
            {
                "key": "gh:ex/repo",
                "url": "https://github.com/ex/repo",
                "title": "chased repo",
                "class": "code-github",
                "origin-class": "community-reddit",
                "origin-key": "reddit.com/r/x/comments/abc/t",
                "grade": "B",
                "source": "community-reddit",
                "rank": None,
            }
        ]
        keys = self._seed_study_wave(rd, docs=docs)
        code, _out, err = self._rank(run_id, rd, keys)
        self.assertEqual(code, 0, err)
        text = (rd / "waves" / "01" / "study.en.md").read_text(encoding="utf-8")
        self.assertIn("## 節 1: gh:ex/repo", text)
        self.assertIn(
            "含まれる文書: gh:ex/repo (origin reddit.com/r/x/comments/abc/t)",
            text,
        )
        sns_at = text.find("## SNS")
        self.assertGreater(sns_at, 0, text)
        self.assertNotIn("gh:ex/repo", text[sns_at:])
        self.assertNotIn("community-reddit", text[sns_at:])

    def test_r8_word_only_docs_omitted_from_study(self) -> None:
        run_id, rd = self._new_run("r8word")
        docs = [
            {
                "key": "gh:x/y",
                "url": "https://github.com/x/y",
                "title": "repo",
                "class": "code-github",
                "grade": "B",
                "source": "code-github",
                "rank": None,
            },
            {
                "key": "example.com/word",
                "url": "https://example.com/word",
                "title": "word only",
                "class": "shelf",
                "grade": "B",
                "source": "shelf",
                "seen-in-shelf-word-only": True,
                "rank": None,
            },
        ]
        keys = self._seed_study_wave(rd, docs=docs)
        code, _out, err = self._rank(run_id, rd, keys)
        self.assertEqual(code, 0, err)
        text = (rd / "waves" / "01" / "study.en.md").read_text(encoding="utf-8")
        self.assertIn("# 第 01 波 ── study guide(新規 1 件を project 単位で)", text)
        self.assertIn("## 節 1: gh:x/y", text)
        self.assertNotIn("example.com/word", text)
        self.assertNotIn("## 節 2:", text)

    def test_r9_study_file_names_question_flag(self) -> None:
        run_id, rd = self._new_run("r9qflag")
        keys = self._seed_study_wave(rd)
        code, _out, err = self._rank(run_id, rd, keys)
        self.assertEqual(code, 0, err)
        text = (rd / "waves" / "01" / "study.en.md").read_text(encoding="utf-8")
        self.assertIn("--question", text)
        self.assertIn("run.py qa --note --said --question Qn", text)

    def test_r13_rank_wave_00_writes_no_study(self) -> None:
        run_id, rd = self._new_run("r13w0")
        keys = self._seed_study_wave(rd, wave=0)
        code, _out, err = self._rank(run_id, rd, keys, wave=0)
        self.assertEqual(code, 0, err)
        self.assertFalse((rd / "waves" / "00" / "study.en.md").is_file())
        self.assertNotIn("STUDY-EXISTS", err)
        self.assertNotIn("STUDY-NONE", err)

    def test_r15_rank_all_word_only_prints_study_none(self) -> None:
        run_id, rd = self._new_run("r15none")
        docs = [
            {
                "key": "example.com/word",
                "url": "https://example.com/word",
                "title": "word only",
                "class": "shelf",
                "grade": "B",
                "source": "shelf",
                "seen-in-shelf-word-only": True,
                "rank": None,
            }
        ]
        keys = self._seed_study_wave(rd, docs=docs)
        code, _out, err = self._rank(run_id, rd, keys)
        self.assertEqual(code, 0, err)
        self.assertFalse((rd / "waves" / "01" / "study.en.md").is_file())
        self.assertIn("STUDY-NONE waves/01 all word-only", err)

    def test_f17_qa_question_said_writes_tag(self) -> None:
        run_id, rd = self._new_run("f17q2")
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--question",
                "Q2",
                "--said",
                "drop the hf model",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        qa = (rd / "waves" / "00" / "qa.md").read_text(encoding="utf-8")
        self.assertIn("[Q2]", qa)
        self.assertIn("drop the hf model", qa)
        self.assertIn("[owner]", qa)

    def test_f17_qa_question_without_said_exits_2(self) -> None:
        run_id, rd = self._new_run("f17qnos")
        code, _out, err = _run(
            [
                "qa",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "00",
                "--question",
                "Q1",
            ],
            self.env,
        )
        self.assertEqual(code, 2)
        self.assertIn("QUESTION-NEEDS-SAID", err)
        self.assertFalse((rd / "waves" / "00" / "qa.md").is_file())


class ParsePublishedTests(unittest.TestCase):
    def test_calendar_and_offset(self) -> None:
        date, bad = run.parse_published("2026-04-01")
        self.assertEqual(date.isoformat(), "2026-04-01")
        self.assertFalse(bad)
        date, bad = run.parse_published("2026-04-01T00:00:00Z")
        self.assertEqual(date.isoformat(), "2026-04-01")
        self.assertFalse(bad)
        date, bad = run.parse_published("2026-04-01T00:30:00+02:00")
        self.assertEqual(date.isoformat(), "2026-03-31")
        self.assertFalse(bad)
        date, bad = run.parse_published("2026-03-31T23:00:00-02:00")
        self.assertEqual(date.isoformat(), "2026-04-01")
        self.assertFalse(bad)
        date, bad = run.parse_published("2026-04-01T12:00:00.500Z")
        self.assertEqual(date.isoformat(), "2026-04-01")
        self.assertFalse(bad)
        date, bad = run.parse_published(None)
        self.assertIsNone(date)
        self.assertFalse(bad)
        date, bad = run.parse_published("not-a-date")
        self.assertIsNone(date)
        self.assertTrue(bad)


class SinceWindowTests(unittest.TestCase):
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

    def test_wave_drops_before_since_keeps_null(self) -> None:
        code, out, err = _run(
            [
                "new",
                "--shelf",
                str(self.shelf),
                "--question",
                QUESTION,
                "--target",
                "since-wave",
                "--genre",
                "dry",
                "--since",
                "2026-04-01",
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        run_id = out.strip()
        rd = self.shelf / "runs" / run_id
        _write(
            rd / "waves" / "00" / "new.json",
            {"wave": 0, "docs": [], "counts": {"returned": 0, "deduped": 0, "new": 0}},
        )
        _write(
            rd / "waves" / "00" / "next.json",
            {
                "wave": 1,
                "classes": ["literature"],
                "focus": "",
                "site": None,
                "probe-sites": [],
                "queries-hint": [],
            },
        )
        qpath = Path(self.tmp.name) / "since-wave.json"
        _write(
            qpath,
            {
                "wave": 1,
                "shared": [{"text": QUESTION, "lang": "en"}],
                "per-class": {},
                "focus": "",
            },
        )
        code, _out, err = _run(
            [
                "queries",
                "--shelf",
                str(self.shelf),
                "--run",
                run_id,
                "--wave",
                "01",
                "--file",
                str(qpath),
            ],
            self.env,
        )
        self.assertEqual(code, 0, err)
        _write_env(
            self.envdir,
            "literature",
            [
                _payload_doc(
                    url="https://example.com/old",
                    title="old",
                    **{"class": "literature", "published": "2026-03-15"},
                ),
                _payload_doc(
                    url="https://example.com/on-since",
                    title="on since",
                    **{"class": "literature", "published": "2026-04-01"},
                ),
                _payload_doc(
                    url="https://example.com/undated",
                    title="undated",
                    **{"class": "literature", "published": None},
                ),
                _payload_doc(
                    url="https://example.com/bad-date",
                    title="bad date",
                    **{"class": "literature", "published": "not-a-date"},
                ),
                _payload_doc(
                    url="https://example.com/offset-old",
                    title="offset old",
                    **{
                        "class": "literature",
                        "published": "2026-04-01T00:30:00+02:00",
                    },
                ),
            ],
        )
        code, _out, err = _run(
            ["wave", "--shelf", str(self.shelf), "--run", run_id],
            self.env,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("PUBLISHED-UNPARSEABLE literature example.com/bad-date not-a-date", err)
        new = json.loads((rd / "waves" / "01" / "new.json").read_text(encoding="utf-8"))
        keys = [d["key"] for d in new["docs"]]
        self.assertEqual(
            keys,
            ["example.com/on-since", "example.com/undated", "example.com/bad-date"],
        )
        by_key = {d["key"]: d for d in new["docs"]}
        self.assertEqual(by_key["example.com/on-since"]["published"], "2026-04-01")
        self.assertIsNone(by_key["example.com/undated"]["published"])
        self.assertEqual(by_key["example.com/bad-date"]["published"], "not-a-date")
        self.assertEqual(new["counts"]["returned"], 5)
        self.assertEqual(new["counts"]["before-since"], 2)
        self.assertEqual(new["counts"]["undated"], 2)
        self.assertEqual(new["counts"]["new"], 3)
        dropped = json.loads(
            (rd / "waves" / "01" / "dropped-before-since.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            dropped,
            [
                {
                    "key": "example.com/old",
                    "class": "literature",
                    "published": "2026-03-15",
                    "since": "2026-04-01",
                },
                {
                    "key": "example.com/offset-old",
                    "class": "literature",
                    "published": "2026-04-01T00:30:00+02:00",
                    "since": "2026-04-01",
                },
            ],
        )


if __name__ == "__main__":
    unittest.main()


class FreshDateTests(unittest.TestCase):
    def test_fresh_is_later_of_updated_and_published(self) -> None:
        self.assertEqual(
            run.fresh_date({"published": "2026-03-01", "updated": "2026-05-09"}),
            "2026-05-09",
        )
        self.assertEqual(
            run.fresh_date({"published": "2026-06-01T10:00:00Z", "updated": "2026-05-09"}),
            "2026-06-01",
        )

    def test_fresh_falls_back_and_nulls(self) -> None:
        self.assertEqual(run.fresh_date({"published": "2026-03-01", "updated": None}), "2026-03-01")
        self.assertEqual(run.fresh_date({"published": None, "updated": "not-a-date"}), None)
        self.assertEqual(run.fresh_date({}), None)

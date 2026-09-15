#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0, str(SCRIPTS))

import gate  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
WAYBACK = "https://web.archive.org/web/20200101000000/https://example.com/doc"


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = gate.main(argv)
    return code, out.getvalue(), err.getvalue()


def _write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, str):
        path.write_text(obj, encoding="utf-8")
    else:
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _knowledge_row(run_id: str, **over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": f"{run_id}-shelf-001",
        "shelf": "knowledge",
        "target": "ex-source-fleet",
        "genre": ["horror"],
        "class": "shelf",
        "grade": "A",
        "claim": "A documented silhouette pipeline.",
        "master": {"who": "Example Studio", "shipped": "Example title"},
        "source-urls": [WAYBACK],
        "source-grades": ["A"],
        "run": run_id,
        "wave": 0,
        "path": None,
        "claimed-output": None,
        "smoke": None,
        "skip-reason": None,
        "added": "import",
        "rank-at-adoption": 1,
        "explanation": "Adopted from the shelf search hit.",
        "candidate-api": None,
    }
    row.update(over)
    return row


def _study_md(*, section: bool = True, questions: list[str] | None = None) -> str:
    if questions is None:
        questions = ["keep the shelf hit?"]
    lines = [
        "# 第 00 波 ── study guide(新規 1 件を project 単位で)",
        "",
        "## 前置き",
        "",
        "何を調べたか: exsource dry run",
        "この波で聞いた source: shelf",
        "判断基準(平文で): keep A/B",
        "",
    ]
    if section:
        lines.extend(
            [
                "## 節 1: k1(1 件、grade A)",
                "",
                "何を出したか: Example title",
                "数字: none",
                "含まれる文書: k1",
                "planner 案: keep(採る / 落とす / 保留)",
                "",
            ]
        )
    lines.extend(
        [
            "## SNS で話題の project",
            "",
            "## 主軸外",
            "",
            "none",
            "",
            "## 質問(一問一答、最大 4 問)",
            "",
        ]
    )
    for i, q in enumerate(questions, 1):
        lines.append(f"Q{i}: {q}")
    lines.append("")
    return "\n".join(lines)


def _payload() -> dict[str, Any]:
    return {
        "source": "shelf",
        "question": "q",
        "sent": [],
        "docs": [
            {
                "url": WAYBACK,
                "title": "shelf hit",
                "class": "shelf",
                "grade": "A",
                "fetched": True,
                "master": {"who": "Example Studio", "shipped": "Example title"},
                "why": "shelf row",
                "terminal-url": None,
                "needs-chase": False,
                "lang": "en",
                "api": None,
                "published": None,
                "updated": None,
            }
        ],
        "rejected": [],
        "skip-reason": None,
        "tools_count": 0,
        "tools_list": [],
    }


def build_pass(root: Path, run_id: str = "r-test-dry") -> Path:
    shelf = root / "shelf"
    rows = shelf / "rows"
    rd = shelf / "runs" / run_id
    wave = rd / "waves" / "00"
    disp = wave / "dispatch"
    rows.mkdir(parents=True)
    disp.mkdir(parents=True)
    payload = _payload()
    _write(
        disp / "shelf.json",
        {
            "source": "shelf",
            "runtime": "local",
            "ok": True,
            "hole": None,
            "payload": payload,
        },
    )
    _write(
        wave / "new.json",
        {
            "wave": 0,
            "docs": [
                {
                    "key": "k1",
                    "class": "shelf",
                    "grade": "A",
                    "seen-in-shelf": None,
                }
            ],
        },
    )
    _write(wave / "explain.md", "claim: a documented method\n\nbody\n")
    _write(wave / "study.en.md", _study_md())
    _write(
        rd / "question.json",
        {
            "question": "exsource dry run",
            "target": "dry",
            "genre": ["dry"],
            "classes": ["shelf"],
        },
    )
    _write(wave / "stop.json", {"by": "skill"})
    _write(rd / "stop.json", {"by": "skill"})
    _write(rd / "ranking.json", {"entries": [{"key": "k1", "status": "adopted", "row": f"{run_id}-shelf-001"}]})
    _write(rd / "rejects.json", [])
    skips = []
    for cid in gate.active_stub_ids():
        if cid == "shelf":
            continue
        skips.append({"class": cid, "wave": 0, "reason": "not dispatched this wave"})
    _write(rd / "skips.json", skips)
    row = _knowledge_row(run_id)
    _write(rows / f"{row['id']}.json", row)
    return shelf


class SourcesIdsTests(unittest.TestCase):
    def test_ids_match_fixture(self) -> None:
        expected = (FIXTURES / "sources-ids.txt").read_text(encoding="utf-8").strip().splitlines()
        got = []
        for row in gate.load_sources():
            bind = row["bind"] if row["bind"] is not None else "null"
            chase = "true" if row["chase-partner"] else "false"
            got.append(f"{row['id']} {row['status']} {bind} {chase}")
        self.assertEqual(sorted(got), expected)

    def test_r6_chase_partner_agrees_with_chase(self) -> None:
        for row in gate.load_sources():
            self.assertEqual(
                bool(row.get("chase")),
                row.get("chase-partner", False),
                row.get("id"),
            )


class SkillMdContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")

    def test_r10_language_invariant_names_study_template(self) -> None:
        self.assertIn("`templates/explain.md`", self.text)
        self.assertIn("`templates/qa.md`", self.text)
        self.assertIn("`templates/study.md`", self.text)
        invariant = [
            line
            for line in self.text.splitlines()
            if "`templates/explain.md`" in line and "`templates/qa.md`" in line
        ]
        self.assertTrue(invariant, "language invariant line missing")
        self.assertIn("`templates/study.md`", invariant[0])

    def test_r11_skips_rule_records_chase_hole(self) -> None:
        self.assertIn(
            "except a chase dispatch that was a hole, which writes `hole: <text>` under the partner id",
            self.text,
        )

    def test_r12_drop_word_only_documents_not_live(self) -> None:
        self.assertIn("`--drop-word-only`", self.text)
        self.assertIn("NOT-LIVE", self.text)
        self.assertIn("not yet in ranking.json", self.text)

    def test_r13_study_starts_at_wave_01(self) -> None:
        self.assertIn("starting at wave 01", self.text)
        self.assertIn("wave 00 is the shelf-only wave", self.text)

    def test_r15_skill_md_names_study_none(self) -> None:
        self.assertIn("STUDY-NONE", self.text)
        blob = self.text.replace("\n", " ")
        marker = "`qa --drop-word-only`"
        self.assertIn(marker, blob)
        i = blob.index(marker)
        start = blob.rfind(". ", 0, i)
        start = 0 if start < 0 else start + 2
        end = blob.find(". ", i)
        sentence = blob[start:] if end < 0 else blob[start:end]
        self.assertIn("`--continue`", sentence)
        self.assertIn("`--stop`", sentence)


class PassFixtureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.run_id = "r-test-dry"
        self.shelf = build_pass(self.root, self.run_id)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_each_check_passes(self) -> None:
        for name in gate.CHECK_NAMES:
            code, out, err = _run(
                ["check", name, "--shelf", str(self.shelf), "--run", self.run_id]
            )
            self.assertEqual(code, 0, f"{name}: {out}{err}")
            self.assertTrue(out.startswith(f"PASS {name}"), out)

    def test_all_pass(self) -> None:
        code, out, err = _run(
            ["all", "--shelf", str(self.shelf), "--run", self.run_id]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("GATE PASS", out)


class BlockFixtureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.run_id = "r-test-dry"
        self.shelf = build_pass(self.root, self.run_id)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _check(self, name: str) -> tuple[int, str]:
        code, out, err = _run(
            ["check", name, "--shelf", str(self.shelf), "--run", self.run_id]
        )
        return code, out + err

    def test_class_coverage_missing_skip(self) -> None:
        path = self.shelf / "runs" / self.run_id / "skips.json"
        skips = json.loads(path.read_text(encoding="utf-8"))
        skips = [s for s in skips if s["class"] != "literature"]
        path.write_text(json.dumps(skips) + "\n", encoding="utf-8")
        code, out = self._check("class_coverage")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK class_coverage"), out)
        self.assertIn("literature", out)

    def test_skip_log_complete_missing(self) -> None:
        path = self.shelf / "runs" / self.run_id / "skips.json"
        skips = json.loads(path.read_text(encoding="utf-8"))
        skips = [s for s in skips if s["class"] != "forums"]
        path.write_text(json.dumps(skips) + "\n", encoding="utf-8")
        code, out = self._check("skip_log_complete")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK skip_log_complete"), out)
        self.assertIn("forums", out)

    def test_adopt_min_no_rows(self) -> None:
        for path in (self.shelf / "rows").glob("*.json"):
            path.unlink()
        code, out = self._check("adopt_min")
        self.assertEqual(code, 1)
        self.assertIn("adopt_min no rows for run", out)

    def test_sources_fetchable_non_wayback(self) -> None:
        row_path = self.shelf / "rows" / f"{self.run_id}-shelf-001.json"
        row = json.loads(row_path.read_text(encoding="utf-8"))
        row["source-urls"] = ["https://example.invalid/missing"]
        row_path.write_text(json.dumps(row) + "\n", encoding="utf-8")

        def boom(url: str) -> int:
            raise RuntimeError("blocked")

        orig = gate.http_status
        gate.http_status = boom  # type: ignore[assignment]
        try:
            code, out = self._check("sources_fetchable")
        finally:
            gate.http_status = orig
        self.assertEqual(code, 1)
        # a network-level error says nothing about the page: a decision, not a block
        self.assertTrue(out.startswith("REQUIRES_DECISION sources_fetchable blocked 1"), out)

    def test_shelf_split_bad_kind(self) -> None:
        row_path = self.shelf / "rows" / f"{self.run_id}-shelf-001.json"
        row = json.loads(row_path.read_text(encoding="utf-8"))
        row["shelf"] = "other"
        row_path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        code, out = self._check("shelf_split")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK shelf_split"), out)

    def test_smoke_isolated_inside_harness(self) -> None:
        row = _knowledge_row(
            self.run_id,
            id="tx-inside",
            shelf="transplant",
            path="~/ex-source-fleet-smoke-m1/lit-sm-04",
            smoke={
                "log": "ok",
                "isolated-cwd": str(Path.home() / "harness" / "inside"),
            },
            run="import",
            explanation=None,
        )
        _write(self.shelf / "rows" / "tx-inside.json", row)
        code, out = self._check("smoke_isolated")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK smoke_isolated"), out)
        self.assertIn("inside", out)

    def test_wave_records_missing_explain(self) -> None:
        path = self.shelf / "runs" / self.run_id / "waves" / "00" / "explain.md"
        path.unlink()
        code, out = self._check("wave_records")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK wave_records"), out)

    def test_rejects_unreasoned(self) -> None:
        path = self.shelf / "runs" / self.run_id / "rejects.json"
        path.write_text(json.dumps([{"url": "https://example.com", "reason": ""}]) + "\n")
        code, out = self._check("rejects_reasoned")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK rejects_reasoned"), out)

    def test_ranking_extra_key(self) -> None:
        path = self.shelf / "runs" / self.run_id / "ranking.json"
        path.write_text(
            json.dumps({"entries": [{"key": "k1"}, {"key": "extra"}]}) + "\n"
        )
        code, out = self._check("ranking_consistent")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK ranking_consistent"), out)

    def test_stop_recorded_missing(self) -> None:
        path = self.shelf / "runs" / self.run_id / "stop.json"
        path.unlink()
        code, out = self._check("stop_recorded")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK stop_recorded"), out)

    def test_f18_stop_recorded_accepts_planner(self) -> None:
        path = self.shelf / "runs" / self.run_id / "stop.json"
        path.write_text(json.dumps({"by": "planner"}) + "\n", encoding="utf-8")
        code, out = self._check("stop_recorded")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("PASS stop_recorded"), out)
        self.assertIn("planner", out)

    def test_rows_explained_empty(self) -> None:
        row_path = self.shelf / "rows" / f"{self.run_id}-shelf-001.json"
        row = json.loads(row_path.read_text(encoding="utf-8"))
        row["explanation"] = ""
        row_path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        code, out = self._check("rows_explained")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK rows_explained"), out)

    def test_all_block_count(self) -> None:
        path = self.shelf / "runs" / self.run_id / "stop.json"
        path.unlink()
        code, out, err = _run(
            ["all", "--shelf", str(self.shelf), "--run", self.run_id]
        )
        self.assertEqual(code, 1)
        self.assertIn("GATE BLOCK n=", out)


class PublishedInWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.run_id = "r-test-dry"
        self.shelf = build_pass(Path(self.tmp.name), self.run_id)
        self.rd = self.shelf / "runs" / self.run_id
        self.row_path = self.shelf / "rows" / f"{self.run_id}-shelf-001.json"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _question(self, **over: Any) -> None:
        path = self.rd / "question.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(over)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def _row(self, **over: Any) -> None:
        row = json.loads(self.row_path.read_text(encoding="utf-8"))
        row.update(over)
        self.row_path.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")

    def _add_row(self, **over: Any) -> dict[str, Any]:
        row = _knowledge_row(self.run_id, **over)
        _write(self.shelf / "rows" / f"{row['id']}.json", row)
        return row

    def _check(self) -> tuple[int, str]:
        code, out, err = _run(
            [
                "check",
                "published_in_window",
                "--shelf",
                str(self.shelf),
                "--run",
                self.run_id,
            ]
        )
        return code, out + err

    def test_since_none_passes_with_undated_count(self) -> None:
        code, out = self._check()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip(), "PASS published_in_window since none rows 1 undated 1")

    def test_since_set_all_dated_in_window(self) -> None:
        self._question(since="2026-04-01")
        self._row(published="2026-04-01")
        code, out = self._check()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip(), "PASS published_in_window since 2026-04-01 rows 1")

    def test_since_set_undated_requires_decision(self) -> None:
        self._question(since="2026-04-01")
        self._row(published=None)
        self._add_row(
            id=f"{self.run_id}-literature-001",
            **{"class": "literature"},
        )
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertEqual(
            out.strip(),
            "REQUIRES_DECISION published_in_window since 2026-04-01 "
            "undated 2 of 2 classes literature=1,shelf=1",
        )
        code, out, err = _run(
            ["all", "--shelf", str(self.shelf), "--run", self.run_id]
        )
        self.assertEqual(code, 0, out + err)
        self.assertTrue(
            out.strip().splitlines()[-1].startswith("GATE PASS decisions=1"), out
        )

    def test_since_set_before_window_blocks(self) -> None:
        self._question(since="2026-04-01")
        self._row(id="z-old", published="2026-03-15")
        self._add_row(id="a-old", published="2026-03-01", **{"class": "literature"})
        self._add_row(id="undated-row", published=None)
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertEqual(
            out.strip(),
            "BLOCK published_in_window since 2026-04-01 before-window 2 a-old,z-old",
        )
        self.assertNotIn("REQUIRES_DECISION", out)
        code, out, err = _run(
            ["all", "--shelf", str(self.shelf), "--run", self.run_id]
        )
        self.assertEqual(code, 1, out + err)
        self.assertIn("GATE BLOCK n=1", out)

    def test_malformed_published_counts_as_undated(self) -> None:
        self._question(since="2026-04-01")
        self._row(published="not-a-date")
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertEqual(
            out.strip(),
            "REQUIRES_DECISION published_in_window since 2026-04-01 "
            "undated 1 of 1 classes shelf=1",
        )
        self.assertNotIn("before-window", out)


class RowsExplainedLiveTests(unittest.TestCase):
    def test_section_required_when_not_dry(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            run_id = "r-live"
            shelf = build_pass(Path(tmp.name), run_id="r-test-dry")
            rd_old = shelf / "runs" / "r-test-dry"
            rd_new = shelf / "runs" / run_id
            shutil.move(str(rd_old), str(rd_new))
            row_path = shelf / "rows" / "r-test-dry-shelf-001.json"
            row = json.loads(row_path.read_text(encoding="utf-8"))
            row["id"] = "existing-01"
            row["run"] = "import"
            row["explanation"] = "original"
            new_path = shelf / "rows" / "existing-01.json"
            row_path.rename(new_path)
            new_path.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
            live_row = _knowledge_row(run_id, explanation="live adopt")
            _write(shelf / "rows" / f"{live_row['id']}.json", live_row)
            new_json = rd_new / "waves" / "00" / "new.json"
            data = json.loads(new_json.read_text(encoding="utf-8"))
            data["docs"][0]["seen-in-shelf"] = "existing-01"
            new_json.write_text(json.dumps(data) + "\n", encoding="utf-8")
            code, out, err = _run(
                ["check", "rows_explained", "--shelf", str(shelf), "--run", run_id]
            )
            self.assertEqual(code, 1, out + err)
            self.assertIn("no-section", out)
        finally:
            tmp.cleanup()


class _FakeHttpResp:
    def __init__(self, status: int) -> None:
        self.status = status

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> "_FakeHttpResp":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _http_error(url: str, code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, code, "error", hdrs=None, fp=io.BytesIO())


class HttpStatusRetryTests(unittest.TestCase):
    """HEAD error statuses are retried with GET; GET status is recorded."""

    def setUp(self) -> None:
        self.orig = urllib.request.urlopen

    def tearDown(self) -> None:
        urllib.request.urlopen = self.orig

    def test_head_404_get_200_returns_200(self) -> None:
        def fake(req: urllib.request.Request, timeout: float | None = None) -> _FakeHttpResp:
            if req.get_method() == "HEAD":
                raise _http_error(req.full_url, 404)
            return _FakeHttpResp(200)

        urllib.request.urlopen = fake  # type: ignore[assignment]
        self.assertEqual(
            gate.http_status("https://www.googleapis.com/discovery/v1/apis/youtube/v3/rest"),
            200,
        )

    def test_head_404_get_404_returns_404(self) -> None:
        calls: list[str] = []

        def fake(req: urllib.request.Request, timeout: float | None = None) -> _FakeHttpResp:
            calls.append(req.get_method())
            raise _http_error(req.full_url, 404)

        urllib.request.urlopen = fake  # type: ignore[assignment]
        self.assertEqual(gate.http_status("https://example.org/gone"), 404)
        self.assertEqual(calls, ["HEAD", "GET"])


class SourcesFetchableTests(unittest.TestCase):
    """F14: bot-blocked hosts are a decision, gone pages a block, probes cached, Wayback covers."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.run_id = "r-test-dry"
        self.shelf = build_pass(Path(self.tmp.name), run_id=self.run_id)
        self.row_path = self.shelf / "rows" / f"{self.run_id}-shelf-001.json"
        self.orig = gate.http_status

    def tearDown(self) -> None:
        gate.http_status = self.orig  # type: ignore[assignment]
        self.tmp.cleanup()

    def _urls(self, urls: list[str]) -> None:
        row = json.loads(self.row_path.read_text(encoding="utf-8"))
        row["source-urls"] = urls
        self.row_path.write_text(json.dumps(row) + "\n", encoding="utf-8")

    def _check(self) -> tuple[int, str]:
        code, out, err = _run(["check", "sources_fetchable", "--shelf", str(self.shelf), "--run", self.run_id])
        return code, out + err

    def test_403_is_decision_not_block(self) -> None:
        self._urls(["https://www.zhihu.com/question/1"])
        gate.http_status = lambda url: 403  # type: ignore[assignment]
        code, out = self._check()
        self.assertTrue(out.startswith("REQUIRES_DECISION sources_fetchable blocked 1 ok 0"), out)
        self.assertIn("hosts www.zhihu.com", out)
        code, out, err = _run(["all", "--shelf", str(self.shelf), "--run", self.run_id])
        self.assertEqual(code, 0, out + err)
        self.assertTrue(out.strip().splitlines()[-1].startswith("GATE PASS decisions=1"), out)

    def test_404_is_block(self) -> None:
        self._urls(["https://example.org/gone"])
        gate.http_status = lambda url: 404  # type: ignore[assignment]
        code, out = self._check()
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("BLOCK sources_fetchable gone 1 blocked 0 ok 0"), out)

    def test_network_error_is_not_cached(self) -> None:
        self._urls(["https://github.com/x/y"])

        def dns(url: str) -> int:
            raise RuntimeError("nodename nor servname provided")

        gate.http_status = dns  # type: ignore[assignment]
        code, out = self._check()
        self.assertTrue(out.startswith("REQUIRES_DECISION sources_fetchable blocked 1"), out)
        cache_path = self.shelf / "runs" / self.run_id / gate.PROBE_CACHE
        cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.is_file() else {}
        self.assertNotIn("https://github.com/x/y", cache)
        gate.http_status = lambda url: 200  # type: ignore[assignment]
        code, out = self._check()
        self.assertEqual(code, 0, out)

    def test_probe_is_cached_per_run(self) -> None:
        self._urls(["https://www.zhihu.com/question/1"])
        gate.http_status = lambda url: 403  # type: ignore[assignment]
        self._check()
        cache = json.loads((self.shelf / "runs" / self.run_id / gate.PROBE_CACHE).read_text(encoding="utf-8"))
        self.assertEqual(cache["https://www.zhihu.com/question/1"]["status"], 403)

        def boom(url: str) -> int:
            raise AssertionError("network must not be touched while the cache is fresh")

        gate.http_status = boom  # type: ignore[assignment]
        code, out = self._check()
        self.assertTrue(out.startswith("REQUIRES_DECISION sources_fetchable blocked 1 ok 0 cached 1"), out)

    def test_wayback_copy_covers_original(self) -> None:
        orig = "https://old.reddit.com/r/x/comments/1"
        self._urls([orig, f"https://web.archive.org/web/20240101000000/{orig}"])

        def boom(url: str) -> int:
            raise AssertionError("covered urls are not probed")

        gate.http_status = boom  # type: ignore[assignment]
        code, out = self._check()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("PASS sources_fetchable n 2"), out)


class RowsExplainedUnadoptedWaveTests(unittest.TestCase):
    """F20: a seen-in-shelf document in a wave the owner did not adopt owes no section."""

    def test_unadopted_document_needs_no_section(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            run_id = "r-live"
            shelf = build_pass(Path(tmp.name), run_id="r-test-dry")
            rd_old = shelf / "runs" / "r-test-dry"
            rd_new = shelf / "runs" / run_id
            shutil.move(str(rd_old), str(rd_new))
            row_path = shelf / "rows" / "r-test-dry-shelf-001.json"
            row = json.loads(row_path.read_text(encoding="utf-8"))
            row["id"] = "existing-01"
            row["run"] = "import"
            row["explanation"] = "original"
            new_path = shelf / "rows" / "existing-01.json"
            row_path.rename(new_path)
            new_path.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
            live_row = _knowledge_row(run_id, explanation="live adopt")
            _write(shelf / "rows" / f"{live_row['id']}.json", live_row)
            new_json = rd_new / "waves" / "00" / "new.json"
            data = json.loads(new_json.read_text(encoding="utf-8"))
            data["docs"][0]["seen-in-shelf"] = "existing-01"
            new_json.write_text(json.dumps(data) + "\n", encoding="utf-8")
            ranking = rd_new / "ranking.json"
            rk = json.loads(ranking.read_text(encoding="utf-8"))
            for e in rk["entries"]:
                e["status"] = "live"
                e.pop("row", None)
            ranking.write_text(json.dumps(rk) + "\n", encoding="utf-8")
            code, out, err = _run(["check", "rows_explained", "--shelf", str(shelf), "--run", run_id])
            self.assertEqual(code, 0, out + err)
            self.assertNotIn("no-section", out)
        finally:
            tmp.cleanup()


class OriginClassCoverageTests(unittest.TestCase):
    """F19: class_coverage counts a chased doc for origin-class as well as class."""

    def test_f19_docs_ab_counts_origin_class(self) -> None:
        doc = {
            "class": "code-github",
            "source": "web-general",
            "origin-class": "community-x",
            "grade": "A",
        }
        self.assertEqual(gate.docs_ab([doc], "community-x"), 1)
        self.assertEqual(gate.docs_ab([doc], "code-github"), 1)
        self.assertEqual(gate.docs_ab([doc], "web-general"), 1)
        self.assertEqual(gate.docs_ab([doc], "community-reddit"), 0)

    def test_f19_class_coverage_counts_chased_origin(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            run_id = "r-test-dry"
            shelf = build_pass(Path(tmp.name), run_id=run_id)
            rd = shelf / "runs" / run_id
            skips_path = rd / "skips.json"
            skips = json.loads(skips_path.read_text(encoding="utf-8"))
            skips = [s for s in skips if s["class"] != "community-x"]
            skips_path.write_text(json.dumps(skips) + "\n", encoding="utf-8")
            _write(
                rd / "waves" / "00" / "dispatch" / "community-x.json",
                {
                    "source": "community-x",
                    "ok": False,
                    "hole": "timeout 1s",
                    "payload": {
                        "source": "community-x",
                        "docs": [
                            {
                                "url": "https://x.com/a/status/1",
                                "class": "community-x",
                                "source": "community-x",
                                "grade": "C",
                            }
                        ],
                    },
                },
            )
            new_path = rd / "waves" / "00" / "new.json"
            data = json.loads(new_path.read_text(encoding="utf-8"))
            data["docs"].append(
                {
                    "key": "gh:x/y",
                    "class": "code-github",
                    "source": "code-github",
                    "origin-class": "community-x",
                    "origin-key": "x:1",
                    "grade": "A",
                }
            )
            new_path.write_text(json.dumps(data) + "\n", encoding="utf-8")
            code, out, err = _run(
                ["check", "class_coverage", "--shelf", str(shelf), "--run", run_id]
            )
            self.assertEqual(code, 0, out + err)
            self.assertTrue(out.startswith("PASS class_coverage"), out)
        finally:
            tmp.cleanup()


class RowsExplainedWordOnlyTests(unittest.TestCase):
    """F15: a word-only seen-in-shelf doc needs no full explain section."""

    def test_word_only_document_needs_no_section(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            run_id = "r-live"
            shelf = build_pass(Path(tmp.name), run_id="r-test-dry")
            rd_old = shelf / "runs" / "r-test-dry"
            rd_new = shelf / "runs" / run_id
            shutil.move(str(rd_old), str(rd_new))
            row_path = shelf / "rows" / "r-test-dry-shelf-001.json"
            row = json.loads(row_path.read_text(encoding="utf-8"))
            row["id"] = "existing-01"
            row["run"] = "import"
            row["explanation"] = "original"
            new_path = shelf / "rows" / "existing-01.json"
            row_path.rename(new_path)
            new_path.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
            live_row = _knowledge_row(run_id, explanation="live adopt")
            _write(shelf / "rows" / f"{live_row['id']}.json", live_row)
            new_json = rd_new / "waves" / "00" / "new.json"
            data = json.loads(new_json.read_text(encoding="utf-8"))
            data["docs"][0]["seen-in-shelf"] = "existing-01"
            data["docs"][0]["seen-in-shelf-word-only"] = True
            new_json.write_text(json.dumps(data) + "\n", encoding="utf-8")
            ranking = rd_new / "ranking.json"
            rk = json.loads(ranking.read_text(encoding="utf-8"))
            for e in rk["entries"]:
                e["status"] = "adopted"
                e["row"] = "existing-01"
            ranking.write_text(json.dumps(rk) + "\n", encoding="utf-8")
            code, out, err = _run(
                ["check", "rows_explained", "--shelf", str(shelf), "--run", run_id]
            )
            self.assertEqual(code, 0, out + err)
            self.assertNotIn("no-section", out)
        finally:
            tmp.cleanup()


class StudyPresentTests(unittest.TestCase):
    """F17 / R14: study_present gates the owner-facing study guide from wave 01."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.run_id = "r-test-dry"
        self.shelf = build_pass(Path(self.tmp.name), run_id=self.run_id)
        self.wave = self.shelf / "runs" / self.run_id / "waves" / "00"
        self.study = self.wave / "study.en.md"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _check(self) -> tuple[int, str]:
        code, out, err = _run(
            ["check", "study_present", "--shelf", str(self.shelf), "--run", self.run_id]
        )
        return code, out + err

    def _ranked_wave(
        self,
        n: int,
        *,
        rank: Any = 1,
        qa: bool = False,
        study: Any = True,
        word_only: bool = False,
        extra_docs: list[dict[str, Any]] | None = None,
    ) -> Path:
        wave = self.shelf / "runs" / self.run_id / "waves" / f"{n:02d}"
        doc: dict[str, Any] = {
            "key": "k1",
            "class": "shelf",
            "grade": "A",
            "rank": rank,
            "seen-in-shelf": None,
        }
        if word_only:
            doc["seen-in-shelf-word-only"] = True
        docs: list[dict[str, Any]] = [doc]
        if extra_docs:
            docs.extend(extra_docs)
        _write(
            wave / "new.json",
            {
                "wave": n,
                "docs": docs,
                "counts": {"new": len(docs)},
            },
        )
        if study is True:
            _write(wave / "study.en.md", _study_md())
        elif isinstance(study, str):
            _write(wave / "study.en.md", study)
        if qa:
            _write(wave / "qa.md", "[owner]\nanswered\n")
        return wave

    def test_f17_study_present_pass_on_filled(self) -> None:
        self._ranked_wave(1)
        code, out = self._check()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("PASS study_present"), out)
        self.assertIn("waves 1", out)

    def test_f17_study_present_block_missing(self) -> None:
        self._ranked_wave(1, study=False)
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("BLOCK study_present"), out)
        self.assertIn("01 missing", out)

    def test_f17_study_present_block_no_section(self) -> None:
        self._ranked_wave(1, study=_study_md(section=False))
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("BLOCK study_present"), out)
        self.assertIn("01 no project section", out)

    def test_f17_study_present_block_zero_questions(self) -> None:
        self._ranked_wave(
            1,
            study=_study_md(questions=["{{q1}}", "{{q2}}", "{{q3}}", "{{q4}}"]),
        )
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("BLOCK study_present"), out)
        self.assertIn("01 questions 0", out)

    def test_f17_study_present_block_five_questions(self) -> None:
        self._ranked_wave(
            1,
            study=_study_md(questions=[f"q{i}?" for i in range(1, 6)]),
        )
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("BLOCK study_present"), out)
        self.assertIn("01 questions 5", out)

    def test_f17_study_present_skips_zero_new(self) -> None:
        new_path = self.wave / "new.json"
        new_path.write_text(
            json.dumps({"wave": 0, "docs": [], "counts": {"new": 0}}) + "\n",
            encoding="utf-8",
        )
        self.study.unlink()
        code, out = self._check()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("PASS study_present"), out)

    def test_r14_answered_missing_file_is_decision(self) -> None:
        self._ranked_wave(1, study=False, qa=True)
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("REQUIRES_DECISION study_present"), out)
        self.assertIn("01 study missing, wave already answered", out)
        self.assertNotIn("BLOCK", out)

    def test_r14_unanswered_ranked_missing_file_is_block(self) -> None:
        self._ranked_wave(1, study=False, qa=False)
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("BLOCK study_present"), out)
        self.assertIn("01 missing", out)

    def test_r14_wave_00_skipped_even_when_missing(self) -> None:
        self.study.unlink()
        code, out = self._check()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("PASS study_present"), out)
        self.assertIn("waves 0", out)

    def test_r14_unranked_wave_skipped(self) -> None:
        self._ranked_wave(1, rank=None, study=False)
        code, out = self._check()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("PASS study_present"), out)
        self.assertIn("waves 0", out)

    def test_r15_study_present_skips_all_word_only(self) -> None:
        self._ranked_wave(1, study=False, word_only=True)
        code, out = self._check()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("PASS study_present"), out)
        self.assertIn("waves 0", out)

    def test_r15_study_present_block_mixed_missing(self) -> None:
        self._ranked_wave(
            1,
            study=False,
            extra_docs=[
                {
                    "key": "k2",
                    "class": "shelf",
                    "grade": "A",
                    "rank": 2,
                    "seen-in-shelf": None,
                    "seen-in-shelf-word-only": True,
                }
            ],
        )
        code, out = self._check()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("BLOCK study_present"), out)
        self.assertIn("01 missing", out)


if __name__ == "__main__":
    unittest.main()

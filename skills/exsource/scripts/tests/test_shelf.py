#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0, str(SCRIPTS))

import shelf  # noqa: E402


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = shelf.main(argv)
    return code, out.getvalue(), err.getvalue()


def _knowledge_row(**overrides: object) -> dict:
    if "klass" in overrides:
        overrides = dict(overrides)
        overrides["class"] = overrides.pop("klass")
    row = {
        "id": "fleet-ex-01",
        "shelf": "knowledge",
        "target": "ex-source-fleet",
        "genre": ["horror", "game-lighting"],
        "class": "literature",
        "grade": "B",
        "claim": "A documented silhouette pipeline for horror creatures.",
        "master": {"who": "Example Studio", "shipped": "Example title"},
        "source-urls": ["https://example.com/a"],
        "source-grades": ["B"],
        "run": "import",
        "wave": None,
        "path": None,
        "claimed-output": None,
        "smoke": None,
        "skip-reason": None,
        "added": "2026-09-03",
        "rank-at-adoption": None,
        "explanation": None,
        "candidate-api": None,
    }
    row.update(overrides)
    return row


class Helpers(unittest.TestCase):
    def test_best_grade_empty_is_c(self) -> None:
        self.assertEqual(shelf.best_grade([]), "C")
        self.assertEqual(shelf.best_grade(None), "C")
        self.assertEqual(shelf.best_grade(["C", "A", "B"]), "A")

    def test_detect_lang(self) -> None:
        self.assertEqual(shelf.detect_lang("GitHub reddit"), "en")
        self.assertEqual(shelf.detect_lang("查询语法"), "zh")
        self.assertEqual(shelf.detect_lang("クエリ形"), "ja")
        self.assertEqual(shelf.detect_lang("漢字とひらがな"), "ja")

    def test_split_question_phase4_tokens(self) -> None:
        q = (
            "各 source(arxiv、reddit、X、GitHub、YouTube、bilibili、itch.io、"
            "CSDN、掘金、SegmentFault、微信公众号、知乎、web 検索、Hugging Face)"
            "を機械的に検索・取得する先駆者の成果物: どの API・CLI・クエリ形・"
            "検索演算子を使い、何を出荷したか"
        )
        tokens = shelf.split_question(q)
        for expected in ("各", "source", "arxiv", "reddit", "API", "CLI", "クエリ形"):
            self.assertIn(expected, tokens)

    def test_ascii_word_boundary_not_substring(self) -> None:
        self.assertTrue(shelf.token_matches("see GitHub today", "GitHub"))
        self.assertFalse(shelf.token_matches("see GitHubActions today", "GitHub"))
        self.assertTrue(shelf.token_matches("クエリ形を使う", "クエリ形"))


class SchemaAndLint(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.shelf = Path(self.tmp.name) / "shelf"
        self.shelf.mkdir()
        (self.shelf / "rows").mkdir()
        self.isolated = Path(self.tmp.name) / "clone"
        self.isolated.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_row(self, row: dict) -> Path:
        path = self.shelf / "rows" / f"{row['id']}.json"
        path.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n")
        return path

    def test_lint_ok(self) -> None:
        self._write_row(_knowledge_row())
        code, out, err = _run(["lint", "--shelf", str(self.shelf)])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("LINT-OK rows=1", out)

    def test_lint_filename_mismatch(self) -> None:
        path = self.shelf / "rows" / "wrong.json"
        path.write_text(json.dumps(_knowledge_row()) + "\n")
        code, _out, err = _run(["lint", "--shelf", str(self.shelf)])
        self.assertEqual(code, 1)
        self.assertIn("does not match file name", err)

    def test_schema_rejects_bad_id(self) -> None:
        row = _knowledge_row(id="Bad_ID")
        msgs = shelf.schema_errors(row)
        self.assertTrue(any("pattern" in m or "Bad" in m or "id" in m for m in msgs))

    def test_transplant_requires_smoke(self) -> None:
        row = _knowledge_row(shelf="transplant", path="/tmp/x")
        msgs = shelf.schema_errors(row)
        self.assertTrue(msgs)

    def test_non_import_requires_explanation(self) -> None:
        row = _knowledge_row(run="r-20260903", wave=1, explanation=None)
        msgs = shelf.schema_errors(row)
        self.assertTrue(msgs)

    def test_candidate_source_requires_api(self) -> None:
        row = _knowledge_row()
        row["genre"] = ["horror", "candidate-source"]
        row["candidate-api"] = None
        extra = shelf.extra_lint_errors(
            row, self.shelf / "rows" / "fleet-ex-01.json", self.shelf
        )
        self.assertTrue(any("candidate-api" in m for m in extra))

    def test_lint_rejects_cwd_under_harness(self) -> None:
        harness = Path.home() / "harness"
        row = _knowledge_row(
            id="fleet-ex-01",
            shelf="transplant",
            path=str(harness / "inside"),
            smoke={
                "log": "ok",
                "isolated-cwd": str(harness / "inside"),
            },
        )
        self._write_row(row)
        code, _out, err = _run(["lint", "--shelf", str(self.shelf)])
        self.assertEqual(code, 1)
        self.assertIn("under ~/harness", err)

    def test_f19_lint_accepts_origin_key(self) -> None:
        row = _knowledge_row(**{"origin-key": "x:123"})
        self._write_row(row)
        code, out, err = _run(["lint", "--shelf", str(self.shelf)])
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertIn("LINT-OK rows=1", out)
        msgs = shelf.schema_errors(row)
        self.assertEqual(msgs, [])

    def test_lint_accepts_transplant_outside(self) -> None:
        row = _knowledge_row(
            id="fleet-ex-01",
            shelf="transplant",
            path=str(self.isolated),
            smoke={"log": "help_exit=0", "isolated-cwd": str(self.isolated)},
        )
        row["claimed-output"] = "cli --help"
        self._write_row(row)
        code, out, err = _run(["lint", "--shelf", str(self.shelf)])
        self.assertEqual(err, "", msg=err)
        self.assertEqual(code, 0)
        self.assertIn("LINT-OK", out)


class AddUpdate(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.shelf = Path(self.tmp.name) / "shelf"
        self.shelf.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_add_row_and_exists(self) -> None:
        src = Path(self.tmp.name) / "row.json"
        src.write_text(json.dumps(_knowledge_row()), encoding="utf-8")
        code, _out, err = _run(
            ["add-row", "--shelf", str(self.shelf), "--json", str(src)]
        )
        self.assertEqual(code, 0, err)
        dest = self.shelf / "rows" / "fleet-ex-01.json"
        self.assertTrue(dest.exists())
        code, _out, err = _run(
            ["add-row", "--shelf", str(self.shelf), "--json", str(src)]
        )
        self.assertEqual(code, 2)
        self.assertIn("EXISTS", err)

    def test_update_row_merge_and_append(self) -> None:
        dest = self.shelf / "rows"
        dest.mkdir()
        (dest / "fleet-ex-01.json").write_text(
            json.dumps(_knowledge_row()), encoding="utf-8"
        )
        patch = Path(self.tmp.name) / "patch.json"
        patch.write_text(
            json.dumps(
                {
                    "grade": "A",
                    "explanation-append": "wave note",
                    "run": "r-1",
                    "wave": 1,
                }
            ),
            encoding="utf-8",
        )
        code, _out, err = _run(
            [
                "update-row",
                "--shelf",
                str(self.shelf),
                "--id",
                "fleet-ex-01",
                "--json",
                str(patch),
            ]
        )
        self.assertEqual(code, 0, err)
        row = json.loads((dest / "fleet-ex-01.json").read_text())
        self.assertEqual(row["grade"], "A")
        self.assertEqual(row["explanation"], "wave note")
        self.assertEqual(row["run"], "r-1")

    def test_published_optional_on_rows(self) -> None:
        dest = self.shelf / "rows"
        dest.mkdir()
        row = _knowledge_row()
        self.assertNotIn("published", row)
        (dest / f"{row['id']}.json").write_text(
            json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        code, out, err = _run(["lint", "--shelf", str(self.shelf)])
        self.assertEqual(code, 0, err)
        self.assertIn("LINT-OK rows=1", out)

        dated = _knowledge_row(id="pub-date", **{"published": "2026-04-01"})
        src = Path(self.tmp.name) / "pub-date.json"
        src.write_text(json.dumps(dated), encoding="utf-8")
        code, _out, err = _run(
            ["add-row", "--shelf", str(self.shelf), "--json", str(src)]
        )
        self.assertEqual(code, 0, err)
        saved = json.loads((dest / "pub-date.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["published"], "2026-04-01")

        nulled = _knowledge_row(id="pub-null", **{"published": None})
        src2 = Path(self.tmp.name) / "pub-null.json"
        src2.write_text(json.dumps(nulled), encoding="utf-8")
        code, _out, err = _run(
            ["add-row", "--shelf", str(self.shelf), "--json", str(src2)]
        )
        self.assertEqual(code, 0, err)
        saved2 = json.loads((dest / "pub-null.json").read_text(encoding="utf-8"))
        self.assertIsNone(saved2["published"])

    def test_update_missing(self) -> None:
        patch = Path(self.tmp.name) / "patch.json"
        patch.write_text("{}", encoding="utf-8")
        code, _out, err = _run(
            [
                "update-row",
                "--shelf",
                str(self.shelf),
                "--id",
                "no-such",
                "--json",
                str(patch),
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("MISSING", err)


class ImportFleet(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fleet = self.root / "fleet"
        self.shelf = self.root / "shelf"
        self.shelf.mkdir()
        self.isolated = self.root / "smoke" / "tool-a"
        self.isolated.mkdir(parents=True)
        self._write_fleet()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _claim(
        self, cid: str, claim: str, klass: str = "literature", grades: list[str] | None = None
    ) -> dict:
        return {
            "id": cid,
            "claim": claim,
            "source-class": klass,
            "source-grades": list(grades) if grades is not None else ["B"],
            "source-urls": [f"https://example.com/{cid}"],
            "master": {"who": "Who " + cid, "what-they-shipped": "Ship " + cid},
            "ladder": "sourced-claim",
            "measured": None,
            "harvest": None,
        }

    def _write_catalog(self, rel: str, claims: list[dict]) -> None:
        path = self.fleet / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"schema-version": 1, "topic": "t", "claims": claims}),
            encoding="utf-8",
        )

    def _write_fleet(self) -> None:
        empty: list[dict] = []
        c1 = self._claim("ex-01", "GitHub search CLI ships query syntax")
        c2 = self._claim("ex-02", "reddit crawler ships dump files")
        later = self._claim(
            "ex-01", "GitHub search CLI ships query syntax (cycle later)", grades=["A"]
        )
        sm = self._claim(
            "tool-a",
            "A search-methodology tool with unique token zzmtool",
            klass="code-github",
            grades=["A"],
        )
        self._write_catalog("work/fleet-1/catalog.json", [c1, c2])
        self._write_catalog("work/fleet-1/cycle-2/catalog.json", [later])
        for n in range(3, 7):
            self._write_catalog(f"work/fleet-1/cycle-{n}/catalog.json", empty)
        self._write_catalog(
            "work/fleet-1/search-methodology-catalog.json", [sm]
        )
        tdir = self.fleet / "shelf" / "transplant"
        tdir.mkdir(parents=True)
        (tdir / "tool-a.json").write_text(
            json.dumps(
                {
                    "id": "tool-a",
                    "shelf": "transplant",
                    "path": "shelf/transplant/tool-a.json",
                    "claimed-output": "tool --help exits 0",
                    "smoke": {
                        "log": "help_exit=0",
                        "isolated-cwd": str(self.isolated),
                    },
                }
            ),
            encoding="utf-8",
        )

    def test_import_conflict_later_cycle_and_transplant(self) -> None:
        code, out, err = _run(
            [
                "import-fleet",
                "--shelf",
                str(self.shelf),
                "--fleet",
                str(self.fleet),
            ]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("IMPORT-OK", out)
        self.assertIn("rows-written=3", out)
        self.assertIn("skipped-existing=0", out)
        self.assertIn("promoted=1", out)
        self.assertIn("catalogs=7", out)
        self.assertIn("transplant=1", out)
        self.assertIn("conflict id=ex-01", err)
        row = json.loads((self.shelf / "rows" / "fleet-ex-01.json").read_text())
        self.assertIn("cycle later", row["claim"])
        self.assertEqual(row["grade"], "A")
        sm = json.loads((self.shelf / "rows" / "fleet-tool-a.json").read_text())
        self.assertEqual(sm["shelf"], "transplant")
        self.assertEqual(sm["genre"], ["search-methodology"])
        self.assertEqual(sm["path"], str(self.isolated))
        self.assertNotEqual(sm["path"], "shelf/transplant/tool-a.json")
        self.assertEqual(sm["smoke"]["isolated-cwd"], str(self.isolated))

    def test_import_idempotent(self) -> None:
        _run(
            [
                "import-fleet",
                "--shelf",
                str(self.shelf),
                "--fleet",
                str(self.fleet),
            ]
        )
        code, out, err = _run(
            [
                "import-fleet",
                "--shelf",
                str(self.shelf),
                "--fleet",
                str(self.fleet),
            ]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("rows-written=0", out)
        self.assertIn("skipped-existing=3", out)

    def test_empty_grades_become_c(self) -> None:
        claim = self._claim("ex-03", "no grades here", grades=[])
        self._write_catalog("work/fleet-1/cycle-6/catalog.json", [claim])
        code, out, err = _run(
            [
                "import-fleet",
                "--shelf",
                str(self.shelf),
                "--fleet",
                str(self.fleet),
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("no source-grades id=ex-03", err)
        row = json.loads((self.shelf / "rows" / "fleet-ex-03.json").read_text())
        self.assertEqual(row["grade"], "C")

    def test_missing_transplant_claim_exits_1(self) -> None:
        tdir = self.fleet / "shelf" / "transplant"
        (tdir / "orphan.json").write_text(
            json.dumps(
                {
                    "id": "orphan",
                    "shelf": "transplant",
                    "path": "shelf/transplant/orphan.json",
                    "claimed-output": "x",
                    "smoke": {"log": "l", "isolated-cwd": str(self.isolated)},
                }
            ),
            encoding="utf-8",
        )
        code, _out, err = _run(
            [
                "import-fleet",
                "--shelf",
                str(self.shelf),
                "--fleet",
                str(self.fleet),
            ]
        )
        self.assertEqual(code, 1)
        self.assertIn("transplant id=orphan has no catalog claim", err)


class SearchAndReindex(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.shelf = Path(self.tmp.name) / "shelf"
        rows = self.shelf / "rows"
        rows.mkdir(parents=True)
        rows_data = [
            _knowledge_row(
                id="fleet-a-01",
                claim="GitHub CLI for programmatic search",
                genre=["horror", "game-lighting"],
                klass="code-github",
                grade="A",
            ),
            _knowledge_row(
                id="fleet-b-01",
                claim="reddit dump of horror lighting notes",
                genre=["horror", "game-lighting"],
                klass="community-reddit",
                grade="B",
            ),
            _knowledge_row(
                id="fleet-c-01",
                claim="unrelated widget about crawl methodology",
                genre=["search-methodology"],
                klass="literature",
                grade="A",
            ),
            _knowledge_row(
                id="fleet-d-01",
                claim="another methodology paper about crawlers",
                genre=["search-methodology"],
                klass="literature",
                grade="B",
            ),
        ]
        for row in rows_data:
            (rows / f"{row['id']}.json").write_text(
                json.dumps(row, ensure_ascii=False, indent=2) + "\n"
            )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _search(self, **kwargs: str) -> dict:
        out = Path(self.tmp.name) / "out.json"
        argv = [
            "search",
            "--shelf",
            str(self.shelf),
            "--question",
            kwargs.get("question", "GitHub reddit"),
            "--classes",
            kwargs.get("classes", ""),
            "--out",
            str(out),
        ]
        if "genre" in kwargs:
            argv.extend(["--genre", kwargs["genre"]])
        if "limit" in kwargs:
            argv.extend(["--limit", kwargs["limit"]])
        code, _stdout, err = _run(argv)
        self.assertEqual(code, 0, err)
        return json.loads(out.read_text())

    def test_limit_cuts_word_hits(self) -> None:
        payload = self._search(question="GitHub reddit", limit="1")
        self.assertEqual(len(payload["docs"]), 1)
        self.assertTrue(payload["docs"][0]["why"].startswith("hits: "))
        self.assertEqual(payload["source"], "shelf")
        self.assertEqual(payload["rejected"], [])
        self.assertIsNone(payload["skip-reason"])
        self.assertEqual(payload["tools_count"], 0)
        self.assertEqual(payload["docs"][0]["api"], None)
        self.assertFalse(payload["docs"][0]["needs-chase"])
        self.assertTrue(payload["docs"][0]["url"].startswith("shelf:"))

    def test_f15_search_marks_word_only_when_no_genre_hit(self) -> None:
        payload = self._search(question="GitHub reddit", genre="no-such-genre")
        self.assertGreaterEqual(len(payload["docs"]), 1)
        for doc in payload["docs"]:
            self.assertEqual(doc["match"], "word-only")
            self.assertTrue(doc["why"].startswith("hits: "))
            self.assertTrue(
                "GitHub" in doc["why"] or "reddit" in doc["why"], doc["why"]
            )

    def test_f15_search_marks_genre_when_genre_hits_exist(self) -> None:
        payload = self._search(
            question="GitHub",
            genre="search-methodology",
        )
        self.assertGreaterEqual(len(payload["docs"]), 2)
        matches = {d["match"] for d in payload["docs"]}
        self.assertEqual(matches, {"genre"})
        ids = [d["url"] for d in payload["docs"]]
        self.assertIn("shelf:fleet-c-01", ids)
        self.assertIn("shelf:fleet-d-01", ids)
        self.assertIn("shelf:fleet-a-01", ids)

    def test_genre_hits_uncapped_and_first(self) -> None:
        payload = self._search(
            question="zznosuchword",
            genre="search-methodology",
            limit="1",
        )
        ids = [d["url"] for d in payload["docs"]]
        self.assertEqual(
            ids, ["shelf:fleet-c-01", "shelf:fleet-d-01"]
        )
        for doc in payload["docs"]:
            self.assertTrue(doc["why"].startswith("genre: "))

    def test_classes_filter(self) -> None:
        payload = self._search(
            question="GitHub reddit crawlers",
            classes="code-github",
        )
        self.assertEqual([d["url"] for d in payload["docs"]], ["shelf:fleet-a-01"])

    def test_sent_langs(self) -> None:
        payload = self._search(question="クエリ形 GitHub")
        langs = {s["text"]: s["lang"] for s in payload["sent"]}
        self.assertEqual(langs["クエリ形"], "ja")
        self.assertEqual(langs["GitHub"], "en")

    def test_reindex_sort_order(self) -> None:
        code, _out, err = _run(["reindex", "--shelf", str(self.shelf)])
        self.assertEqual(code, 0, err)
        text = (self.shelf / "index.md").read_text()
        self.assertIn("Generated by `shelf.py reindex`", text)
        pos = [text.index(i) for i in (
            "fleet-a-01",
            "fleet-b-01",
            "fleet-c-01",
            "fleet-d-01",
        )]
        # target is the same; genre horror before search-methodology; grade A before B
        self.assertEqual(pos, sorted(pos))


class HomePathForm(unittest.TestCase):
    def test_clone_path_uses_tilde_under_home(self) -> None:
        isolated = os.path.expanduser("~/ex-source-fleet-smoke-m1/agent-reach")
        stored = shelf.clone_path_from_isolated_cwd(
            "~/ex-source-fleet-smoke-m1/agent-reach"
        )
        self.assertTrue(stored.startswith("~/"))
        self.assertEqual(os.path.expanduser(stored), isolated)
        self.assertNotIn("/Users/", stored)


if __name__ == "__main__":
    unittest.main()

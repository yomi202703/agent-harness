#!/usr/bin/env python3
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


if __name__ == "__main__":
    unittest.main()

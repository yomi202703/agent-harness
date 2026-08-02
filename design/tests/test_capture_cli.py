import importlib.util
import io
import json
import pathlib
import platform
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "design" / "capture"
FIXTURES = ROOT / "design" / "tests" / "fixtures" / "capture"
sys.path.insert(0, str(CAPTURE))
import cli  # noqa: E402

HAS_PLAYWRIGHT = importlib.util.find_spec("playwright") is not None
WHY = "playwright is not on this interpreter; run through design/capture/.venv"


def _write(tmp, doc):
    path = pathlib.Path(tmp) / "states.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


class ValidationExitTest(unittest.TestCase):
    """These must not need a browser, and must prove they did not start one."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_an_unknown_probe_name_exits_two_without_launching(self):
        path = _write(self.tmp, {"page": str(FIXTURES / "static.html"),
                                 "states": [{"name": "a", "probes": ["no-such"]}]})
        with mock.patch.object(cli, "runner") as fake:
            code = cli.main(["--states", str(path), "--out", str(self.tmp / "runs")])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()

    def test_a_duplicate_name_exits_two_without_launching(self):
        path = _write(self.tmp, {"page": str(FIXTURES / "static.html"),
                                 "states": [{"name": "a"}, {"name": "a"}]})
        with mock.patch.object(cli, "runner") as fake:
            code = cli.main(["--states", str(path), "--out", str(self.tmp / "runs")])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()

    def test_a_scroll_fraction_out_of_range_exits_two_without_launching(self):
        path = _write(self.tmp, {"page": str(FIXTURES / "static.html"),
                                 "states": [{"name": "a", "scroll": 2.0}]})
        with mock.patch.object(cli, "runner") as fake:
            code = cli.main(["--states", str(path), "--out", str(self.tmp / "runs")])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()

    def test_a_page_that_is_not_on_disk_exits_two_without_launching(self):
        path = _write(self.tmp, {"page": "gone.html", "states": [{"name": "a"}]})
        with mock.patch.object(cli, "runner") as fake:
            code = cli.main(["--states", str(path), "--out", str(self.tmp / "runs")])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()

    def test_a_manifest_missing_replay_keys_exits_two_without_launching(self):
        # schema-valid enough for manifest.read, missing the keys --replay reads.
        path = self.tmp / "manifest.json"
        path.write_text(json.dumps({"schema": 1}), encoding="utf-8")
        err = io.StringIO()
        with mock.patch.object(cli, "runner") as fake, \
                mock.patch.object(sys, "stderr", err):
            code = cli.main(["--replay", str(path)])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()
        msg = err.getvalue()
        self.assertIn(str(path), msg)
        self.assertIn("inputs", msg)


class BaselineDirTest(unittest.TestCase):
    def test_the_directory_carries_the_platform_and_the_chromium_major(self):
        got = cli.baseline_dir(pathlib.Path("/b"), {"chromium": "141.0.7390.37"})
        expected = f"{platform.system().lower()}-141"
        self.assertEqual(got.name, expected)
        self.assertEqual(got, pathlib.Path("/b") / expected)


class MissingFileCompareTest(unittest.TestCase):
    """A missing PNG is a per-state fail, not a raised exception that aborts."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.model = {
            "states": [
                {"name": "a", "compare": {"threshold": 0.2, "max_diff_ratio": 0.002}},
                {"name": "b", "compare": {"threshold": 0.2, "max_diff_ratio": 0.002}},
            ],
        }

    def test_do_compare_records_fail_when_actual_png_is_missing(self):
        run_dir = self.tmp / "run"
        run_dir.mkdir()
        base_root = self.tmp / "baseline"
        env = {"chromium": "141.0.0.0"}
        golden_dir = cli.baseline_dir(base_root, env)
        golden_dir.mkdir(parents=True)
        # A real PNG so a missing actual is FileNotFoundError, not a bad image.
        from PIL import Image
        Image.new("RGB", (2, 2), (255, 0, 0)).save(golden_dir / "a.png")
        record = {
            "environment": env,
            "captured": [
                {"name": "a", "file": "a.png", "error": None,
                 "warnings": [], "mask_rects": []},
            ],
        }
        out = cli._do_compare(record, run_dir, self.model, base_root)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["verdict"], "fail")
        self.assertIn(str(run_dir / "a.png"), out[0]["reason"])

    def test_do_replay_records_fail_when_previous_png_is_missing_and_continues(self):
        run_dir = self.tmp / "run"
        prev_dir = self.tmp / "prev"
        run_dir.mkdir()
        prev_dir.mkdir()
        # Current run has both images; previous run is missing a.png only.
        (run_dir / "a.png").write_bytes(b"actual-a")
        (run_dir / "b.png").write_bytes(b"actual-b")
        (prev_dir / "b.png").write_bytes(b"golden-b")
        record = {
            "replay_of": {
                "run_id": "prev",
                "captured": [
                    {"name": "a", "file": "a.png"},
                    {"name": "b", "file": "b.png"},
                ],
            },
            "captured": [
                {"name": "a", "file": "a.png", "error": None,
                 "warnings": [], "mask_rects": []},
                {"name": "b", "file": "b.png", "error": None,
                 "warnings": [], "mask_rects": []},
            ],
        }

        def _pass(*_args, **_kwargs):
            return {"verdict": "pass", "reason": None, "diff_pixels": 0,
                    "diff_ratio": 0.0, "diff": None}

        with mock.patch.object(cli.compare, "compare_files",
                               side_effect=_pass) as fake_cmp:
            out = cli._do_replay(record, run_dir, self.model, prev_dir)
        self.assertEqual(len(out), 2)
        by_name = {row["name"]: row for row in out}
        self.assertEqual(by_name["a"]["verdict"], "fail")
        self.assertIn(str(prev_dir / "a.png"), by_name["a"]["reason"])
        self.assertEqual(by_name["b"]["verdict"], "pass")
        fake_cmp.assert_called_once()


@unittest.skipUnless(HAS_PLAYWRIGHT, WHY)
class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.runs = self.tmp / "runs"

    def _states(self, doc):
        return _write(self.tmp, doc)

    def _latest(self):
        run = sorted(self.runs.iterdir())[-1]
        return run, json.loads((run / "manifest.json").read_text(encoding="utf-8"))

    def test_a_clean_run_exits_zero_and_writes_a_manifest_and_a_sheet(self):
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "states": [{"name": "hero", "scroll": 0.0}]})
        code = cli.main(["--states", str(path), "--out", str(self.runs)])
        self.assertEqual(code, 0)
        run, record = self._latest()
        self.assertEqual(record["environment"]["parallel"], 1)
        self.assertIn("gl_renderer", record["environment"])
        self.assertTrue((run / record["sheets"][0]).is_file())
        self.assertTrue((run / record["captured"][0]["file"]).is_file())

    def test_a_dead_state_makes_the_exit_non_zero_and_the_others_still_capture(self):
        path = self._states({"page": str(FIXTURES / "missing.html"),
                             "states": [{"name": "gone", "scroll": "#absent"},
                                        {"name": "fine", "scroll": 0.0}]})
        code = cli.main(["--states", str(path), "--out", str(self.runs)])
        self.assertEqual(code, 1)
        run, record = self._latest()
        by_name = {e["name"]: e for e in record["captured"]}
        self.assertIsNotNone(by_name["gone"]["error"])
        self.assertTrue((run / by_name["fine"]["file"]).is_file())
        self.assertTrue((run / record["sheets"][0]).is_file())

    def test_seventeen_states_split_the_sheet_in_two(self):
        # A short settle: seventeen browser captures at the default 6s ceiling
        # would dominate the suite, and this test is about the split.
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "defaults": {"settle": {"timeout": 1500,
                                                     "quiet_frames": 2}},
                             "states": [{"name": f"s{i}", "scroll": i / 100}
                                        for i in range(17)]})
        code = cli.main(["--states", str(path), "--out", str(self.runs)])
        self.assertEqual(code, 0)
        _, record = self._latest()
        self.assertEqual(len(record["sheets"]), 2)
        self.assertEqual(len(record["captured"]), 17)

    def test_the_first_compare_reports_new_and_does_not_pass(self):
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "states": [{"name": "hero", "scroll": 0.0}]})
        base = self.tmp / "baseline"
        code = cli.main(["--states", str(path), "--out", str(self.runs),
                         "--compare", "--baseline", str(base)])
        self.assertEqual(code, 1)
        _, record = self._latest()
        self.assertEqual(record["compared"][0]["verdict"], "new")

    def test_the_second_compare_against_that_baseline_passes(self):
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "states": [{"name": "hero", "scroll": 0.0}]})
        base = self.tmp / "baseline"
        cli.main(["--states", str(path), "--out", str(self.runs),
                  "--compare", "--baseline", str(base)])
        code = cli.main(["--states", str(path), "--out", str(self.runs),
                         "--compare", "--baseline", str(base)])
        self.assertEqual(code, 0)
        _, record = self._latest()
        self.assertEqual(record["compared"][0]["verdict"], "pass")

    def test_replay_runs_at_the_recorded_parallel_count(self):
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "states": [{"name": "hero", "scroll": 0.0}]})
        cli.main(["--states", str(path), "--out", str(self.runs),
                  "--parallel", "2"])
        run, first = self._latest()
        self.assertEqual(first["environment"]["parallel"], 2)
        code = cli.main(["--replay", str(run / "manifest.json")])
        self.assertEqual(code, 0)
        _, record = self._latest()
        self.assertEqual(record["environment"]["parallel"], 2)
        self.assertTrue(record["compared"])


if __name__ == "__main__":
    unittest.main()

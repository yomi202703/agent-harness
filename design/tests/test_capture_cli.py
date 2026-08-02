import importlib.util
import json
import pathlib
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


class BaselineDirTest(unittest.TestCase):
    def test_the_directory_carries_the_platform_and_the_chromium_major(self):
        got = cli.baseline_dir(pathlib.Path("/b"), {"chromium": "141.0.7390.37"})
        self.assertIn("141", got.name)


@unittest.skipUnless(HAS_PLAYWRIGHT, WHY)
class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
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
        cli.main(["--states", str(path), "--out", str(self.runs)])
        run, _ = self._latest()
        code = cli.main(["--replay", str(run / "manifest.json")])
        self.assertEqual(code, 0)
        _, record = self._latest()
        self.assertEqual(record["environment"]["parallel"], 1)


if __name__ == "__main__":
    unittest.main()

"""Fixtures for the lane-prompt renderer.

Each test pins one clause that failed as prose. The renderer's job is that a
lane prompt cannot disagree with the run it belongs to, so the tests check the
prompt against the recorded state rather than against a golden string.
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


evidence_state = _load("evidence_state")
observation_dag = _load("observation_dag")
lane_prompt = _load("lane_prompt")

RunState = evidence_state.RunState


class LanePromptTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "target"
        self.target.mkdir()
        (self.target / "a.py").write_text("import gone\n")
        (self.target / "b.py").write_text("print('b')\n")
        (self.target / "c.md").write_text("doc\n")
        self.state = RunState.create(root / "state", "run-1", self.target)
        self.hash = observation_dag.record_catalog(
            self.state,
            [{"id": "S1", "path": "a.py", "evidence": "import gone: no module 'gone'"}],
            {"lanes": {"code": ["a.py", "b.py"], "docs": ["c.md"]}, "skipped": {}},
        )

    def tearDown(self):
        self.state.release()
        self._tmp.cleanup()

    def prompt(self, lane="code", **kw):
        return lane_prompt.render(self.state, lane, **kw)

    def test_assignment_is_the_recorded_one(self):
        cat = self.state.nodes("catalog")["catalog"]["payload"]
        text = self.prompt()
        for p in cat["plan"]["lanes"]["code"]:
            self.assertIn(p, text)
        self.assertNotIn("c.md", text)          # the other lane's file

    def test_bound_hash_is_given_outside_the_example_object(self):
        # The 2026-07-25 failure: a real hash inside the example reads as a
        # placeholder and three of four lanes recomputed their own.
        text = self.prompt()
        self.assertIn(f"catalog_hash = {self.hash}", text)
        example = text[text.index("OUTPUT CONTRACT"):text.index("BOUND VALUE")]
        self.assertNotIn(self.hash, example)
        self.assertIn('"catalog_hash": "<the bound value below>"', example)

    def test_schema_is_shown_as_a_named_object_not_a_bare_array(self):
        text = self.prompt()
        for key in ("claimed_files", "catalog_hash", "findings",
                    "stale_assessments", "failed_files"):
            self.assertIn(f'"{key}"', text)
        self.assertIn("finding_id", text)
        self.assertIn("occurrences", text)
        self.assertIn("not_implicated", text)

    def test_every_catalog_entry_is_listed_for_assessment(self):
        text = self.prompt()
        self.assertIn("S1", text)
        self.assertIn("import gone", text)

    def test_read_only_names_the_tools_rather_than_the_word_alone(self):
        text = self.prompt()
        for tool in ("pytest", "ruff", "mypy"):
            self.assertIn(tool, text)

    def test_venv_raises_a_hazard_line(self):
        (self.target / ".venv").mkdir()
        self.assertIn("virtual environment", self.prompt())

    def test_no_venv_no_hazard_line(self):
        self.assertNotIn("virtual environment", self.prompt())

    def test_reserved_word_rule_states_the_boundary_behaviour(self):
        text = self.prompt()
        self.assertIn("Status.CLEAN", text)      # caught
        self.assertIn("cleanup", text)           # not caught
        self.assertIn("no action needed", text)  # the replacement

    def test_lane_not_in_plan_is_refused(self):
        with self.assertRaises(SystemExit):
            self.prompt("nonexistent")

    def test_prompt_fits_the_spawn_limit_for_an_ordinary_lane(self):
        self.assertLess(len(self.prompt()), lane_prompt.SPAWN_LIMIT)

    def test_oversize_assignment_is_visible_as_length(self):
        # The limit is the clean-fork hook's, and the renderer must not hide an
        # overrun by trimming the contract: the assignment is what grew.
        big = Path(self._tmp.name) / "big"
        big.mkdir()
        for i in range(400):
            (big / f"file_{i:04d}_with_a_long_name.py").write_text("x\n")
        state = RunState.create(Path(self._tmp.name) / "state2", "run-2", big)
        try:
            files = observation_dag.inventory_files(state)
            observation_dag.record_catalog(
                state, [], {"lanes": {"code": files}, "skipped": {}})
            self.assertGreater(len(lane_prompt.render(state, "code")),
                               lane_prompt.SPAWN_LIMIT)
        finally:
            state.release()


if __name__ == "__main__":
    unittest.main()

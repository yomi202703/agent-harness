#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import gate  # noqa: E402
import hook_slots  # noqa: E402
import slots  # noqa: E402


class SlotEnv(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.state_root = root / "state"
        self.cwd = root / "tree"
        self.cwd.mkdir()
        self._env = mock.patch.dict(
            os.environ, {"GRILL_STATE_ROOT": str(self.state_root)})
        self._env.start()
        self._old_cwd = os.getcwd()
        os.chdir(self.cwd)

    def tearDown(self) -> None:
        os.chdir(self._old_cwd)
        self._env.stop()
        self._tmp.cleanup()

    def run_slots(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = slots.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def run_gate(self) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gate.main()
        return code, out.getvalue(), err.getvalue()

    def run_hook(self, payload: dict) -> tuple[int, dict | None]:
        out = io.StringIO()
        stdin = io.StringIO(json.dumps(payload))
        with redirect_stdout(out), mock.patch.object(sys, "stdin", stdin):
            code = hook_slots.main()
        raw = out.getvalue().strip()
        return code, (json.loads(raw) if raw else None)


class OpenSetGate(SlotEnv):
    def test_open_set_show_gate(self) -> None:
        code, out, _ = self.run_slots("open")
        self.assertEqual(code, 0)
        self.assertIn("unfilled:", out)

        code, _, err = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn("unfilled", err)

        for name in slots.SLOT_NAMES:
            code, out, _ = self.run_slots("set", name, f"value for {name}")
            self.assertEqual(code, 0, out)

        code, out, _ = self.run_gate()
        self.assertEqual(code, 0)
        self.assertIn("gate: pass", out)
        self.assertIn("value for done_criteria", out)

    def test_open_refuses_over_live_table(self) -> None:
        self.assertEqual(self.run_slots("open")[0], 0)
        code, _, err = self.run_slots("open")
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)
        self.assertEqual(self.run_slots("open", "--force")[0], 0)

    def test_set_rejects_unknown_slot_and_newline(self) -> None:
        self.run_slots("open")
        code, _, err = self.run_slots("set", "nope", "x")
        self.assertEqual(code, 1)
        self.assertIn("unknown slot", err)

    def test_close_removes(self) -> None:
        self.run_slots("open")
        self.assertEqual(self.run_slots("close")[0], 0)
        code, _, err = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn("no live slot table", err)


class HookInjection(SlotEnv):
    def payload(self, session: str) -> dict:
        return {"cwd": str(self.cwd), "session_id": session}

    def test_silent_without_table(self) -> None:
        code, out = self.run_hook(self.payload("s1"))
        self.assertEqual(code, 0)
        self.assertIsNone(out)

    def test_injects_and_binds(self) -> None:
        self.run_slots("open")
        self.run_slots("set", "outcome", "a smaller grill")
        code, out = self.run_hook(self.payload("s1"))
        self.assertEqual(code, 0)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("outcome: a smaller grill", ctx)
        self.assertIn("unfilled: constraint", ctx)
        state = json.loads(
            slots.state_path(str(self.cwd)).read_text(encoding="utf-8"))
        self.assertEqual(state["session_id"], "s1")

    def test_sibling_is_named_not_shown(self) -> None:
        self.run_slots("open")
        self.run_slots("set", "outcome", "secret direction")
        self.run_hook(self.payload("s1"))
        _, out = self.run_hook(self.payload("s2"))
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("another session", ctx)
        self.assertNotIn("secret direction", ctx)

    def test_all_filled_announces_gate(self) -> None:
        self.run_slots("open")
        for name in slots.SLOT_NAMES:
            self.run_slots("set", name, "v")
        _, out = self.run_hook(self.payload("s1"))
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("gate passes", ctx)

    def test_bad_schema_is_reported(self) -> None:
        path = slots.state_path(str(self.cwd))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{"schema": 99, "slots": {}}', encoding="utf-8")
        _, out = self.run_hook(self.payload("s1"))
        self.assertIn("unreadable schema", out["systemMessage"])


if __name__ == "__main__":
    unittest.main()

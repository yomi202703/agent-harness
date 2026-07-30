"""session-cut の2フックが claude 面だけに、正しい event で登録されていること。

計画は tests/test_render_harness.py への追記としていたが、そのファイルは別
セッションが未コミットで編集中で、追記して `git add` すると他人の作業を巻き
込む。検査している対象は hooks.toml の宣言そのものなので、独立したファイルで
同じ義務を固定できる。
"""
from __future__ import annotations

import tomllib
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class SessionCutRegistrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = tomllib.loads(
            (REPO / "harness" / "config" / "hooks.toml").read_text(encoding="utf-8")
        )

    def _hook(self, hook_id: str) -> dict:
        for hook in self.config["hooks"]:
            if hook["id"] == hook_id:
                return hook
        self.fail(f"{hook_id} is not registered in hooks.toml")

    def test_session_cut_hooks_render_onto_the_claude_surface_only(self):
        ids = {h["id"] for h in self.config["hooks"]}
        self.assertIn("session-cut-watch", ids)
        self.assertIn("session-cut-sense", ids)

        watch = self._hook("session-cut-watch")
        self.assertEqual(watch["claude_events"], ["Stop"])
        self.assertEqual(watch["codex_events"], [])
        self.assertEqual(watch["script"], "harness/hooks/cut_watch.py")
        self.assertGreaterEqual(watch["default_timeout"], 20)

        sense = self._hook("session-cut-sense")
        self.assertEqual(sense["claude_events"], ["SessionStart"])
        self.assertEqual(sense["codex_events"], [])
        self.assertEqual(sense["script"], "harness/hooks/cut_sense.py")

    def test_the_declared_scripts_exist(self):
        # A declaration naming a missing script takes down render, install,
        # audit and the test suite at once. That is how the retired stream hook
        # failed, and the registration is the only place it can be caught early.
        for hook_id in ("session-cut-watch", "session-cut-sense"):
            script = REPO / self._hook(hook_id)["script"]
            self.assertTrue(script.is_file(), f"{script} is missing")


if __name__ == "__main__":
    unittest.main()

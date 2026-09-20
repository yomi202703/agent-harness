"""Every hook script under harness/hooks/ is declared in hooks.toml.

The defect this closes, measured 2026-09-20: three guards -- render-guard,
shape-guard and heredoc-guard -- were installed in ~/.claude/settings.json and
ran on every session, while hooks.toml named none of them. Nothing failed,
because the machine was already carrying them. What the gap cost is the two
directions nobody was watching:

  * `harnessctl install` renders the hook surface from hooks.toml and takes
    the managed projection, so the next install on this machine would have
    removed all three without a word. The render was the authority and the
    config did not know they existed.
  * A script named by no config is a script no test reaches. Two of the three
    had no test at all, so they could have broken silently and kept being
    invoked on every Edit and Write.

A per-hook test cannot catch this: the missing declaration is exactly the
thing a test written for a declared hook would not think to assert. The
closure has to run over the directory, so a new file under harness/hooks/ is
either declared or fails here.
"""
from __future__ import annotations

import tomllib
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOOKS_DIR = REPO / "harness" / "hooks"


def _config() -> dict:
    return tomllib.loads(
        (REPO / "harness" / "config" / "hooks.toml").read_text(encoding="utf-8")
    )


class HookDeclarationClosureTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = _config()
        self.hooks = self.config["hooks"]

    def _hook(self, hook_id: str) -> dict:
        for hook in self.hooks:
            if hook["id"] == hook_id:
                return hook
        self.fail(f"{hook_id} is not declared in harness/config/hooks.toml")

    def test_every_hook_script_is_declared(self):
        # `external_script` names a command on PATH rather than a file here,
        # so it carries no repo path and is not part of this closure.
        declared = {h["script"] for h in self.hooks if "script" in h}
        on_disk = {
            str(p.relative_to(REPO))
            for p in HOOKS_DIR.glob("*.py")
            if p.name != "__init__.py"
        }
        undeclared = sorted(on_disk - declared)
        self.assertEqual(
            undeclared,
            [],
            "hook scripts exist that hooks.toml does not name. An undeclared "
            "hook is removed by the next `harnessctl install` as unmanaged, "
            "and is reached by no test. Declare it in harness/config/hooks.toml "
            "or delete it.",
        )

    def test_every_declared_script_exists(self):
        missing = sorted(
            h["script"] for h in self.hooks
            if "script" in h and not (REPO / h["script"]).is_file()
        )
        self.assertEqual(missing, [], "hooks.toml names scripts that are absent")

    def test_the_write_guards_are_declared_as_they_run(self):
        for hook_id, script in (
            ("render-guard", "harness/hooks/render_guard.py"),
            ("shape-guard", "harness/hooks/shape_guard.py"),
        ):
            with self.subTest(hook=hook_id):
                hook = self._hook(hook_id)
                self.assertEqual(hook["script"], script)
                self.assertEqual(hook["claude_events"], ["PostToolUse"])
                self.assertEqual(hook["codex_events"], [])
                self.assertEqual(hook["matchers"]["PostToolUse"], "Edit|Write")

    def test_heredoc_guard_is_declared_as_it_runs(self):
        hook = self._hook("heredoc-guard")
        self.assertEqual(hook["script"], "harness/hooks/heredoc_guard.py")
        self.assertEqual(hook["claude_events"], ["PreToolUse"])
        self.assertEqual(hook["codex_events"], [])
        self.assertEqual(hook["matchers"]["PreToolUse"], "Bash")

    def test_hook_ids_are_unique(self):
        ids = [h["id"] for h in self.hooks]
        self.assertEqual(sorted(ids), sorted(set(ids)), "duplicate hook id")


if __name__ == "__main__":
    unittest.main()

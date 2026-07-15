import importlib.util
import sys
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "render_harness.py"
SPEC = importlib.util.spec_from_file_location("render_harness", MODULE_PATH)
render_harness = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = render_harness
SPEC.loader.exec_module(render_harness)


# 16 KiB. Deliberately chosen, not derived from either file's current size.
# Upstream (yzhao062/anywhere-agents, tests/test_bootstrap_size.py) gates its
# generated agent config at 75KB, but that ceiling fits ITS file, which runs
# 43.9KB. Inheriting the number here would gate nothing, since both files
# below sit near 12KB. 16384 leaves roughly 3.6KB of headroom on the larger
# file today: enough for real additions, tight enough that padding gets
# caught. If a change needs more room, the answer is to shorten the addition,
# not to edit this constant; see the test docstring below for why.
BYTE_CEILING = 16384

# The two files symlinked into every Claude and Codex session, forever, by
# harnessctl.py install: harness/global/CLAUDE.md becomes ~/.claude/CLAUDE.md,
# harness/generated/AGENTS.md becomes ~/.codex/AGENTS.md. Resolved from
# render_harness.py's own constants rather than re-listing the paths here, so
# this test cannot drift from what actually gets rendered and installed.
GATED_FILES = (render_harness.CLAUDE_GLOBAL, render_harness.GENERATED_AGENTS)


class ContextBudgetTest(unittest.TestCase):
    def test_generated_context_files_stay_under_the_byte_ceiling(self):
        """Catch silent growth in the files every session pays for, forever.

        harness/global/CLAUDE.md and harness/generated/AGENTS.md are
        symlinked into every Claude and Codex session on this machine
        (harnessctl.py install), so every byte in them is a permanent
        per-session context cost, paid whether or not that session ever
        touches the guidance the byte encodes. Nothing else measures the
        running total: each addition looks small in isolation, so the file
        creeps upward one reasonable looking commit at a time with no signal
        until context feels crowded and someone finally goes looking. This
        test is that signal, raised before the fact instead of after.

        A failure here means a file crossed BYTE_CEILING. The correct
        response is to shorten whatever grew, not to raise BYTE_CEILING: a
        ceiling that moves to fit its contents has stopped being a ceiling.
        Moving it is a deliberate owner decision, not something this test
        talks itself into.
        """
        for path in GATED_FILES:
            size = path.stat().st_size
            self.assertLessEqual(
                size,
                BYTE_CEILING,
                f"{path} is {size} bytes, over the {BYTE_CEILING} byte "
                "ceiling. Shorten its content; do not raise BYTE_CEILING.",
            )


if __name__ == "__main__":
    unittest.main()

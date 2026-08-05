"""PreToolUse clean-fork gate ── task text plus a path passes, an attachment does not.

Three obligations, and the last is what keeps the gate installed: a spawn
carrying bulk parent context with no stated reason is refused, the same spawn
with one written reason line is allowed, and anything the gate cannot read
passes untouched.

unittest.TestCase classes throughout, deliberately: the canonical command here
is `python3 -m unittest discover -s tests`, which silently collects zero tests
from bare pytest-style functions, so a file written that way would pass by
never running.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOOK = REPO / "harness" / "hooks" / "clean_fork.py"

ALLOWED = 0
BLOCKED = 2


def load_hook():
    spec = importlib.util.spec_from_file_location("clean_fork", HOOK)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HOOK_MODULE = load_hook()
BULK_CHARS = HOOK_MODULE.BULK_CHARS
MIN_REASON_CHARS = HOOK_MODULE.MIN_REASON_CHARS

TASK_TEXT = (
    "Build harness/farm/collision_check.py as a pure function over the four "
    "materials the caller collects. The contract is at "
    "_dev/contracts/lane-collision.md ── read it there rather than working "
    "from anything quoted here.\n"
)

# Stands in for pasted parent material: file contents, transcript excerpts,
# prior findings. Only its size matters to the gate.
def bulk(size: int) -> str:
    return "x" * size


class CleanForkCase(unittest.TestCase):
    def run_hook(self, payload: object) -> subprocess.CompletedProcess[str]:
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=text,
            capture_output=True,
            text=True,
        )

    def spawn(self, prompt: str, tool: str = "Agent") -> subprocess.CompletedProcess[str]:
        return self.run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": tool,
                "tool_input": {
                    "description": "build the collision check",
                    "prompt": prompt,
                    "subagent_type": "general-purpose",
                },
            }
        )


class TheShapeThatPasses(CleanForkCase):
    """Task text plus a contract path. The gate must be invisible here."""

    def test_task_text_with_a_contract_path_passes(self):
        proc = self.spawn(TASK_TEXT)
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_a_long_but_reasoned_prompt_passes(self):
        prompt = (
            "parent-context: the child grades output the parent already "
            "produced and cannot regenerate\n" + TASK_TEXT + bulk(BULK_CHARS)
        )
        proc = self.spawn(prompt)
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_the_reason_line_is_read_case_insensitively_and_indented(self):
        prompt = (
            "  Parent-Context:  the child must diff against the parent's own "
            "earlier draft\n" + bulk(BULK_CHARS * 2)
        )
        self.assertEqual(self.spawn(prompt).returncode, ALLOWED)

    def test_a_reason_line_further_down_the_prompt_still_counts(self):
        prompt = (
            TASK_TEXT
            + bulk(BULK_CHARS)
            + "\nparent-context: the transcript excerpt below is the evidence "
            "under review\n"
        )
        self.assertEqual(self.spawn(prompt).returncode, ALLOWED)


class BulkWithoutAReason(CleanForkCase):
    def test_bulk_parent_context_with_no_reason_is_refused(self):
        proc = self.spawn(TASK_TEXT + bulk(BULK_CHARS))
        self.assertEqual(proc.returncode, BLOCKED, proc.stdout)

    def test_the_boundary_itself_is_the_first_blocking_value(self):
        # BULK_CHARS allows, BULK_CHARS + 1 refuses. Pinned because an
        # off-by-one here is invisible in any test that uses round numbers far
        # from the edge.
        self.assertEqual(self.spawn(bulk(BULK_CHARS)).returncode, ALLOWED)
        self.assertEqual(self.spawn(bulk(BULK_CHARS + 1)).returncode, BLOCKED)

    def test_a_marker_with_no_reason_behind_it_is_not_a_reason(self):
        for line in ("parent-context:", "parent-context:   ", "parent-context: yes"):
            with self.subTest(line=line):
                proc = self.spawn(line + "\n" + bulk(BULK_CHARS + 1))
                self.assertEqual(proc.returncode, BLOCKED, proc.stdout)

    def test_the_reason_length_boundary(self):
        short = "a" * (MIN_REASON_CHARS - 1)
        exact = "a" * MIN_REASON_CHARS
        self.assertEqual(
            self.spawn(f"parent-context: {short}\n" + bulk(BULK_CHARS + 1)).returncode,
            BLOCKED,
        )
        self.assertEqual(
            self.spawn(f"parent-context: {exact}\n" + bulk(BULK_CHARS + 1)).returncode,
            ALLOWED,
        )

    def test_the_marker_must_be_a_line_of_its_own(self):
        # The words appearing inside the pasted material are not an opt-in;
        # otherwise any prompt quoting this rule would exempt itself.
        prompt = (
            "The rule says a spawn may carry parent-context: with a reason.\n"
            + bulk(BULK_CHARS + 1)
        )
        self.assertEqual(self.spawn(prompt).returncode, BLOCKED)

    def test_the_refusal_says_what_to_do_instead(self):
        err = self.spawn(bulk(BULK_CHARS + 1)).stderr
        self.assertIn("parent-context:", err)
        self.assertIn("path", err)
        # Not a scolding: no accusation vocabulary, and it says what to do.
        for word in ("should not", "must not", "you failed", "wasteful", "careless"):
            self.assertNotIn(word, err.lower())


class ToolNames(CleanForkCase):
    def test_the_legacy_task_spelling_is_gated_too(self):
        # Claude Code 2.1.222 maps the alias `Task` onto the canonical `Agent`;
        # the script accepts either so it is correct whichever the payload has.
        self.assertEqual(self.spawn(bulk(BULK_CHARS + 1), tool="Task").returncode, BLOCKED)
        self.assertEqual(self.spawn(TASK_TEXT, tool="Task").returncode, ALLOWED)

    def test_a_tool_that_is_not_a_spawn_passes(self):
        for tool in ("Bash", "Read", "Edit", "Write", "WebFetch"):
            with self.subTest(tool=tool):
                proc = self.run_hook(
                    {"tool_name": tool, "tool_input": {"prompt": bulk(BULK_CHARS * 2)}}
                )
                self.assertEqual(proc.returncode, ALLOWED, proc.stderr)


class FailsOpen(CleanForkCase):
    """Doubt resolves toward letting the work continue. This is not exec-guard."""

    def test_an_unparseable_payload_passes(self):
        self.assertEqual(self.run_hook("{not json at all").returncode, ALLOWED)

    def test_a_payload_that_is_not_an_object_passes(self):
        self.assertEqual(self.run_hook('["Agent"]').returncode, ALLOWED)

    def test_a_spawn_with_no_readable_tool_input_passes(self):
        proc = self.run_hook({"tool_name": "Agent", "tool_input": "a string"})
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_a_spawn_with_no_prompt_string_passes(self):
        for tool_input in ({}, {"prompt": None}, {"prompt": 4000}):
            with self.subTest(tool_input=tool_input):
                proc = self.run_hook({"tool_name": "Agent", "tool_input": tool_input})
                self.assertEqual(proc.returncode, ALLOWED, proc.stderr)


class Registration(unittest.TestCase):
    def config(self) -> dict:
        return tomllib.loads(
            (REPO / "harness" / "config" / "hooks.toml").read_text(encoding="utf-8")
        )

    def test_the_hook_is_declared_on_the_claude_surface_with_the_right_matcher(self):
        hooks = {h["id"]: h for h in self.config()["hooks"]}
        self.assertIn("clean-fork", hooks)
        spec = hooks["clean-fork"]
        self.assertEqual(spec["claude_events"], ["PreToolUse"])
        self.assertEqual(spec["codex_events"], [])
        self.assertEqual(spec["script"], "harness/hooks/clean_fork.py")
        # The canonical spawn tool is `Agent`; `Task` is its legacy alias and
        # matcher strings are alias-expanded, so either spelling reaches it.
        self.assertEqual(spec["matchers"]["PreToolUse"], "Agent|Task")
        self.assertTrue((REPO / spec["script"]).is_file())

    def test_the_neighbouring_matchers_survive_the_insertion(self):
        # Each matcher is a separate [hooks.matchers] table and a misplaced one
        # silently reassigns the hook above it.
        hooks = {h["id"]: h for h in self.config()["hooks"]}
        self.assertEqual(hooks["exec-guard"]["matchers"]["PreToolUse"], "Bash")
        self.assertEqual(hooks["obs-budget"]["matchers"]["PreToolUse"], "Bash|Read")
        self.assertEqual(hooks["visual-guard"]["matchers"]["PostToolUse"], "Edit|Write")


class Threshold(unittest.TestCase):
    def test_the_threshold_sits_above_the_ordinary_spawn_and_below_the_tail(self):
        # 1,946 Agent/Task spawns measured across the 3,710 local transcripts:
        # median 2,139 characters, p75 3,137, p90 4,308. The gate is meant to
        # bind on the top eighth, so it must clear p75 and stay under p95. A
        # later edit that drops it to the median would refuse most ordinary
        # delegation, which is how a gate gets uninstalled.
        self.assertGreater(BULK_CHARS, 3_137)
        self.assertLess(BULK_CHARS, 5_131)


if __name__ == "__main__":
    unittest.main()

"""PreToolUse observation budget ── bounds reads only once the window is large.

Two obligations, and the second is the one that makes the gate survivable:
above the ceiling an unbounded observation is refused, and BELOW it nothing is
touched at all. A third sits underneath both ── the hook fails open, so a
transcript it cannot read must never block a tool call.

unittest.TestCase classes throughout, deliberately: the canonical command here
is `python3 -m unittest discover -s tests`, which silently collects zero tests
from bare pytest-style functions, so a file written that way would pass by
never running.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "harness" / "hooks" / "obs_budget.py"

ALLOWED = 0
BLOCKED = 2

OVER = 320_000      # past the 300,000 ceiling
UNDER = 120_000     # comfortably below it


def usage_line(total: int, *, sidechain: bool = False) -> str:
    """One transcript row shaped like a real assistant turn.

    The three fields are split rather than dumped into input_tokens because
    the hook must sum all three; a single-field fixture would pass against a
    hook that only read input_tokens.
    """
    third, rest = total // 3, total - 2 * (total // 3)
    return json.dumps(
        {
            "type": "assistant",
            "isSidechain": sidechain,
            "message": {
                "role": "assistant",
                "content": [],
                "usage": {
                    "input_tokens": third,
                    "cache_creation_input_tokens": third,
                    "cache_read_input_tokens": rest,
                },
            },
        }
    )


class ObsBudgetCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def transcript(self, total: int) -> str:
        path = self.tmp / "transcript.jsonl"
        path.write_text(usage_line(total) + "\n", encoding="utf-8")
        return str(path)

    def run_hook(self, payload: object) -> subprocess.CompletedProcess[str]:
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=text,
            capture_output=True,
            text=True,
        )

    def bash(self, command: str, total: int) -> subprocess.CompletedProcess[str]:
        return self.run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {"command": command},
                "transcript_path": self.transcript(total),
            }
        )

    def read(self, tool_input: dict, total: int) -> subprocess.CompletedProcess[str]:
        return self.run_hook(
            {
                "tool_name": "Read",
                "tool_input": tool_input,
                "transcript_path": self.transcript(total),
            }
        )


class UnderTheCeiling(ObsBudgetCase):
    """Below the ceiling the gate is invisible. This is half the contract."""

    def test_unbounded_bash_passes(self):
        proc = self.bash("cat harness/hooks/obs_budget.py", UNDER)
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_read_without_limit_passes(self):
        proc = self.read({"file_path": "/etc/hosts"}, UNDER)
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_the_boundary_itself_is_the_first_blocking_value(self):
        # 299,999 allows, 300,000 refuses. Pinned because an off-by-one here
        # is invisible in any test that uses round numbers far from the edge.
        self.assertEqual(self.bash("cat big.log", 299_999).returncode, ALLOWED)
        self.assertEqual(self.bash("cat big.log", 300_000).returncode, BLOCKED)


class OverTheCeilingBash(ObsBudgetCase):
    def test_unbounded_cat_is_refused(self):
        proc = self.bash("cat harness/hooks/obs_budget.py", OVER)
        self.assertEqual(proc.returncode, BLOCKED, proc.stdout)

    def test_the_refusal_names_the_bound_to_add(self):
        err = self.bash("cat big.log", OVER).stderr
        self.assertIn("head -50", err)
        self.assertIn("wc -l", err)
        # Not a scolding: no accusation vocabulary, and it says what to do.
        for word in ("should not", "must not", "you failed", "wasteful", "careless"):
            self.assertNotIn(word, err.lower())

    def test_head_passes(self):
        proc = self.bash("cat harness/hooks/obs_budget.py | head -50", OVER)
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_the_other_bounded_shapes_pass(self):
        for command in (
            "tail -20 big.log",
            "wc -l big.log",
            "grep -c TODO big.log",
            "grep -rc TODO harness/",
            "git log -n 5",
            "ls -la > /tmp/out.txt",
            "cat big.log >> /tmp/out.txt",
        ):
            with self.subTest(command=command):
                proc = self.bash(command, OVER)
                self.assertEqual(proc.returncode, ALLOWED, f"{command}: {proc.stderr}")

    def test_stream_plumbing_is_not_mistaken_for_a_bound(self):
        # `2>&1` and `>&2` move streams around; neither bounds any output.
        for command in ("cat big.log 2>&1", "cat big.log >&2"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command, OVER).returncode, BLOCKED)


class OverTheCeilingRead(ObsBudgetCase):
    def test_read_without_limit_is_refused(self):
        proc = self.read({"file_path": "/etc/hosts"}, OVER)
        self.assertEqual(proc.returncode, BLOCKED, proc.stdout)
        self.assertIn("limit", proc.stderr)

    def test_read_with_limit_passes(self):
        proc = self.read({"file_path": "/etc/hosts", "limit": 100}, OVER)
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_offset_alone_is_not_a_limit(self):
        proc = self.read({"file_path": "/etc/hosts", "offset": 400}, OVER)
        self.assertEqual(proc.returncode, BLOCKED, proc.stdout)


class OutOfScope(ObsBudgetCase):
    def test_a_tool_that_is_neither_bash_nor_read_passes(self):
        for tool in ("Grep", "Edit", "Write", "WebFetch"):
            with self.subTest(tool=tool):
                proc = self.run_hook(
                    {
                        "tool_name": tool,
                        "tool_input": {"pattern": "x"},
                        "transcript_path": self.transcript(OVER),
                    }
                )
                self.assertEqual(proc.returncode, ALLOWED, proc.stderr)


class FailsOpen(ObsBudgetCase):
    """Doubt resolves toward letting the work continue. This is not exec-guard."""

    def test_an_unreadable_transcript_passes(self):
        proc = self.run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "cat big.log"},
                "transcript_path": str(self.tmp / "does-not-exist.jsonl"),
            }
        )
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_a_missing_transcript_path_passes(self):
        proc = self.run_hook(
            {"tool_name": "Read", "tool_input": {"file_path": "/etc/hosts"}}
        )
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_a_transcript_with_no_usage_row_passes(self):
        path = self.tmp / "empty.jsonl"
        path.write_text('{"type":"user","message":{"role":"user"}}\n', encoding="utf-8")
        proc = self.run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "cat big.log"},
                "transcript_path": str(path),
            }
        )
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_an_unparseable_payload_passes(self):
        proc = self.run_hook("{not json at all")
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)

    def test_a_bash_call_with_no_command_string_passes(self):
        proc = self.run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {},
                "transcript_path": self.transcript(OVER),
            }
        )
        self.assertEqual(proc.returncode, ALLOWED, proc.stderr)


class Registration(unittest.TestCase):
    def test_the_hook_is_declared_on_the_claude_surface_with_the_right_matcher(self):
        import tomllib

        repo = Path(__file__).resolve().parents[1]
        config = tomllib.loads(
            (repo / "harness" / "config" / "hooks.toml").read_text(encoding="utf-8")
        )
        hooks = {h["id"]: h for h in config["hooks"]}
        self.assertIn("obs-budget", hooks)
        spec = hooks["obs-budget"]
        self.assertEqual(spec["claude_events"], ["PreToolUse"])
        self.assertEqual(spec["codex_events"], [])
        self.assertEqual(spec["script"], "harness/hooks/obs_budget.py")
        self.assertEqual(spec["matchers"]["PreToolUse"], "Bash|Read")
        self.assertTrue((repo / spec["script"]).is_file())
        # exec-guard must survive the insertion: its matcher is a separate
        # [hooks.matchers] table and a misplaced one silently reassigns it.
        self.assertEqual(hooks["exec-guard"]["matchers"]["PreToolUse"], "Bash")

    def test_the_ceiling_matches_the_autocompact_override(self):
        # The two numbers are one number. If the override moves and this does
        # not, the gate stops firing where compaction actually starts.
        import importlib.util

        repo = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location(
            "obs_budget", repo / "harness" / "hooks" / "obs_budget.py"
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        import tomllib

        settings = tomllib.loads(
            (repo / "harness" / "config" / "settings.toml").read_text(encoding="utf-8")
        )
        pct = settings["env"]["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"]
        # 30 per cent of the 1M window.
        self.assertEqual(mod.CEILING, int(pct) * 10_000)


if __name__ == "__main__":
    unittest.main()

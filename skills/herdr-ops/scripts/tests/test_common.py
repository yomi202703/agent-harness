import unittest
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import _common as C

from tests import fake_herdr as F

CLI = {
    "pin_check.py": [],
    "spawn.py": ["--kind", "claude", "--model", "caller-model", "--name", "w1", "--created-file", "/tmp/ho-none/ledger.json"],
    "deliver.py": ["--target", "w1", "--text", "hi"],
    "wait_report.py": ["--target", "w1", "--report", "/tmp/ho-none/report.md"],
    "cleanup.py": ["--created-file", "/tmp/ho-none/ledger.json"],
}


class CommonTests(unittest.TestCase):
    def setUp(self):
        self.fake = F.FakeHerdr([])
        self.addCleanup(self.fake.close)

    def test_common_not_in_herdr(self):
        # Process: each CLI's exit status and its one stdout line, read from outside.
        env = self.fake.env(HERDR_ENV=None)
        for script, args in CLI.items():
            code, out, _, _ = F.run(script, args, env)
            self.assertEqual(code, 1, script)
            self.assertEqual(out["error"]["code"], "not_in_herdr", script)
        self.assertEqual(self.fake.calls(), [])

    def test_entry_points_outside_herdr_checks(self):
        # Process: pending.py and worktrees.py, which need no herdr, start as scripts
        # and answer with their exit status and one stdout JSON line.
        with tempfile.TemporaryDirectory(prefix="ho-") as root:
            env = self.fake.env(HERDR_ENV=None)
            code, out, stdout, _ = F.run("pending.py", ["--root", root], env)
            self.assertEqual((code, out["id"], out["result"]["runs"]), (0, "herdr-ops:pending", []))
            self.assertEqual(stdout.count("\n"), 1)
            code, out, stdout, _ = F.run("worktrees.py", ["list", "--repo", root], env)
            self.assertEqual((code, out["error"]["code"]), (2, "not_git"))
            self.assertEqual(stdout.count("\n"), 1)
        self.assertEqual(self.fake.calls(), [])

    def test_common_help_without_env(self):
        env = self.fake.env(HERDR_ENV=None)
        for script in CLI:
            code, _, stdout, _ = F.call(script, ["--help"], env)
            self.assertEqual(code, 0, script)
            self.assertIn("usage:", stdout, script)


class OutputCapTests(unittest.TestCase):
    def test_huge_writer_and_explain_preserve_recipe_fields(self):
        writer = {"branch": "deleg/w1-test", "worktree": "/tmp/worktree", "base_commit": "a" * 40,
                  "main_dirty": ["?? dirty-" + str(i) for i in range(1000)], "linked": ["data"]}
        fixtures = [
            {"id": "herdr-ops:spawn", "result": {"attempts": 2, "start_s": 0.1, "writer": writer}},
            {"id": "herdr-ops:wait_report", "error": {"code": "blocked", "message": "explain=" + "大" * 7005}},
            {"id": "herdr-ops:wait_report", "error": {"code": "needs_decision", "message": "x" * 7005,
             "status_lines": 1, "line": "needs-decision: choose", "status_file": "/tmp/report.status"}},
            {"id": "herdr-ops:cleanup", "result": {"closed": ["w1"], "writers": [
                {"branch": "deleg/w1-test", "commits": 2, "uncommitted": ["x"]}], "noise": "x" * 7005}},
            {"id": "herdr-ops:wait_report", "result": {"report": "/tmp/report", "bytes": 123,
                "waited_ms": 12, "noise": "x" * 7005}},
            {"id": "herdr-ops:deliver", "result": {"prompts": 1, "wait_s": 0.2, "noise": "x" * 7005}},
        ]
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            C.set_trace_path(str(Path(directory) / "report.md"))
            for envelope in fixtures:
                verb = envelope["id"].split(":")[1]
                line = C.output_line(envelope, verb)
                self.assertLessEqual(len(line.encode()), 1024)
                self.assertEqual(line.count("\n"), 1)
                self.assertEqual(line, C.output_line(envelope, verb))
                out = json.loads(line)
                self.assertEqual(json.loads(Path(out["detail_path"]).read_text()), envelope)
                full_bytes = len((json.dumps(envelope, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
                self.assertEqual(out["bytes_suppressed"], full_bytes - len(line.encode()))
                body_key = "result" if "result" in envelope else "error"
                for key, value in envelope[body_key].items():
                    if key not in ("noise", "message", "writer"):
                        self.assertEqual(out[body_key][key], value)
                if verb == "spawn":
                    for key in ("branch", "worktree", "base_commit", "linked"):
                        self.assertEqual(out["result"]["writer"][key], writer[key])
                    self.assertEqual(out["result"]["writer"]["main_dirty"], {"count": 1000})
                if verb == "wait_report" and "error" in out:
                    self.assertLessEqual(len(out["error"]["message"]), 200)
            C.set_trace_path(None)

    def test_fallback_detail_and_adversarial_many_fields(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"HERDR_OPS_RUNS_ROOT": directory}, clear=True):
            C.set_trace_path(None)
            envelope = {"id": "herdr-ops:test", "error": {"code": "test", **{f"field{i}": "x" * 199 for i in range(100)}}}
            line = C.output_line(envelope, "test")
            self.assertLessEqual(len(line.encode()), 1024)
            out = json.loads(line)
            self.assertEqual(out["error"]["code"], "test")
            self.assertEqual(Path(out["detail_path"]).parent, Path(directory))
            self.assertEqual(json.loads(Path(out["detail_path"]).read_text()), envelope)


    def test_hook_self_contained_and_bounded(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as directory:
            # Copy only the hook: no package imports may be required at runtime.
            script = Path(directory) / "deny_delegation.py"
            script.write_bytes((F.SCRIPTS / script.name).read_bytes())
            for tool in ("Agent", "Task", "Workflow"):
                proc = subprocess.run([sys.executable, "-I", str(script)],
                                      input=json.dumps({"tool_name": tool}), capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertLessEqual(len(proc.stdout.encode()), 1024)
                out = json.loads(proc.stdout)
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PreToolUse")

    def test_detail_oserror_does_not_crash_emit(self):
        import io
        for failing in ("os.makedirs", "builtins.open"):
            for emit, exit_code in ((lambda: C.emit_result("test", {"message": "x" * 7005}), 0),
                                    (lambda: C.emit_error("test", "blocked", "x" * 7005), 1)):
                with patch.dict(os.environ, {"HERDR_OPS_TRACE": ""}), \
                        patch(failing, side_effect=OSError("disk full " + "x" * 500)), \
                        patch("sys.stdout", new_callable=io.StringIO) as stdout:
                    with self.assertRaises(SystemExit) as exited:
                        emit()
                    self.assertEqual(exited.exception.code, exit_code)
                    line = stdout.getvalue()
                    self.assertLessEqual(len(line.encode()), 1024)
                    out = json.loads(line)
                    self.assertIsNone(out["detail_path"])
                    self.assertIn("disk full", out["detail_error"])
                    self.assertLessEqual(len(out["detail_error"]), 100)
                    if exit_code:
                        self.assertEqual(out["error"]["code"], "blocked")


class DirectCallStateTests(unittest.TestCase):
    """`F.call` resets only the state the scripts own per invocation, by name
    (d-ah-20261011-111225). It makes no claim that anything else is fresh."""

    def test_named_reset_matches_the_scripts_globals_and_import_time_settings(self):
        # Keeps the names in step with production's own: a `global` a script
        # assigns, and a top-level value it reads from the environment.
        import ast
        globals_, settings = set(), set()
        for path in sorted(F.SCRIPTS.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Global):
                    globals_.update((path.stem, name) for name in node.names)
            for node in tree.body:
                # A string describing the environment is not an environment read.
                if isinstance(node, (ast.Assign, ast.AnnAssign)) and any(
                        isinstance(part, ast.Attribute) and part.attr == "environ"
                        for part in ast.walk(node)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    settings.update((path.stem, t.id) for t in targets)
        self.assertEqual(globals_, {("_common", name) for name in F.RESET_COMMON})
        # HERDR_BIN is only read by _herdr_process, which F.call replaces.
        self.assertEqual(settings, {("_common", "HERDR_BIN")} | {("_start", name) for name in F.RESET_START})

    def test_each_named_item_is_reset_for_the_call_and_given_back(self):
        import _start as S
        import pending
        dirty = {"_trace_path": Path("/nonexistent/trace.jsonl"), "_run_started": 1.0, "_sleep_count": 7,
                 "_sleep_ms": 9.5, "_socket_seq": 11}
        for name, value in dirty.items():
            self.addCleanup(setattr, C, name, getattr(C, name))
            setattr(C, name, value)
        for name in F.RESET_START:
            self.addCleanup(setattr, S, name, getattr(S, name))
            setattr(S, name, -1.0)
        seen = {}

        def main(argv):
            seen.update({name: getattr(C, name) for name in F.RESET_COMMON})
            seen.update({name: getattr(S, name) for name in F.RESET_START})

        root = tempfile.mkdtemp(prefix="ho-reset-")
        self.addCleanup(os.rmdir, root)
        with patch.object(pending, "main", main):
            F.call("pending.py", ["--root", root],
                   {"HERDR_OPS_LAUNCH_OBSERVE_S": "3", "HERDR_OPS_CODEX_THREAD_DEADLINE_S": ""})
        self.assertEqual(set(dirty), set(F.RESET_COMMON))
        self.assertEqual(seen, {**F.RESET_COMMON, "LAUNCH_OBSERVE_S": 3.0, "THREAD_DEADLINE_S": 180.0})
        self.assertEqual({name: getattr(C, name) for name in dirty}, dirty)
        self.assertEqual({name: getattr(S, name) for name in F.RESET_START}, dict.fromkeys(F.RESET_START, -1.0))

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
    """`F.call` runs many mains in one interpreter, so every piece of module state a
    process would start fresh must be reset by it; a new one has to be named there."""

    def test_call_resets_every_global_and_import_time_setting(self):
        import ast
        globals_, settings = set(), set()
        for path in sorted(F.SCRIPTS.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Global):
                    globals_.update((path.stem, name) for name in node.names)
            for node in tree.body:
                if isinstance(node, (ast.Assign, ast.AnnAssign)) and "environ" in ast.unparse(node):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    settings.update((path.stem, t.id) for t in targets)
        self.assertEqual(globals_, {("_common", name) for name in F.FRESH_COMMON})
        # HERDR_BIN is only read by _herdr_process, which F.call replaces.
        self.assertEqual(settings, {("_common", "HERDR_BIN")} | {("_start", name) for name in F._START_ENV})

    def test_call_gives_every_module_container_its_fresh_contents(self):
        # In-place state: a dict, list or set at module level that a script
        # fills (codex_client._VERSIONS) survives `global`-free code, so the
        # scan above cannot see it (review 3:1).
        import __future__
        import ast
        import pickle
        import re
        import subprocess
        import sys
        import types
        import typing
        modules = F.script_modules()
        self.assertLessEqual({path.stem for path in F.SCRIPTS.glob("*.py")} - set(F.HOOKS), set(modules))
        # 1. Every module-level value is immutable, code, or a container F.call refills.
        plain = (types.ModuleType, types.FunctionType, types.BuiltinFunctionType, type, int, float, str, bytes,
                 bool, type(None), tuple, frozenset, re.Pattern, os.PathLike, __future__._Feature,
                 typing._SpecialForm)
        loose = []
        for name in F.FRESH_MODULES:
            for attr, value in vars(modules[name]).items():
                if attr.startswith("__"):
                    continue
                if isinstance(value, F.CONTAINER_TYPES):
                    if (name, attr) not in F.FRESH_CONTAINERS:
                        loose.append((name, attr))
                elif not isinstance(value, plain):
                    loose.append((name, attr, type(value).__name__))
                if isinstance(value, type) and value.__module__ == name:
                    loose += [(name, attr, key) for key, held in vars(value).items()
                              if isinstance(held, F.CONTAINER_TYPES) and not key.startswith("__")]
        self.assertEqual(loose, [])
        # 2. Every module-level name a function mutates in place is one of those containers.
        mutators = {"append", "extend", "insert", "pop", "popitem", "remove", "clear", "update", "add",
                    "discard", "setdefault", "sort", "reverse", "__setitem__", "__delitem__"}
        mutated = set()
        for path in sorted(F.SCRIPTS.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            top = {t.id for node in tree.body if isinstance(node, (ast.Assign, ast.AnnAssign))
                   for t in (node.targets if isinstance(node, ast.Assign) else [node.target])
                   if isinstance(t, ast.Name)}
            for func in ast.walk(tree):
                if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    continue
                local = {a.arg for a in ast.walk(func.args) if isinstance(a, ast.arg)}
                local |= {n.id for n in ast.walk(func) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
                local -= {n for g in ast.walk(func) if isinstance(g, ast.Global) for n in g.names}
                for node in ast.walk(func):
                    target = None
                    if isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)):
                        target = node.value
                    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                            and node.func.attr in mutators:
                        target = node.func.value
                    elif isinstance(node, ast.AugAssign):
                        target = node.target
                    if isinstance(target, ast.Name) and target.id in top and target.id not in local:
                        mutated.add((path.stem, target.id))
        self.assertIn(("codex_client", "_VERSIONS"), mutated)
        rebound = {("_common", name) for name in F.FRESH_COMMON}
        self.assertEqual({key for key in mutated if key not in rebound} - set(F.FRESH_CONTAINERS), set())
        # 3. The fresh contents are what a fresh process imports.
        names = sorted({name for name, _ in F.FRESH_CONTAINERS})
        probe = ("import importlib, pickle, sys\n"
                 f"sys.path.insert(0, {str(F.SCRIPTS)!r})\n"
                 f"names = {names!r}\n"
                 "mods = {n: importlib.import_module(n) for n in names}\n"
                 f"keys = {sorted(F.FRESH_CONTAINERS)!r}\n"
                 "sys.stdout.buffer.write(pickle.dumps({k: getattr(mods[k[0]], k[1]) for k in keys}))\n")
        proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, check=True, timeout=60,
                              env={k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "CODEX_"))})
        self.assertEqual(pickle.loads(proc.stdout), F.FRESH_CONTAINERS)

    def test_call_refills_containers_and_gives_the_caller_its_own_back(self):
        import codex_client
        sentinel = ("/nonexistent/codex", 1)
        codex_client._VERSIONS[sentinel] = "9.9.9"
        self.addCleanup(codex_client._VERSIONS.pop, sentinel, None)
        alias = codex_client._VERSIONS
        with F._fresh_containers():
            self.assertNotIn(sentinel, codex_client._VERSIONS)
            codex_client._VERSIONS[("/inner", 2)] = "1.0.0"
            with F._fresh_containers():  # a nested call (round.py's child) starts fresh too
                self.assertEqual(codex_client._VERSIONS, F.FRESH_CONTAINERS[("codex_client", "_VERSIONS")])
            self.assertIn(("/inner", 2), codex_client._VERSIONS)
        self.assertIs(codex_client._VERSIONS, alias)
        self.assertEqual(codex_client._VERSIONS[sentinel], "9.9.9")
        self.assertNotIn(("/inner", 2), codex_client._VERSIONS)

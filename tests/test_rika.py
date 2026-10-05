"""Workflow invariants of rika.py, driven through its CLI over throwaway repos.

Leak scan, the concurrency probe and the pre-commit hook are stubbed by
command so each exit code can be forced. The verify command is a shell line
each test chooses, so a deletion can be made to go green or red.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RIKA = Path(__file__).resolve().parents[1] / "scripts" / "rika" / "rika.py"
sys.path.insert(0, str(RIKA.parent))
import rika  # noqa: E402


class RikaCase(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(os.path.realpath(self._td.name))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        gitconfig = self.tmp / "gitconfig"
        gitconfig.write_text("[user]\n\tname = t\n\temail = t@example.invalid\n"
                             "[init]\n\tdefaultBranch = main\n")
        self.codes = self.tmp / "codes"
        self.codes.mkdir()
        stub = self.tmp / "stub.sh"
        stub.write_text('#!/bin/sh\nf="$1"; shift\nc=$(cat "$f" 2>/dev/null || echo 0)\n'
                        'echo "stub $f $*"\nexit "$c"\n')
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(gitconfig),
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "RIKA_STATE_ROOT": str(self.tmp / "state"),
                    "RIKA_LEAK_SCAN": f"sh {stub} {self.codes / 'leak'}",
                    "RIKA_PROBE": f"sh {stub} {self.codes / 'probe'}",
                    "RIKA_HOOK": f"sh {stub} {self.codes / 'hook'}"}
        self.git("init", "-q")
        (self.repo / "keep.txt").write_text("keep\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "seed")

    def tearDown(self) -> None:
        self._td.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *args], env=self.env,
                              capture_output=True, text=True, check=True).stdout

    def seed(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "files")

    def rika(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(RIKA), *args], env=self.env,
                              capture_output=True, text=True)

    def run_(self, *extra: str) -> tuple[int, str, str]:
        p = self.rika("run", str(self.repo), *extra)
        run = p.stderr.split()[1] if p.stderr.startswith("run ") else ""
        return p.returncode, p.stdout, run

    def state(self, run: str) -> dict:
        return json.loads((self.tmp / "state" / run / "state.json").read_text())


class HappyPath(RikaCase):
    def test_dirty_tree_is_checkpointed_and_nothing_else_happens_without_verify(self):
        (self.repo / "dirty.txt").write_text("dirty\n")
        code, out, run = self.run_("--trailer", "Co-Authored-By: x <x@example.invalid>")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("DONE rika-chan"), out)
        self.assertIn("- 3c 削除: SKIPPED ── verify command なし", out)
        self.assertIn("- 締め commit: CLEAN", out)
        body = self.git("log", "-1", "--format=%B")
        self.assertIn(f"Rika-Run: {run}", body)
        self.assertIn("Rika-Phase: C0", body)
        self.assertIn("Co-Authored-By: x", body)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_clean_tree_seeds_c0_from_head(self):
        head = self.git("rev-parse", "HEAD").strip()
        code, out, run = self.run_()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(run)["c0"], head)
        self.assertTrue(self.state(run)["c0_seed"])

    def test_no_port_is_left(self):
        self.assertFalse(hasattr(rika, "SCHEMAS"))
        self.assertNotIn("blind", " ".join(rika.STEPS))
        self.assertEqual(self.rika("submit", "x", "ripple", "a.json").returncode, 2)


class Gates(RikaCase):
    def test_probe_unmeasured_blocks(self):
        (self.codes / "probe").write_text("2")
        code, out, _ = self.run_()
        self.assertEqual(code, 1)
        self.assertIn("PROBE_UNMEASURED", out)

    def test_visible_writer_blocks_unless_allowed(self):
        (self.codes / "probe").write_text("1")
        code, out, _ = self.run_()
        self.assertEqual(code, 1)
        self.assertIn("CONCURRENT", out)
        code, out, _ = self.run_("--allow-concurrent")
        self.assertEqual(code, 0, out)
        self.assertIn("- 並走: RAN", out)

    def test_committed_leak_blocks_before_anything(self):
        (self.codes / "leak").write_text("1")
        (self.repo / "dirty.txt").write_text("dirty\n")
        head = self.git("rev-parse", "HEAD")
        code, out, _ = self.run_()
        self.assertEqual(code, 1)
        self.assertIn("LEAK_TRACKED", out)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_red_hook_blocks_before_any_commit(self):
        (self.codes / "hook").write_text("1")
        (self.repo / "dirty.txt").write_text("dirty\n")
        head = self.git("rev-parse", "HEAD")
        code, out, run = self.run_()
        self.assertEqual(code, 1)
        self.assertIn("HOOK_PREFLIGHT", out)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertIsNone(self.state(run)["c0"])

    def test_hook_sees_the_c0_set_and_the_real_index_is_untouched(self):
        seen = self.tmp / "seen.txt"
        hook = self.tmp / "hook.sh"
        hook.write_text(f'#!/bin/sh\ngit diff --cached --name-only > "{seen}"\n')
        self.env["RIKA_HOOK"] = f"sh {hook}"
        (self.repo / "dirty.txt").write_text("dirty\n")
        code, out, _ = self.run_()
        self.assertEqual(code, 0, out)
        self.assertIn("dirty.txt", seen.read_text())

    def test_interrupted_commit_is_recovered_from_trailers(self):
        (self.codes / "hook").write_text("1")
        (self.repo / "dirty.txt").write_text("dirty\n")
        _, _, run = self.run_()
        # Simulate a crash after git commit and before the state recorded C0.
        (self.codes / "hook").write_text("0")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"c0\n\nRika-Run: {run}\nRika-Phase: C0\n")
        st = self.state(run)
        st.update(blocked=None, pending="C0", cursor=rika.STEPS.index("c0"))
        (self.tmp / "state" / run / "state.json").write_text(json.dumps(st))
        p = self.rika("resume", run)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.state(run)["c0"], self.git("rev-parse", "HEAD").strip())
        self.assertFalse(self.state(run)["c0_seed"])


VERIFY_IMPORT = "python3 -c 'import main'"


class Deletion(RikaCase):
    def test_unreferenced_definition_is_deleted_and_committed(self):
        self.seed({"main.py": "import lib\n\nlib.used_fn()\n",
                   "lib.py": "def used_fn():\n    return 1\n\n\n"
                             "# helper nobody calls\n"
                             "def orphan_helper():\n    return 2\n"})
        code, out, run = self.run_("--verify-cmd", VERIFY_IMPORT)
        self.assertEqual(code, 0, out)
        self.assertIn("削除 1 件: lib.py:orphan_helper", out)
        self.assertEqual((self.repo / "lib.py").read_text(), "def used_fn():\n    return 1\n")
        self.assertIn("Rika-Phase: close", self.git("log", "-1", "--format=%B"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_deletion_that_turns_verify_red_is_restored(self):
        lib = "def used_fn():\n    return 1\n\n\ndef orphan_helper():\n    return 2\n"
        self.seed({"main.py": "import lib\n\nlib.used_fn()\n", "lib.py": lib})
        code, out, run = self.run_("--verify-cmd", "grep -q orphan lib.py")
        self.assertEqual(code, 0, out)
        self.assertIn("削除 0 件", out)
        self.assertIn("赤で戻した 1", out)
        self.assertEqual((self.repo / "lib.py").read_text(), lib)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_second_order_orphan_goes_in_the_next_round(self):
        self.seed({"main.py": "import lib\n\nlib.used_fn()\n",
                   "lib.py": "def used_fn():\n    return 1\n\n\n"
                             "def inner_helper():\n    return 2\n\n\n"
                             "def outer_helper():\n    return inner_helper()\n"})
        code, out, run = self.run_("--verify-cmd", VERIFY_IMPORT)
        self.assertEqual(code, 0, out)
        self.assertIn("削除 2 件", out)
        self.assertEqual(self.state(run)["deletion"]["round"], 2)
        self.assertEqual((self.repo / "lib.py").read_text(), "def used_fn():\n    return 1\n")

    def test_an_unreferenced_file_is_removed(self):
        self.seed({"main.py": "print(1)\n", "lonely.py": "X = 1\n"})
        code, out, _ = self.run_("--verify-cmd", VERIFY_IMPORT)
        self.assertEqual(code, 0, out)
        self.assertIn("lonely.py", out)
        self.assertFalse((self.repo / "lonely.py").exists())
        self.assertNotIn("lonely.py", self.git("ls-files"))

    def test_red_baseline_that_cannot_be_compared_deletes_nothing(self):
        self.seed({"main.py": "print(1)\n", "lonely.py": "X = 1\n"})
        code, out, _ = self.run_("--verify-cmd", "false")
        self.assertEqual(code, 0, out)
        self.assertIn("- 3c 削除: SKIPPED", out)
        self.assertTrue((self.repo / "lonely.py").exists())

    def test_an_interrupted_deletion_is_undone_on_resume(self):
        self.seed({"main.py": "print(1)\n", "lonely.py": "X = 1\n"})
        code, out, run = self.run_("--verify-cmd", VERIFY_IMPORT)
        self.assertEqual(code, 0, out)
        # Rewind to just after the edit, before its verdict was recorded.
        self.git("reset", "-q", "--hard", "HEAD~1")
        st = self.state(run)
        saved = {"path": "lonely.py", "mode": 0o644,
                 "bytes": __import__("base64").b64encode(b"X = 1\n").decode()}
        self.git("rm", "-q", "lonely.py")
        st.update(cursor=rika.STEPS.index("deletion"), passes={},
                  deletion={"round": 0, "tried": {}, "inflight": saved})
        (self.tmp / "state" / run / "state.json").write_text(json.dumps(st))
        p = self.rika("resume", run)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        # Restored, then tried again from a clean start and kept.
        self.assertIn("削除 1 件: lonely.py", p.stdout)
        self.assertIsNone(self.state(run)["deletion"]["inflight"])


class Rewrite(RikaCase):
    def test_a_renamed_path_is_rewritten_and_committed_without_verify(self):
        self.seed({"a/tool.sh": "echo " + "x" * 200 + "\n", "README.md": "Run a/tool.sh.\n"})
        self.git("mv", "a/tool.sh", "a/run.sh")
        self.git("commit", "-q", "-m", "rename")
        code, out, _ = self.run_()
        self.assertEqual(code, 0, out)
        self.assertIn("- 書き換え: RAN ── パス 1 / 識別子 0 箇所: README.md", out)
        self.assertEqual((self.repo / "README.md").read_text(), "Run a/run.sh.\n")
        self.assertIn("Rika-Phase: close", self.git("log", "-1", "--format=%B"))


class Spans(unittest.TestCase):
    def test_python_span_takes_decorators(self):
        text = "import x\n\n\n@deco\n@other(1)\ndef target():\n    pass\n"
        self.assertEqual(rika.py_span(text, "target"), (4, 7))
        self.assertIsInstance(rika.py_span(text, "missing"), str)

    def test_cut_keeps_one_separator_and_takes_the_comment_above(self):
        text = "a = 1\n\n\n# about f\ndef f():\n    pass\n\n\nb = 2\n"
        self.assertEqual(rika.cut_lines(text, 5, 6, "#"), "a = 1\n\n\nb = 2\n")

    def test_cut_at_either_edge_leaves_no_stray_blank(self):
        self.assertEqual(rika.cut_lines("def f():\n    pass\n\n\nb = 2\n", 1, 2, "#"),
                         "b = 2\n")
        self.assertEqual(rika.cut_lines("a = 1\n\n\ndef f():\n    pass\n", 4, 5, "#"),
                         "a = 1\n")


def _typescript() -> Path | None:
    v = os.environ.get("RIKA_TEST_TYPESCRIPT")
    if v:
        return Path(v)
    npm = shutil.which("npm")
    if not npm:
        return None
    root = subprocess.run([npm, "root", "-g"], capture_output=True, text=True).stdout.strip()
    ts = Path(root) / "typescript"
    return ts if ts.is_dir() else None


@unittest.skipUnless(shutil.which("node") and _typescript(),
                     "needs node and a typescript package (RIKA_TEST_TYPESCRIPT)")
class TsSpans(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self._td.name))
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / "typescript").symlink_to(_typescript())

    def tearDown(self) -> None:
        self._td.cleanup()

    def span(self, text: str, name: str):
        f = self.root / "m.ts"
        f.write_text(text)
        return rika.ts_span(f, name)

    def test_jsdoc_and_overloads_are_one_span(self):
        text = ("export const a = 1;\n\n/**\n * doc\n */\nexport function f (x: string): string;\n"
                "export function f (x: number): number;\nexport function f (x: any) {\n"
                "  return x;\n}\n\nexport type T = 1;\n")
        self.assertEqual(self.span(text, "f"), (3, 10))
        self.assertEqual(self.span(text, "T"), (12, 12))

    def test_shared_line_and_multi_declarations_are_refused(self):
        self.assertIsInstance(self.span("const a = 1, b = 2;\n", "a"), str)
        self.assertIsInstance(self.span("const z = 0; function g () {}\n", "g"), str)


class VerifyCommand(RikaCase):
    def test_package_scripts_chain_typecheck_and_lint_before_tests(self):
        self.seed({"tests/index.ts": "// ts\n",
                   "package.json": '{"scripts": {"test": "true", "lint": "true", '
                                   '"typecheck": "true"}}\n'})
        code, out, run = self.run_()
        self.assertEqual(self.state(run)["baseline"]["cmd"],
                         "npm run -s typecheck && npm run -s lint && npm test --silent")

    def test_a_tests_directory_without_python_is_not_pytest(self):
        self.seed({"tests/index.ts": "// ts\n"})
        code, out, run = self.run_()
        self.assertIsNone(self.state(run)["baseline"])


class DeadcodeGenerator(unittest.TestCase):
    def test_test_files_are_not_candidates_and_ts_exports_are(self):
        import candidates
        with tempfile.TemporaryDirectory() as td:
            r = Path(os.path.realpath(td))
            env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
            (r / "src").mkdir()
            (r / "src" / "a.spec.ts").write_text("import { used } from './used.ts';\n")
            (r / "src" / "used.ts").write_text("export function used () {}\n"
                                               "export function orphanFn () {}\n")
            subprocess.run(["git", "-C", str(r), "init", "-q"], env=env, check=True)
            subprocess.run(["git", "-C", str(r), "add", "-A"], env=env, check=True)
            got, skipped, _ = candidates.deadcode(r, r)
        names = {(c["kind"], c["name"]) for c in got}
        self.assertNotIn(("file", "src/a.spec.ts"), names)
        self.assertIn(("definition", "orphanFn"), names)
        self.assertNotIn(("definition", "used"), names)
        self.assertEqual(skipped, 0)


if __name__ == "__main__":
    unittest.main()

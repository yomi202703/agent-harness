"""Every error envelope carries `next`, the move for its code (sweep of 2026-10-05).

The table in _common.NEXT is checked against the codes the scripts actually
emit, read from their source, so a new emit_error code without a move fails
here and not in an orchestrator's context.
"""
import glob
import json
import os
import re
import subprocess
import sys
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)
import _common as C  # noqa: E402

LITERAL_CODE = re.compile(r'emit_error\(\s*\w+\s*,\s*"([a-z_]+)"')
# Codes raised as exception attributes and passed through `exc.code`.
RAISED_CODE = re.compile(r'(?:WorktreeError)\(\s*"([a-z_]+)"')


def emitted_codes():
    codes = set()
    for path in glob.glob(os.path.join(SCRIPTS, "*.py")):
        if os.path.islink(path):  # codex_client.py is codex-ops'; its codes surface here as codex_refused
            continue
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        codes.update(LITERAL_CODE.findall(text))
        codes.update(RAISED_CODE.findall(text))
    return codes


def run(script, *args, env=None):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, env=env)


class NextTests(unittest.TestCase):
    def test_every_emitted_code_has_a_move(self):
        codes = emitted_codes()
        self.assertGreater(len(codes), 25, codes)
        missing = sorted(c for c in codes if c not in C.NEXT)
        self.assertEqual(missing, [], f"codes without a NEXT entry: {missing}")

    def test_every_move_fits_the_line_unshortened(self):
        for code, move in C.NEXT.items():
            with self.subTest(code=code):
                self.assertLessEqual(len(move), 200)
                self.assertTrue(move.endswith("."), move)

    def test_a_refusal_outside_herdr_carries_next(self):
        env = {k: v for k, v in os.environ.items() if k != "HERDR_ENV"}
        done = run("pin_check.py", env=env)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual(out["error"]["code"], "not_in_herdr")
        self.assertEqual(out["error"]["next"], C.NEXT["not_in_herdr"])

    def test_a_usage_refusal_carries_next_at_exit_2(self):
        env = dict(os.environ, HERDR_ENV="1")
        done = run("wait_report.py", "--target", "w1", "--report", "relative.md", env=env)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual(out["error"]["code"], "report_not_absolute")
        self.assertEqual(out["error"]["next"], "Pass --report as an absolute path.")

    def test_an_unknown_code_gets_the_default_and_the_cap_keeps_next(self):
        line = C.output_line({"id": "herdr-ops:test", "error": {"code": "whatever", "message": "m" * 5000,
                                                              "next": C.NEXT_DEFAULT}}, "test")
        out = json.loads(line)
        self.assertEqual(out["error"]["next"], C.NEXT_DEFAULT)
        self.assertLessEqual(len(line.encode()), C.STDOUT_CAP)


if __name__ == "__main__":
    unittest.main()

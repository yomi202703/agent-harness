"""The router (tests/inproc.py) answers as a real process does where review found it did not.

Each case runs the same `python -c` call once as a real process and once
through `inproc.route`, and asserts the two outcomes are equal.
"""
import json
import os
import subprocess
import sys
import time
import types
import unittest

from tests import inproc

PY = sys.executable


def outcome(runner, code, streams=False, **kwargs):
    try:
        done = runner([PY, "-c", code], capture_output=True, text=True, **kwargs)
    except subprocess.TimeoutExpired:
        return ("timeout",)
    return ("exit", done.returncode, done.stdout, *((done.stderr,) if streams else ()))


class RouterFidelityTests(unittest.TestCase):
    def same_as_process(self, code, streams=False, **kwargs):
        real = outcome(inproc.REAL_RUN, code, streams, **kwargs)
        started = time.monotonic()
        routed = outcome(inproc.route, code, streams, **kwargs)
        self.assertEqual(routed, real, code)
        return real, time.monotonic() - started

    def test_a_timeout_ends_every_blocking_wait(self):
        # Review of 5be06862: only sleeps were bounded, so Event.wait(.08)
        # under timeout=.03 finished in process and timed out as a process.
        waits = {
            "event": "import threading\nthreading.Event().wait(3)",
            "condition": "import threading\nc = threading.Condition()\nc.acquire()\nc.wait(3)",
            "queue": "import queue\nqueue.Queue().get(timeout=3)",
            "lock": "import threading\nl = threading.Lock()\nl.acquire()\nl.acquire(timeout=3)",
            "select": "import os, select\nr, w = os.pipe()\nselect.select([r], [], [], 3)",
            "polling": "import time\nend = time.monotonic() + 3\nwhile time.monotonic() < end:\n    pass",
            "sleep": "import time\ntime.sleep(3)",
            "swallowed": "import threading\ntry:\n    threading.Event().wait(3)\nexcept BaseException:\n"
                         "    pass\nthreading.Event().wait(3)",
        }
        for label, code in waits.items():
            with self.subTest(wait=label):
                real, elapsed = self.same_as_process(code + "\nprint('finished')", timeout=0.5)
                self.assertEqual(real, ("timeout",))
                self.assertLess(elapsed, 2.0)

    def test_a_wait_within_the_timeout_finishes(self):
        real, _ = self.same_as_process("import threading\nthreading.Event().wait(0.05)\nprint('finished')",
                                       timeout=5)
        self.assertEqual(real, ("exit", 0, "finished\n"))

    def test_a_module_only_the_parent_imported_is_not_importable(self):
        # Review of 5be06862: sys.modules entries present only in the parent
        # made an import succeed in process that fails in a fresh process.
        name = "ho_parent_only_module"
        sys.modules[name] = types.ModuleType(name)
        try:
            real, _ = self.same_as_process(f"import {name}\nprint('imported')")
        finally:
            del sys.modules[name]
        self.assertEqual(real[:2], ("exit", 1))

    def test_class_and_module_mutations_end_with_the_run(self):
        # Review of 5be06862: a JSONEncoder change survived into later runs.
        mutations = (
            ("json class", "import json\njson.JSONEncoder.item_separator = ';'",
             "import json\nprint(json.dumps([1, 2]))"),
            ("shared class", "import enum\nenum.Enum.ho_mark = 1",
             "import enum\nprint(hasattr(enum.Enum, 'ho_mark'))"),
            ("pinned class", "import subprocess\nsubprocess.Popen.ho_mark = 1",
             "import subprocess\nprint(hasattr(subprocess.Popen, 'ho_mark'))"),
            ("shared module", "import os\nos.ho_mark = 1", "import os\nprint(hasattr(os, 'ho_mark'))"),
        )
        for label, mutate, observe in mutations:
            with self.subTest(mutation=label):
                self.same_as_process(mutate)
                real, _ = self.same_as_process(observe)
                self.assertEqual(real[:2], ("exit", 0))
        import enum
        self.assertEqual(json.JSONEncoder.item_separator, ", ")
        self.assertFalse(hasattr(enum.Enum, "ho_mark"))
        self.assertFalse(hasattr(subprocess.Popen, "ho_mark"))
        self.assertFalse(hasattr(os, "ho_mark"))

    def test_streams_follow_the_environment_encoding(self):
        # Review of 5be06862: fixed UTF-8 streams let Japanese output exit 0
        # under PYTHONIOENCODING=ascii, where a process exits 1.
        ascii_env = dict(os.environ, PYTHONIOENCODING="ascii")
        real, _ = self.same_as_process("print('答え')", env=ascii_env)
        self.assertEqual(real[:2], ("exit", 1))
        real, _ = self.same_as_process("import sys\nsys.stderr.write('答え\\n')", streams=True, env=ascii_env)
        self.assertEqual(real, ("exit", 0, "", "\\u7b54\\u3048\n"))
        real, _ = self.same_as_process("print('答え')", streams=True)
        self.assertEqual(real, ("exit", 0, "答え\n", ""))


if __name__ == "__main__":
    unittest.main()

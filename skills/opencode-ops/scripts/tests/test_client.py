"""Tests for the opencode client. No network, no opencode binary: the
subprocess is faked throughout (a fake `opencode --version` script for
check_version, an injected runner for run). Runnable with:

    python3 -m unittest discover -s skills/opencode-ops/scripts/tests -t skills/opencode-ops/scripts -q
"""
import json
import os
import stat
import unittest

import client


def line(**event):
    return json.dumps(event)


def text_part(text):
    return line(type="text", part={"type": "text", "text": text})


STREAM = "\n".join([
    line(type="step_start", sessionID="s-1"),
    text_part("probe-ok"),
    line(type="step_finish", sessionID="s-1"),
])


def fake_opencode(path, out, code=0):
    path.write_text(f"#!/bin/sh\necho '{out}'\nexit {code}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return str(path)


class PinTest(unittest.TestCase):
    def test_model_pin(self):
        self.assertEqual(client.MODEL, "opencode/muse-spark-1.3-contributor-free")

    def test_tested_version(self):
        self.assertEqual(client.TESTED_VERSION, "1.18.35")


class RunCommandTest(unittest.TestCase):
    def setUp(self):
        client._VERSIONS.clear()
        self._check = client.check_version
        client.check_version = lambda bin="opencode", **_: client.TESTED_VERSION
        self.addCleanup(setattr, client, "check_version", self._check)
        self.tmp = self._tmpdir()
        self.addCleanup(self._rmtree, self.tmp)

    def _tmpdir(self):
        import tempfile
        return tempfile.mkdtemp(prefix="opencode-ops-test-")

    def _rmtree(self, path):
        import shutil
        shutil.rmtree(path, ignore_errors=True)

    def test_argv_shape(self):
        cmd = client.run_command("hello", cwd=self.tmp)
        self.assertEqual(cmd[:6], ["opencode", "run", "--format", "json", "-m", client.MODEL])
        self.assertIn("--dir", cmd)
        self.assertEqual(cmd[cmd.index("--dir") + 1], str(__import__("pathlib").Path(self.tmp).resolve()))
        self.assertEqual(cmd[-1], "hello")
        self.assertNotIn("--agent", cmd)
        self.assertNotIn("--auto", cmd)

    def test_agent_is_passed(self):
        cmd = client.run_command("hello", cwd=self.tmp, agent="plan")
        self.assertEqual(cmd[cmd.index("--agent") + 1], "plan")

    def test_model_override(self):
        cmd = client.run_command("hello", cwd=self.tmp, model="openai/gpt-5.5")
        self.assertEqual(cmd[cmd.index("-m") + 1], "openai/gpt-5.5")

    def test_relative_cwd_is_made_absolute(self):
        cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, cwd)
        os.mkdir("w")
        cmd = client.run_command("hello", cwd="w")
        want = str((__import__("pathlib").Path(self.tmp) / "w").resolve())
        self.assertEqual(cmd[cmd.index("--dir") + 1], want)

    def test_refuses_a_bad_call(self):
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.run_command("  ", cwd=self.tmp)
        self.assertEqual(err.exception.kind, "argument")
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.run_command("hi", cwd="/no/such/dir")
        self.assertEqual(err.exception.kind, "argument")
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.run_command("hi", cwd=self.tmp, model=" ")
        self.assertEqual(err.exception.kind, "argument")
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.run_command("hi", cwd=self.tmp, agent=" ")
        self.assertEqual(err.exception.kind, "argument")

    def test_builder_checks_the_version(self):
        def refuse(bin="opencode", **_):
            raise client.OpencodeOpsError("version", "found opencode 9.9.9")
        client.check_version = refuse
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.run_command("hi", cwd=self.tmp)
        self.assertEqual(err.exception.kind, "version")


class CheckVersionTest(unittest.TestCase):
    def setUp(self):
        client._VERSIONS.clear()
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="opencode-ops-test-")
        self.addCleanup(self._rmtree, self.tmp)

    def _rmtree(self, path):
        import shutil
        shutil.rmtree(path, ignore_errors=True)

    def test_accepts_the_tested_build(self):
        from pathlib import Path
        bin = fake_opencode(Path(self.tmp) / "opencode", f"1.18.35")
        self.assertEqual(client.check_version(bin), "1.18.35")

    def test_refuses_an_untested_build(self):
        from pathlib import Path
        bin = fake_opencode(Path(self.tmp) / "other", "9.9.9", )
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.check_version(bin)
        self.assertEqual(err.exception.kind, "version")

    def test_refuses_broken_and_missing_binaries(self):
        from pathlib import Path
        bin = fake_opencode(Path(self.tmp) / "boom", "boom", code=3)
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.check_version(bin)
        self.assertEqual(err.exception.kind, "binary")
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.check_version(os.path.join(self.tmp, "missing"))
        self.assertEqual(err.exception.kind, "binary")

    def test_reprobes_a_replaced_binary(self):
        from pathlib import Path
        target = Path(self.tmp) / "opencode"
        fake_opencode(target, "1.18.35")
        self.assertEqual(client.check_version(str(target)), "1.18.35")
        os.utime(target, ns=(1, 1))
        target.write_text("#!/bin/sh\necho '0.0.0'\n", encoding="utf-8")
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.check_version(str(target))
        self.assertEqual(err.exception.kind, "version")


class HoleTest(unittest.TestCase):
    def test_success_is_no_hole(self):
        self.assertIsNone(client.hole(0, STREAM, ""))

    def test_error_event_is_a_hole(self):
        bad = line(type="error", error={"name": "UnknownError",
                                        "data": {"message": "Unexpected server error"}})
        reason = client.hole(1, bad, "")
        self.assertIn("exit 1", reason)
        self.assertIn("Unexpected server error", reason)

    def test_nonzero_exit_without_events_is_a_hole(self):
        reason = client.hole(1, "", "bad flag")
        self.assertIn("exit 1", reason)
        self.assertIn("bad flag", reason)

    def test_exit_zero_without_answer_text_is_a_hole(self):
        quiet = line(type="step_start", sessionID="s-1") + "\n" + \
            line(type="step_finish", sessionID="s-1")
        self.assertIn("without answer text", client.hole(0, quiet, ""))

    def test_non_json_line_is_a_hole(self):
        reason = client.hole(0, STREAM + "\nnot json", "")
        self.assertIn("not JSON", reason)

    def test_nonzero_exit_keeps_its_code_and_stderr(self):
        # The bad-flag case from the manual: usage text on stdout, exit 1.
        reason = client.hole(1, "opencode run [message..]\nrun opencode with a message", "bad flag")
        self.assertIn("exit 1", reason)
        self.assertIn("bad flag", reason)


class ReadOutputTest(unittest.TestCase):
    def test_joins_text_parts(self):
        stream = text_part("a") + "\n" + text_part("b")
        self.assertEqual(client.read_output(stream), "ab")

    def test_ignores_non_text_events(self):
        self.assertEqual(client.read_output(STREAM), "probe-ok")

    def test_empty_stream_is_a_payload_error(self):
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.read_output("")
        self.assertEqual(err.exception.kind, "payload")


class RunTest(unittest.TestCase):
    def setUp(self):
        client._VERSIONS.clear()
        self._check = client.check_version
        client.check_version = lambda bin="opencode", **_: client.TESTED_VERSION
        self.addCleanup(setattr, client, "check_version", self._check)
        import tempfile, shutil
        self.tmp = tempfile.mkdtemp(prefix="opencode-ops-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_run_returns_answer_text(self):
        seen = {}

        def runner(argv, *, cwd, env, timeout):
            seen.update(argv=argv, cwd=cwd, env=env, timeout=timeout)
            return 0, STREAM, ""

        self.assertEqual(client.run("hi", self.tmp, runner=runner), "probe-ok")
        self.assertEqual(seen["cwd"], str(__import__("pathlib").Path(self.tmp).resolve()))
        self.assertEqual(seen["argv"][-1], "hi")

    def test_run_applies_permission_env(self):
        seen = {}

        def runner(argv, *, cwd, env, timeout):
            seen["env"] = env
            return 0, STREAM, ""

        client.run("hi", self.tmp, permission={"edit": "deny"}, runner=runner,
                   env={"HOME": "/x"})
        self.assertEqual(json.loads(seen["env"]["OPENCODE_PERMISSION"]), {"edit": "deny"})
        self.assertEqual(seen["env"]["HOME"], "/x")

    def test_run_raises_on_failure(self):
        def runner(argv, *, cwd, env, timeout):
            return 1, line(type="error", error={"data": {"message": "nope"}}), ""
        with self.assertRaises(client.OpencodeOpsError):
            client.run("hi", self.tmp, runner=runner)

    def _kind_of(self, code, out, err):
        def runner(argv, *, cwd, env, timeout):
            return code, out, err
        with self.assertRaises(client.OpencodeOpsError) as caught:
            client.run("hi", self.tmp, runner=runner)
        return caught.exception.kind

    def test_bad_flag_maps_to_exit_not_protocol(self):
        kind = self._kind_of(1, "opencode run [message..]\nrun opencode with a message", "bad flag")
        self.assertEqual(kind, "exit")

    def test_non_json_stdout_on_exit_zero_is_protocol(self):
        self.assertEqual(self._kind_of(0, STREAM + "\nnot json", ""), "protocol")

    def test_author_is_not_auth(self):
        self.assertEqual(self._kind_of(1, "", "author of the change"), "exit")

    def test_free_tier_refusal_has_its_own_kind(self):
        out = line(type="error", error={"data": {"message":
            "Error from provider (Console): OpenCode's free tier can only be used from within OpenCode"}})
        self.assertEqual(self._kind_of(1, out, ""), "origin-refused")

    def test_usage_limit_still_maps(self):
        out = line(type="error", error={"data": {"message": "You hit your usage limit, reset at 5pm"}})
        self.assertEqual(self._kind_of(1, out, ""), "usage-limit")

    def test_run_timeout_is_a_kind(self):
        import subprocess

        def runner(argv, **_):
            raise subprocess.TimeoutExpired(argv, 1)
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.run("hi", self.tmp, runner=runner, timeout=1)
        self.assertEqual(err.exception.kind, "timeout")


class PermissionEnvTest(unittest.TestCase):
    def test_none_returns_env_unchanged(self):
        env = client.permission_env({"A": "b"}, None)
        self.assertEqual(env, {"A": "b"})

    def test_dict_is_inlined(self):
        env = client.permission_env({}, {"edit": "deny", "bash": {"*": "ask"}})
        self.assertEqual(json.loads(env["OPENCODE_PERMISSION"]),
                         {"edit": "deny", "bash": {"*": "ask"}})

    def test_non_json_raises_argument(self):
        with self.assertRaises(client.OpencodeOpsError) as err:
            client.permission_env({}, {"x": object()})
        self.assertEqual(err.exception.kind, "argument")


class ReportTest(unittest.TestCase):
    def test_report_is_an_error_line_and_a_next_line(self):
        err = client.OpencodeOpsError("usage-limit", "free tier wall")
        self.assertEqual(err.report(),
                         f"ERROR: usage-limit: free tier wall\nNEXT: {client.NEXT['usage-limit']}")

    def test_every_kind_has_a_next_move(self):
        import inspect
        kinds = set(__import__("re").findall(r'OpencodeOpsError\("([a-z-]+)"',
                                             inspect.getsource(client)))
        self.assertLessEqual(kinds, set(client.NEXT))


if __name__ == "__main__":
    unittest.main()

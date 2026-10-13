"""Regression replays for reviewer-fixes round 2, using only sacrificial lanes."""
import errno
import json
import os
from pathlib import Path
import tempfile
from types import ModuleType
from unittest import TestCase
from unittest.mock import patch

import outside_check as O
import round as Q
from tests.test_round import RoundFixture


class CleanCommitTests(RoundFixture):
    def test_absent_acceptance_still_requires_clean_worktree(self):
        self.row.pop("acceptance")
        self.write_queue(self.row)
        (self.lane / "stray.txt").write_text("uncommitted")
        code, result = self.run_round(self.fake())
        self.assertEqual(code, 10, result)
        record = self.record(1)
        self.assertFalse(record["done"])
        self.assertFalse(record["clean"])
        self.assertEqual(record["open_items"][0]["source"], "worktree")

    def test_absent_acceptance_still_checks_head(self):
        self.row.pop("acceptance")
        self.write_queue(self.row)
        def moved(*args, **kwargs):
            self.commit("Concurrent change", "moved.txt", "moved")
            return self.row
        with patch.object(Q, "row_of", side_effect=moved):
            code, result = self.run_round(self.fake())
        self.assertEqual((code, result["error"]["code"]), (2, "round_commit_moved"))


class FailureOutputTests(RoundFixture):
    def test_each_failed_test_keeps_its_whole_traceback(self):
        output = ("================ FAILURES ================\n"
                  "________________ test_first ________________\n"
                  "FIRST-TRACEBACK\n" + "first detail\n" * 600 +
                  "________________ test_second[empty] ________________\n"
                  "SECOND-TRACEBACK\n" + "second detail\n" * 600 +
                  "================ short test summary info ================\n"
                  "FAILED tests/test_x.py::test_first - first error\n"
                  "FAILED tests/test_x.py::test_second[empty] - second error\n")
        with patch.object(Q, "run_acceptance", return_value=(1, output)):
            code, result = self.run_round(self.fake())
        self.assertEqual(code, 11)
        items = self.record(1)["open_items"]
        self.assertEqual(len(items), 2)
        self.assertIn("FIRST-TRACEBACK", items[0]["output"])
        self.assertEqual(items[0]["output"].count("first detail"), 600)
        self.assertNotIn("SECOND-TRACEBACK", items[0]["output"])
        self.assertIn("SECOND-TRACEBACK", items[1]["output"])
        self.assertEqual(items[1]["output"].count("second detail"), 600)
        self.assertNotIn("FIRST-TRACEBACK", items[1]["output"])

    def test_unrecognized_failure_format_keeps_all_output(self):
        output = "EARLY ERROR\n" + "detail\n" * 900
        with patch.object(Q, "run_acceptance", return_value=(1, output)):
            code, _ = self.run_round(self.fake())
        self.assertEqual(code, 11)
        self.assertEqual(self.record(1)["open_items"][0]["output"], output)

    def test_unittest_failures_keep_separate_blocks(self):
        output = ("FAIL: test_a (suite.Case.test_a)\n----------------\nA-TRACE\n"
                  "======================================================================\n"
                  "ERROR: test_b (suite.Case.test_b)\n----------------\nB-TRACE\n"
                  "----------------------------------------------------------------------\nRan 2 tests\nFAILED (failures=1, errors=1)\n")
        with patch.object(Q, "run_acceptance", return_value=(1, output)):
            code, _ = self.run_round(self.fake())
        self.assertEqual(code, 11)
        first, second = self.record(1)["open_items"]
        self.assertIn("A-TRACE", first["output"])
        self.assertNotIn("B-TRACE", first["output"])
        self.assertIn("B-TRACE", second["output"])
        self.assertNotIn("A-TRACE", second["output"])


class RelatedMaterialTests(RoundFixture):
    def test_related_files_are_delivered_whole_without_a_cap(self):
        self.base = self.commit("Callee", "src/callee.py", "#" + "related material " * 40000 + "\nEND_OF_CALLEE = True\n")
        self.commit("Caller", "src/caller.py", "import callee\nprint(callee.END_OF_CALLEE)\n")
        fake = self.fake()
        code, _ = self.run_round(fake)
        self.assertEqual(code, 0)
        outside = self.record(1)["outside"]
        self.assertEqual(outside["omitted"], [])
        self.assertIn("src/callee.py", outside["related"])
        material = __import__('pathlib').Path(outside["material"]).read_text()
        self.assertIn("END_OF_CALLEE = True", material)
        self.assertEqual(material.count("related material "), 40000)
        self.assertIn(material, fake.outside_calls()[0]["stdin"])


class BareContextTests(RoundFixture):
    def test_opus_disables_claude_md_discovery_explicitly(self):
        fake = self.fake()
        code, _ = self.run_round(fake)
        self.assertEqual(code, 0)
        argv = fake.outside_calls()[0]["argv"]
        self.assertIn("--safe-mode", argv)
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "")
        self.assertIn("--disable-slash-commands", argv)
        self.assertIn("--strict-mcp-config", argv)


class CompleteMaterialTests(RoundFixture):
    def test_deleted_code_still_collects_its_callers_and_callees(self):
        self.commit("Utility", "src/utility.py", "def utility():\n    return 1\n")
        self.commit("Callee", "src/callee.py", "from utility import utility\ndef callee():\n    return utility()\n")
        self.base = self.commit("Caller", "src/caller.py", "from callee import callee\nprint(callee())\n")
        (self.lane / "src/callee.py").unlink()
        self.commit("Delete callee")
        fake = self.fake()
        code, _ = self.run_round(fake)
        self.assertEqual(code, 0)
        outside = self.record(1)["outside"]
        self.assertIn("src/callee.py", outside["changed"])
        self.assertCountEqual(outside["related"], ["src/caller.py", "src/utility.py"])
        material = __import__('pathlib').Path(outside["material"]).read_text()
        self.assertIn("DELETED FILE src/callee.py", material)
        self.assertIn("RELATED FILE src/caller.py", material)
        self.assertIn("RELATED FILE src/utility.py", material)

    def test_unreadable_changed_file_stops_incomplete_instead_of_disappearing(self):
        (self.lane / "binary.dat").write_bytes(b'\xff\x00\xfe')
        self.commit("Binary input")
        code, result = self.run_round(self.fake())
        self.assertEqual(code, 2)
        self.assertEqual(result["error"]["code"], "outside_incomplete")
        record = self.record(1)
        self.assertFalse(record["outside"]["complete"])
        self.assertNotIn("open_items", record)
        self.assertEqual(record["stage"], "outside_check")

    def test_qualified_client_path_collects_the_shared_client(self):
        self.base = self.commit("Shared client", "src/client.py", "def send():\n    pass\n")
        self.commit("Client caller", "src/launch.py", "CLIENT = 'src/client.py'\n")
        fake = self.fake()
        code, _ = self.run_round(fake)
        self.assertEqual(code, 0)
        self.assertIn("src/client.py", self.record(1)["outside"]["related"])

    def test_changed_generic_client_collects_its_qualified_path_caller(self):
        self.commit("Shared client", "src/client.py", "def send():\n    pass\n")
        self.base = self.commit("Existing caller", "src/launch.py", "CLIENT = 'src/client.py'\n")
        self.commit("Change shared client", "src/client.py", "def send():\n    return True\n")
        fake = self.fake()
        code, _ = self.run_round(fake)
        self.assertEqual(code, 0)
        outside = self.record(1)["outside"]
        self.assertIn("src/launch.py", outside["related"])
        self.assertIn("CLIENT = 'src/client.py'", Path(outside["material"]).read_text())

    def test_unreadable_called_file_is_an_incomplete_check(self):
        (self.lane / 'src').mkdir()
        (self.lane / 'src/callee.py').write_bytes(b'\xff\xfe')
        self.base = self.commit("Unreadable callee")
        self.commit("New caller", "src/caller.py", "import callee\n")
        code, result = self.run_round(self.fake())
        self.assertEqual(code, 2)
        self.assertEqual(result["error"]["code"], "outside_incomplete")


class TransportTests(RoundFixture):
    def large_material(self):
        self.commit("Large change", "src/large.py", "# transport marker " + "x" * os.sysconf("SC_ARG_MAX") + "\n")

    def test_oversized_chatgpt_prompt_stops_with_counts_and_prompt_file_next(self):
        self.large_material()
        fake = self.fake(writer=False)
        with patch.object(O, "load_chatgpt", return_value=fake_chatgpt_client()):
            code, result = self.run_round(fake, "--round-offset", "1")
        self.assertEqual(code, 2)
        error = result["error"]
        self.assertEqual(error["code"], "outside_incomplete")
        self.assertIn("argv transport limit", error["message"])
        record = self.record(1)
        directory = Path(record["outside_attempts"][-1])
        material = (directory / "material.md").read_text()
        for count in (len(material.encode()), len(O.prompt(material).encode()), os.sysconf("SC_ARG_MAX")):
            self.assertIn(str(count), error["message"])
        self.assertIn("chatgpt-app prompt-file route is required", error["next"])
        self.assertEqual(fake.outside_calls(), [])
        self.assertEqual(record["stage"], "outside_check")
        self.assertFalse(record["outside"]["complete"])
        self.assertNotIn("open_items", record)
        self.assertNotIn("done", record)

    def test_real_shared_client_oversized_material_follows_its_transport(self):
        self.large_material()
        client = O.load_chatgpt()
        probe = client.send_command("probe", self.root / "probe-meta.json", 1, ask="ask-fake.py")
        fake = self.fake(writer=False)
        code, result = self.run_round(fake, "--round-offset", "1")
        record = self.record(1)
        if "--prompt-file" not in probe:
            self.assertEqual((code, result["error"]["code"]), (2, "outside_incomplete"))
            self.assertEqual(fake.outside_calls(), [])
            return
        self.assertEqual(code, 0, result)
        self.assertTrue(record["done"])
        call, fetch = fake.outside_calls()
        path = Path(call["argv"][call["argv"].index("--prompt-file") + 1])
        expected = O.prompt(Path(record["outside"]["material"]).read_text())
        self.assertGreater(len(expected.encode()), os.sysconf("SC_ARG_MAX"))
        self.assertEqual(path.read_bytes(), expected.encode())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(call["stdin"], expected)
        self.assertNotIn(expected, call["argv"])
        self.assertEqual(fetch["client"], "chatgpt-fetch")

    def test_oversized_opus_prompt_is_delivered_whole_over_stdin(self):
        self.large_material()
        fake = self.fake()
        code, _ = self.run_round(fake)
        self.assertEqual(code, 0)
        record = self.record(1)
        material = Path(record["outside"]["material"]).read_text()
        expected = O.prompt(material)
        self.assertGreater(len(expected.encode()), os.sysconf("SC_ARG_MAX"))
        call = fake.outside_calls()[0]
        self.assertEqual(call["stdin"], expected)
        self.assertFalse(any("transport marker" in argument for argument in call["argv"]))


def fake_chatgpt_client(prompt_file=False):
    """Both shared-client shapes, with no app import or process invocation."""
    client = ModuleType("fake_chatgpt_client")
    client.commands = []

    def send_command(message, meta_path, timeout, ask=None):
        command = ["python-fake", str(ask or "ask-fake.py"), "--timeout", str(int(timeout)),
                   "--meta", str(meta_path)]
        if prompt_file:
            path = str(meta_path) + ".prompt"
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(message.encode("utf-8"))
            command += ["--prompt-file", path]
        else:
            command.append(message)
        client.commands.append(command)
        return command

    client.send_command = send_command
    client.fetch_command = lambda conversation, ask=None: ["python-fake", "ask-fake.py", "fetch", conversation]
    client.conversation_id = lambda out: out.strip()
    client.read_fetch = json.loads
    client.latest_reply = lambda data: data["turns"][-1]["assistant"]
    client.parse_reply = json.loads
    client.exit_hole = lambda code, err: "fake client failure"
    return client


class ClientTransportTests(TestCase):
    def test_both_client_shapes_measure_the_returned_argv_and_environment(self):
        limit = 8192
        # Byte count matters: this prompt exceeds the limit in UTF-8, not characters.
        text = "三" * 3000 + "\nEND_OF_MATERIAL\n"
        environment = {"LANG": "ja_JP.UTF-8", "TEST_VALUE": "三"}
        for prompt_file in (False, True):
            with self.subTest(prompt_file=prompt_file), tempfile.TemporaryDirectory() as directory:
                client = fake_chatgpt_client(prompt_file)
                reply = json.dumps({"complete": True, "findings": []})
                def process(command, **kwargs):
                    if "fetch" in command:
                        return 0, json.dumps({"turns": [{"assistant": reply}]}), ""
                    self.assertEqual(command, client.commands[0])
                    self.assertNotIn(text, command)
                    path = Path(command[command.index("--prompt-file") + 1])
                    self.assertEqual(path.read_bytes(), O.prompt(text).encode())
                    return 0, "conversation-fake", ""
                with patch.object(O, "load_chatgpt", return_value=client), \
                        patch.object(O.os, "sysconf", return_value=limit), \
                        patch.dict(os.environ, environment, clear=True), \
                        patch.object(O, "run_process", side_effect=process) as runner:
                    if prompt_file:
                        raw, answer = O.ask_chatgpt(text, 1, directory)
                        self.assertEqual((raw, answer), (reply, json.loads(reply)))
                        self.assertEqual(runner.call_count, 2)
                    else:
                        with self.assertRaises(O.TransportLimit) as caught:
                            O.ask_chatgpt(text, 1, directory)
                        counts = caught.exception.details
                        self.assertEqual(counts["material_bytes"], len(text.encode()))
                        self.assertEqual(counts["prompt_bytes"], len(O.prompt(text).encode()))
                        self.assertEqual(counts["argv_bytes"], sum(len(os.fsencode(a)) + 1 for a in client.commands[0]))
                        self.assertEqual(counts["environment_bytes"], sum(
                            len(os.fsencode(k)) + len(os.fsencode(v)) + 2 for k, v in environment.items()))
                        self.assertEqual(counts["argv_limit_bytes"], limit)
                        self.assertEqual(counts["next"], O.CHATGPT_TRANSPORT_NEXT)
                        runner.assert_not_called()

    def test_environment_can_exceed_the_limit_even_with_a_prompt_file(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(O, "load_chatgpt", return_value=fake_chatgpt_client(True)), \
                patch.object(O.os, "sysconf", return_value=8192), \
                patch.dict(os.environ, {"TEST_LARGE_ENV": "x" * 8192}, clear=True), \
                patch.object(O, "run_process") as runner:
            with self.assertRaises(O.TransportLimit) as caught:
                O.ask_chatgpt("small material", 1, directory)
            self.assertGreater(caught.exception.details["environment_bytes"], 8192)
            self.assertIn("If --prompt-file is already in use", caught.exception.details["next"])
            self.assertNotIn("lands", caught.exception.details["next"])
            runner.assert_not_called()

    def test_prompt_file_write_failure_is_an_incomplete_check(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(O, "load_chatgpt", return_value=fake_chatgpt_client(True)), \
                patch.object(O, "run_process") as runner:
            # A deterministic filesystem refusal, independent of the test user's permissions.
            Path(directory, "chatgpt-meta.json.prompt").mkdir()
            with self.assertRaises(O.Incomplete):
                O.ask_chatgpt("whole material", 1, directory)
            runner.assert_not_called()


class KernelTransportTests(TestCase):
    def test_e2big_below_aggregate_limit_still_names_the_transport_and_counts(self):
        text = "三" * 50
        with patch.object(O, "load_chatgpt", return_value=fake_chatgpt_client()), \
                patch.object(O, "run_process", side_effect=OSError(errno.E2BIG, "argument too large")):
            with self.assertRaises(O.Incomplete) as caught:
                O.ask_chatgpt(text, 1, "/tmp/unused-transport-test")
        self.assertIn("argv transport limit", str(caught.exception))
        self.assertIn(str(len(text.encode())), str(caught.exception))
        self.assertIn(str(len(O.prompt(text).encode())), str(caught.exception))
        self.assertIn(str(os.sysconf("SC_ARG_MAX")), str(caught.exception))

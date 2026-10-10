import copy
import json
import unittest

from tests import fake_herdr as F


class PinCheckTests(unittest.TestCase):
    def _run(self, status: dict, ping: dict, run=F.call):
        # The real `status --json` has no id/result wrapper: the top level is {client, server, update}.
        fake = F.FakeHerdr([{"match": ["status", "--json"], "stdout": json.dumps(status) + "\n"}])
        self.addCleanup(fake.close)
        server = F.PingServer(ping)
        self.addCleanup(server.close)
        return run("pin_check.py", [], fake.env(HERDR_SOCKET_PATH=server.path))

    def test_pin_check_match(self):
        # Process: the script calls the fake herdr binary and the socket from its own process.
        code, out, _, _ = self._run(F.STATUS_OK, F.PING_OK, run=F.run)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["client"]["version"], "0.9.0")
        self.assertEqual(out["result"]["ping"]["endpoint_protocol_generation"], 1)

    def test_pin_check_version_mismatch(self):
        status = copy.deepcopy(F.STATUS_OK)
        status["client"]["version"] = "0.9.1"
        code, out, _, _ = self._run(status, F.PING_OK)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "pin_mismatch")
        self.assertIn("client.version", out["error"]["message"])

    def test_pin_check_generation_mismatch(self):
        status = copy.deepcopy(F.STATUS_OK)
        status["client"]["endpoint_protocol_generation"] = 2
        code, out, _, _ = self._run(status, F.PING_OK)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "pin_mismatch")

    def test_pin_check_server_down(self):
        status = copy.deepcopy(F.STATUS_OK)
        status["server"]["running"] = False
        code, out, _, _ = self._run(status, F.PING_OK)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "server_down")

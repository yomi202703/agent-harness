import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "skills" / "self-model" / "scripts" / "collect_claude_sessions.py"


class SelfModelCollectorTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.history = Path(self.temp.name) / "history.jsonl"

    def tearDown(self):
        self.temp.cleanup()

    def write(self, rows):
        self.history.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def invoke(self, *args):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--history", str(self.history), *args],
            text=True,
            capture_output=True,
            check=True,
        )
        return json.loads(result.stdout)

    def test_groups_bounds_and_evenly_samples(self):
        self.write(
            [
                {"sessionId": "s1", "project": "/one", "timestamp": 1000 + index, "display": f"message {index}"}
                for index in range(10)
            ]
        )
        pack = self.invoke("--session", "s1", "--max-messages", "3")
        session = pack["sessions"][0]
        self.assertEqual(session["available_messages"], 10)
        self.assertEqual([item["text"] for item in session["sampled_messages"]], ["message 0", "message 4", "message 9"])
        self.assertFalse(pack["constraints"]["raw_transcripts_read"])

    def test_filters_queries_and_omits_controls(self):
        self.write(
            [
                {"sessionId": "s1", "timestamp": 1000, "display": "/model opus"},
                {"sessionId": "s1", "timestamp": 2000, "display": "目的がわからない"},
                {"sessionId": "s2", "timestamp": 3000, "display": "unrelated"},
            ]
        )
        pack = self.invoke("--session", "s1", "--session", "s2", "--query", "目的")
        self.assertEqual([session["session_id"] for session in pack["sessions"]], ["s1"])
        self.assertNotIn("/model", json.dumps(pack, ensure_ascii=False))

    def test_redacts_secrets_and_keeps_line_reference(self):
        self.write([{"sessionId": "s1", "timestamp": 1000, "display": "api_key=FAKE investigate"}])
        pack = self.invoke("--session", "s1")
        message = pack["sessions"][0]["sampled_messages"][0]
        self.assertIn("[REDACTED]", message["text"])
        self.assertNotIn("abcdefghijklmno", message["text"])
        self.assertTrue(message["source"].endswith(":1"))


if __name__ == "__main__":
    unittest.main()

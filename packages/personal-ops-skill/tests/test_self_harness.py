import argparse
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "skills" / "self-harness" / "scripts" / "self_harness.py"
SPEC = importlib.util.spec_from_file_location("self_harness", SCRIPT)
HARNESS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HARNESS)


class SelfHarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_redacts_secrets(self):
        value = HARNESS.redact("api_key=abc123 token: xyz987 sk-abcdefghijklmnop")  # leak-ok: synthetic redaction fixture
        self.assertNotIn("abc123", value)
        self.assertNotIn("xyz987", value)
        self.assertNotIn("sk-abcdefghijklmnop", value)  # leak-ok: synthetic redaction fixture

    def test_stream_routing_has_positive_and_negative_examples(self):
        self.assertEqual("capture", HARNESS.route_stream("これをアイデアとして覚えておいて")[0])
        self.assertIsNone(HARNESS.route_stream("このPythonの例外を直して")[0])
        self.assertTrue(HARNESS.golden_metrics()["passed"])

    def test_missed_trigger_and_fulfillment_are_distinct(self):
        base = {
            "schema": HARNESS.SCHEMA_TURN,
            "id": "one", "surface": "codex", "session_id": "s", "turn_index": 1,
            "timestamp": "2026-07-15T00:00:00Z", "user_text": "このアイデアを覚えておいて",
            "assistant_text": "了解しました", "tools": [], "skills": [], "outcome": "completed",
        }
        events = HARNESS.evaluate_turns([base])
        self.assertEqual(["opportunity", "missed_trigger"], [event["event"] for event in events])
        done = dict(base, id="two", skills=["stream"], assistant_text="I-20260715-example を保存", turn_index=2)
        events = HARNESS.evaluate_turns([done])
        self.assertEqual(["opportunity", "invoked", "fulfilled"], [event["event"] for event in events])

    def test_claude_adapter_keeps_pending_until_result(self):
        source = self.root / "session.jsonl"
        rows = [
            {"type": "user", "sessionId": "s", "timestamp": "2026-07-15T00:00:00Z", "message": {"role": "user", "content": "ideaを覚えて"}},
            {"type": "assistant", "sessionId": "s", "message": {"role": "assistant", "content": [{"type": "text", "text": "保存します"}, {"type": "tool_use", "name": "exec", "input": {}}]}},
        ]
        source.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        turns, offset, pending = HARNESS.parse_claude(source, 0, None)
        self.assertEqual([], turns)
        self.assertIsNotNone(pending)
        with source.open("a") as handle:
            handle.write(json.dumps({"type": "result", "sessionId": "s"}) + "\n")
        turns, _, pending = HARNESS.parse_claude(source, offset, pending)
        self.assertEqual(1, len(turns))
        self.assertIn("exec", turns[0]["tools"])
        self.assertIsNone(pending)

    def test_codex_adapter_parses_completed_turn(self):
        source = self.root / "rollout-x.jsonl"
        rows = [
            {"type": "session_meta", "payload": {"id": "c"}},
            {"type": "event_msg", "timestamp": "2026-07-15T00:00:00Z", "payload": {"type": "user_message", "message": "壁打ちしたい"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": "skills/stream/SKILL.md"}},
            {"type": "event_msg", "payload": {"type": "agent_message", "message": "I-20260715-demo"}},
            {"type": "event_msg", "payload": {"type": "task_complete"}},
        ]
        source.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        turns, _, pending = HARNESS.parse_codex(source, 0, None)
        self.assertEqual(1, len(turns))
        self.assertIn("stream", turns[0]["skills"])
        self.assertIsNone(pending)

    def test_derived_events_write_only_compact_cues(self):
        turn = {"id": "x", "surface": "codex", "timestamp": "2026-07-15", "user_text": "アイデア " + "a" * 500}
        row = HARNESS.event(turn, "opportunity", "capture", "rule", 0.8)
        self.assertLessEqual(len(row["cue"]), 160)
        self.assertNotIn("assistant_text", row)


if __name__ == "__main__":
    unittest.main()

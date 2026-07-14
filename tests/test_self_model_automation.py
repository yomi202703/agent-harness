import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / "skills" / "self-model" / "scripts"
sys.path.insert(0, str(SCRIPTS))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


collector = load("chatgpt_collector", SCRIPTS / "chatgpt_collector.py")
automation = load("self_model_automation", SCRIPTS / "self_model_automation.py")


class ChatGPTCollectorTest(unittest.TestCase):
    def test_redacts_and_deduplicates_local_prompt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            payload = {
                "at": "2026-07-14T10:00:00+09:00",
                "conversation": "conversation-1",
                "message_id": "message-1",
                "title": "Study",
                "text": "why does this work api_key=FAKE",
            }
            event = collector.normalize(payload, "test-mac")
            self.assertIn("[REDACTED]", event["text"])
            self.assertTrue(collector.append_capture(root, event))
            self.assertFalse(collector.append_capture(root, event))
            path = next((root / "raw" / "chatgpt").glob("*.jsonl"))
            self.assertEqual(len(path.read_text().splitlines()), 1)


class SelfModelAutomationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.local = self.base / "local"
        self.ops = self.base / "ops"
        self.history = self.base / "history.jsonl"

    def tearDown(self):
        self.temp.cleanup()

    def test_collects_bounded_claude_and_chatgpt_prompts(self):
        stamp = int(datetime(2026, 7, 14, 9, tzinfo=ZoneInfo("Asia/Tokyo")).timestamp() * 1000)
        self.history.write_text(json.dumps({"sessionId": "claude-1", "project": "/repo", "timestamp": stamp, "display": "why this step?"}) + "\n")
        event = collector.normalize(
            {"at": "2026-07-14T10:00:00+09:00", "conversation": "chat-1", "message_id": "m1", "text": "show a concrete example"},
            "test-mac",
        )
        collector.append_capture(self.local, event)
        pack = automation.collect_pack("2026-07-14", self.history, self.local)
        self.assertEqual({session["surface"] for session in pack["sessions"]}, {"claude-code", "chatgpt"})
        self.assertTrue(pack["constraints"]["raw_prompts_remain_local"])

    def test_daily_validation_rejects_invented_source_refs(self):
        pack = {
            "date": "2026-07-14",
            "sessions": [{"prompts": [{"source_ref": "real:1", "text": "why"}]}],
        }
        result = {
            "observations": [
                {"id": "one", "definition": "Stops when purpose is missing", "source_refs": ["real:1"]},
                {"id": "two", "definition": "Invented", "source_refs": ["fake:9"]},
            ]
        }
        valid = automation.validate_daily(pack, result)
        self.assertEqual([item["id"] for item in valid["observations"]], ["one"])

    def test_weekly_gate_caps_supported_at_provisional_for_two_contexts(self):
        payload = {"observations": [{"source_refs": ["a:1", "b:2"]}]}
        feature = {
            "id": "purpose-gate",
            "title": "Purpose gate",
            "status": "SUPPORTED",
            "definition": "Stops when purpose is absent",
            "scope": "Learning and development",
            "utility": ["Finds gaps"],
            "cost": ["Delays progress"],
            "support": [
                {"context": "learning", "source_refs": ["a:1"]},
                {"context": "development", "source_refs": ["b:2"]},
            ],
            "counterevidence": ["Sometimes continues"],
            "alternatives": ["Poor explanation"],
            "falsifier": "Transfers despite missing purpose",
            "next_test": "Compare matched tasks",
        }
        valid = automation.validate_weekly(payload, {"summary": "changed", "features": [feature]})
        self.assertEqual(valid["features"][0]["status"], "PROVISIONAL")

    def test_weekly_does_not_silently_downgrade_existing_supported_feature(self):
        payload = {
            "observations": [{"source_refs": ["a:1"]}],
            "current_features": {"purpose-gate": "# Purpose\n\nStatus: SUPPORTED\n"},
        }
        feature = {
            "id": "purpose-gate", "title": "Purpose gate", "status": "PROVISIONAL",
            "definition": "Stops", "scope": "Learning", "utility": [], "cost": [],
            "support": [{"context": "learning", "source_refs": ["a:1"]}],
            "counterevidence": [], "alternatives": ["Tutor"], "falsifier": "Continues", "next_test": "Retry",
        }
        valid = automation.validate_weekly(payload, {"summary": "changed", "features": [feature]})
        self.assertEqual(valid["features"], [])

    def test_apply_weekly_versions_existing_feature(self):
        current = self.ops / "30-reviews" / "self-model" / "features" / "purpose-gate" / "CURRENT.md"
        current.parent.mkdir(parents=True)
        current.write_text("# Old\n\nStatus: CANDIDATE\n")
        feature = {
            "id": "purpose-gate",
            "title": "Purpose gate",
            "status": "PROVISIONAL",
            "definition": "Stops when purpose is absent",
            "scope": "Learning and development",
            "utility": ["Finds gaps"],
            "cost": ["Delays progress"],
            "support": [{"context": "learning", "source_refs": ["a:1"]}],
            "counterevidence": [],
            "alternatives": ["Poor explanation"],
            "falsifier": "Transfers despite missing purpose",
            "next_test": "Compare matched tasks",
        }
        automation.apply_weekly(self.ops, "2026-07-14", {"summary": "Updated purpose gate", "features": [feature]})
        self.assertTrue((current.parent / "history" / "2026-07-14.md").exists())
        self.assertIn("PROVISIONAL", current.read_text())
        self.assertIn("Updated purpose gate", (self.ops / "30-reviews" / "self-model" / "weekly" / "latest-summary.txt").read_text())


if __name__ == "__main__":
    unittest.main()

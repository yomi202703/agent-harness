import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "skills" / "pattern-coach" / "scripts" / "prepare_evidence.py"


class PatternCoachEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name) / "ops"
        self.home.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, *args):
        result = subprocess.run([sys.executable, str(SCRIPT), "--home", str(self.home), *args], text=True, capture_output=True, check=True)
        return json.loads(result.stdout)

    def test_prefers_daily_reduction_and_does_not_read_pending(self):
        review = self.home / "30-reviews" / "daily" / "2026" / "07" / "12"
        review.mkdir(parents=True)
        (review / "SUMMARY.md").write_text("# Summary\nFinished one artifact.\n")
        pending = self.home / "00-inbox" / "pending" / "inferred"
        pending.mkdir(parents=True)
        (pending / "2026-07-12.device.jsonl").write_text(json.dumps({"text": "must not appear"}) + "\n")
        pack = self.invoke("--date", "2026-07-12")
        self.assertEqual(pack["coverage"][0]["mode"], "review")
        self.assertNotIn("must not appear", json.dumps(pack))
        self.assertFalse(pack["constraints"]["raw_transcripts_read"])

    def test_pending_fallback_is_bounded_evenly_and_redacted(self):
        pending = self.home / "00-inbox" / "pending" / "inferred"
        pending.mkdir(parents=True)
        rows = []
        for index in range(10):
            text = f"event {index}"
            if index == 9:
                text += " api_key=FAKE"
            rows.append({"at": f"2026-07-12T00:00:{index:02d}+09:00", "device": "mac", "surface": "claude-code", "text": text})
        (pending / "2026-07-12.mac.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        pack = self.invoke("--date", "2026-07-12", "--max-events-per-day", "3")
        item = pack["coverage"][0]
        self.assertEqual(item["available_events"], 10)
        self.assertEqual(len(item["events"]), 3)
        rendered = json.dumps(pack)
        self.assertIn("[REDACTED]", rendered)
        self.assertNotIn("abcdefghijklmno", rendered)

    def test_missing_day_is_explicit(self):
        pack = self.invoke("--date", "2026-07-12")
        item = pack["coverage"][0]
        self.assertEqual(item["mode"], "event-fallback")
        self.assertEqual(item["available_events"], 0)

    def test_heading_only_review_is_not_treated_as_reduced(self):
        review = self.home / "30-reviews" / "daily" / "2026" / "07" / "12"
        review.mkdir(parents=True)
        (review / "SUMMARY.md").write_text("# 2026-07-12\n\n## Outcomes\n\n## Decisions\n")
        pending = self.home / "00-inbox" / "pending" / "inferred"
        pending.mkdir(parents=True)
        (pending / "2026-07-12.device.jsonl").write_text(json.dumps({"text": "fallback evidence"}) + "\n")
        pack = self.invoke("--date", "2026-07-12")
        self.assertEqual(pack["coverage"][0]["mode"], "event-fallback")
        self.assertIn("fallback evidence", json.dumps(pack))

    def test_lifecycle_events_expose_idea_to_project_timing_without_raw_logs(self):
        routed = self.home / "00-inbox" / "routed"
        routed.mkdir(parents=True)
        rows = [
            {"at": "2026-07-12T10:00:00+09:00", "device": "mac", "kind": "idea.captured", "entity": "I-1", "payload": {}},
            {"at": "2026-07-12T10:01:00+09:00", "device": "mac", "kind": "idea.promoted", "entity": "I-1", "payload": {"project": "P-1"}},
        ]
        (routed / "2026-07-12.mac.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        pack = self.invoke("--date", "2026-07-12")
        item = pack["coverage"][0]
        self.assertEqual(item["available_lifecycle_events"], 2)
        self.assertEqual([event["kind"] for event in item["lifecycle_events"]], ["idea.captured", "idea.promoted"])
        self.assertFalse(pack["constraints"]["raw_transcripts_read"])


if __name__ == "__main__":
    unittest.main()

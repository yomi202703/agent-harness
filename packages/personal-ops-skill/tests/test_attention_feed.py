import importlib.util
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).parents[1]
STREAM_SCRIPTS = ROOT / "skills" / "stream" / "scripts"
sys.path.insert(0, str(STREAM_SCRIPTS))
SPEC = importlib.util.spec_from_file_location("attention_events", STREAM_SCRIPTS / "attention_events.py")
attention_events = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
sys.modules[SPEC.name] = attention_events
SPEC.loader.exec_module(attention_events)


BASE = datetime.fromisoformat("2026-07-17T12:00:00+09:00")


def event(kind, minute, session, cwd="/Users/x/proj"):
    return {
        "kind": kind,
        "at": (BASE + timedelta(minutes=minute)).isoformat(),
        "session": session,
        "cwd": cwd,
    }


class BuildFeedTest(unittest.TestCase):
    def test_blocked_unresolved_permission(self):
        events = [
            event("ai.user_prompted", 0, "s1"),
            event("ai.permission_waiting", 1, "s1"),
        ]
        result = attention_events.build_feed(events, min_work_seconds=600, idle_gap_seconds=900)
        self.assertEqual(len(result["blocked"]), 1)
        self.assertEqual(result["blocked"][0]["session"], "s1")
        self.assertEqual(result["finished"], [])

    def test_permission_resolved_by_turn_is_not_blocked(self):
        events = [
            event("ai.user_prompted", 0, "s1"),
            event("ai.permission_waiting", 1, "s1"),
            event("ai.turn_completed", 2, "s1"),
        ]
        result = attention_events.build_feed(events, min_work_seconds=600, idle_gap_seconds=900)
        self.assertEqual(result["blocked"], [])

    def test_finished_after_long_quiet_run(self):
        # 30m of work, then quiet (no later prompt) -> finished
        events = [
            event("ai.user_prompted", 0, "s2"),
            event("ai.turn_completed", 30, "s2"),
        ]
        result = attention_events.build_feed(
            events, min_work_seconds=600, idle_gap_seconds=900, as_of=BASE + timedelta(minutes=40)
        )
        self.assertEqual(len(result["finished"]), 1)
        self.assertEqual(result["finished"][0]["session"], "s2")
        self.assertAlmostEqual(result["finished"][0]["work_seconds"], 1800, delta=1)

    def test_short_run_is_not_finished(self):
        events = [
            event("ai.user_prompted", 0, "s3"),
            event("ai.turn_completed", 3, "s3"),
        ]
        result = attention_events.build_feed(events, min_work_seconds=600, idle_gap_seconds=900)
        self.assertEqual(result["finished"], [])

    def test_run_followed_by_prompt_soon_is_not_finished(self):
        # long work but the human re-engaged within idle_gap -> not surfaced
        events = [
            event("ai.user_prompted", 0, "s4"),
            event("ai.turn_completed", 30, "s4"),
            event("ai.user_prompted", 35, "s4"),
        ]
        result = attention_events.build_feed(events, min_work_seconds=600, idle_gap_seconds=900)
        self.assertEqual(result["finished"], [])

    def test_finished_window_drops_stale(self):
        events = [
            event("ai.user_prompted", 0, "s5"),
            event("ai.turn_completed", 30, "s5"),
        ]
        # as_of is 4h after the finish; a 120m window drops it.
        result = attention_events.build_feed(
            events, min_work_seconds=600, idle_gap_seconds=900,
            finished_window_seconds=120 * 60, as_of=BASE + timedelta(minutes=30 + 240),
        )
        self.assertEqual(result["finished"], [])

    def test_empty_events(self):
        result = attention_events.build_feed([], min_work_seconds=600, idle_gap_seconds=900)
        self.assertEqual(result["blocked"], [])
        self.assertEqual(result["finished"], [])


if __name__ == "__main__":
    unittest.main()

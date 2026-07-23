import importlib.util
import hashlib
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from unittest import mock


ROOT = Path(__file__).parents[1]
STREAM_SCRIPTS = ROOT / "skills" / "stream" / "scripts"
REVIEW = STREAM_SCRIPTS / "daily_review.py"
INSTALL = STREAM_SCRIPTS / "install_automation.py"
HOOK = STREAM_SCRIPTS / "hook_collect.py"
sys.path.insert(0, str(STREAM_SCRIPTS))
SPEC = importlib.util.spec_from_file_location("stream_daily_review", REVIEW)
daily_review = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
sys.modules[SPEC.name] = daily_review
SPEC.loader.exec_module(daily_review)


FAKE_MODEL = r'''#!/usr/bin/env python3
import json
import pathlib
import sys
payload = json.load(sys.stdin)
events = payload["input"]["delta_events"]
refs = [event["source_ref"] for event in events]
prior = payload["input"].get("previous_state")
mode = pathlib.Path(__file__).with_suffix(".mode").read_text().strip()
if mode == "fail":
    raise SystemExit(7)
if mode == "bad-ref":
    refs = ["00-inbox/routed/reviewed/invented.jsonl:9"]
text = " / ".join(str(event["event"].get("text") or event["event"].get("kind") or "event") for event in events)
item = {"text": text, "source_refs": refs, "uncertainty": ""}
additions = {
  "summary": {"outcomes": [item], "decisions": [], "projects_changed": [], "friction": []},
  "harvest": {"explicit": [], "inferred": [item], "uncertain": []},
  "handoff": {"open_loops": [item], "next_entry_points": []}
}
closures = []
if mode == "close-first" and prior and prior["handoff"]["open_loops"]:
    closures = [{"id": prior["handoff"]["open_loops"][0]["id"], "reason": "settled by new evidence"}]
if mode == "close-unknown":
    closures = [{"id": "handoff.open_loops.999", "reason": "no such item"}]
print(json.dumps({"additions": additions, "closures": closures}))
'''


class StreamDailyReviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.home = self.base / "ops"
        subprocess.run([sys.executable, str(STREAM_SCRIPTS / "personal_ops.py"), "--home", str(self.home), "init"], check=True, capture_output=True)
        self.model = self.base / "fake_model.py"
        self.model.write_text(FAKE_MODEL)
        self.model.chmod(0o755)
        self.mode = self.model.with_suffix(".mode")
        self.mode.write_text("ok")
        self.day = "2026-07-14"

    def tearDown(self):
        self.temp.cleanup()

    def shard(self, text: str, category: str = "inferred") -> Path:
        path = self.home / "00-inbox" / "pending" / category / f"{self.day}.test-mac.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"at": f"{self.day}T10:00:00+09:00", "surface": "codex", "session": "s1", "text": text}) + "\n")
        return path

    def run_review(self, check: bool = True, cli: Optional[Path] = None):
        return subprocess.run(
            [sys.executable, str(REVIEW), "day", "--home", str(self.home), "--date", self.day, "--model-cli", str(cli or self.model)],
            text=True, capture_output=True, check=check,
        )

    def review_dir(self) -> Path:
        return self.home / "30-reviews" / "daily" / "2026" / "07" / "14"

    def tree_snapshot(self, path: Path) -> dict[str, bytes]:
        return {str(item.relative_to(path)): item.read_bytes() for item in path.rglob("*") if item.is_file()}

    def test_populated_output_manifest_and_routed_sources(self):
        self.shard("rough idea about a reading flow")
        result = json.loads(self.run_review().stdout)["results"][0]
        self.assertEqual(result["status"], "completed")
        review = self.review_dir()
        for name in ("SUMMARY.md", "HARVEST.md", "HANDOFF.md"):
            self.assertIn("rough idea", (review / name).read_text())
        manifest = json.loads((review / "COMPLETION.json").read_text())
        self.assertEqual(manifest["schema"], "stream-daily-review/v2")
        self.assertEqual(manifest["prompt_version"], "stream-daily-review-prompt/v2")
        self.assertEqual(manifest["open_counts"]["summary.outcomes"], 1)
        self.assertEqual(manifest["closures"], 0)
        self.assertEqual(manifest["counts"], {"inferred": 1})
        for source in manifest["sources"]:
            self.assertTrue((self.home / source).is_file())
        self.assertFalse(list((self.home / "00-inbox" / "pending").rglob(f"{self.day}.*.jsonl")))

    def test_invalid_source_reference_preserves_pending_and_valid_review(self):
        self.shard("first")
        self.run_review()
        before = self.tree_snapshot(self.review_dir())
        pending = self.shard("late")
        self.mode.write_text("bad-ref")
        failed = self.run_review(check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertTrue(pending.exists())
        self.assertEqual(self.tree_snapshot(self.review_dir()), before)

    def test_missing_model_cli_preserves_pending(self):
        pending = self.shard("unprocessed")
        before = self.tree_snapshot(self.home)
        failed = self.run_review(check=False, cli=self.base / "missing-cli")
        self.assertNotEqual(failed.returncode, 0)
        self.assertTrue(pending.exists())
        self.assertEqual(self.tree_snapshot(self.home), before)
        self.assertFalse((self.review_dir() / "COMPLETION.json").exists())

    def test_routing_failure_preserves_pending_and_valid_review(self):
        self.shard("first")
        self.run_review()
        before = self.tree_snapshot(self.review_dir())
        manifest = json.loads((self.review_dir() / "COMPLETION.json").read_text())
        prior_source = self.home / manifest["sources"][0]
        pending = self.shard("first")
        second = self.shard("second", "explicit")
        real_write = daily_review.write_destination_exclusive

        def fail_routing(destination, content):
            if "/explicit/" in str(destination):
                raise OSError("simulated routing failure")
            return real_write(destination, content)

        with mock.patch.object(daily_review, "write_destination_exclusive", side_effect=fail_routing):
            with self.assertRaises(OSError):
                daily_review.compile_day(self.home, self.day, str(self.model), "sonnet")
        self.assertTrue(pending.exists())
        self.assertTrue(second.exists())
        self.assertTrue(prior_source.exists())
        self.assertEqual(self.tree_snapshot(self.review_dir()), before)

    def test_no_op_rerun_and_late_delta_update(self):
        self.shard("first")
        self.run_review()
        before = (self.review_dir() / "COMPLETION.json").read_bytes()
        rerun = json.loads(self.run_review().stdout)["results"][0]
        self.assertEqual(rerun["status"], "no-op")
        self.assertEqual((self.review_dir() / "COMPLETION.json").read_bytes(), before)
        self.shard("late addition")
        late = json.loads(self.run_review().stdout)["results"][0]
        self.assertEqual(late["status"], "completed")
        self.assertIn("late addition", (self.review_dir() / "SUMMARY.md").read_text())
        self.assertIn("first", (self.review_dir() / "SUMMARY.md").read_text())
        manifest = json.loads((self.review_dir() / "COMPLETION.json").read_text())
        self.assertEqual(manifest["counts"], {"inferred": 2})
        self.assertEqual(len(manifest["delta_fingerprints"]), 2)
        state = json.loads((self.review_dir() / "STATE.json").read_text())
        refs = {ref for row in state["summary"]["outcomes"] for ref in row["source_refs"]}
        self.assertEqual(len(refs), 2)
        self.assertTrue(all((self.home / ref.rsplit(":", 1)[0]).is_file() for ref in refs))

    def test_merge_refuses_to_drop_or_silently_close_a_prior_item(self):
        ref = "00-inbox/routed/reviewed/2026-07-14/inferred/a.jsonl:1"
        prior = daily_review.migrate_state({
            "summary": {"outcomes": [{"text": "kept", "source_refs": [ref], "uncertainty": ""}],
                        "decisions": [], "projects_changed": [], "friction": []},
            "harvest": {"explicit": [], "inferred": [], "uncertain": []},
            "handoff": {"open_loops": [], "next_entry_points": []},
        })
        empty = {group: {name: [] for name in names} for group, names in daily_review.SECTIONS.items()}
        merged = daily_review.merge_state(prior, {"additions": empty, "closures": []}, "2026-07-15")
        self.assertEqual([row["text"] for row in merged["summary"]["outcomes"]], ["kept"])
        self.assertIsNone(merged["summary"]["outcomes"][0]["closed"])

        vanished = json.loads(json.dumps(merged))
        vanished["summary"]["outcomes"] = []
        with self.assertRaises(ValueError):
            daily_review.assert_prior_survives(prior, vanished, {})
        silently_closed = json.loads(json.dumps(merged))
        silently_closed["summary"]["outcomes"][0]["closed"] = {"day": "2026-07-15", "reason": "unannounced"}
        with self.assertRaises(ValueError):
            daily_review.assert_prior_survives(prior, silently_closed, {})

    def test_closure_retires_a_prior_item_from_render_but_not_from_state(self):
        self.shard("first")
        self.run_review()
        self.assertIn("first", (self.review_dir() / "HANDOFF.md").read_text())
        self.shard("late")
        self.mode.write_text("close-first")
        result = json.loads(self.run_review().stdout)["results"][0]
        self.assertEqual(result["status"], "completed")
        handoff = (self.review_dir() / "HANDOFF.md").read_text()
        self.assertNotIn("first", handoff)
        self.assertIn("late", handoff)
        state = json.loads((self.review_dir() / "STATE.json").read_text())
        rows = state["handoff"]["open_loops"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["closed"]["reason"], "settled by new evidence")
        manifest = json.loads((self.review_dir() / "COMPLETION.json").read_text())
        self.assertEqual(manifest["closures"], 1)
        self.assertEqual(manifest["open_counts"]["handoff.open_loops"], 1)

    def test_closure_naming_an_unknown_item_preserves_pending_and_valid_review(self):
        self.shard("first")
        self.run_review()
        before = self.tree_snapshot(self.review_dir())
        pending = self.shard("late")
        self.mode.write_text("close-unknown")
        failed = self.run_review(check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertTrue(pending.exists())
        self.assertEqual(self.tree_snapshot(self.review_dir()), before)

    def test_cross_category_late_delta_retains_cumulative_counts_sources_and_items(self):
        self.shard("prior inferred", "inferred")
        self.run_review()
        self.shard("late explicit", "explicit")
        result = json.loads(self.run_review().stdout)["results"][0]
        self.assertEqual(result["status"], "completed")
        manifest = json.loads((self.review_dir() / "COMPLETION.json").read_text())
        self.assertEqual(manifest["counts"], {"explicit": 1, "inferred": 1})
        self.assertEqual(len(manifest["sources"]), 2)
        self.assertTrue(all((self.home / source).is_file() for source in manifest["sources"]))
        summary = (self.review_dir() / "SUMMARY.md").read_text()
        self.assertIn("prior inferred", summary)
        self.assertIn("late explicit", summary)
        state = json.loads((self.review_dir() / "STATE.json").read_text())
        self.assertEqual(len(state["summary"]["outcomes"]), 2)

    def test_strict_validation_rejects_extra_keys_and_non_string_uncertainty(self):
        ref = "00-inbox/routed/reviewed/2026-07-14/inferred/a.jsonl:1"
        item = {"text": "supported", "source_refs": [ref], "uncertainty": ""}
        base = {
            "additions": {
                "summary": {"outcomes": [item], "decisions": [], "projects_changed": [], "friction": []},
                "harvest": {"explicit": [], "inferred": [], "uncertain": []},
                "handoff": {"open_loops": [], "next_entry_points": []},
            },
            "closures": [],
        }
        malformed = []
        value = json.loads(json.dumps(base)); value["extra"] = {}; malformed.append(value)
        value = json.loads(json.dumps(base)); value["additions"]["extra"] = {}; malformed.append(value)
        value = json.loads(json.dumps(base)); value["additions"]["summary"]["extra"] = []; malformed.append(value)
        value = json.loads(json.dumps(base)); value["additions"]["summary"]["outcomes"][0]["extra"] = True; malformed.append(value)
        value = json.loads(json.dumps(base)); value["additions"]["summary"]["outcomes"][0]["uncertainty"] = 7; malformed.append(value)
        value = json.loads(json.dumps(base)); value["closures"] = [{"id": "x"}]; malformed.append(value)
        for value in malformed:
            with self.assertRaises(ValueError):
                daily_review.validate(value, {ref})

    def test_busy_day_makes_bounded_progress_without_starving_later_day(self):
        busy = self.home / "00-inbox" / "pending" / "inferred" / f"{self.day}.busy.jsonl"
        busy.parent.mkdir(parents=True, exist_ok=True)
        busy.write_text("".join(json.dumps({"at": self.day, "text": f"event {index}"}) + "\n" for index in range(241)))
        later = "2026-07-15"
        later_shard = busy.parent / f"{later}.test.jsonl"
        later_shard.write_text(json.dumps({"at": later, "text": "later day"}) + "\n")
        result = subprocess.run(
            [sys.executable, str(REVIEW), "run", "--home", str(self.home), "--through", later, "--model-cli", str(self.model)],
            text=True, capture_output=True, check=True,
        )
        values = {item["date"]: item for item in json.loads(result.stdout)["results"]}
        self.assertEqual(values[self.day]["status"], "completed-partial")
        self.assertEqual(values[self.day]["events"], 240)
        self.assertEqual(len(busy.read_text().splitlines()), 1)
        busy_manifest = json.loads((self.review_dir() / "COMPLETION.json").read_text())
        self.assertEqual(sum(len((self.home / source).read_text().splitlines()) for source in busy_manifest["sources"]), 240)
        self.assertEqual(values[later]["status"], "completed")
        later_review = self.home / "30-reviews" / "daily" / "2026" / "07" / "15" / "SUMMARY.md"
        self.assertIn("later day", later_review.read_text())

    def test_publish_journal_recovers_uncommitted_and_committed_prefixes(self):
        pending = self.shard("remaining")
        selected = (json.dumps({"at": self.day, "text": "selected"}) + "\n").encode()
        remaining = pending.read_bytes()
        original = selected + remaining
        destination = self.home / "00-inbox" / "routed" / "reviewed" / self.day / "inferred" / "selected.jsonl"
        destination.parent.mkdir(parents=True)
        destination.write_bytes(selected)
        operation = {
            "pending": str(pending.relative_to(self.home)), "destination": str(destination.relative_to(self.home)),
            "preexisting": False,
            **daily_review.bytes_metadata(original, "original"),
            **daily_review.bytes_metadata(selected, "selected"),
            **daily_review.bytes_metadata(remaining, "remaining"),
        }
        journal = daily_review.journal_path(self.home, self.day)
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text(json.dumps({"input_fingerprint": "new", "operations": [operation]}))
        daily_review.recover_publish(self.home, self.day)
        self.assertEqual(pending.read_bytes(), original)
        self.assertFalse(destination.exists())
        destination.write_bytes(selected)
        pending.write_bytes(original)
        review = self.review_dir(); review.mkdir(parents=True, exist_ok=True)
        (review / "COMPLETION.json").write_text(json.dumps({"input_fingerprint": "new"}))
        journal.write_text(json.dumps({"input_fingerprint": "new", "operations": [{**operation, "preexisting": True}]}))
        daily_review.recover_publish(self.home, self.day)
        self.assertEqual(pending.read_bytes(), remaining)
        self.assertTrue(destination.exists())

    def test_publish_journal_distinguishes_identical_selected_and_remaining_records(self):
        record = (json.dumps({"at": self.day, "text": "same"}) + "\n").encode()
        pending = self.home / "00-inbox" / "pending" / "inferred" / f"{self.day}.same.jsonl"
        pending.write_bytes(record)
        destination = self.home / "00-inbox" / "routed" / "reviewed" / self.day / "inferred" / "same.jsonl"
        destination.parent.mkdir(parents=True)
        destination.write_bytes(record)
        operation = {
            "pending": str(pending.relative_to(self.home)), "destination": str(destination.relative_to(self.home)), "preexisting": False,
            **daily_review.bytes_metadata(record + record, "original"),
            **daily_review.bytes_metadata(record, "selected"),
            **daily_review.bytes_metadata(record, "remaining"),
        }
        journal = daily_review.journal_path(self.home, self.day)
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text(json.dumps({"input_fingerprint": "new", "operations": [operation]}))
        daily_review.recover_publish(self.home, self.day)
        self.assertEqual(pending.read_bytes(), record + record)
        self.assertFalse(destination.exists())
        destination.write_bytes(record)
        pending.write_bytes(record)
        review = self.review_dir(); review.mkdir(parents=True, exist_ok=True)
        (review / "COMPLETION.json").write_text(json.dumps({"input_fingerprint": "new"}))
        journal.write_text(json.dumps({"input_fingerprint": "new", "operations": [{**operation, "preexisting": True}]}))
        daily_review.recover_publish(self.home, self.day)
        self.assertEqual(pending.read_bytes(), record)
        self.assertTrue(destination.exists())

    def test_recovery_restores_backup_before_failed_retry(self):
        self.shard("first")
        self.run_review()
        old_summary = (self.review_dir() / "SUMMARY.md").read_bytes()
        old_manifest = (self.review_dir() / "COMPLETION.json").read_bytes()
        pending = self.shard("late")
        batch = daily_review.select_batch(self.home, self.day)[0]
        batch.destination.parent.mkdir(parents=True, exist_ok=True)
        batch.destination.write_bytes(b"".join(batch.selected))
        pending.unlink()
        stage = self.review_dir().parent / ".14.review.crashed"
        stage.mkdir()
        journal = daily_review.journal_path(self.home, self.day)
        operation = daily_review.journal_operation(self.home, batch)
        operation["preexisting"] = False
        journal.write_text(json.dumps({
            "input_fingerprint": "unfinished", "stage": str(stage),
            "operations": [operation],
        }))
        backup = self.review_dir().with_name(".14.backup")
        os.replace(self.review_dir(), backup)
        self.mode.write_text("fail")
        failed = self.run_review(check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual((self.review_dir() / "SUMMARY.md").read_bytes(), old_summary)
        self.assertEqual((self.review_dir() / "COMPLETION.json").read_bytes(), old_manifest)
        self.assertTrue(pending.exists())
        self.assertFalse(backup.exists())
        self.assertFalse(stage.exists())

    def test_recreated_identical_shard_is_no_op_without_model_or_duplicate_state(self):
        self.shard("first")
        self.run_review()
        before = self.tree_snapshot(self.review_dir())
        manifest_before = json.loads((self.review_dir() / "COMPLETION.json").read_text())
        self.shard("first")
        self.mode.write_text("fail")
        result = json.loads(self.run_review().stdout)["results"][0]
        self.assertEqual(result["status"], "no-op")
        self.assertEqual(self.tree_snapshot(self.review_dir()), before)
        self.assertFalse(list((self.home / "00-inbox" / "pending").rglob(f"{self.day}.*.jsonl")))
        manifest_after = json.loads((self.review_dir() / "COMPLETION.json").read_text())
        self.assertEqual(manifest_after["counts"], {"inferred": 1})
        self.assertEqual(len(manifest_after["delta_fingerprints"]), 1)
        self.assertEqual(manifest_after, manifest_before)
        self.assertTrue(all((self.home / source).is_file() for source in manifest_after["sources"]))

    def test_no_input_succeeds_without_empty_review(self):
        value = json.loads(self.run_review().stdout)["results"][0]
        self.assertEqual(value["status"], "no-input")
        self.assertFalse(self.review_dir().exists())

    def test_daily_review_never_mutates_ideas_or_work(self):
        before_ideas = self.tree_snapshot(self.home / "10-ideas")
        before_work = self.tree_snapshot(self.home / "20-work")
        self.shard("make this into a task with priority P0 and ten ideas")
        self.run_review()
        self.assertEqual(self.tree_snapshot(self.home / "10-ideas"), before_ideas)
        self.assertEqual(self.tree_snapshot(self.home / "20-work"), before_work)
        self.assertFalse(list((self.home / "20-work").rglob("T-*.json")))

    def test_installer_writes_expected_schedule_and_arguments_under_temporary_home(self):
        user_home = self.base / "user"
        local = self.base / "local"
        result = subprocess.run(
            [sys.executable, str(INSTALL), "install", "--user-home", str(user_home), "--local-root", str(local),
             "--ops-home", str(self.home), "--model-cli", "claude", "--no-load"],
            text=True, capture_output=True, check=True,
        )
        value = json.loads(result.stdout)
        with Path(value["plist"]).open("rb") as handle:
            plist = plistlib.load(handle)
        self.assertEqual(plist["Label"], "com.ivymee.personal-ops-stream.daily")
        self.assertEqual(plist["StartCalendarInterval"], {"Hour": 3, "Minute": 0})
        self.assertTrue(plist["RunAtLoad"])
        self.assertIn("daily_review.py", " ".join(plist["ProgramArguments"]))
        self.assertIn(str(self.home), plist["ProgramArguments"])
        self.assertEqual(Path(plist["StandardOutPath"]).parent.resolve(), local.resolve() / "logs")
        # A regenerated plist must not silently drop the budget and fall back
        # to the script default, which is what broke the manual path.
        self.assertEqual(plist["EnvironmentVariables"]["PERSONAL_OPS_REVIEW_BUDGET"], "5.00")
        self.assertEqual(Path(plist["ProgramArguments"][1]).resolve(), REVIEW.resolve())

    def test_session_start_announces_manifest_once_and_keeps_pending_warning(self):
        yesterday = (datetime.now().astimezone().date() - timedelta(days=1)).isoformat()
        review = self.home / "30-reviews" / "daily" / yesterday[:4] / yesterday[5:7] / yesterday[8:10]
        review.mkdir(parents=True)
        (review / "COMPLETION.json").write_text(json.dumps({"counts": {"inferred": 2}}))
        pending = self.home / "00-inbox" / "pending" / "inferred" / f"{yesterday}.test.jsonl"
        pending.write_text(json.dumps({"at": yesterday, "text": "late"}) + "\n")
        command = [sys.executable, str(HOOK), "--event", "SessionStart", "--home", str(self.home), "--telemetry-home", str(self.base / "telemetry")]
        payload = json.dumps({"session_id": "s", "cwd": str(self.home)})
        first = subprocess.run(command, input=payload, text=True, capture_output=True, check=True)
        second = subprocess.run(command, input=payload, text=True, capture_output=True, check=True)
        self.assertIn("daily review is ready (2 source event(s))", first.stdout)
        self.assertIn("still has 1 pending source shard(s)", first.stdout)
        self.assertNotIn("daily review is ready", second.stdout)
        self.assertIn("still has 1 pending source shard(s)", second.stdout)

    def test_session_outside_the_ops_home_neither_announces_nor_consumes_the_review(self):
        yesterday = (datetime.now().astimezone().date() - timedelta(days=1)).isoformat()
        review = self.home / "30-reviews" / "daily" / yesterday[:4] / yesterday[5:7] / yesterday[8:10]
        review.mkdir(parents=True)
        (review / "COMPLETION.json").write_text(json.dumps({"counts": {"inferred": 2}}))
        pending = self.home / "00-inbox" / "pending" / "inferred" / f"{yesterday}.test.jsonl"
        pending.write_text(json.dumps({"at": yesterday, "text": "late"}) + "\n")
        command = [sys.executable, str(HOOK), "--event", "SessionStart", "--home", str(self.home), "--telemetry-home", str(self.base / "telemetry")]
        outside = subprocess.run(
            command, input=json.dumps({"session_id": "s", "cwd": str(self.base / "elsewhere")}),
            text=True, capture_output=True, check=True,
        )
        # Silent, and the marker is untouched, so the announcement still waits.
        self.assertNotIn("daily review is ready", outside.stdout)
        self.assertIn("still has 1 pending source shard(s)", outside.stdout)
        self.assertFalse((review / ".completion-announced").exists())
        inside = subprocess.run(
            command, input=json.dumps({"session_id": "s", "cwd": str(self.home)}),
            text=True, capture_output=True, check=True,
        )
        self.assertIn("daily review is ready (2 source event(s))", inside.stdout)
        self.assertTrue((review / ".completion-announced").exists())


if __name__ == "__main__":
    unittest.main()

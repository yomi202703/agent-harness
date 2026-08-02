import datetime
import json
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "capture"))
import manifest  # noqa: E402


class RunIdTest(unittest.TestCase):
    def test_the_shape_is_timestamp_then_a_short_hash(self):
        when = datetime.datetime(2026, 8, 2, 13, 45, 12, tzinfo=datetime.timezone.utc)
        self.assertTrue(re.fullmatch(r"20260802T134512Z-[0-9a-f]{4}",
                                     manifest.new_run_id(when, salt="x")))

    def test_the_same_salt_and_time_give_the_same_id(self):
        when = datetime.datetime(2026, 8, 2, 13, 45, 12, tzinfo=datetime.timezone.utc)
        self.assertEqual(manifest.new_run_id(when, salt="x"),
                         manifest.new_run_id(when, salt="x"))

    def test_a_different_salt_gives_a_different_id(self):
        when = datetime.datetime(2026, 8, 2, 13, 45, 12, tzinfo=datetime.timezone.utc)
        self.assertNotEqual(manifest.new_run_id(when, salt="x"),
                            manifest.new_run_id(when, salt="y"))


class RoundTripTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def test_write_then_read_returns_the_same_record(self):
        record = {"run_id": "r", "captured": [{"name": "hero"}]}
        path = manifest.write(self.tmp, record)
        back = manifest.read(path)
        self.assertEqual(back["run_id"], "r")
        self.assertEqual(back["captured"][0]["name"], "hero")

    def test_write_stamps_the_schema_and_a_created_time(self):
        path = manifest.write(self.tmp, {"run_id": "r"})
        back = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(back["schema"], manifest.SCHEMA)
        self.assertTrue(back["created"].endswith("Z"))

    def test_reading_a_missing_file_is_a_named_error(self):
        with self.assertRaises(manifest.ManifestError):
            manifest.read(self.tmp / "nope.json")

    def test_reading_a_future_schema_is_a_named_error(self):
        path = self.tmp / "manifest.json"
        path.write_text(json.dumps({"schema": 99}), encoding="utf-8")
        with self.assertRaises(manifest.ManifestError):
            manifest.read(path)


class HashTest(unittest.TestCase):
    def test_the_same_bytes_hash_the_same(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        (tmp / "a").write_bytes(b"abc")
        (tmp / "b").write_bytes(b"abc")
        self.assertEqual(manifest.sha256_file(tmp / "a"), manifest.sha256_file(tmp / "b"))

    def test_different_bytes_hash_differently(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        (tmp / "a").write_bytes(b"abc")
        (tmp / "b").write_bytes(b"abd")
        self.assertNotEqual(manifest.sha256_file(tmp / "a"), manifest.sha256_file(tmp / "b"))


if __name__ == "__main__":
    unittest.main()

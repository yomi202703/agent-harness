"""Tests for the grill generation check: every seat landed, briefs unchanged."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_generation as checker


SEATS = ("coldread", "assumption", "attacker", "citation", "refuter", "outside", "external")
COMMIT = "0123456789abcdef0123456789abcdef01234567"


class CheckGenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.run_dir = Path(self.temporary.name)

    def write_record(self, generation: str = "g1", **overrides: object) -> Path:
        record: dict[str, object] = {
            "generation": generation,
            "commit": None,
            "dispatch_dirs": [],
            "holes": [],
        }
        record.update(overrides)
        path = self.run_dir / f"{generation}.record.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return path

    def write_results(self, dispatch_dir: str, *results: tuple[str, bool]) -> None:
        directory = self.run_dir / dispatch_dir
        directory.mkdir(parents=True, exist_ok=True)
        for index, (seat, ok) in enumerate(results):
            payload = {"seat": f"{seat}#{index}", "ok": ok, "path": "unused", "cost_usd": 0}
            (directory / f"{index:02d}-{seat}.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )
        (directory / "ledger.json").write_text(
            json.dumps({"seat": "ledger#0", "ok": False, "rows": []}), encoding="utf-8"
        )

    def write_brief(self, name: str, text: str) -> tuple[str, str]:
        path = self.run_dir / f"briefs-{name}.json"
        path.write_text(text, encoding="utf-8")
        return path.name, hashlib.sha256(text.encode("utf-8")).hexdigest()

    def all_seats_landed(self) -> list[str]:
        """Seven ok results spread over two dispatch dirs, as the real runs do."""
        self.write_results("g1", *((seat, True) for seat in SEATS[:5]))
        self.write_results("g1-ext", ("outside", True), ("external", True))
        return ["g1", "g1-ext"]

    def run_main(self, generation: str = "g1") -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            returncode = checker.main([str(self.run_dir), generation])
        return returncode, stdout.getvalue(), stderr.getvalue()

    def test_seven_seats_ok_pass_silently(self) -> None:
        self.write_record(dispatch_dirs=self.all_seats_landed())
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_seat_whose_only_result_is_not_ok_is_named(self) -> None:
        self.write_results("g1", *((seat, seat != "attacker") for seat in SEATS))
        self.write_record(dispatch_dirs=["g1"])
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "missing seat: attacker\n")

    def test_seat_with_no_result_at_all_is_named(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS if seat != "refuter"))
        self.write_record(dispatch_dirs=["g1"])
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "missing seat: refuter\n")

    def test_several_missing_seats_are_each_named_once_in_seat_order(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS[:4]))
        self.write_results("g1-ext", ("external", True))
        self.write_record(dispatch_dirs=["g1", "g1-ext"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing seat: refuter\nmissing seat: outside\n")

    def test_a_retry_that_landed_covers_an_earlier_failure(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS if seat != "refuter"))
        self.write_results("g1-refuter", ("refuter", False))
        self.write_results("g1-refuter-b", ("refuter", True))
        self.write_record(dispatch_dirs=["g1", "g1-refuter", "g1-refuter-b"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_holes_key_is_not_trusted(self) -> None:
        self.write_record(dispatch_dirs=self.all_seats_landed(), holes=["attacker"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_ledger_json_is_not_read_as_a_result(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "g1" / "ledger.json").write_text("not JSON", encoding="utf-8")
        self.write_record(dispatch_dirs=["g1"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_brief_digest_mismatch_with_commit_fails_and_names_dispatch_dir(self) -> None:
        dirs = self.all_seats_landed()
        name, digest = self.write_brief("g1", '{"seat": "coldread"}')
        self.write_record(
            dispatch_dirs=dirs,
            commit=COMMIT,
            briefs={"g1": {"path": name, "sha256": digest.replace(digest[0], "x", 1)}},
        )
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "brief digest mismatch: g1\n")

    def test_brief_digest_mismatch_with_null_commit_is_not_checked(self) -> None:
        dirs = self.all_seats_landed()
        name, digest = self.write_brief("g1", '{"seat": "coldread"}')
        self.write_record(
            dispatch_dirs=dirs,
            commit=None,
            briefs={"g1": {"path": name, "sha256": digest.replace(digest[0], "x", 1)}},
        )
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_brief_digest_match_with_commit_passes(self) -> None:
        dirs = self.all_seats_landed()
        name, digest = self.write_brief("g1", '{"seat": "coldread"}')
        self.write_record(
            dispatch_dirs=dirs, commit=COMMIT, briefs={"g1": {"path": name, "sha256": digest}}
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_absent_brief_file_with_commit_is_a_mismatch(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(
            dispatch_dirs=dirs,
            commit=COMMIT,
            briefs={"g1-ext": {"path": "briefs-absent.json", "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest mismatch: g1-ext\n")

    def test_missing_seat_and_digest_mismatch_are_both_reported(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS if seat != "outside"))
        name, _digest = self.write_brief("g1", "{}")
        self.write_record(
            dispatch_dirs=["g1"], commit=COMMIT, briefs={"g1": {"path": name, "sha256": "0" * 64}}
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing seat: outside\nbrief digest mismatch: g1\n")

    def test_absent_record_exits_two_and_names_it(self) -> None:
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertIn("g9.record.json", stderr)

    def test_record_that_is_not_json_exits_two(self) -> None:
        (self.run_dir / "g1.record.json").write_text("not JSON", encoding="utf-8")
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("g1.record.json", stderr)

    def test_record_of_the_wrong_shape_exits_two(self) -> None:
        cases: dict[str, dict[str, object]] = {
            "generation differs": {"generation": "g2"},
            "commit not a string": {"commit": 7},
            "dispatch_dirs not a list": {"dispatch_dirs": "g1"},
            "holes missing": {"holes": None},
            "briefs entry malformed": {"briefs": {"g1": {"path": "x"}}},
        }
        for label, overrides in cases.items():
            with self.subTest(case=label):
                self.write_record(dispatch_dirs=self.all_seats_landed())
                record = json.loads((self.run_dir / "g1.record.json").read_text(encoding="utf-8"))
                record.update(overrides)
                if record["holes"] is None:
                    del record["holes"]
                (self.run_dir / "g1.record.json").write_text(json.dumps(record), encoding="utf-8")
                returncode, _stdout, stderr = self.run_main()
                self.assertEqual(returncode, 2)
                self.assertIn("g1.record.json", stderr)

    def test_absent_dispatch_dir_exits_two_and_names_it(self) -> None:
        dirs = self.all_seats_landed() + ["g1-gone"]
        self.write_record(dispatch_dirs=dirs)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("g1-gone", stderr)

    def test_malformed_result_file_exits_two_and_names_it(self) -> None:
        dirs = self.all_seats_landed()
        (self.run_dir / "g1" / "99-broken.json").write_text('{"seat": 1}', encoding="utf-8")
        self.write_record(dispatch_dirs=dirs)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("99-broken.json", stderr)

    def test_seat_name_is_the_part_before_the_hash(self) -> None:
        self.assertEqual(checker.seat_name("attacker#2"), "attacker")
        self.assertEqual(checker.seat_name("outside#0"), "outside")
        self.assertEqual(checker.seat_name("refuter"), "refuter")

    def test_seat_tuple_is_the_seven_seats_in_order(self) -> None:
        self.assertEqual(checker.SEATS, SEATS)


if __name__ == "__main__":
    unittest.main()

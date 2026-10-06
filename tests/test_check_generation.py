"""Tests for the grill generation check: every seat landed, briefs unchanged."""

from __future__ import annotations

import hashlib
import io
import json
import os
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

    def run_main(self, generation: str = "g1", run_dir: Path | None = None) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            returncode = checker.main([str(run_dir or self.run_dir), generation])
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

    # A6: holes are derived from the results; a declared hole the results contradict is malformed.

    def test_declared_hole_with_a_landed_result_exits_two_and_names_the_seat(self) -> None:
        self.write_record(dispatch_dirs=self.all_seats_landed(), holes=["attacker"])
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: declared hole has a landed result: attacker\n",
        )

    def test_each_contradicted_hole_is_named_on_its_own_line(self) -> None:
        self.write_record(dispatch_dirs=self.all_seats_landed(), holes=["outside", "coldread"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        record = self.run_dir / "g1.record.json"
        self.assertEqual(
            stderr,
            f"{record}: declared hole has a landed result: outside\n"
            f"{record}: declared hole has a landed result: coldread\n",
        )

    def test_declared_hole_matching_the_results_is_still_a_missing_seat(self) -> None:
        self.write_results("g1", *((seat, seat != "attacker") for seat in SEATS))
        self.write_record(dispatch_dirs=["g1"], holes=["attacker"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing seat: attacker\n")

    def test_undeclared_hole_is_still_a_missing_seat(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS if seat != "refuter"))
        self.write_record(dispatch_dirs=["g1"], holes=[])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing seat: refuter\n")

    def test_ledger_json_is_not_read_as_a_result(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "g1" / "ledger.json").write_text("not JSON", encoding="utf-8")
        self.write_record(dispatch_dirs=["g1"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def briefs_for(self, *dirs: str) -> dict[str, dict[str, str]]:
        """A matching briefs entry per dispatch dir.

        The file is a JSON list (A45) of objects holding ``seat`` and ``brief``
        (A57, the seats skill's dispatch input), as the real ones are.
        """
        briefs: dict[str, dict[str, str]] = {}
        for directory in dirs:
            name, digest = self.write_brief(
                directory, json.dumps([{"seat": "attacker", "brief": f"brief for {directory}"}])
            )
            briefs[directory] = {"path": name, "sha256": digest}
        return briefs

    # A11: a briefs entry whose digest differs from the file is a mismatch naming the dir.

    def test_brief_digest_mismatch_with_commit_fails_and_names_dispatch_dir(self) -> None:
        dirs = self.all_seats_landed()
        briefs = self.briefs_for(*dirs)
        digest = briefs["g1"]["sha256"]
        briefs["g1"]["sha256"] = digest.replace(digest[0], "x", 1)
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=briefs)
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "brief digest mismatch: g1\n")

    # A24: a present briefs entry is checked against its file, commit null or not;
    # a null commit waives only the coverage rule (A1).

    def test_brief_digest_mismatch_with_null_commit_is_still_checked(self) -> None:
        dirs = self.all_seats_landed()
        name, digest = self.write_brief("g1", '{"seat": "coldread"}')
        self.write_record(
            dispatch_dirs=dirs,
            commit=None,
            briefs={"g1": {"path": name, "sha256": digest.replace(digest[0], "x", 1)}},
        )
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "brief digest mismatch: g1\n")

    def test_stale_digest_with_null_commit_names_the_dir_as_the_sealed_case_does(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "briefs.json").write_text("[]\n", encoding="utf-8")
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            commit=None,
            briefs={"g9": {"path": "g9/briefs.json", "sha256": "0" * 64}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "brief digest mismatch: g9\n")

    def test_matching_digest_with_null_commit_passes(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(dispatch_dirs=dirs, commit=None, briefs=self.briefs_for(*dirs))
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_absent_brief_file_with_null_commit_is_a_mismatch(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(
            dispatch_dirs=dirs,
            commit=None,
            briefs={"g1": {"path": "briefs-absent.json", "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest mismatch: g1\n")

    def test_null_commit_waives_only_the_coverage_rule(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(dispatch_dirs=dirs, commit=None, briefs=self.briefs_for("g1"))
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_null_commit_mismatch_is_reported_after_missing_seats(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS if seat != "outside"))
        name, _digest = self.write_brief("g1", "{}")
        self.write_record(
            dispatch_dirs=["g1"], commit=None, briefs={"g1": {"path": name, "sha256": "0" * 64}}
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing seat: outside\nbrief digest mismatch: g1\n")

    def test_brief_digest_match_with_commit_passes(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=self.briefs_for(*dirs))
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_absent_brief_file_with_commit_is_a_mismatch(self) -> None:
        dirs = self.all_seats_landed()
        briefs = self.briefs_for(*dirs)
        briefs["g1-ext"] = {"path": "briefs-absent.json", "sha256": "0" * 64}
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=briefs)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest mismatch: g1-ext\n")

    # A1: with a commit, every dispatch dir needs a briefs entry.

    def test_commit_with_empty_briefs_names_every_dispatch_dir(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs={})
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "brief digest missing: g1\nbrief digest missing: g1-ext\n")

    def test_commit_without_briefs_key_names_every_dispatch_dir(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(dispatch_dirs=dirs, commit=COMMIT)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest missing: g1\nbrief digest missing: g1-ext\n")

    def test_one_dispatch_dir_without_a_briefs_entry_is_named(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=self.briefs_for("g1"))
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest missing: g1-ext\n")

    def test_missing_seat_missing_digest_and_mismatch_are_all_reported(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS[:5]))
        self.write_results("g1-ext", ("external", True))
        briefs = self.briefs_for("g1")
        briefs["g1"]["sha256"] = "0" * 64
        self.write_record(dispatch_dirs=["g1", "g1-ext"], commit=COMMIT, briefs=briefs)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(
            stderr,
            "missing seat: outside\nbrief digest mismatch: g1\nbrief digest missing: g1-ext\n",
        )

    def test_null_commit_with_empty_briefs_passes(self) -> None:
        self.write_record(dispatch_dirs=self.all_seats_landed(), commit=None, briefs={})
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    # A7: the briefs file inside its dispatch dir is not a seat result.

    def test_briefs_file_inside_its_dispatch_dir_is_skipped(self) -> None:
        dirs = self.all_seats_landed()
        text = json.dumps([{"seat": "coldread", "brief": "..."}])
        (self.run_dir / "g1" / "briefs.json").write_text(text, encoding="utf-8")
        briefs = self.briefs_for("g1-ext")
        briefs["g1"] = {
            "path": "g1/briefs.json",
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=briefs)
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_briefs_file_inside_its_dispatch_dir_is_skipped_with_null_commit(self) -> None:
        dirs = self.all_seats_landed()
        text = "[]\n"
        (self.run_dir / "g1" / "briefs.json").write_text(text, encoding="utf-8")
        self.write_record(
            dispatch_dirs=dirs,
            commit=None,
            briefs={
                "g1": {
                    "path": "g1/briefs.json",
                    "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                }
            },
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_other_malformed_json_beside_the_briefs_file_is_still_exit_two(self) -> None:
        dirs = self.all_seats_landed()
        (self.run_dir / "g1" / "briefs.json").write_text("[]\n", encoding="utf-8")
        (self.run_dir / "g1" / "99-broken.json").write_text("[]\n", encoding="utf-8")
        self.write_record(
            dispatch_dirs=dirs,
            commit=COMMIT,
            briefs={"g1": {"path": "g1/briefs.json", "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("99-broken.json", stderr)

    def test_a_briefs_file_named_for_another_dir_is_still_a_result(self) -> None:
        dirs = self.all_seats_landed()
        (self.run_dir / "g1" / "briefs.json").write_text("[]\n", encoding="utf-8")
        self.write_record(
            dispatch_dirs=dirs,
            commit=None,
            briefs={"g1-ext": {"path": "g1/briefs.json", "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("briefs.json", stderr)

    # A2: dispatch dirs and briefs paths stay inside the run directory.

    def test_dispatch_dir_with_dot_dot_segment_is_a_malformed_record(self) -> None:
        self.write_record(dispatch_dirs=["../escaped-g1"])
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the run directory: ../escaped-g1\n",
        )

    def test_absolute_dispatch_dir_is_a_malformed_record_even_when_inside(self) -> None:
        dirs = self.all_seats_landed()
        absolute = str(self.run_dir / "g1")
        self.write_record(dispatch_dirs=[absolute, dirs[1]])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the run directory: {absolute}\n",
        )

    def test_dot_dot_in_the_middle_of_a_dispatch_dir_is_refused(self) -> None:
        self.all_seats_landed()
        self.write_record(dispatch_dirs=["g1/../g1", "g1-ext"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("path escapes the run directory: g1/../g1", stderr)

    def test_briefs_path_escaping_the_run_dir_is_a_malformed_record(self) -> None:
        dirs = self.all_seats_landed()
        briefs = self.briefs_for(*dirs)
        briefs["g1"]["path"] = "../briefs-g1.json"
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=briefs)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the run directory: ../briefs-g1.json\n",
        )

    def test_containment_is_checked_before_dispatch_dirs_are_read(self) -> None:
        dirs = self.all_seats_landed()
        (self.run_dir / "g1" / "99-broken.json").write_text('{"seat": 1}', encoding="utf-8")
        self.write_record(dispatch_dirs=dirs + ["../elsewhere"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("path escapes the run directory: ../elsewhere", stderr)
        self.assertNotIn("99-broken.json", stderr)

    def test_contained_dispatch_dir_in_a_subdirectory_is_accepted(self) -> None:
        self.write_results("gens/g1", *((seat, True) for seat in SEATS))
        self.write_record(dispatch_dirs=["gens/g1"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A9: a `*.json` symlink in a dispatch dir must resolve inside the run directory
    # (and, since A50, inside its own dispatch directory; see the A50 tests).

    def write_outside(self, name: str, text: str) -> Path:
        """A file in a second temporary directory, outside the run dir."""
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        path = Path(outside.name) / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_result_symlink_escaping_the_run_dir_is_a_malformed_record(self) -> None:
        dirs = self.all_seats_landed()
        target = self.write_outside("attacker.json", json.dumps({"seat": "attacker#0", "ok": True}))
        link = self.run_dir / "g1" / "02-attacker.json"
        link.unlink()
        link.symlink_to(target)
        self.write_record(dispatch_dirs=dirs)
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the run directory: g1/02-attacker.json\n",
        )

    def test_result_symlink_to_the_run_dir_root_is_a_malformed_record(self) -> None:
        # Rewritten for A50: until round 8 this symlink, resolving inside RUN_DIR,
        # was read as a result (0); now a result must resolve inside its own
        # dispatch directory.
        dirs = self.all_seats_landed()
        shared = self.run_dir / "shared-attacker.json"
        shared.write_text(json.dumps({"seat": "attacker#0", "ok": True}), encoding="utf-8")
        link = self.run_dir / "g1" / "02-attacker.json"
        link.unlink()
        link.symlink_to(shared)
        self.write_record(dispatch_dirs=dirs)
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the dispatch directory: g1/02-attacker.json\n",
        )

    def test_result_symlink_inside_its_dispatch_dir_still_counts_for_its_seat(self) -> None:
        # Rewritten for A50: the shared file now sits inside the dispatch directory.
        self.write_results("g1", *((seat, True) for seat in SEATS if seat != "attacker"))
        real = self.run_dir / "g1" / "attacker-real.json"
        real.write_text(json.dumps({"seat": "attacker#0", "ok": True}), encoding="utf-8")
        (self.run_dir / "g1" / "99-attacker.json").symlink_to(real)
        self.write_record(dispatch_dirs=["g1"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_escaping_symlink_is_refused_before_any_entry_is_parsed(self) -> None:
        dirs = self.all_seats_landed()
        target = self.write_outside("broken.json", "not JSON")
        (self.run_dir / "g1" / "00-broken.json").write_text('{"seat": 1}', encoding="utf-8")
        (self.run_dir / "g1" / "98-escape.json").symlink_to(target)
        self.write_record(dispatch_dirs=dirs)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("path escapes the run directory: g1/98-escape.json", stderr)
        self.assertNotIn("00-broken.json", stderr)

    def test_escaping_symlink_in_a_nested_dispatch_dir_names_the_record_path(self) -> None:
        self.write_results("gens/g1", *((seat, True) for seat in SEATS))
        target = self.write_outside("x.json", json.dumps({"seat": "coldread#0", "ok": True}))
        (self.run_dir / "gens" / "g1" / "50-x.json").symlink_to(target)
        self.write_record(dispatch_dirs=["gens/g1"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the run directory: gens/g1/50-x.json\n",
        )

    def test_record_containment_is_still_checked_before_symlinks(self) -> None:
        dirs = self.all_seats_landed()
        target = self.write_outside("attacker.json", json.dumps({"seat": "attacker#0", "ok": True}))
        (self.run_dir / "g1" / "98-escape.json").symlink_to(target)
        self.write_record(dispatch_dirs=dirs + ["../elsewhere"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertIn("path escapes the run directory: ../elsewhere", stderr)
        self.assertNotIn("98-escape.json", stderr)

    def test_missing_seat_and_digest_mismatch_are_both_reported(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS if seat != "outside"))
        name, _digest = self.write_brief("g1", "{}")
        self.write_record(
            dispatch_dirs=["g1"], commit=COMMIT, briefs={"g1": {"path": name, "sha256": "0" * 64}}
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing seat: outside\nbrief digest mismatch: g1\n")

    # A16: every one of the seven seats missing is named alone.

    def test_each_of_the_seven_seats_missing_is_named_and_no_other(self) -> None:
        for missing in SEATS:
            with self.subTest(seat=missing):
                directory = f"g1-without-{missing}"
                self.write_results(directory, *((seat, True) for seat in SEATS if seat != missing))
                self.write_record(dispatch_dirs=[directory])
                returncode, stdout, stderr = self.run_main()
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"missing seat: {missing}\n")

    # A17: a briefs path with `..` or an absolute one is a malformed record (A2 again).

    def test_briefs_path_with_dot_dot_is_a_malformed_record(self) -> None:
        dirs = self.all_seats_landed()
        briefs = self.briefs_for(*dirs)
        briefs["g1"]["path"] = "../g1/briefs.json"
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=briefs)
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the run directory: ../g1/briefs.json\n",
        )

    def test_absolute_briefs_path_is_a_malformed_record_even_when_inside(self) -> None:
        dirs = self.all_seats_landed()
        briefs = self.briefs_for(*dirs)
        absolute = str(self.run_dir / briefs["g1"]["path"])
        briefs["g1"]["path"] = absolute
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=briefs)
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the run directory: {absolute}\n",
        )

    # A18: GEN must be a simple name, checked before the record is opened.

    def test_gen_that_is_not_a_simple_name_is_refused_with_exit_two(self) -> None:
        for bad in ("../elsewhere/g9", "g9/", ".", "..", ""):
            with self.subTest(gen=bad):
                returncode, stdout, stderr = self.run_main(bad)
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"generation name is not a simple name: {bad}\n")

    def test_gen_check_runs_before_the_record_is_opened(self) -> None:
        run_dir = self.run_dir / "run"
        run_dir.mkdir()
        elsewhere = self.run_dir / "elsewhere"
        elsewhere.mkdir()
        results = [(seat, True) for seat in SEATS]
        self.write_results("elsewhere/g9", *results)
        (elsewhere / "g9.record.json").write_text(
            json.dumps({"generation": "g9", "commit": None, "dispatch_dirs": ["g9"], "holes": []}),
            encoding="utf-8",
        )
        returncode, _stdout, stderr = self.run_main("../elsewhere/g9", run_dir=run_dir)
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, "generation name is not a simple name: ../elsewhere/g9\n")

    # A20: the record file itself, when a symlink, must resolve inside the run directory.

    def test_record_symlink_escaping_the_run_dir_is_a_malformed_record(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        target = self.write_outside(
            "g9.record.json",
            json.dumps({"generation": "g9", "commit": None, "dispatch_dirs": ["g9"], "holes": []}),
        )
        link = self.run_dir / "g9.record.json"
        link.symlink_to(target)
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{link}: path escapes the run directory: g9.record.json\n")

    def test_record_symlink_inside_the_run_dir_is_read_as_the_record(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        records = self.run_dir / "records"
        records.mkdir()
        (records / "g9.record.json").write_text(
            json.dumps({"generation": "g9", "commit": None, "dispatch_dirs": ["g9"], "holes": []}),
            encoding="utf-8",
        )
        (self.run_dir / "g9.record.json").symlink_to(records / "g9.record.json")
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_record_symlink_inside_the_run_dir_is_still_shape_checked(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "real.json").write_text("not JSON", encoding="utf-8")
        (self.run_dir / "g9.record.json").symlink_to(self.run_dir / "real.json")
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertIn("g9.record.json", stderr)
        self.assertIn("could not read JSON", stderr)

    def test_record_symlink_containment_is_checked_before_the_record_is_read(self) -> None:
        target = self.write_outside("broken.json", "not JSON")
        (self.run_dir / "g9.record.json").symlink_to(target)
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9.record.json\n",
        )

    def test_gen_check_runs_before_the_record_symlink_is_resolved(self) -> None:
        target = self.write_outside("g9.record.json", "{}")
        (self.run_dir / "g9.record.json").symlink_to(target)
        returncode, _stdout, stderr = self.run_main("g9/")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, "generation name is not a simple name: g9/\n")

    def test_plain_gen_names_are_read_as_before(self) -> None:
        for name in ("g9", "g30"):
            with self.subTest(gen=name):
                self.write_record(generation=name, dispatch_dirs=self.all_seats_landed())
                returncode, stdout, stderr = self.run_main(name)
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_is_simple_name(self) -> None:
        for name in ("g9", "g30", "g1-ext", "a.b"):
            self.assertTrue(checker.is_simple_name(name), name)
        for name in ("", ".", "..", "g9/", "/g9", "../g9", "a/b"):
            self.assertFalse(checker.is_simple_name(name), name)

    # A29: a JSON object repeating a key, in a result file or the record, is malformed.

    def test_a_result_repeating_ok_is_a_malformed_record_naming_the_key(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        broken = self.run_dir / "g9" / "00-coldread.json"
        broken.write_text('{"seat": "coldread#0", "ok": false, "ok": true}\n', encoding="utf-8")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{broken}: duplicate key: ok\n")

    def test_a_record_repeating_holes_is_malformed_naming_the_key(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        record = self.run_dir / "g9.record.json"
        record.write_text(
            '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], '
            '"holes": [], "holes": ["attacker"]}\n',
            encoding="utf-8",
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{record}: duplicate key: holes\n")

    def test_the_first_repeated_key_is_the_one_named(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        record = self.run_dir / "g9.record.json"
        record.write_text(
            '{"generation": "g9", "commit": null, "commit": "x", "dispatch_dirs": ["g9"], '
            '"holes": [], "holes": []}\n',
            encoding="utf-8",
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{record}: duplicate key: commit\n")

    def test_a_repeated_key_in_a_nested_object_is_refused_too(self) -> None:
        dirs = self.all_seats_landed()
        record = self.run_dir / "g1.record.json"
        record.write_text(
            json.dumps({"generation": "g1", "commit": None, "dispatch_dirs": dirs, "holes": []})[:-1]
            + ', "briefs": {"g1": {"path": "a", "path": "b", "sha256": "0"}}}',
            encoding="utf-8",
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{record}: duplicate key: path\n")

    def test_a_repeated_key_is_refused_before_the_record_shape_is_judged(self) -> None:
        record = self.run_dir / "g9.record.json"
        record.write_text('{"generation": "other", "generation": "g9"}\n', encoding="utf-8")
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{record}: duplicate key: generation\n")

    def test_a_repeated_key_in_the_ledger_is_not_read(self) -> None:
        # Until A45 this test also let the briefs file repeat a key, since it was
        # hashed and never parsed; now the briefs file is read once its digest
        # matches, and the repeated key inside it is refused (see the A45 tests).
        dirs = self.all_seats_landed()
        (self.run_dir / "g1" / "ledger.json").write_text('{"a": 1, "a": 2}', encoding="utf-8")
        text = '[{"seat": "attacker", "brief": "x"}]'
        (self.run_dir / "g1" / "briefs.json").write_text(text, encoding="utf-8")
        self.write_record(
            dispatch_dirs=dirs,
            commit=None,
            briefs={
                "g1": {
                    "path": "g1/briefs.json",
                    "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                }
            },
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_repeated_key_inside_the_briefs_list_is_refused_once_the_digest_matches(self) -> None:
        dirs = self.all_seats_landed()
        text = '[{"seat": "attacker", "brief": "x", "a": 1, "a": 2}]'
        brief_file = self.run_dir / "g1" / "briefs.json"
        brief_file.write_text(text, encoding="utf-8")
        self.write_record(
            dispatch_dirs=dirs,
            commit=None,
            briefs={
                "g1": {
                    "path": "g1/briefs.json",
                    "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                }
            },
        )
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{brief_file}: duplicate key: a\n")

    def test_distinct_keys_are_read_as_before(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "00-coldread.json").write_text(
            '{"seat": "coldread#0", "ok": true, "path": "x", "cost_usd": 0}\n', encoding="utf-8"
        )
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A31: the symlink refusal covers what the check reads: result files and the
    # briefs file.  `ledger.json` is never read, so a symlinked one is not refused.

    def test_a_ledger_symlinked_outside_the_run_dir_is_not_refused(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        target = self.write_outside("ledger.json", "{}\n")
        ledger = self.run_dir / "g9" / "ledger.json"
        ledger.unlink()
        ledger.symlink_to(target)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_ledger_symlinked_to_a_missing_target_is_not_refused(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        ledger = self.run_dir / "g9" / "ledger.json"
        ledger.unlink()
        ledger.symlink_to(Path(self.write_outside("gone.json", "").parent) / "absent.json")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_briefs_file_symlinked_outside_the_run_dir_is_a_malformed_record(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        target = self.write_outside("briefs.json", "[]\n")
        (self.run_dir / "g9" / "briefs.json").symlink_to(target)
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(b"[]\n").hexdigest()}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9/briefs.json\n",
        )

    def test_a_briefs_file_outside_its_dispatch_dir_symlinked_outside_is_refused_too(self) -> None:
        dirs = self.all_seats_landed()
        target = self.write_outside("briefs.json", "[]\n")
        (self.run_dir / "briefs-g1.json").symlink_to(target)
        self.write_record(
            dispatch_dirs=dirs,
            commit=COMMIT,
            briefs={"g1": {"path": "briefs-g1.json", "sha256": hashlib.sha256(b"[]\n").hexdigest()}},
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the run directory: briefs-g1.json\n",
        )

    def test_a_briefs_file_symlinked_inside_the_run_dir_is_read_for_its_digest(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        shared = self.run_dir / "shared-briefs.json"
        shared.write_text("[]\n", encoding="utf-8")
        (self.run_dir / "g9" / "briefs.json").symlink_to(shared)
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(b"[]\n").hexdigest()}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_result_symlinked_outside_is_still_refused_beside_a_symlinked_ledger(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        ledger = self.run_dir / "g9" / "ledger.json"
        ledger.unlink()
        ledger.symlink_to(self.write_outside("ledger.json", "{}\n"))
        target = self.write_outside("attacker.json", json.dumps({"seat": "attacker#0", "ok": True}))
        (self.run_dir / "g9" / "02-attacker.json").unlink()
        (self.run_dir / "g9" / "02-attacker.json").symlink_to(target)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9/02-attacker.json\n",
        )

    # A32: every declared hole must be one of the seven seat names.

    def test_an_unknown_hole_is_a_malformed_record_naming_it(self) -> None:
        for bad in ("chatgpt", "opus-refuter"):
            with self.subTest(hole=bad):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                self.write_record(generation="g9", dispatch_dirs=["g9"], holes=[bad])
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"{self.run_dir / 'g9.record.json'}: unknown hole: {bad}\n")

    def test_every_unknown_hole_is_named_on_its_own_line(self) -> None:
        self.write_record(dispatch_dirs=self.all_seats_landed(), holes=["chatgpt", "attacker", "Refuter"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        record = self.run_dir / "g1.record.json"
        self.assertEqual(stderr, f"{record}: unknown hole: chatgpt\n{record}: unknown hole: Refuter\n")

    def test_an_unknown_hole_is_refused_before_dispatch_dirs_are_read(self) -> None:
        self.write_record(dispatch_dirs=["g1-gone"], holes=["chatgpt"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{self.run_dir / 'g1.record.json'}: unknown hole: chatgpt\n")

    def test_a_hole_with_a_seat_suffix_is_a_known_seat(self) -> None:
        self.write_results("g1", *((seat, seat != "attacker") for seat in SEATS))
        self.write_record(dispatch_dirs=["g1"], holes=["attacker#2"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing seat: attacker\n")

    def test_each_seat_name_is_a_known_hole(self) -> None:
        for hole in SEATS:
            with self.subTest(hole=hole):
                self.write_results("g1", *((seat, seat != hole) for seat in SEATS))
                self.write_record(dispatch_dirs=["g1"], holes=[hole])
                returncode, _stdout, stderr = self.run_main()
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, f"missing seat: {hole}\n")

    # A33: a seat whose only result says ok false is missing, named alone.

    def test_each_of_the_seven_seats_with_only_a_failed_result_is_named_and_no_other(self) -> None:
        for failed in SEATS:
            with self.subTest(seat=failed):
                directory = f"g1-failed-{failed}"
                self.write_results(directory, *((seat, seat != failed) for seat in SEATS))
                self.write_record(dispatch_dirs=[directory])
                returncode, stdout, stderr = self.run_main()
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"missing seat: {failed}\n")

    def test_a_failed_result_with_an_error_field_is_still_missing(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "04-refuter.json").write_text(
            json.dumps({"seat": "refuter#0", "ok": False, "error": "x"}), encoding="utf-8"
        )
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing seat: refuter\n")

    # A36: a `*.json` entry that is not a readable file once symlinks are followed
    # (a dangling symlink, a symlink loop, a directory) is a malformed record.

    def test_a_dangling_result_symlink_is_a_malformed_record_naming_the_entry(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        entry = self.run_dir / "g9" / "zz-dangling.json"
        entry.symlink_to(self.run_dir / "g9" / "nowhere.json")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith(f"{entry}: could not read JSON: "), stderr)
        self.assertEqual(stderr.count("\n"), 1)

    def test_a_result_symlink_loop_is_a_malformed_record_naming_the_entry(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        entry = self.run_dir / "g9" / "zz-loop.json"
        entry.symlink_to(entry)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith(f"{entry}: could not read JSON: "), stderr)
        self.assertEqual(stderr.count("\n"), 1)

    def test_a_directory_named_json_is_a_malformed_record_naming_the_entry(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        entry = self.run_dir / "g9" / "zz-dir.json"
        entry.mkdir()
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith(f"{entry}: could not read JSON: "), stderr)
        self.assertEqual(stderr.count("\n"), 1)

    def test_an_unreadable_entry_is_refused_even_when_every_seat_landed(self) -> None:
        for name, make in (
            ("zz-dangling.json", lambda p: p.symlink_to(p.parent / "nowhere.json")),
            ("zz-loop.json", lambda p: p.symlink_to(p)),
            ("zz-dir.json", lambda p: p.mkdir()),
        ):
            with self.subTest(entry=name):
                dirs = self.all_seats_landed()
                entry = self.run_dir / "g1-ext" / name
                make(entry)
                self.write_record(dispatch_dirs=dirs)
                returncode, _stdout, stderr = self.run_main()
                self.assertEqual(returncode, 2)
                self.assertIn("could not read JSON", stderr)
                self.assertIn(name, stderr)
                self.assertNotIn("missing seat", stderr)
                if entry.is_dir():
                    entry.rmdir()
                else:
                    entry.unlink()

    def test_a_dangling_symlink_pointing_outside_the_run_dir_is_a_containment_refusal(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        outside = Path(self.write_outside("present.json", "{}").parent)
        (self.run_dir / "g9" / "zz-dangling.json").symlink_to(outside / "nowhere.json")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9/zz-dangling.json\n",
        )

    def test_the_containment_refusal_runs_before_an_unreadable_entry_is_read(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "00-dangling.json").symlink_to(self.run_dir / "g9" / "nowhere.json")
        target = self.write_outside("attacker.json", json.dumps({"seat": "attacker#0", "ok": True}))
        (self.run_dir / "g9" / "zz-escape.json").symlink_to(target)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9/zz-escape.json\n",
        )
        self.assertNotIn("could not read JSON", stderr)

    def test_a_directory_named_ledger_json_is_still_not_read(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        ledger = self.run_dir / "g9" / "ledger.json"
        ledger.unlink()
        ledger.mkdir()
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A38: a result whose `ok` is missing or not a JSON boolean is malformed.

    def test_a_result_without_ok_or_with_a_non_boolean_ok_is_a_malformed_record(self) -> None:
        for label, body in (
            ("missing ok", '{"seat": "attacker#0"}'),
            ("string ok", '{"seat": "attacker#0", "ok": "true"}'),
            ("integer ok", '{"seat": "attacker#0", "ok": 1}'),
        ):
            with self.subTest(case=label):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                broken = self.run_dir / "g9" / "02-attacker.json"
                broken.write_text(body + "\n", encoding="utf-8")
                self.write_record(generation="g9", dispatch_dirs=["g9"])
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(
                    stderr,
                    f"{broken}: result must be a JSON object with string 'seat' and boolean 'ok'\n",
                )

    def test_a_result_with_a_null_ok_or_a_non_string_seat_is_a_malformed_record(self) -> None:
        for label, body in (
            ("null ok", '{"seat": "attacker#0", "ok": null}'),
            ("integer seat", '{"seat": 1, "ok": true}'),
            ("missing seat", '{"ok": true}'),
            ("not an object", '["attacker#0", true]'),
        ):
            with self.subTest(case=label):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                broken = self.run_dir / "g9" / "02-attacker.json"
                broken.write_text(body + "\n", encoding="utf-8")
                self.write_record(generation="g9", dispatch_dirs=["g9"])
                returncode, _stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(
                    stderr,
                    f"{broken}: result must be a JSON object with string 'seat' and boolean 'ok'\n",
                )

    # A39: the record's `generation` must be the GEN it is checked under.

    def test_a_record_naming_another_generation_is_a_malformed_record(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        record = self.run_dir / "g9.record.json"
        record.write_text(
            json.dumps({"generation": "g1", "commit": None, "dispatch_dirs": ["g9"], "holes": []}),
            encoding="utf-8",
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{record}: key 'generation' is 'g1', not 'g9'\n")

    def test_a_record_symlinked_to_another_generations_record_is_a_malformed_record(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        self.write_record(generation="g1", dispatch_dirs=["g9"])
        link = self.run_dir / "g9.record.json"
        link.symlink_to(self.run_dir / "g1.record.json")
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{link}: key 'generation' is 'g1', not 'g9'\n")

    def test_a_generation_that_is_not_a_string_is_a_malformed_record(self) -> None:
        for value in (9, None, ["g9"]):
            with self.subTest(generation=value):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                record = self.run_dir / "g9.record.json"
                record.write_text(
                    json.dumps({"generation": value, "commit": None, "dispatch_dirs": ["g9"], "holes": []}),
                    encoding="utf-8",
                )
                returncode, _stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stderr, f"{record}: key 'generation' is {value!r}, not 'g9'\n")

    def test_the_generation_mismatch_is_refused_before_dispatch_dirs_are_read(self) -> None:
        record = self.run_dir / "g9.record.json"
        record.write_text(
            json.dumps({"generation": "g1", "commit": None, "dispatch_dirs": ["g9-gone"], "holes": []}),
            encoding="utf-8",
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{record}: key 'generation' is 'g1', not 'g9'\n")

    # A42: a NUL character in a dispatch name or a briefs path is a malformed
    # record, named on one line; `Path.resolve` used to raise through `main`.

    def test_a_nul_in_a_dispatch_name_is_a_malformed_record_without_a_traceback(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        self.write_record(generation="g9", dispatch_dirs=["g9\u0000"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertNotIn("Traceback", stderr)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch name contains a NUL character: 'g9\\x00'\n",
        )

    def test_a_nul_in_a_briefs_path_is_a_malformed_record_without_a_traceback(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/br\u0000iefs.json", "sha256": "0" * 64}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertNotIn("Traceback", stderr)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: briefs['g9'] path contains a NUL character: "
            "'g9/br\\x00iefs.json'\n",
        )

    def test_a_nul_is_refused_before_containment_and_before_dispatch_dirs_are_read(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "99-broken.json").write_text("not JSON", encoding="utf-8")
        self.write_record(generation="g9", dispatch_dirs=["g9", "g9\u0000", "../elsewhere"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch name contains a NUL character: 'g9\\x00'\n",
        )

    def test_a_nul_in_a_hole_name_is_an_unknown_hole_as_before(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        self.write_record(generation="g9", dispatch_dirs=["g9"], holes=["attacker\u0000"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{self.run_dir / 'g9.record.json'}: unknown hole: attacker\u0000\n")

    # A43: a result whose `seat` is missing or not a string is malformed, with the
    # same message as a bad `ok` (A38); the three shapes the sealed check carries.

    def test_a_result_whose_seat_is_missing_or_not_a_string_is_a_malformed_record(self) -> None:
        for label, body in (
            ("missing seat", '{"ok": true}'),
            ("integer seat", '{"seat": 7, "ok": true}'),
            ("null seat", '{"seat": null, "ok": true}'),
        ):
            with self.subTest(case=label):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                broken = self.run_dir / "g9" / "02-attacker.json"
                broken.write_text(body + "\n", encoding="utf-8")
                self.write_record(generation="g9", dispatch_dirs=["g9"])
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(
                    stderr,
                    f"{broken}: result must be a JSON object with string 'seat' and boolean 'ok'\n",
                )

    def test_a_result_whose_seat_is_a_list_or_an_object_is_a_malformed_record(self) -> None:
        for label, body in (
            ("list seat", '{"seat": ["attacker#0"], "ok": true}'),
            ("object seat", '{"seat": {"name": "attacker"}, "ok": true}'),
            ("boolean seat", '{"seat": true, "ok": true}'),
        ):
            with self.subTest(case=label):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                broken = self.run_dir / "g9" / "02-attacker.json"
                broken.write_text(body + "\n", encoding="utf-8")
                self.write_record(generation="g9", dispatch_dirs=["g9"])
                returncode, _stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(
                    stderr,
                    f"{broken}: result must be a JSON object with string 'seat' and boolean 'ok'\n",
                )

    # A44: a `*.json` entry or the briefs file that exists but is not a regular
    # file (a FIFO) is refused before it is opened; the ledger is never opened.

    def test_a_fifo_result_entry_is_a_malformed_record_naming_the_entry(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        fifo = self.run_dir / "g9" / "zz-fifo.json"
        os.mkfifo(fifo)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{fifo}: not a regular file\n")

    def test_a_fifo_result_entry_is_refused_before_any_entry_is_opened(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "00-broken.json").write_text("not JSON", encoding="utf-8")
        fifo = self.run_dir / "g9" / "zz-fifo.json"
        os.mkfifo(fifo)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{fifo}: not a regular file\n")

    def test_a_fifo_reached_through_a_symlink_inside_the_dispatch_dir_is_refused_too(self) -> None:
        # Rewritten for A50: the FIFO sits inside the dispatch directory (under a
        # name that is not itself a `*.json` entry), where the symlink may resolve.
        self.write_results("g9", *((seat, True) for seat in SEATS))
        fifo = self.run_dir / "g9" / "shared.fifo"
        os.mkfifo(fifo)
        link = self.run_dir / "g9" / "zz-link.json"
        link.symlink_to(fifo)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{link}: not a regular file\n")

    def test_the_containment_refusal_runs_before_the_regular_file_check(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        os.mkfifo(self.run_dir / "g9" / "00-fifo.json")
        target = self.write_outside("attacker.json", json.dumps({"seat": "attacker#0", "ok": True}))
        (self.run_dir / "g9" / "zz-escape.json").symlink_to(target)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9/zz-escape.json\n",
        )

    def test_a_fifo_briefs_file_is_a_malformed_record_before_it_is_hashed(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        fifo = self.run_dir / "g9" / "briefs.json"
        os.mkfifo(fifo)
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": "0" * 64}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{fifo}: not a regular file\n")

    def test_a_fifo_briefs_file_outside_its_dispatch_dir_is_refused_too(self) -> None:
        dirs = self.all_seats_landed()
        fifo = self.run_dir / "briefs-g1.json"
        os.mkfifo(fifo)
        self.write_record(
            dispatch_dirs=dirs,
            commit=COMMIT,
            briefs={"g1": {"path": "briefs-g1.json", "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{fifo}: not a regular file\n")

    def test_a_fifo_named_ledger_json_changes_nothing(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        ledger = self.run_dir / "g9" / "ledger.json"
        ledger.unlink()
        os.mkfifo(ledger)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_fifo_with_another_suffix_in_the_dispatch_dir_is_not_read(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        os.mkfifo(self.run_dir / "g9" / "notes.fifo")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_the_a36_entries_keep_their_could_not_read_json_message(self) -> None:
        for name, make in (
            ("zz-dangling.json", lambda p: p.symlink_to(p.parent / "nowhere.json")),
            ("zz-loop.json", lambda p: p.symlink_to(p)),
            ("zz-dir.json", lambda p: p.mkdir()),
        ):
            with self.subTest(entry=name):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                entry = self.run_dir / "g9" / name
                make(entry)
                self.write_record(generation="g9", dispatch_dirs=["g9"])
                returncode, _stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertTrue(stderr.startswith(f"{entry}: could not read JSON: "), stderr)
                self.assertNotIn("not a regular file", stderr)
                if entry.is_dir():
                    entry.rmdir()
                else:
                    entry.unlink()

    def test_a_directory_named_as_the_briefs_file_is_still_a_digest_mismatch(self) -> None:
        dirs = self.all_seats_landed()
        (self.run_dir / "briefs-g1.json").mkdir()
        self.write_record(
            dispatch_dirs=dirs,
            commit=None,
            briefs={"g1": {"path": "briefs-g1.json", "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest mismatch: g1\n")

    # A45: the briefs file must parse as a JSON list once its digest matches, so
    # a record cannot name a seat result as a directory's briefs file to skip it.

    def write_briefs_file(self, dispatch_dir: str, name: str, text: str) -> tuple[Path, str]:
        path = self.run_dir / dispatch_dir / name
        path.write_text(text, encoding="utf-8")
        return path, hashlib.sha256(text.encode("utf-8")).hexdigest()

    def test_a_corrupt_result_named_as_the_briefs_file_is_not_a_json_list(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        bad, digest = self.write_briefs_file(
            "g9", "zz-bad.json", '{"seat": "attacker#1", "ok": false, "ok": true}\n'
        )
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/zz-bad.json", "sha256": digest}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{bad}: briefs file is not a JSON list\n")

    def test_a_seat_result_named_as_the_briefs_file_is_not_a_json_list(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        bad, digest = self.write_briefs_file("g9", "zz-bad.json", '{"seat": "attacker#1", "ok": true}\n')
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/zz-bad.json", "sha256": digest}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{bad}: briefs file is not a JSON list\n")

    def test_a_briefs_file_that_is_not_a_list_is_refused_whatever_it_holds(self) -> None:
        for label, text in (
            ("object", '{"seat": "attacker", "brief": "x"}\n'),
            ("string", '"briefs"\n'),
            ("number", "7\n"),
            ("null", "null\n"),
            ("true", "true\n"),
        ):
            with self.subTest(case=label):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                brief_file, digest = self.write_briefs_file("g9", "briefs.json", text)
                self.write_record(
                    generation="g9",
                    dispatch_dirs=["g9"],
                    briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
                )
                returncode, _stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stderr, f"{brief_file}: briefs file is not a JSON list\n")

    def test_a_list_briefs_file_with_a_matching_digest_passes(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        _brief_file, digest = self.write_briefs_file(
            "g9", "briefs.json", '[{"seat": "attacker", "brief": "x"}]\n'
        )
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_an_empty_list_briefs_file_passes(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        _brief_file, digest = self.write_briefs_file("g9", "briefs.json", "[]\n")
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            commit=COMMIT,
            briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_digest_mismatch_stays_exit_one_and_the_list_check_does_not_run(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        self.write_briefs_file("g9", "briefs.json", '{"seat": "attacker", "brief": "x"}\n')
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest mismatch: g9\n")

    def test_a_non_list_briefs_file_outside_its_dispatch_dir_is_refused_too(self) -> None:
        dirs = self.all_seats_landed()
        name, digest = self.write_brief("g1", '{"dir": "g1"}')
        self.write_record(
            dispatch_dirs=dirs, commit=COMMIT, briefs={"g1": {"path": name, "sha256": digest}}
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{self.run_dir / name}: briefs file is not a JSON list\n")

    def test_a_briefs_entry_for_a_name_outside_dispatch_dirs_is_list_checked_too(self) -> None:
        dirs = self.all_seats_landed()
        name, digest = self.write_brief("other", "{}")
        self.write_record(
            dispatch_dirs=dirs, commit=None, briefs={"other": {"path": name, "sha256": digest}}
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{self.run_dir / name}: briefs file is not a JSON list\n")

    def test_a_briefs_json_the_record_does_not_name_is_read_as_a_result_as_before(self) -> None:
        # The list rule reaches only the file the record's `briefs` names; a record
        # without that key (as the real run's records are) leaves every `*.json`
        # entry a result, `briefs.json` included.
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "briefs.json").write_text('{"not": "a list"}', encoding="utf-8")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9' / 'briefs.json'}: result must be a JSON object with "
            "string 'seat' and boolean 'ok'\n",
        )

    # A57: a briefs file is the seats skill's dispatch input, a JSON list whose
    # objects hold `seat` and `brief` (Targets (b) as P-i ruled it); a list
    # holding anything else is a malformed record once its digest matches.

    NOT_BRIEFS_MESSAGE = "briefs file is not a list of objects holding seat and brief"

    def test_a_briefs_list_whose_elements_are_not_briefs_is_a_malformed_record(self) -> None:
        for text in (
            "[42]\n",
            "[{}]\n",
            '[{"seat": "attacker"}]\n',
            '[{"brief": "x"}]\n',
            '[{"x": 1}]\n',
            '[{"seat": 1, "brief": "x"}]\n',
            '[{"seat": "attacker", "brief": 1}]\n',
            '[{"seat": "attacker", "brief": "x"}, {"seat": "refuter"}]\n',
            '[[]]\n',
            "[null]\n",
        ):
            with self.subTest(text=text.strip()):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                brief_file, digest = self.write_briefs_file("g9", "briefs.json", text)
                self.write_record(
                    generation="g9",
                    dispatch_dirs=["g9"],
                    briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
                )
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"{brief_file}: {self.NOT_BRIEFS_MESSAGE}\n")

    def test_a_briefs_list_of_objects_holding_seat_and_brief_passes(self) -> None:
        for text in (
            '[{"seat": "attacker", "brief": "x"}]\n',
            '[{"seat": "attacker", "brief": "x", "runtime": "codex"}]\n',
            '[{"seat": "attacker", "brief": "x"}, {"seat": "refuter", "brief": "y", "n": 2}]\n',
        ):
            with self.subTest(text=text.strip()):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                _brief_file, digest = self.write_briefs_file("g9", "briefs.json", text)
                self.write_record(
                    generation="g9",
                    dispatch_dirs=["g9"],
                    commit=COMMIT,
                    briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
                )
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_the_briefs_shape_is_judged_only_once_the_digest_matches(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        self.write_briefs_file("g9", "briefs.json", "[42]\n")
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest mismatch: g9\n")

    def test_a_non_list_briefs_file_keeps_the_json_list_message(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        brief_file, digest = self.write_briefs_file("g9", "briefs.json", "42\n")
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{brief_file}: briefs file is not a JSON list\n")

    def test_a_repeated_key_in_a_misshapen_brief_is_named_before_the_shape(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        brief_file, digest = self.write_briefs_file("g9", "briefs.json", '[{"a": 1, "a": 2}]\n')
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{brief_file}: duplicate key: a\n")

    def test_a_misshapen_briefs_list_outside_its_dispatch_dir_is_refused_too(self) -> None:
        dirs = self.all_seats_landed()
        name, digest = self.write_brief("g1", '[{"brief": "x"}]')
        self.write_record(
            dispatch_dirs=dirs, commit=COMMIT, briefs={"g1": {"path": name, "sha256": digest}}
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{self.run_dir / name}: {self.NOT_BRIEFS_MESSAGE}\n")

    def test_a_misshapen_briefs_list_for_a_name_outside_dispatch_dirs_is_refused_too(self) -> None:
        dirs = self.all_seats_landed()
        name, digest = self.write_brief("other", "[{}]")
        self.write_record(
            dispatch_dirs=dirs, commit=None, briefs={"other": {"path": name, "sha256": digest}}
        )
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{self.run_dir / name}: {self.NOT_BRIEFS_MESSAGE}\n")

    def test_is_brief_wants_string_seat_and_brief_and_allows_more_keys(self) -> None:
        self.assertTrue(checker._is_brief({"seat": "attacker", "brief": "x"}))
        self.assertTrue(checker._is_brief({"seat": "attacker", "brief": "", "runtime": "codex"}))
        self.assertFalse(checker._is_brief({"seat": "attacker"}))
        self.assertFalse(checker._is_brief({"brief": "x"}))
        self.assertFalse(checker._is_brief({"seat": None, "brief": "x"}))
        self.assertFalse(checker._is_brief({"seat": "attacker", "brief": ["x"]}))
        self.assertFalse(checker._is_brief(["seat", "brief"]))
        self.assertFalse(checker._is_brief(42))

    # A48: the record file itself, once symlinks are followed, must be a regular
    # file or a directory; a FIFO there is refused before it is opened.

    def test_a_fifo_record_is_a_malformed_record_before_it_is_opened(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        record = self.run_dir / "g9.record.json"
        os.mkfifo(record)
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{record}: not a regular file\n")

    def test_a_fifo_record_reached_through_a_symlink_inside_the_run_dir_is_refused_too(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "records").mkdir()
        os.mkfifo(self.run_dir / "records" / "g9.fifo")
        record = self.run_dir / "g9.record.json"
        record.symlink_to(self.run_dir / "records" / "g9.fifo")
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{record}: not a regular file\n")

    def test_the_record_containment_refusal_runs_before_the_regular_file_check(self) -> None:
        outside = Path(self.write_outside("present.json", "{}").parent)
        os.mkfifo(outside / "g9.fifo")
        record = self.run_dir / "g9.record.json"
        record.symlink_to(outside / "g9.fifo")
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{record}: path escapes the run directory: g9.record.json\n")

    def test_the_gen_check_runs_before_the_record_regular_file_check(self) -> None:
        os.mkfifo(self.run_dir / "g9.record.json")
        returncode, _stdout, stderr = self.run_main("g9/")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, "generation name is not a simple name: g9/\n")

    def test_a_directory_at_the_record_path_is_still_could_not_read_json(self) -> None:
        record = self.run_dir / "g9.record.json"
        record.mkdir()
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertTrue(stderr.startswith(f"{record}: could not read JSON: "), stderr)
        self.assertNotIn("not a regular file", stderr)

    def test_a_regular_record_file_is_read_as_before(self) -> None:
        self.write_record(dispatch_dirs=self.all_seats_landed())
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A49: a list briefs file that repeats a key inside one of its objects is
    # malformed once its digest matches, naming the key (the sealed check's shape).

    def test_a_list_briefs_file_repeating_seat_is_a_malformed_record_naming_the_key(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        brief_file, digest = self.write_briefs_file(
            "g9", "briefs.json", '[{"seat": "attacker", "seat": "x", "brief": "y"}]\n'
        )
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{brief_file}: duplicate key: seat\n")

    def test_a_repeated_key_deeper_in_the_briefs_list_is_refused_too(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        brief_file, digest = self.write_briefs_file(
            "g9",
            "briefs.json",
            '[{"seat": "attacker", "brief": "y"}, {"seat": "x", "brief": "z", "extra": {"a": 1, "a": 2}}]\n',
        )
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{brief_file}: duplicate key: a\n")

    def test_a_list_briefs_file_without_a_repeated_key_passes(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        _brief_file, digest = self.write_briefs_file(
            "g9", "briefs.json", '[{"seat": "attacker", "brief": "y"}, {"seat": "x", "brief": "z"}]\n'
        )
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            briefs={"g9": {"path": "g9/briefs.json", "sha256": digest}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A50: a `*.json` result entry that is a symlink must resolve inside its own
    # dispatch directory.  One resolving elsewhere inside RUN_DIR (another
    # dispatch directory, or RUN_DIR's root) is a malformed record; A9's message
    # and the RUN_DIR check come first for a target outside RUN_DIR.

    def test_a_result_symlinked_into_another_generations_dispatch_dir_is_a_malformed_record(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS))
        self.write_results("g9", *((seat, True) for seat in SEATS))
        link = self.run_dir / "g9" / "02-attacker.json"
        link.unlink()
        link.symlink_to(Path("..") / "g1" / "02-attacker.json")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the dispatch directory: g9/02-attacker.json\n",
        )

    def test_a_result_symlinked_to_a_file_at_the_run_dir_root_is_a_malformed_record(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        shared = self.run_dir / "shared-attacker.json"
        shared.write_text(json.dumps({"seat": "attacker#0", "ok": True}), encoding="utf-8")
        link = self.run_dir / "g9" / "02-attacker.json"
        link.unlink()
        link.symlink_to(shared)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the dispatch directory: g9/02-attacker.json\n",
        )

    def test_a_result_symlinked_inside_its_own_dispatch_dir_is_read(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        real = self.run_dir / "g9" / "attacker-real.json"
        real.write_text(json.dumps({"seat": "attacker#0", "ok": True}), encoding="utf-8")
        link = self.run_dir / "g9" / "02-attacker.json"
        link.unlink()
        link.symlink_to(real)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_relative_symlink_inside_its_own_dispatch_dir_is_read(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "sub").mkdir()
        (self.run_dir / "g9" / "sub" / "attacker.json").write_text(
            json.dumps({"seat": "attacker#0", "ok": True}), encoding="utf-8"
        )
        link = self.run_dir / "g9" / "02-attacker.json"
        link.unlink()
        link.symlink_to(Path("sub") / "attacker.json")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_result_symlinked_into_a_sibling_dispatch_dir_of_the_same_record_is_refused(self) -> None:
        # Both directories belong to the record, yet a result may not come from the other.
        dirs = self.all_seats_landed()
        (self.run_dir / "g1-ext" / "99-attacker.json").symlink_to(self.run_dir / "g1" / "02-attacker.json")
        self.write_record(dispatch_dirs=dirs)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the dispatch directory: g1-ext/99-attacker.json\n",
        )

    def test_a_target_outside_the_run_dir_keeps_the_run_directory_message(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        target = self.write_outside("attacker.json", json.dumps({"seat": "attacker#0", "ok": True}))
        link = self.run_dir / "g9" / "02-attacker.json"
        link.unlink()
        link.symlink_to(target)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9/02-attacker.json\n",
        )

    def test_the_dispatch_dir_refusal_runs_before_any_entry_is_parsed(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "00-broken.json").write_text("not JSON", encoding="utf-8")
        shared = self.run_dir / "shared-attacker.json"
        shared.write_text(json.dumps({"seat": "attacker#0", "ok": True}), encoding="utf-8")
        (self.run_dir / "g9" / "zz-shared.json").symlink_to(shared)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the dispatch directory: g9/zz-shared.json\n",
        )
        self.assertNotIn("00-broken.json", stderr)

    def test_a_nested_dispatch_dir_names_the_record_spelling_in_the_dispatch_dir_message(self) -> None:
        self.write_results("gens/g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "gens" / "other.json").write_text(
            json.dumps({"seat": "coldread#0", "ok": True}), encoding="utf-8"
        )
        (self.run_dir / "gens" / "g1" / "50-x.json").symlink_to(self.run_dir / "gens" / "other.json")
        self.write_record(dispatch_dirs=["gens/g1"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g1.record.json'}: path escapes the dispatch directory: gens/g1/50-x.json\n",
        )

    def test_a_dangling_symlink_pointing_at_the_run_dir_root_is_a_dispatch_dir_refusal(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "zz-dangling.json").symlink_to(self.run_dir / "nowhere.json")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the dispatch directory: g9/zz-dangling.json\n",
        )

    def test_a_symlink_to_the_dispatch_dir_itself_is_a_dispatch_dir_refusal(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "zz-self.json").symlink_to(self.run_dir / "g9")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: path escapes the dispatch directory: g9/zz-self.json\n",
        )

    def test_the_briefs_file_may_still_sit_at_the_run_dir_root_or_be_symlinked_inside_run_dir(self) -> None:
        # The briefs file's containment rule (A17, A31: inside RUN_DIR) is unchanged.
        self.write_results("g9", *((seat, True) for seat in SEATS))
        shared = self.run_dir / "shared-briefs.json"
        shared.write_text("[]\n", encoding="utf-8")
        (self.run_dir / "g9" / "briefs.json").symlink_to(shared)
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            commit=COMMIT,
            briefs={"g9": {"path": "g9/briefs.json", "sha256": hashlib.sha256(b"[]\n").hexdigest()}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        (self.run_dir / "g9" / "briefs.json").unlink()
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            commit=COMMIT,
            briefs={"g9": {"path": "shared-briefs.json", "sha256": hashlib.sha256(b"[]\n").hexdigest()}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_the_record_symlink_rule_is_unchanged_by_the_dispatch_dir_rule(self) -> None:
        # A20: the record may still resolve anywhere inside RUN_DIR.
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "records").mkdir()
        (self.run_dir / "records" / "g9.record.json").write_text(
            json.dumps({"generation": "g9", "commit": None, "dispatch_dirs": ["g9"], "holes": []}),
            encoding="utf-8",
        )
        (self.run_dir / "g9.record.json").symlink_to(self.run_dir / "records" / "g9.record.json")
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A52: `NaN`, `Infinity` and `-Infinity` are not JSON (RFC 8259); a result,
    # the record or the briefs file holding one cannot be read.

    def test_a_result_holding_a_non_json_constant_is_could_not_read_json_naming_it(self) -> None:
        for name, constant in (
            ("00-coldread.json", "NaN"),
            ("01-assumption.json", "Infinity"),
            ("03-citation.json", "-Infinity"),
        ):
            with self.subTest(constant=constant):
                self.write_results("g9", *((seat, True) for seat in SEATS))
                entry = self.run_dir / "g9" / name
                entry.write_text(
                    '{"seat": "%s#0", "ok": true, "payload": %s}\n' % (name[3:-5], constant),
                    encoding="utf-8",
                )
                self.write_record(generation="g9", dispatch_dirs=["g9"])
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertTrue(stderr.startswith(f"{entry}: could not read JSON: "), stderr)
                self.assertEqual(stderr.count("\n"), 1)

    def test_a_record_holding_nan_beside_the_required_keys_is_could_not_read_json(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        record = self.run_dir / "g9.record.json"
        record.write_text(
            '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [], '
            '"briefs": {}, "cost": NaN}\n',
            encoding="utf-8",
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith(f"{record}: could not read JSON: "), stderr)

    def test_a_briefs_file_holding_nan_is_could_not_read_json_once_its_digest_matches(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        name, digest = self.write_brief("g9", '[{"seat": "attacker", "cost": NaN}]\n')
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            commit=COMMIT,
            briefs={"g9": {"path": name, "sha256": digest}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertTrue(stderr.startswith(f"{self.run_dir / name}: could not read JSON: "), stderr)

    def test_a_briefs_file_holding_nan_with_a_stale_digest_is_still_a_mismatch(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        name, _digest = self.write_brief("g9", '[{"cost": NaN}]\n')
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            commit=COMMIT,
            briefs={"g9": {"path": name, "sha256": "0" * 64}},
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "brief digest mismatch: g9\n")

    def test_a_good_run_directory_is_unchanged_by_the_constant_rule(self) -> None:
        self.write_record(dispatch_dirs=self.all_seats_landed())
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_the_json_literals_true_false_and_null_are_still_read(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "00-coldread.json").write_text(
            '{"seat": "coldread#0", "ok": true, "retry": false, "error": null, "cost": 1.5e3}\n',
            encoding="utf-8",
        )
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A53: a dispatch directory `RUN_DIR/<name>` that is itself a symlink is a
    # malformed record, judged with lstat before any dispatch directory is
    # listed; RUN_DIR itself may be reached through a symlink.  A59 extends the
    # judging to every component of the recorded name (its tests follow).

    def test_a_dispatch_dir_symlinked_to_another_generations_is_a_malformed_record(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9").symlink_to(self.run_dir / "g1")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr, f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9\n"
        )

    def test_a_dispatch_dir_symlinked_with_a_relative_target_is_refused_too(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9").symlink_to(Path("g1"))
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr, f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9\n"
        )

    def test_the_same_record_passes_once_the_symlink_is_replaced_by_the_real_directory(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9").symlink_to(self.run_dir / "g1")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, _stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        (self.run_dir / "g9").unlink()
        self.write_results("g9", *((seat, True) for seat in SEATS))
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_the_dispatch_dir_symlink_is_refused_before_any_entry_is_opened(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "g1" / "00-broken.json").write_text("not JSON", encoding="utf-8")
        os.mkfifo(self.run_dir / "g1" / "zz-fifo.json")
        (self.run_dir / "g9").symlink_to(self.run_dir / "g1")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr, f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9\n"
        )

    def test_every_named_dispatch_dir_is_judged_before_any_is_listed(self) -> None:
        # The first dispatch dir is real but holds an unreadable entry; the
        # second is a symlink.  The symlink is named, so no entry was opened.
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "00-broken.json").write_text("not JSON", encoding="utf-8")
        (self.run_dir / "g9-ext").symlink_to(self.run_dir / "g9")
        self.write_record(generation="g9", dispatch_dirs=["g9", "g9-ext"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr, f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9-ext\n"
        )

    def test_a_symlinked_dispatch_dir_escaping_the_run_dir_keeps_the_containment_message(self) -> None:
        outside = self.write_outside("attacker.json", "{}").parent
        (self.run_dir / "g9").symlink_to(outside)
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr, f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9\n"
        )

    def test_a_nested_dispatch_dir_whose_last_component_is_a_symlink_names_the_record_spelling(self) -> None:
        self.write_results("gens/g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "gens" / "g9").symlink_to(self.run_dir / "gens" / "g1")
        self.write_record(generation="g9", dispatch_dirs=["gens/g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: gens/g9\n",
        )

    def test_a_dispatch_dir_under_a_symlinked_parent_is_a_malformed_record(self) -> None:
        # Until A59 only the last component was judged and `gens` could be a
        # symlink; now every component of the recorded name is.
        self.write_results("real/g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "gens").symlink_to(self.run_dir / "real")
        self.write_record(generation="g9", dispatch_dirs=["gens/g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: gens/g9 (gens)\n",
        )

    def test_a_run_dir_reached_through_a_symlink_is_read(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        with tempfile.TemporaryDirectory() as other:
            link = Path(other) / "run"
            link.symlink_to(self.run_dir)
            returncode, _stdout, stderr = self.run_main("g9", run_dir=link)
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_an_absent_or_non_directory_dispatch_dir_keeps_its_message(self) -> None:
        dirs = self.all_seats_landed()
        (self.run_dir / "g1-file").write_text("", encoding="utf-8")
        for extra in ("g1-gone", "g1-file"):
            with self.subTest(dispatch_dir=extra):
                self.write_record(dispatch_dirs=dirs + [extra])
                returncode, _stdout, stderr = self.run_main()
                self.assertEqual(returncode, 2)
                self.assertTrue(
                    stderr.startswith(f"{self.run_dir / extra}: could not read directory: "), stderr
                )
                self.assertNotIn("is a symlink", stderr)

    # A59: every component of a nested dispatch directory name under RUN_DIR is
    # judged with lstat (`RUN_DIR/g9`, then `RUN_DIR/g9/dispatch`), so a
    # symlinked parent cannot make the record describe one directory while the
    # checker reads another.  The message names the directory as recorded and
    # the linked component in parentheses when it is not the whole name.

    def test_a_nested_dispatch_dir_under_a_symlinked_parent_is_a_malformed_record(self) -> None:
        self.write_results("g1/dispatch", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9").symlink_to(self.run_dir / "g1")
        self.write_record(generation="g9", dispatch_dirs=["g9/dispatch"])
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9/dispatch (g9)\n",
        )

    def test_the_same_nested_record_passes_once_the_parent_is_a_real_directory(self) -> None:
        self.write_results("g1/dispatch", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9").symlink_to(self.run_dir / "g1")
        self.write_record(generation="g9", dispatch_dirs=["g9/dispatch"])
        returncode, _stdout, _stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        (self.run_dir / "g9").unlink()
        self.write_results("g9/dispatch", *((seat, True) for seat in SEATS))
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_symlinked_parent_with_a_relative_target_is_refused_too(self) -> None:
        self.write_results("g1/dispatch", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9").symlink_to(Path("g1"))
        self.write_record(generation="g9", dispatch_dirs=["g9/dispatch"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9/dispatch (g9)\n",
        )

    def test_a_symlinked_middle_component_is_named_in_parentheses(self) -> None:
        self.write_results("real/x/g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "a").mkdir()
        (self.run_dir / "a" / "b").symlink_to(self.run_dir / "real" / "x")
        self.write_record(generation="g9", dispatch_dirs=["a/b/g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: a/b/g9 (a/b)\n",
        )

    def test_the_first_linked_component_is_the_one_named(self) -> None:
        # Both `g9` and the `dispatch` it reaches are symlinks; the outermost is named.
        self.write_results("g1/real", *((seat, True) for seat in SEATS))
        (self.run_dir / "g1" / "dispatch").symlink_to(self.run_dir / "g1" / "real")
        (self.run_dir / "g9").symlink_to(self.run_dir / "g1")
        self.write_record(generation="g9", dispatch_dirs=["g9/dispatch"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9/dispatch (g9)\n",
        )

    def test_a_single_component_name_keeps_the_a53_message_without_parentheses(self) -> None:
        self.write_results("g1", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9").symlink_to(self.run_dir / "g1")
        self.write_record(generation="g9", dispatch_dirs=["g9"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr, f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9\n"
        )

    def test_the_symlinked_parent_is_refused_before_any_entry_is_opened(self) -> None:
        self.write_results("g1/dispatch", *((seat, True) for seat in SEATS))
        (self.run_dir / "g1" / "dispatch" / "00-broken.json").write_text("not JSON", encoding="utf-8")
        os.mkfifo(self.run_dir / "g1" / "dispatch" / "zz-fifo.json")
        (self.run_dir / "g9").symlink_to(self.run_dir / "g1")
        self.write_record(generation="g9", dispatch_dirs=["g9/dispatch"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: g9/dispatch (g9)\n",
        )

    def test_every_component_of_every_dispatch_dir_is_judged_before_any_is_listed(self) -> None:
        # The first dispatch dir is real but holds an unreadable entry; the
        # second sits under a symlinked parent.  The symlink is named.
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g9" / "00-broken.json").write_text("not JSON", encoding="utf-8")
        self.write_results("real/ext", ("outside", True))
        (self.run_dir / "gens").symlink_to(self.run_dir / "real")
        self.write_record(generation="g9", dispatch_dirs=["g9", "gens/ext"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr,
            f"{self.run_dir / 'g9.record.json'}: dispatch directory is a symlink: gens/ext (gens)\n",
        )

    def test_a_run_dir_reached_through_a_symlink_with_a_nested_dispatch_dir_is_read(self) -> None:
        # Only the components inside the recorded name are judged; RUN_DIR is not one.
        self.write_results("gens/g9", *((seat, True) for seat in SEATS))
        self.write_record(generation="g9", dispatch_dirs=["gens/g9"])
        with tempfile.TemporaryDirectory() as other:
            link = Path(other) / "run"
            link.symlink_to(self.run_dir)
            returncode, _stdout, stderr = self.run_main("g9", run_dir=link)
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_an_absent_parent_component_keeps_the_could_not_read_directory_message(self) -> None:
        dirs = self.all_seats_landed()
        self.write_record(dispatch_dirs=dirs + ["gone/g1"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertTrue(
            stderr.startswith(f"{self.run_dir / 'gone' / 'g1'}: could not read directory: "), stderr
        )
        self.assertNotIn("is a symlink", stderr)

    def test_a_symlinked_parent_escaping_the_run_dir_keeps_the_containment_message(self) -> None:
        outside = self.write_outside("attacker.json", "{}").parent
        (outside / "dispatch").mkdir()
        (self.run_dir / "g9").symlink_to(outside)
        self.write_record(generation="g9", dispatch_dirs=["g9/dispatch"])
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr, f"{self.run_dir / 'g9.record.json'}: path escapes the run directory: g9/dispatch\n"
        )

    def test_refuse_symlinked_dispatch_dir_judges_each_component_in_turn(self) -> None:
        (self.run_dir / "real" / "x").mkdir(parents=True)
        (self.run_dir / "a").mkdir()
        (self.run_dir / "a" / "b").symlink_to(self.run_dir / "real")
        checker.refuse_symlinked_dispatch_dir(self.run_dir, "real/x", Path("r"))
        checker.refuse_symlinked_dispatch_dir(self.run_dir, "a", Path("r"))
        checker.refuse_symlinked_dispatch_dir(self.run_dir, "absent/x", Path("r"))
        with self.assertRaises(checker.RecordError) as caught:
            checker.refuse_symlinked_dispatch_dir(self.run_dir, "a/b/x", Path("r"))
        self.assertEqual(str(caught.exception), "r: dispatch directory is a symlink: a/b/x (a/b)")
        with self.assertRaises(checker.RecordError) as caught:
            checker.refuse_symlinked_dispatch_dir(self.run_dir, "a/b", Path("r"))
        self.assertEqual(str(caught.exception), "r: dispatch directory is a symlink: a/b")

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

    # A64: a record of the wrong shape is malformed (exit 2) with the message
    # `load_record` emits for it; no case before this pinned those messages.

    def write_record_text(self, text: str, generation: str = "g9") -> Path:
        path = self.run_dir / f"{generation}.record.json"
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_record_that_is_not_a_json_object_is_malformed(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        for text in ("[]\n", "null\n", '"g9"\n', "7\n"):
            with self.subTest(text=text.strip()):
                record = self.write_record_text(text)
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"{record}: record is not a JSON object\n")

    def test_a_record_missing_a_key_is_malformed_naming_the_key(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        full = {"generation": "g9", "commit": None, "dispatch_dirs": ["g9"], "holes": []}
        for key in full:
            with self.subTest(key=key):
                record = self.write_record_text(
                    json.dumps({name: value for name, value in full.items() if name != key}) + "\n"
                )
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"{record}: record is missing key {key!r}\n")

    def test_a_commit_neither_string_nor_null_is_malformed(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        for commit in (5, True, ["x"], {}):
            with self.subTest(commit=commit):
                record = self.write_record_text(
                    '{"generation": "g9", "commit": ' + json.dumps(commit)
                    + ', "dispatch_dirs": ["g9"], "holes": []}\n'
                )
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"{record}: key 'commit' must be a string or null\n")

    def test_dispatch_dirs_or_holes_not_a_list_of_strings_is_malformed(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        for key, value in (
            ("dispatch_dirs", '"g9"'),
            ("dispatch_dirs", "[1]"),
            ("dispatch_dirs", '["g9", null]'),
            ("dispatch_dirs", "{}"),
            ("holes", "[1]"),
            ("holes", '"attacker"'),
            ("holes", '["attacker", 2]'),
        ):
            with self.subTest(key=key, value=value):
                fields = {"generation": '"g9"', "commit": "null", "dispatch_dirs": '["g9"]', "holes": "[]"}
                fields[key] = value
                record = self.write_record_text(
                    "{" + ", ".join(f'"{name}": {text}' for name, text in fields.items()) + "}\n"
                )
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"{record}: key {key!r} must be a list of strings\n")

    def test_briefs_that_is_not_an_object_is_malformed(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        for briefs in ("[]", '"g9/briefs.json"', "7"):
            with self.subTest(briefs=briefs):
                record = self.write_record_text(
                    '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [], '
                    '"briefs": ' + briefs + "}\n"
                )
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"{record}: key 'briefs' must be an object\n")

    def test_a_briefs_entry_without_string_path_and_sha256_is_malformed(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        for entry in (
            '{"path": "g9/briefs.json"}',
            '{"sha256": "' + "0" * 64 + '"}',
            '{"path": "g9/briefs.json", "sha256": 0}',
            '{"path": 1, "sha256": "' + "0" * 64 + '"}',
            '"g9/briefs.json"',
            "[]",
            "null",
        ):
            with self.subTest(entry=entry):
                record = self.write_record_text(
                    '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [], '
                    '"briefs": {"g9": ' + entry + "}}\n"
                )
                returncode, stdout, stderr = self.run_main("g9")
                self.assertEqual(returncode, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(
                    stderr,
                    f"{record}: briefs['g9'] must be an object with string 'path' and 'sha256'\n",
                )

    def test_a_null_briefs_key_is_read_as_no_briefs(self) -> None:
        # `briefs: null` is the absent key: with a null commit nothing is checked.
        self.write_results("g9", *((seat, True) for seat in SEATS))
        self.write_record_text(
            '{"generation": "g9", "commit": null, "dispatch_dirs": ["g9"], "holes": [], "briefs": null}\n'
        )
        returncode, _stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A65: a briefs entry keyed on a name outside `dispatch_dirs` is checked too
    # (Targets (b): every brief digest the record carries), a stale one failing
    # and a matching one passing.

    def test_a_stale_digest_keyed_on_a_name_outside_dispatch_dirs_is_a_mismatch(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g1").mkdir()
        (self.run_dir / "g1" / "briefs.json").write_text(
            '[{"seat": "attacker", "brief": "x"}]\n', encoding="utf-8"
        )
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            commit=None,
            briefs={"g1": {"path": "g1/briefs.json", "sha256": "0" * 64}},
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "brief digest mismatch: g1\n")

    def test_a_matching_digest_keyed_on_a_name_outside_dispatch_dirs_passes(self) -> None:
        self.write_results("g9", *((seat, True) for seat in SEATS))
        (self.run_dir / "g1").mkdir()
        text = '[{"seat": "attacker", "brief": "x"}]\n'
        (self.run_dir / "g1" / "briefs.json").write_text(text, encoding="utf-8")
        self.write_record(
            generation="g9",
            dispatch_dirs=["g9"],
            commit=None,
            briefs={
                "g1": {
                    "path": "g1/briefs.json",
                    "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                }
            },
        )
        returncode, stdout, stderr = self.run_main("g9")
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_stale_digest_outside_dispatch_dirs_is_named_beside_matching_ones_with_a_commit(self) -> None:
        dirs = self.all_seats_landed()
        briefs = self.briefs_for(*dirs)
        name, digest = self.write_brief("other", '[{"seat": "attacker", "brief": "x"}]')
        briefs["other"] = {"path": name, "sha256": "0" * 64}
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=briefs)
        returncode, stdout, stderr = self.run_main()
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "brief digest mismatch: other\n")
        briefs["other"]["sha256"] = digest
        self.write_record(dispatch_dirs=dirs, commit=COMMIT, briefs=briefs)
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_seat_name_is_the_part_before_the_hash(self) -> None:
        self.assertEqual(checker.seat_name("attacker#2"), "attacker")
        self.assertEqual(checker.seat_name("outside#0"), "outside")
        self.assertEqual(checker.seat_name("refuter"), "refuter")

    def test_seat_tuple_is_the_seven_seats_in_order(self) -> None:
        self.assertEqual(checker.SEATS, SEATS)


if __name__ == "__main__":
    unittest.main()

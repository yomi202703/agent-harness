"""Tests for the grill generation check: the record of the rewritten seats skill.

Every fixture is synthetic, built in a temporary directory from the shapes the
seats skill's ``dispatch.py`` writes: a destination with ``header.json``,
``gates.json`` and ``ledger.jsonl`` (one canonical JSON row per line, each
row's ``header`` the digest of the header object), a run file ``plan.validate``
accepts, and the record ``RUN_DIR/GEN.record.json``.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_generation as checker


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_generation.py"
OID = "3f9c2a7e5b1d8046c3e2f7a9b4d6e8c1a5f3b7d9"
OTHER = "a" * 40
SEATS = ("s-a", "s-b", "v-c")
RUN = {
    "kind": "normal",
    "seats": [
        {"seat": "s-a", "locus": "subject", "mode": "exploratory", "phase": "pre-fix",
         "class": "rules-contradict", "scope": ["scripts/"], "budget_s": 600},
        {"seat": "s-b", "locus": "subject", "mode": "mutation-gap", "phase": "pre-fix",
         "scope": ["scripts/"], "budget_s": 600},
        {"seat": "v-c", "locus": "verifier", "mode": "exploratory", "phase": "pre-fix",
         "class": "validator-hook-split", "scope": ["tests/"], "budget_s": 600},
    ],
}
TAGS = {seat["seat"]: seat for seat in RUN["seats"]}


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def digest(obj: object) -> str:
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def header(object_id: str = OID, version: str = "header-v1") -> dict[str, object]:
    return {
        "header": version,
        "ts": "2026-10-06T04:00:00Z",
        "repo": "/repo",
        "object_id": object_id,
        "run_kind": "normal",
        "worker": {"runtime": "codex", "model": "gpt-5-codex", "effort": "high",
                   "version": "0.1", "launcher": "codex"},
        "boundary": {"runner_profile": "runner-v1", "probe_set": "codex-v1",
                     "runner": "pass", "worker": "pass"},
        "copy_profile": "git-v1",
        "mtime_policy": "commit-time",
        "env": {"manifest": "env-v1", "digest": "0" * 64, "toolchain": ["python3", "git"]},
        "manifest": {"version": "manifest-v1",
                     "checks": {"plan": {"self_test": "pass", "baseline": "pass"}}},
        "qualified": ["plan"],
        "red": [],
        "work_root": "/work",
    }


def row(
    seat: str,
    status: str = "admitted:new",
    hdr: dict[str, object] | None = None,
    object_id: str = OID,
    **overrides: object,
) -> dict[str, object]:
    tags = TAGS.get(seat, RUN["seats"][0])
    result: dict[str, object] = {
        "arm": "seat", "seat": seat, "locus": tags["locus"], "mode": tags["mode"],
        "phase": tags["phase"], "class": tags.get("class"), "break_id": None,
        "object_id": object_id, "runtime": "codex", "status": status,
        "header": digest(header() if hdr is None else hdr),
        "brief_digest": "1" * 64, "transcript_digest": "2" * 64, "ts": "2026-10-06T04:30:00Z",
    }
    result.update(overrides)
    return result


class CheckGenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.run_dir = Path(self.temporary.name) / "run"
        self.run_dir.mkdir()
        self.record = self.run_dir / "g1.record.json"
        self.run_file = self.run_dir / "g1" / "run.json"
        self.d1 = self.run_dir / "g1" / "d1"

    # fixtures

    def write_run_file(self, run: object = RUN, text: str | None = None) -> Path:
        self.run_file.parent.mkdir(parents=True, exist_ok=True)
        if self.run_file.is_symlink() or (self.run_file.exists() and not self.run_file.is_file()):
            self.run_file.unlink()
        self.run_file.write_text(
            json.dumps(run, indent=1) + "\n" if text is None else text, encoding="utf-8"
        )
        return self.run_file

    def write_dest(
        self,
        name: str,
        rows: list[dict[str, object]],
        hdr: dict[str, object] | None = None,
        gates_text: str = '{"oracle": {}}\n',
        lines: list[str] | None = None,
        header_text: str | None = None,
    ) -> Path:
        directory = self.run_dir / name
        if directory.is_symlink() or directory.exists():
            # a fresh directory each time: a FIFO or symlink left by an earlier
            # case must not be written through
            if directory.is_dir() and not directory.is_symlink():
                shutil.rmtree(directory)
            else:
                directory.unlink()
        directory.mkdir(parents=True)
        (directory / "header.json").write_text(
            json.dumps(header() if hdr is None else hdr, indent=1, sort_keys=True)
            if header_text is None else header_text,
            encoding="utf-8",
        )
        (directory / "gates.json").write_text(gates_text, encoding="utf-8")
        if lines is None:
            lines = [canonical(r) for r in rows]
        (directory / "ledger.jsonl").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        return directory

    def write_record(
        self,
        generation: str = "g1",
        dests: tuple[str, ...] = ("g1/d1",),
        text: str | None = None,
        **overrides: object,
    ) -> Path:
        record: dict[str, object] = {
            "generation": generation,
            "object_id": OID,
            "runtime": "codex",
            "holes": [],
        }
        if "run_file" not in overrides:
            record["run_file"] = {"path": "g1/run.json", "sha256": sha(self.run_file)}
        if "destinations" not in overrides:
            record["destinations"] = [
                {"path": d, "sha256": sha(self.run_dir / d / "header.json")} for d in dests
            ]
        record.update(overrides)
        path = self.run_dir / f"{generation}.record.json"
        if path.is_symlink() or (path.exists() and not path.is_file()):
            path.unlink()
        path.write_text(json.dumps(record, indent=1) + "\n" if text is None else text, encoding="utf-8")
        return path

    def complete(self, statuses: dict[str, str] | None = None) -> None:
        """A run file, one destination with a row per seat, and the record."""
        self.write_run_file()
        self.write_dest("g1/d1", [row(s, (statuses or {}).get(s, "admitted:new")) for s in SEATS])
        self.write_record()

    def run_main(self, generation: str = "g1") -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            returncode = checker.main([str(self.run_dir), generation])
        return returncode, stdout.getvalue(), stderr.getvalue()

    def assert_result(self, want: int, *lines: str, generation: str = "g1") -> None:
        returncode, stdout, stderr = self.run_main(generation)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "".join(line + "\n" for line in lines))
        self.assertEqual(returncode, want)

    # the generation name, before anything is read

    def test_generation_that_is_not_a_simple_name_is_refused_before_reading(self) -> None:
        for generation in ("", ".", "..", "a/b", "../g1", "g\x001"):
            with self.subTest(generation=generation):
                self.assert_result(
                    2, f"generation name is not a simple name: {generation}", generation=generation
                )

    # the record file

    def test_complete_run_exits_zero_silently(self) -> None:
        self.complete()
        self.assert_result(0)

    def test_every_non_hole_status_lands(self) -> None:
        self.complete({"s-a": "admitted:witness_of plan", "s-b": "unverified:one_sided", "v-c": "none"})
        self.assert_result(0)
        self.complete({"s-a": "malformed:stimulus", "s-b": "unverified"})
        self.assert_result(0)

    def test_absent_record_cannot_be_read(self) -> None:
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertTrue(stderr.startswith(f"{self.record}: could not read JSON: "), stderr)

    def test_record_that_is_a_fifo_is_refused_before_it_is_opened(self) -> None:
        self.complete()
        self.record.unlink()
        os.mkfifo(self.record)
        self.assert_result(2, f"{self.record}: not a regular file")

    def test_record_that_is_a_directory_is_not_a_regular_file(self) -> None:
        self.complete()
        self.record.unlink()
        self.record.mkdir()
        self.assert_result(2, f"{self.record}: not a regular file")

    def test_record_symlinked_outside_run_dir_escapes(self) -> None:
        self.complete()
        outside = Path(self.temporary.name) / "outside.record.json"
        outside.write_text(self.record.read_text())
        self.record.unlink()
        self.record.symlink_to(outside)
        self.assert_result(2, f"{self.record}: path escapes the run directory: g1.record.json")

    def test_record_symlinked_inside_run_dir_is_read(self) -> None:
        self.complete()
        inside = self.run_dir / "g1-real.record.json"
        inside.write_text(self.record.read_text())
        self.record.unlink()
        self.record.symlink_to(inside)
        self.assert_result(0)

    def test_record_that_is_not_json_cannot_be_read(self) -> None:
        self.complete()
        self.record.write_text("not json\n")
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertTrue(stderr.startswith(f"{self.record}: could not read JSON: "), stderr)

    def test_record_holding_nan_cannot_be_read(self) -> None:
        self.complete()
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                self.record.write_text('{"generation": ' + constant + "}\n")
                returncode, _stdout, stderr = self.run_main()
                self.assertEqual(returncode, 2)
                self.assertEqual(
                    stderr, f"{self.record}: could not read JSON: {constant} is not JSON\n"
                )

    def test_record_repeating_a_key_is_malformed(self) -> None:
        self.complete()
        self.record.write_text('{"generation": "g1", "generation": "g1"}\n')
        self.assert_result(2, f"{self.record}: duplicate key: generation")

    # record shape

    def test_record_that_is_not_an_object(self) -> None:
        self.complete()
        self.write_record(text="[]\n")
        self.assert_result(2, f"{self.record}: record is not a JSON object")

    def test_record_missing_a_key_names_it(self) -> None:
        for key in ("generation", "object_id", "run_file", "runtime", "destinations", "holes"):
            with self.subTest(key=key):
                self.complete()
                record = json.loads(self.record.read_text())
                del record[key]
                self.write_record(text=json.dumps(record) + "\n")
                self.assert_result(2, f"{self.record}: record is missing key {key!r}")

    def test_record_of_another_generation(self) -> None:
        self.complete()
        self.write_record(text=self.record.read_text().replace('"g1"', '"g2"', 1))
        self.assert_result(2, f"{self.record}: key 'generation' is 'g2', not 'g1'")

    def test_object_id_must_be_forty_hex_characters(self) -> None:
        for object_id in ("abc", "g" * 40, 7, None, OID + "0"):
            with self.subTest(object_id=object_id):
                self.complete()
                self.write_record(object_id=object_id)
                self.assert_result(
                    2, f"{self.record}: key 'object_id' must be a 40-character hexadecimal commit id"
                )

    def test_run_file_entry_shape(self) -> None:
        for run_file in ("g1/run.json", {"path": "g1/run.json"}, {"path": 1, "sha256": "0" * 64}, []):
            with self.subTest(run_file=run_file):
                self.complete()
                self.write_record(run_file=run_file)
                self.assert_result(
                    2,
                    f"{self.record}: key 'run_file' must be an object with string 'path' and 'sha256'",
                )

    def test_runtime_must_be_a_string(self) -> None:
        self.complete()
        self.write_record(runtime=5)
        self.assert_result(2, f"{self.record}: key 'runtime' must be a string")

    def test_destinations_entry_shape(self) -> None:
        for destinations in ("g1/d1", [{"path": "g1/d1"}], ["g1/d1"], [{"path": "g1/d1", "sha256": 1}]):
            with self.subTest(destinations=destinations):
                self.complete()
                self.write_record(destinations=destinations)
                self.assert_result(
                    2,
                    f"{self.record}: key 'destinations' must be a list of objects with string 'path' and 'sha256'",
                )

    def test_holes_must_be_a_list_of_strings(self) -> None:
        for holes in ("s-a", [1], [None], {"s-a": True}):
            with self.subTest(holes=holes):
                self.complete()
                self.write_record(holes=holes)
                self.assert_result(2, f"{self.record}: key 'holes' must be a list of strings")

    # the paths the record names

    def test_nul_in_a_recorded_path(self) -> None:
        self.complete()
        self.write_record(run_file={"path": "g1/run\x00.json", "sha256": "0" * 64})
        self.assert_result(2, f"{self.record}: contains a NUL character: 'g1/run\\x00.json'")
        self.complete()
        self.write_record(destinations=[{"path": "g1/d\x001", "sha256": "0" * 64}])
        self.assert_result(
            2,
            f"{self.record}: contains a NUL character: 'g1/d\\x001'",
            "missing seat: s-a",
            "missing seat: s-b",
            "missing seat: v-c",
        )

    def test_run_file_path_escaping_run_dir(self) -> None:
        for path in ("../run.json", str(self.run_file), "", ".", "g1/../../run.json"):
            with self.subTest(path=path):
                self.complete()
                self.write_record(run_file={"path": path, "sha256": "0" * 64})
                self.assert_result(2, f"{self.record}: path escapes the run directory: {path}")

    def test_destination_path_escaping_run_dir(self) -> None:
        self.complete()
        self.write_record(destinations=[{"path": str(self.d1), "sha256": sha(self.d1 / "header.json")}])
        self.assert_result(
            2,
            f"{self.record}: path escapes the run directory: {self.d1}",
            "missing seat: s-a",
            "missing seat: s-b",
            "missing seat: v-c",
        )

    def test_destination_directory_that_is_a_symlink(self) -> None:
        self.complete()
        (self.run_dir / "g1" / "d2").symlink_to(self.d1)
        self.write_record(destinations=[{"path": "g1/d2", "sha256": sha(self.d1 / "header.json")}])
        self.assert_result(
            2,
            f"{self.record}: symlink in path: g1/d2",
            "missing seat: s-a",
            "missing seat: s-b",
            "missing seat: v-c",
        )

    def test_destination_symlinked_outside_run_dir_escapes_and_is_a_symlink(self) -> None:
        self.complete()
        outside = Path(self.temporary.name) / "elsewhere"
        outside.mkdir()
        (self.run_dir / "g1" / "d2").symlink_to(outside)
        self.write_record(destinations=[{"path": "g1/d2", "sha256": "0" * 64}])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr.splitlines()[:2],
            [
                f"{self.record}: path escapes the run directory: g1/d2",
                f"{self.record}: symlink in path: g1/d2",
            ],
        )

    def test_symlinked_parent_component_of_a_destination(self) -> None:
        self.complete()
        (self.run_dir / "link").symlink_to(self.run_dir / "g1")
        self.write_record(destinations=[{"path": "link/d1", "sha256": sha(self.d1 / "header.json")}])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr.splitlines()[0], f"{self.record}: symlink in path: link/d1")

    def test_destination_file_that_is_a_symlink(self) -> None:
        for name in ("header.json", "gates.json", "ledger.jsonl"):
            with self.subTest(name=name):
                self.complete()
                real = self.run_dir / "g1" / f"real-{name}"
                (self.d1 / name).rename(real)
                (self.d1 / name).symlink_to(real)
                self.write_record()
                returncode, _stdout, stderr = self.run_main()
                self.assertEqual(returncode, 2)
                self.assertEqual(stderr.splitlines()[0], f"{self.record}: symlink in path: g1/d1/{name}")

    def test_run_file_that_is_a_symlink(self) -> None:
        self.complete()
        real = self.run_dir / "g1" / "run-real.json"
        self.run_file.rename(real)
        self.run_file.symlink_to(real)
        self.write_record()
        self.assert_result(2, f"{self.record}: symlink in path: g1/run.json")

    def test_run_file_that_is_a_fifo_is_refused_before_it_is_opened(self) -> None:
        self.complete()
        self.run_file.unlink()
        os.mkfifo(self.run_file)
        self.write_record(run_file={"path": "g1/run.json", "sha256": "0" * 64})
        self.assert_result(2, f"{self.run_file}: not a regular file")

    def test_destination_file_that_is_not_regular_is_refused_before_it_is_opened(self) -> None:
        for name, make in (
            ("header.json", os.mkfifo),
            ("gates.json", os.mkfifo),
            ("ledger.jsonl", lambda p: Path(p).mkdir()),
        ):
            with self.subTest(name=name):
                self.complete()
                (self.d1 / name).unlink()
                make(self.d1 / name)
                self.write_record(destinations=[{"path": "g1/d1", "sha256": "0" * 64}])
                returncode, _stdout, stderr = self.run_main()
                self.assertEqual(returncode, 2)
                self.assertIn(f"{self.d1 / name}: not a regular file\n", stderr)

    def test_destination_lacking_a_file_names_it(self) -> None:
        for name in ("header.json", "gates.json", "ledger.jsonl"):
            with self.subTest(name=name):
                self.complete()
                (self.d1 / name).unlink()
                if name == "header.json":
                    self.write_record(destinations=[{"path": "g1/d1", "sha256": "0" * 64}])
                else:
                    self.write_record()
                returncode, _stdout, stderr = self.run_main()
                self.assertEqual(returncode, 2)
                self.assertEqual(stderr.splitlines()[0], f"{self.record}: missing {name}: g1/d1")

    def test_absent_destination_lacks_all_three_files(self) -> None:
        self.complete()
        self.write_record(destinations=[{"path": "g1/d9", "sha256": "0" * 64}])
        self.assert_result(
            2,
            f"{self.record}: missing header.json: g1/d9",
            f"{self.record}: missing gates.json: g1/d9",
            f"{self.record}: missing ledger.jsonl: g1/d9",
            "missing seat: s-a",
            "missing seat: s-b",
            "missing seat: v-c",
        )

    def test_header_that_is_not_an_object(self) -> None:
        self.complete()
        (self.d1 / "header.json").write_text("[]\n")
        self.write_record()
        self.assert_result(
            2,
            f"{self.d1 / 'header.json'}: not a JSON object: g1/d1/header.json",
            "missing seat: s-a",
            "missing seat: s-b",
            "missing seat: v-c",
        )

    def test_gates_that_is_not_an_object(self) -> None:
        self.complete()
        self.write_dest("g1/d1", [row(s) for s in SEATS], gates_text="[]\n")
        self.write_record()
        self.assert_result(2, f"{self.d1 / 'gates.json'}: not a JSON object: g1/d1/gates.json")

    def test_ledger_line_that_is_not_an_object(self) -> None:
        self.complete()
        self.write_dest("g1/d1", [], lines=[canonical(row(s)) for s in SEATS] + ["[]", '"row"'])
        self.write_record()
        self.assert_result(
            2,
            f"{self.d1 / 'ledger.jsonl'}: not a JSON object: g1/d1/ledger.jsonl",
            f"{self.d1 / 'ledger.jsonl'}: not a JSON object: g1/d1/ledger.jsonl",
        )

    # the run file

    def test_run_file_digest_mismatch_alone_is_exit_one(self) -> None:
        self.complete()
        self.write_record(run_file={"path": "g1/run.json", "sha256": "0" * 64})
        self.assert_result(1, f"{self.run_file}: run file digest mismatch")

    def test_run_file_digest_is_checked_whatever_else_holds(self) -> None:
        self.complete({"s-b": "hole:answer"})
        self.write_record(run_file={"path": "g1/run.json", "sha256": "0" * 64}, holes=["s-b"])
        self.assert_result(1, f"{self.run_file}: run file digest mismatch", "hole: s-b hole:answer")

    def test_run_file_digest_is_compared_case_insensitively(self) -> None:
        self.complete()
        self.write_record(run_file={"path": "g1/run.json", "sha256": sha(self.run_file).upper()})
        self.assert_result(0)

    def test_run_file_refused_by_the_seats_skill_names_the_first_reason(self) -> None:
        twin = json.loads(json.dumps(RUN))
        twin["seats"][1]["mode"] = "exploratory"
        twin["seats"][1]["class"] = "index-state"
        self.write_run_file(twin)
        self.write_dest("g1/d1", [row(s) for s in SEATS])
        self.write_record()
        reasons = checker._plan_module().validate(twin)
        self.assertTrue(reasons)
        self.assert_result(2, f"{self.run_file}: run file refused: {reasons[0]}")

    def test_run_file_that_is_not_an_object_is_refused(self) -> None:
        self.write_run_file([])
        self.write_dest("g1/d1", [row(s) for s in SEATS])
        self.write_record()
        self.assert_result(2, f"{self.run_file}: run file refused: the run file is not a JSON object")

    def test_run_file_holding_nan_cannot_be_read(self) -> None:
        self.complete()
        self.write_run_file(text='{"kind": NaN}\n')
        self.write_record()
        self.assert_result(2, f"{self.run_file}: could not read JSON: NaN is not JSON")

    def test_run_file_repeating_a_key(self) -> None:
        self.complete()
        self.write_run_file(text='{"kind": "normal", "kind": "normal"}\n')
        self.write_record()
        self.assert_result(2, f"{self.run_file}: duplicate key: kind")

    def test_rules_needing_the_seat_list_wait_for_a_run_file(self) -> None:
        """An unreadable run file leaves unlisted seats, completion and holes unjudged."""
        self.complete()
        self.write_run_file(text="nonsense\n")
        self.write_dest("g1/d1", [row("zzz")])
        self.write_record(holes=["nope"])
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(len(stderr.splitlines()), 1)
        self.assertTrue(stderr.startswith(f"{self.run_file}: could not read JSON: "), stderr)

    # the header

    def test_header_of_another_object_id(self) -> None:
        self.write_run_file()
        other = header(OTHER)
        self.write_dest("g1/d1", [row(s, hdr=other) for s in SEATS], hdr=other)
        self.write_record()
        self.assert_result(2, f"{self.d1 / 'header.json'}: header of another object id: g1/d1")

    def test_unknown_header_version(self) -> None:
        self.write_run_file()
        v2 = header(version="header-v2")
        self.write_dest("g1/d1", [row(s, hdr=v2) for s in SEATS], hdr=v2)
        self.write_record()
        self.assert_result(2, f"{self.d1 / 'header.json'}: unknown header version: g1/d1")

    def test_header_digest_mismatch_alone_is_exit_one(self) -> None:
        self.complete()
        self.write_record(destinations=[{"path": "g1/d1", "sha256": "0" * 64}])
        self.assert_result(1, f"{self.record}: header digest mismatch: g1/d1")

    def test_header_digest_is_checked_whatever_else_holds(self) -> None:
        self.write_run_file()
        v2 = header(version="header-v2")
        self.write_dest("g1/d1", [row(s, hdr=v2) for s in SEATS], hdr=v2)
        self.write_record(destinations=[{"path": "g1/d1", "sha256": "0" * 64}])
        self.assert_result(
            2,
            f"{self.record}: header digest mismatch: g1/d1",
            f"{self.d1 / 'header.json'}: unknown header version: g1/d1",
        )

    def test_header_repeating_a_key(self) -> None:
        self.complete()
        text = json.dumps(header(), indent=1, sort_keys=True)
        (self.d1 / "header.json").write_text(text[:-1] + ',\n "object_id": "' + OID + '"\n}')
        self.write_record()
        self.assert_result(
            2,
            f"{self.d1 / 'header.json'}: duplicate key: object_id",
            "missing seat: s-a",
            "missing seat: s-b",
            "missing seat: v-c",
        )

    def test_header_holding_nan(self) -> None:
        self.complete()
        (self.d1 / "header.json").write_text('{"header": "header-v1", "red": NaN}\n')
        self.write_record()
        returncode, _stdout, stderr = self.run_main()
        self.assertEqual(returncode, 2)
        self.assertEqual(
            stderr.splitlines()[0], f"{self.d1 / 'header.json'}: could not read JSON: NaN is not JSON"
        )

    # ledger rows

    def test_seat_row_lacking_a_string_key(self) -> None:
        ledger = self.d1 / "ledger.jsonl"
        for key in ("seat", "status", "object_id", "header"):
            for broken in (None, 7):
                with self.subTest(key=key, broken=broken):
                    self.write_run_file()
                    bad = row("s-a")
                    if broken is None:
                        del bad[key]
                    else:
                        bad[key] = broken
                    self.write_dest("g1/d1", [bad] + [row(s) for s in SEATS[1:]])
                    self.write_record()
                    self.assert_result(
                        2,
                        f"{ledger}: ledger row lacks string {key!r}: g1/d1",
                        "missing seat: s-a",
                    )

    def test_row_without_a_string_arm_lacks_arm(self) -> None:
        ledger = self.d1 / "ledger.jsonl"
        for broken in (None, 7):
            with self.subTest(broken=broken):
                self.write_run_file()
                bad = row("s-a")
                if broken is None:
                    del bad["arm"]
                else:
                    bad["arm"] = broken
                self.write_dest("g1/d1", [bad] + [row(s) for s in SEATS[1:]])
                self.write_record()
                self.assert_result(
                    2, f"{ledger}: ledger row lacks string 'arm': g1/d1", "missing seat: s-a"
                )

    def test_row_lacking_several_keys_names_each(self) -> None:
        self.write_run_file()
        bad = {"arm": "seat", "seat": "s-a"}
        self.write_dest("g1/d1", [bad] + [row(s) for s in SEATS[1:]])
        self.write_record()
        ledger = self.d1 / "ledger.jsonl"
        self.assert_result(
            2,
            f"{ledger}: ledger row lacks string 'status': g1/d1",
            f"{ledger}: ledger row lacks string 'object_id': g1/d1",
            f"{ledger}: ledger row lacks string 'header': g1/d1",
            "missing seat: s-a",
        )

    def test_row_under_another_header_decides_nothing(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row(s, hdr=header(OTHER) if s == "s-a" else None) for s in SEATS])
        self.write_record()
        self.assert_result(
            2,
            f"{self.d1 / 'ledger.jsonl'}: ledger row under another header: g1/d1 s-a",
            "missing seat: s-a",
        )

    def test_row_of_another_object_id_decides_nothing(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row(s, object_id=OTHER if s == "s-a" else OID) for s in SEATS])
        self.write_record()
        self.assert_result(
            2,
            f"{self.d1 / 'ledger.jsonl'}: ledger row of another object id: g1/d1 s-a",
            "missing seat: s-a",
        )

    def test_row_for_an_unlisted_seat(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row(s) for s in SEATS] + [row("zzz")])
        self.write_record()
        self.assert_result(2, f"{self.d1 / 'ledger.jsonl'}: ledger row for an unlisted seat: g1/d1 zzz")

    def test_second_row_of_one_seat_in_one_destination(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row(s) for s in SEATS] + [row("s-a", "hole:answer")])
        self.write_record()
        self.assert_result(2, f"{self.d1 / 'ledger.jsonl'}: ledger row twice: g1/d1 s-a")

    def test_one_row_per_seat_per_destination_allows_a_row_in_each_destination(self) -> None:
        self.complete()
        self.write_dest("g1/d2", [row("s-a")])
        self.write_record(dests=("g1/d1", "g1/d2"))
        self.assert_result(0)

    def test_control_row_beside_landed_seats_is_nothing(self) -> None:
        self.write_run_file()
        control = {"arm": "control", "status": "hole:answer", "object_id": OID,
                   "header": digest(header()), "ts": "x"}
        self.write_dest("g1/d1", [row(s) for s in SEATS] + [control])
        self.write_record()
        self.assert_result(0)

    def test_control_row_carrying_a_seat_name_discharges_nothing(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row(s) for s in SEATS if s != "v-c"] + [row("v-c", arm="control")])
        self.write_record()
        self.assert_result(1, "missing seat: v-c")

    def test_control_row_with_a_hole_status_holes_nothing(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row(s) for s in SEATS] + [row("v-c", "hole:answer", arm="control")])
        self.write_record()
        self.assert_result(0)

    def test_blank_ledger_lines_are_nothing(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [], lines=["", canonical(row("s-a")), "   ", canonical(row("s-b")),
                                             "\t", canonical(row("v-c")), ""])
        self.write_record()
        self.assert_result(0)

    def test_ledger_row_holding_nan_names_the_line(self) -> None:
        self.write_run_file()
        lines = [canonical(row(s)) for s in SEATS[1:]]
        lines.append(canonical(row("s-a")).replace('"ts":"2026-10-06T04:30:00Z"', '"ts":NaN'))
        self.write_dest("g1/d1", [], lines=lines)
        self.write_record()
        self.assert_result(
            2,
            f"{self.d1 / 'ledger.jsonl'}: line 3: could not read JSON: NaN is not JSON",
            "missing seat: s-a",
        )

    def test_ledger_row_repeating_a_key(self) -> None:
        self.write_run_file()
        lines = [canonical(row(s)) for s in SEATS]
        lines[0] = lines[0][:-1] + ',"status":"hole:answer"}'
        self.write_dest("g1/d1", [], lines=lines)
        self.write_record()
        self.assert_result(
            2, f"{self.d1 / 'ledger.jsonl'}: line 1: duplicate key: status", "missing seat: s-a"
        )

    # completion

    def test_hole_status_is_a_hole_when_declared(self) -> None:
        for status in ("hole:answer", "hole:timeout", "hole", "blocked:sandbox"):
            with self.subTest(status=status):
                self.complete({"s-b": status})
                self.write_record(holes=["s-b"])
                self.assert_result(1, f"hole: s-b {status}")

    def test_seat_with_no_row_is_missing(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row(s) for s in SEATS if s != "v-c"])
        self.write_record()
        self.assert_result(1, "missing seat: v-c")

    def test_missing_seats_are_named_in_run_file_order(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row("s-b")])
        self.write_record()
        self.assert_result(1, "missing seat: s-a", "missing seat: v-c")

    def test_a_hole_and_a_missing_seat_are_each_named(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row("s-a"), row("s-b", "hole:answer")])
        self.write_record(holes=["s-b"])
        self.assert_result(1, "hole: s-b hole:answer", "missing seat: v-c")

    def test_re_run_destination_supersedes_a_hole(self) -> None:
        self.complete({"s-b": "hole:answer"})
        self.write_dest("g1/d2", [row("s-b")])
        self.write_record(dests=("g1/d1", "g1/d2"))
        self.assert_result(0)

    def test_re_run_destination_still_a_hole(self) -> None:
        self.complete({"s-b": "hole:answer"})
        self.write_dest("g1/d2", [row("s-b", "hole:timeout")])
        self.write_record(dests=("g1/d1", "g1/d2"), holes=["s-b"])
        self.assert_result(1, "hole: s-b hole:timeout")

    def test_later_destination_hole_wins_over_an_earlier_landing(self) -> None:
        self.complete()
        self.write_dest("g1/d2", [row("s-b", "hole:answer")])
        self.write_record(dests=("g1/d1", "g1/d2"), holes=["s-b"])
        self.assert_result(1, "hole: s-b hole:answer")

    def test_record_order_decides_not_directory_name(self) -> None:
        self.complete({"s-b": "hole:answer"})
        self.write_dest("g1/d0", [row("s-b")])
        self.write_record(dests=("g1/d0", "g1/d1"), holes=["s-b"])
        self.assert_result(1, "hole: s-b hole:answer")

    # declared holes

    def test_undeclared_hole_contradicts_the_ledger(self) -> None:
        self.complete({"s-b": "hole:answer"})
        self.write_record(holes=[])
        self.assert_result(2, "hole: s-b hole:answer", f"{self.record}: holes contradict the ledger")

    def test_declared_hole_on_a_landed_seat_contradicts_the_ledger(self) -> None:
        self.complete()
        self.write_record(holes=["s-b"])
        self.assert_result(2, f"{self.record}: holes contradict the ledger")

    def test_declared_hole_on_a_missing_seat_contradicts_the_ledger(self) -> None:
        self.write_run_file()
        self.write_dest("g1/d1", [row(s) for s in SEATS if s != "v-c"])
        self.write_record(holes=["v-c"])
        self.assert_result(2, "missing seat: v-c", f"{self.record}: holes contradict the ledger")

    def test_unknown_hole_is_named_and_the_known_holes_still_compared(self) -> None:
        self.complete()
        self.write_record(holes=["nope"])
        self.assert_result(2, f"{self.record}: unknown hole: nope")
        self.complete({"s-b": "hole:answer"})
        self.write_record(holes=["nope", "s-b"])
        self.assert_result(2, "hole: s-b hole:answer", f"{self.record}: unknown hole: nope")

    def test_holes_declared_in_any_order_match(self) -> None:
        self.complete({"s-a": "hole:answer", "v-c": "blocked:sandbox"})
        self.write_record(holes=["v-c", "s-a"])
        self.assert_result(1, "hole: s-a hole:answer", "hole: v-c blocked:sandbox")

    # the entry point

    def test_script_runs_as_a_subprocess(self) -> None:
        self.complete({"s-b": "hole:answer"})
        self.write_record(holes=["s-b"])
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.run_dir), "g1"], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "hole: s-b hole:answer\n")
        self.complete()
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.run_dir), "g1"], capture_output=True, text=True
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()

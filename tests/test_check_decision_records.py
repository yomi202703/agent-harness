"""Adversarial fixtures for the per-unit decision record validator.

Each deliberate defect named in the launch brief is a separate case: a missing
field, an empty field (absent-looking fabrication rather than UNKNOWN), a
reused identifier, a nested relation, an unknown relation type, and a relation
whose endpoints do not resolve. The live adoption unit must also pass.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_decision_records


UNIT_FIELDS = (
    "id",
    "question",
    "choice",
    "rejected",
    "unknown-then",
    "retrigger",
    "provenance",
)

RELATION_FIELDS = ("id", "subject", "type", "object", "provenance")


def _unit_body(
    unit_id: str = "d-ah-20260726-001",
    *,
    omit: str | None = None,
    overrides: dict[str, str] | None = None,
    extra_lines: str = "",
) -> str:
    values = {
        "id": unit_id,
        "question": "Should we adopt the unit form?",
        "choice": "Yes, in this repo only.",
        "rejected": "\n  - Keep prose only ── cannot project reversal",
        "unknown-then": "Whether writers will fill unknown-then honestly.",
        "retrigger": "When a new decision is about to be recorded.",
        "provenance": (
            "date=2026-07-26; actor=test; basis=fixture; kind=mixed"
        ),
    }
    if overrides:
        values.update(overrides)
    lines = [f"# {unit_id}", ""]
    for field in UNIT_FIELDS:
        if field == omit:
            continue
        value = values[field]
        if field == "rejected" and value.startswith("\n"):
            lines.append(f"- {field}:{value}")
        else:
            lines.append(f"- {field}: {value}")
    if extra_lines:
        lines.append(extra_lines.rstrip("\n"))
    lines.append("")
    return "\n".join(lines)


def _relation_body(
    rel_id: str = "r-ah-20260726-001",
    *,
    subject: str = "d-ah-20260726-002",
    rel_type: str = "supersedes",
    object_id: str = "d-ah-20260726-001",
    omit: str | None = None,
    overrides: dict[str, str] | None = None,
) -> str:
    values = {
        "id": rel_id,
        "subject": subject,
        "type": rel_type,
        "object": object_id,
        "provenance": (
            "date=2026-07-26; actor=test; basis=fixture; kind=mixed"
        ),
    }
    if overrides:
        values.update(overrides)
    lines = [f"# {rel_id}", ""]
    for field in RELATION_FIELDS:
        if field == omit:
            continue
        lines.append(f"- {field}: {values[field]}")
    lines.append("")
    return "\n".join(lines)


class TreeFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.units = self.root / "units"
        self.relations = self.root / "relations"
        self.units.mkdir()
        self.relations.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def write_unit(self, unit_id: str, text: str | None = None, **kwargs) -> Path:
        path = self.units / f"{unit_id}.md"
        path.write_text(text if text is not None else _unit_body(unit_id, **kwargs), encoding="utf-8")
        return path

    def write_relation(self, rel_id: str, text: str | None = None, **kwargs) -> Path:
        path = self.relations / f"{rel_id}.md"
        path.write_text(
            text if text is not None else _relation_body(rel_id, **kwargs),
            encoding="utf-8",
        )
        return path

    def issues(self) -> list[check_decision_records.Issue]:
        return check_decision_records.validate_tree(self.units, self.relations)

    def issue_texts(self) -> str:
        return "\n".join(issue.format() for issue in self.issues())


class ValidRecordsTest(TreeFixture):
    def test_minimal_valid_unit_passes(self):
        self.write_unit("d-ah-20260726-001")
        self.assertEqual(self.issues(), [])

    def test_unknown_token_is_accepted_for_every_unit_field(self):
        # Absent and UNKNOWN are different: the field is present, value is the
        # literal token, and that is the honest empty state.
        self.write_unit(
            "d-ah-20260726-001",
            overrides={
                "question": "UNKNOWN",
                "choice": "UNKNOWN",
                "rejected": "UNKNOWN",
                "unknown-then": "UNKNOWN",
                "retrigger": "UNKNOWN",
                "provenance": "UNKNOWN",
            },
        )
        self.assertEqual(self.issues(), [])

    def test_valid_relation_between_two_units_passes(self):
        self.write_unit("d-ah-20260726-001")
        self.write_unit("d-ah-20260726-002")
        self.write_relation(
            "r-ah-20260726-001",
            subject="d-ah-20260726-002",
            object_id="d-ah-20260726-001",
            rel_type="supersedes",
        )
        self.assertEqual(self.issues(), [])

    def test_readme_files_are_ignored(self):
        self.write_unit("d-ah-20260726-001")
        (self.units / "README.md").write_text("# units\n", encoding="utf-8")
        (self.relations / "README.md").write_text("# relations\n", encoding="utf-8")
        self.assertEqual(self.issues(), [])


class MissingAndEmptyFieldTest(TreeFixture):
    def test_missing_unit_field_is_error(self):
        self.write_unit("d-ah-20260726-001", omit="unknown-then")
        texts = self.issue_texts()
        self.assertIn("missing field", texts)
        self.assertIn("unknown-then", texts)

    def test_empty_unit_field_is_error_not_unknown(self):
        # Empty value is not UNKNOWN. The validator must not conflate them.
        self.write_unit(
            "d-ah-20260726-001",
            overrides={"unknown-then": ""},
        )
        texts = self.issue_texts()
        self.assertIn("empty", texts.lower())
        self.assertIn("unknown-then", texts)
        self.assertIn("UNKNOWN", texts)

    def test_missing_relation_field_is_error(self):
        self.write_unit("d-ah-20260726-001")
        self.write_unit("d-ah-20260726-002")
        self.write_relation(
            "r-ah-20260726-001",
            subject="d-ah-20260726-002",
            object_id="d-ah-20260726-001",
            omit="provenance",
        )
        texts = self.issue_texts()
        self.assertIn("missing field", texts)
        self.assertIn("provenance", texts)


class IdentifierTest(TreeFixture):
    def test_reused_unit_identifier_is_error(self):
        # Uniqueness within one file proves nothing; reuse across the set fails.
        body_a = _unit_body("d-ah-20260726-001")
        body_b = _unit_body(
            "d-ah-20260726-002",
            overrides={"id": "d-ah-20260726-001"},
        )
        (self.units / "d-ah-20260726-001.md").write_text(body_a, encoding="utf-8")
        (self.units / "d-ah-20260726-002.md").write_text(body_b, encoding="utf-8")
        texts = self.issue_texts()
        self.assertIn("reused", texts.lower())
        self.assertIn("d-ah-20260726-001", texts)

    def test_filename_must_match_id_field(self):
        (self.units / "d-ah-20260726-001.md").write_text(
            _unit_body("d-ah-20260726-001", overrides={"id": "d-ah-20260726-999"}),
            encoding="utf-8",
        )
        texts = self.issue_texts()
        self.assertIn("filename", texts.lower())

    def test_unit_id_must_use_repo_namespace(self):
        self.write_unit("d-ah-20260726-001")
        (self.units / "d-other-20260726-001.md").write_text(
            _unit_body("d-other-20260726-001"),
            encoding="utf-8",
        )
        texts = self.issue_texts()
        self.assertIn("namespace", texts.lower())


class LedgerNamespaceTest(TreeFixture):
    def test_repo_prefix_and_matching_relation_pass(self):
        self.write_unit("d-alb-20260726-001")
        self.write_unit("d-alb-20260726-143012")
        self.write_relation(
            "r-alb-20260726-143013",
            subject="d-alb-20260726-143012",
            object_id="d-alb-20260726-001",
        )
        self.assertEqual(self.issues(), [])

    def test_mixed_unit_prefixes_fail_without_relations(self):
        self.write_unit("d-alb-20260726-001")
        self.write_unit("d-ah-20260726-002")
        self.assertIn("mixed ledger namespace", self.issue_texts())

    def test_relation_prefix_must_match_units(self):
        self.write_unit("d-alb-20260726-001")
        self.write_relation(
            "r-ah-20260726-001",
            subject="d-alb-20260726-001",
            object_id="d-alb-20260726-001",
        )
        issues = self.issues()
        self.assertEqual(len(issues), 1)
        self.assertIn("id prefix 'r-ah-' must match 'r-alb-'", issues[0].message)

    def test_mixed_relation_prefixes_fail_without_units(self):
        for namespace in ("alb", "ah"):
            self.write_relation(
                f"r-{namespace}-20260726-001",
                subject="UNKNOWN",
                object_id="UNKNOWN",
            )
        self.assertIn("mixed ledger namespace", self.issue_texts())

    def test_namespace_shape_matches_allocator_for_unit_and_relation_kinds(self):
        import new_decision

        for kind, pattern in (
            ("d", check_decision_records.UNIT_ID_RE),
            ("r", check_decision_records.RELATION_ID_RE),
        ):
            for namespace in ("ah", "alb", "a", "a1", "123", "longnamespace9",
                              "", "ALB", "a_b", "a-b"):
                for suffix in ("001", "143012", "12", "abc"):
                    record_id = f"{kind}-{namespace}-20260726-{suffix}"
                    with self.subTest(record_id=record_id):
                        self.assertEqual(
                            bool(pattern.match(record_id)),
                            bool(new_decision.ID_RE.match(record_id)),
                        )
        self.assertIsNone(check_decision_records.UNIT_ID_RE.match("r-alb-20260726-001"))
        self.assertIsNone(check_decision_records.RELATION_ID_RE.match("d-alb-20260726-001"))

    def test_dates_and_versioned_checks_do_not_depend_on_prefix_length(self):
        for prefix in ("d-a-", "d-alb-", "d-longnamespace9-"):
            for date in ("20260726", "20260731", "20261002"):
                unit_id = f"{prefix}{date}-143012"
                with self.subTest(unit_id=unit_id):
                    path = self.write_unit(unit_id)
                    record, _ = check_decision_records.parse_record(path)
                    self.assertEqual(check_decision_records._record_date(record), date)
                    text = self.issue_texts()
                    if date == "20260726":
                        self.assertEqual(text, "")
                    else:
                        self.assertIn("missing field 'confirmation'", text)
                        self.assertIn("missing 'model='", text)
                    path.unlink()

    def test_recent_custom_prefix_keeps_content_checks(self):
        self.write_unit(
            "d-alb-20261002-143012",
            overrides={"provenance": "model=fixture", "rejected": "inline option"},
            extra_lines="- confirmation: UNKNOWN",
        )
        text = self.issue_texts()
        self.assertIn("missing 'date='", text)
        self.assertIn("missing 'actor='", text)
        self.assertIn("UNKNOWN with no reason", text)
        self.assertIn("rejected carries its options on the field line", text)

    def test_recent_custom_prefix_valid_form_passes(self):
        self.write_unit(
            "d-alb-20261002-143012",
            overrides={"provenance": "date=2026-10-02; actor=test; model=fixture"},
            extra_lines="- confirmation: `python3 scripts/check.py` exits 0.",
        )
        self.assertEqual(self.issues(), [])


class NestedRelationTest(TreeFixture):
    def test_nested_relations_block_inside_unit_is_error(self):
        self.write_unit(
            "d-ah-20260726-001",
            extra_lines=(
                "- relations:\n"
                "  - type: supersedes\n"
                "    object: d-ah-20260725-001"
            ),
        )
        issues = self.issues()
        self.assertEqual(len(issues), 1)
        self.assertIn("nested", issues[0].message.lower())

    def test_relation_nested_as_sub_bullets_under_a_field_is_error(self):
        # The edge hides under an existing field instead of at column 0, so a
        # top-level-name-only scan would pass it clean.
        self.write_unit(
            "d-ah-20260726-001",
            extra_lines=(
                "  - subject: d-ah-20260726-001\n"
                "  - type: supersedes\n"
                "  - object: d-ah-20260725-001"
            ),
        )
        # One block, one issue, anchored at the first offending line and naming
        # every relation-shaped field it found.
        issues = self.issues()
        self.assertEqual(len(issues), 1)
        self.assertIn("nested relation fields", issues[0].message)
        for name in ("subject", "type", "object"):
            self.assertIn(f"'{name}'", issues[0].message)
        self.assertEqual(issues[0].line, 11)


class WrappedValueTest(TreeFixture):
    def test_two_space_continuation_is_part_of_the_value_not_an_empty_field(self):
        # A wrapped value is an honest value; reporting it empty would tell the
        # writer to replace real content with UNKNOWN.
        body = _unit_body("d-ah-20260726-001").replace(
            "- question: Should we adopt the unit form?",
            "- question:\n  Should we adopt the unit form?",
        )
        self.write_unit("d-ah-20260726-001", text=body)
        self.assertEqual(self.issues(), [])


class DirectoryTest(TreeFixture):
    def test_missing_directory_is_error(self):
        self.write_unit("d-ah-20260726-001")
        issues = check_decision_records.validate_tree(
            self.units, self.root / "no-such-relations"
        )
        texts = "\n".join(issue.format() for issue in issues)
        self.assertIn("does not exist", texts)

    def test_empty_tree_is_error(self):
        # Both directories exist and hold nothing but a README: zero records
        # validated is not a pass.
        (self.units / "README.md").write_text("# units\n", encoding="utf-8")
        texts = self.issue_texts()
        self.assertIn("no decision records found", texts)

    def test_main_exits_1_when_directories_are_missing(self):
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            code = check_decision_records.main(
                [
                    "--units",
                    str(self.root / "nope"),
                    "--relations",
                    str(self.root / "nada"),
                ]
            )
        self.assertEqual(code, 1)
        self.assertIn("does not exist", buffer.getvalue())

    def test_unset_directory_resolves_as_a_sibling_of_the_given_one(self):
        self.write_unit("d-ah-20260726-001")
        self.write_relation(
            "r-ah-20260726-001",
            subject="d-ah-20260726-001",
            object_id="d-ah-20260726-999",
        )
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            code = check_decision_records.main(["--units", str(self.units)])
        self.assertEqual(code, 1)
        self.assertIn("does not resolve", buffer.getvalue())


class ConfirmationContentTest(TreeFixture):
    """`confirmation` must say HOW the decision is checked, from 2026-10-02.

    Presence was the only thing enforced, so the field filled with values that
    answer nothing: measured 2026-10-01 over n=491 units, 202 carry prose with
    no command and 45 of the 80 written that day are the literal UNKNOWN with
    nothing after it.
    """

    LATE = "d-ah-20261002-001"
    EARLY = "d-ah-20261001-001"
    PROV = "date=2026-10-02; actor=test; model=fixture; kind=mixed"

    def _unit(self, unit_id, confirmation):
        return self.write_unit(
            unit_id,
            overrides={"provenance": self.PROV},
            extra_lines=f"- confirmation: {confirmation}",
        )

    def test_a_backticked_command_passes(self):
        self._unit(self.LATE, "`python3 scripts/check.py` exits 0.")
        self.assertEqual(self.issues(), [])

    def test_a_command_anywhere_in_the_field_passes(self):
        # The runner need not open the field: most units state the result
        # first and the command inside the sentence.
        self._unit(self.LATE, "The route is green: `git grep -c foo` prints 3.")
        self.assertEqual(self.issues(), [])

    def test_prose_with_no_command_is_refused(self):
        self._unit(self.LATE, "Step 7b names exactly two levels and no third.")
        text = self.issue_texts()
        self.assertIn("no runnable check", text)

    def test_a_quoted_flag_is_not_a_command(self):
        # `--staged` is a span the prose quotes, not a line anyone can run.
        self._unit(self.LATE, "`--staged` is described as the opt-in.")
        self.assertIn("no runnable check", self.issue_texts())

    def test_bare_unknown_is_refused(self):
        self._unit(self.LATE, "UNKNOWN")
        text = self.issue_texts()
        self.assertIn("UNKNOWN with no reason", text)

    def test_unknown_with_a_reason_passes(self):
        self._unit(
            self.LATE,
            "UNKNOWN: the ruling is about which wording reads better and "
            "nothing in the tree observes a reader's preference.",
        )
        self.assertEqual(self.issues(), [])

    def test_unknown_with_too_short_a_reason_is_refused(self):
        self._unit(self.LATE, "UNKNOWN: no idea")
        self.assertIn("UNKNOWN with no reason", self.issue_texts())

    def test_the_rule_does_not_bind_a_record_written_before_it(self):
        # The ledger is append-only and 60 of the 80 units dated 2026-10-01
        # would fail this; they cannot be fixed, so the rule starts after them.
        self._unit(self.EARLY, "UNKNOWN")
        self.assertEqual(self.issues(), [])

    def test_an_absent_field_is_reported_once_not_twice(self):
        # The required-field check already names it; stacking a content
        # complaint on a missing field would hide which defect came first.
        self.write_unit(self.LATE, overrides={"provenance": self.PROV})
        text = self.issue_texts()
        self.assertIn("confirmation", text)
        self.assertNotIn("no runnable check", text)


class RecordShapeFromTwoThousandTwentySixTenOhTwoTest(TreeFixture):
    """The two forms that drifted in the last two days of September and the
    first of October, both dated forward because the ledger is append-only.

    Measured 2026-10-01 over n=499 units. `provenance`: 460 carry date= and
    actor=, and all 39 that carry neither are dated 2026-09-30 (19) or
    2026-10-01 (20). `rejected`: through 2026-09-29 the split was 342 nested
    bullets against 2 on the field line, then 30 against 37, then 11 against
    77.
    """

    LATE = "d-ah-20261002-002"
    EARLY = "d-ah-20261001-002"
    FULL = "date=2026-10-02; actor=test; model=fixture; basis=fixture; kind=mixed"

    def _unit(self, unit_id, *, provenance=None, rejected=None):
        overrides = {"provenance": provenance if provenance is not None else self.FULL}
        if rejected is not None:
            overrides["rejected"] = rejected
        return self.write_unit(
            unit_id,
            overrides=overrides,
            extra_lines="- confirmation: `python3 scripts/check.py` exits 0.",
        )

    def test_the_documented_form_passes(self):
        self._unit(self.LATE)
        self.assertEqual(self.issues(), [])

    def test_provenance_without_date_is_refused(self):
        self._unit(self.LATE, provenance="actor=test; model=fixture; kind=mixed")
        self.assertIn("missing 'date='", self.issue_texts())

    def test_provenance_without_actor_is_refused(self):
        self._unit(self.LATE, provenance="date=2026-10-02; model=fixture; kind=mixed")
        self.assertIn("missing 'actor='", self.issue_texts())

    def test_each_missing_subkey_says_what_unknown_would_mean_for_it(self):
        self._unit(self.LATE, provenance="model=fixture; kind=mixed")
        text = self.issue_texts()
        self.assertIn("date=UNKNOWN when the day the decision was reached", text)
        self.assertIn("actor=UNKNOWN when who reached it", text)

    def test_unknown_satisfies_the_subkeys(self):
        self._unit(
            self.LATE,
            provenance="date=UNKNOWN; actor=UNKNOWN; model=fixture; kind=mixed",
        )
        self.assertEqual(self.issues(), [])

    def test_the_provenance_rule_does_not_bind_a_record_written_before_it(self):
        self._unit(self.EARLY, provenance="model=fixture; kind=mixed")
        self.assertEqual(self.issues(), [])

    def test_rejected_on_the_field_line_is_refused(self):
        self._unit(self.LATE, rejected="option A - the criterion that ruled it out")
        self.assertIn("rejected carries its options on the field line", self.issue_texts())

    def test_rejected_as_unknown_on_the_field_line_passes(self):
        self._unit(self.LATE, rejected="UNKNOWN")
        self.assertEqual(self.issues(), [])

    def test_the_rejected_rule_does_not_bind_a_record_written_before_it(self):
        self._unit(self.EARLY, rejected="option A - on one line, which is the drift")
        self.assertEqual(self.issues(), [])

    def test_kind_is_not_a_closed_list(self):
        """Measured 2026-10-01: 51 distinct kind= spellings over n=422 uses, and
        the four the contract used to name covered 133 of them -- 111 of those
        before 2026-09-30, so the closed list never described the corpus. The
        contract was corrected to match; nothing here enforces a list."""
        self._unit(
            self.LATE,
            provenance="date=2026-10-02; actor=test; model=fixture; kind=skill-revision",
        )
        self.assertEqual(self.issues(), [])


class RelationTypeTest(TreeFixture):
    def test_unknown_relation_type_is_error(self):
        self.write_unit("d-ah-20260726-001")
        self.write_unit("d-ah-20260726-002")
        self.write_relation(
            "r-ah-20260726-001",
            subject="d-ah-20260726-002",
            object_id="d-ah-20260726-001",
            rel_type="depends-on",
        )
        texts = self.issue_texts()
        self.assertIn("unknown relation type", texts.lower())
        self.assertIn("depends-on", texts)


class ResolutionTest(TreeFixture):
    def test_dangling_object_is_error(self):
        self.write_unit("d-ah-20260726-002")
        self.write_relation(
            "r-ah-20260726-001",
            subject="d-ah-20260726-002",
            object_id="d-ah-20260726-001",
        )
        texts = self.issue_texts()
        self.assertIn("does not resolve", texts.lower())
        self.assertIn("d-ah-20260726-001", texts)

    def test_missing_subject_is_error(self):
        self.write_unit("d-ah-20260726-001")
        self.write_relation(
            "r-ah-20260726-001",
            subject="d-ah-20260726-002",
            object_id="d-ah-20260726-001",
        )
        texts = self.issue_texts()
        self.assertIn("does not resolve", texts.lower())
        self.assertIn("d-ah-20260726-002", texts)


class LiveAdoptionUnitTest(unittest.TestCase):
    def test_live_adoption_unit_passes(self):
        repo = Path(__file__).resolve().parents[1]
        units = repo / "docs" / "decisions" / "units"
        relations = repo / "docs" / "decisions" / "relations"
        issues = check_decision_records.validate_tree(units, relations)
        self.assertEqual(
            issues,
            [],
            "live unit d-ah-20260726-001 must pass; investigate the validator first:\n"
            + "\n".join(i.format() for i in issues),
        )


class MainExitCodeTest(TreeFixture):
    def test_main_exits_1_on_failure_and_prints_stderr(self):
        self.write_unit("d-ah-20260726-001", omit="choice")
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            code = check_decision_records.main(
                ["--units", str(self.units), "--relations", str(self.relations)]
            )
        self.assertEqual(code, 1)
        self.assertIn("missing field", buffer.getvalue())

    def test_main_exits_0_on_success(self):
        self.write_unit("d-ah-20260726-001")
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            code = check_decision_records.main(
                ["--units", str(self.units), "--relations", str(self.relations)]
            )
        self.assertEqual(code, 0)
        self.assertEqual(buffer.getvalue(), "")


class MetricClaimGateTest(unittest.TestCase):
    def test_metric_claim_without_freeze_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit = Path(tmp) / "d-ah-20260805-001.md"
            unit.write_text(
                "# d\n\n- id: d-ah-20260805-001\n\n出力は 2 倍になった。\n",
                encoding="utf-8",
            )
            issues = check_decision_records._check_metric_claims(unit)
            self.assertTrue(issues)
            self.assertIn("2 倍", issues[0].message)


if __name__ == "__main__":
    unittest.main()


class AppendOnlyGuardTest(unittest.TestCase):
    """The index-reading guard that catches a record being overwritten.

    An id collision lands as a rewrite of a file that already exists, and the
    form checks cannot see it: the overwritten file is a well formed record.
    The git index is the only place the loss is still visible.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.units = self.root / "units"
        self.relations = self.root / "relations"
        self.units.mkdir()
        self.relations.mkdir()
        self._previous = Path.cwd()
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@example.invalid"],
            cwd=self.root,
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "test"], cwd=self.root, check=True
        )
        # The machine's global hook dispatcher has no business running inside
        # a fixture; point the repo at an empty hooks directory.
        hooks = self.root / ".nohooks"
        hooks.mkdir()
        subprocess.run(
            ["git", "config", "core.hooksPath", str(hooks)], cwd=self.root, check=True
        )
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self._previous)
        self._tmp.cleanup()

    def _commit_unit(self, unit_id: str) -> Path:
        path = self.units / f"{unit_id}.md"
        path.write_text(_unit_body(unit_id), encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run(
            ["git", "commit", "-qm", "seed"], cwd=self.root, check=True
        )
        return path

    def _issues(self):
        return check_decision_records.validate_tree(self.units, self.relations)

    def test_staged_rewrite_of_an_existing_unit_is_reported(self):
        path = self._commit_unit("d-ah-20260726-001")
        path.write_text(
            _unit_body("d-ah-20260726-001", overrides={"choice": "Something else."}),
            encoding="utf-8",
        )
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        texts = "\n".join(issue.format() for issue in self._issues())
        self.assertIn("append-only", texts)
        self.assertIn("d-ah-20260726-001", texts)

    def test_staged_deletion_of_an_existing_unit_is_reported(self):
        # Two records, so that removing one leaves a tree to validate: an
        # empty directory is reported by its own check before this one runs.
        path = self._commit_unit("d-ah-20260726-001")
        self._commit_unit("d-ah-20260726-002")
        path.unlink()
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        texts = "\n".join(issue.format() for issue in self._issues())
        self.assertIn("append-only", texts)

    def test_a_newly_added_record_is_not_a_rewrite(self):
        self._commit_unit("d-ah-20260726-001")
        (self.units / "d-ah-20260726-002.md").write_text(
            _unit_body("d-ah-20260726-002"), encoding="utf-8"
        )
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        self.assertEqual(self._issues(), [])

    def test_an_unstaged_rewrite_is_not_reported_yet(self):
        # The guard is a commit-time gate. A working-tree edit that nobody has
        # staged is still recoverable with git checkout and is not an error.
        path = self._commit_unit("d-ah-20260726-001")
        path.write_text(
            _unit_body("d-ah-20260726-001", overrides={"choice": "Something else."}),
            encoding="utf-8",
        )
        self.assertEqual(self._issues(), [])

    def test_the_guard_ignores_an_index_from_another_repository(self):
        # validate_tree is often pointed at a directory that has nothing to do
        # with the repository the process is standing in. Only records under
        # the directories being validated may be reported.
        self._commit_unit("d-ah-20260726-001")
        elsewhere = Path(self._tmp.name) / "elsewhere"
        (elsewhere / "units").mkdir(parents=True)
        (elsewhere / "relations").mkdir(parents=True)
        (elsewhere / "units" / "d-ah-20260726-009.md").write_text(
            _unit_body("d-ah-20260726-009"), encoding="utf-8"
        )
        (self.units / "d-ah-20260726-001.md").write_text(
            _unit_body("d-ah-20260726-001", overrides={"choice": "Rewritten."}),
            encoding="utf-8",
        )
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        issues = check_decision_records.validate_tree(
            elsewhere / "units", elsewhere / "relations"
        )
        self.assertEqual(issues, [])

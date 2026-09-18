"""Fixtures for the shared existence-detector table.

The module exists so `detect.sh` and the shape-guard hook run the same patterns;
these pin the behaviour both callers depend on, including the one the table
cannot decide and must not pretend to.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

MODULE = (Path(__file__).resolve().parents[1] / "skills" / "rika-chan"
          / "reference" / "detector_rules.py")
SPEC = importlib.util.spec_from_file_location("detector_rules", MODULE)
detector_rules = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = detector_rules
SPEC.loader.exec_module(detector_rules)

scan = detector_rules.scan_lines


def rules(text: str) -> set[str]:
    return {h[0] for h in scan(text.splitlines())}


@pytest.mark.parametrize(
    "text,expected",
    [
        ("the **ratio** was high", "bold-emphasis"),
        ("a clause — then another", "em-dash"),
        ("measured on 2026-08-05", "history-voice"),
        ("gen=3 of the vault", "history-voice"),
        ("the skill was 退役 last month", "history-voice"),
        ("try to keep it lower", "hedging"),
        ("trim it where appropriate", "hedging"),
        ("Do not open the ledger twice", "negative-no-positive"),
        ("never read the cache", "negative-no-positive"),
    ],
)
def test_each_existence_rule_fires(text, expected):
    assert expected in rules(text)


def test_the_house_separator_is_not_an_em_dash():
    # `─` is the house form and the whole reason the pattern is U+2014
    # only. A rule that caught both would flag every correct line in the fleet.
    assert "em-dash" not in rules("a clause ── then another")


def test_ordinary_instruction_prose_is_quiet():
    # The false-positive floor.
    text = ("Open the ledger before the sweep.\n"
            "The verdict comes from finalize, and from nothing else.\n"
            "Run the gate, then read what it could not decide.\n")
    assert rules(text) == set()


def test_report_is_empty_when_nothing_matched():
    assert detector_rules.report(scan(["a plain line"])) == []


def test_report_groups_by_rule_and_counts():
    out = "\n".join(detector_rules.report(
        scan(["**a**", "**b**", "c — d"])))
    assert "[bold-emphasis] 2件" in out
    assert "[em-dash] 1件" in out


def test_a_mention_matches_exactly_like_a_use():
    # The table cannot tell them apart, so both callers print candidates and
    # leave the judgement to the reader. Pinning it here stops a later change
    # from quietly claiming otherwise.
    quoting = 'the detector looks for `—` in authored prose'
    assert "em-dash" in rules(quoting)


def test_the_table_and_the_order_list_agree():
    assert detector_rules.ORDER == [rid for rid, _ in detector_rules.RULES]


# -- suppression ---------------------------------------------------------------
#
# The anti-bloat rule in detectors.md: a judged false positive is suppressed one
# line at a time, never by widening or narrowing a pattern. These pin the three
# properties that keep that honest ── the reason is mandatory, the suppression is
# scoped to its line, and a marker outliving its cause is reported.

def test_a_reasoned_marker_suppresses_its_line():
    line = ("## skill の設置と退役  "
            "<!-- detect-ok: forward section title, not a retirement record -->")
    assert rules(line) == set()


def test_suppression_does_not_leak_to_the_next_line():
    lines = ["ok <!-- detect-ok: quoted below -->", "the skill was 退役 last month"]
    assert "history-voice" in {h[0] for h in scan(lines)}


def test_a_marker_without_a_reason_is_not_honoured():
    a = detector_rules.audit_lines(["the skill was 退役 <!-- detect-ok: -->"])
    assert a["hits"], "an unreasoned marker must not suppress"
    assert a["unreasoned"]


def test_a_stale_marker_is_reported():
    a = detector_rules.audit_lines(
        ["plain prose <!-- detect-ok: the em-dash that used to be here -->"])
    assert a["stale"]
    assert not a["hits"]


def test_stale_and_unreasoned_are_reported_even_with_no_hits():
    a = detector_rules.audit_lines(["fine <!-- detect-ok: nothing here now -->"])
    out = "\n".join(detector_rules.report(a["hits"], audit=a))
    assert "stale" in out


def test_suppressed_lines_are_counted_not_discarded():
    a = detector_rules.audit_lines(["**x** <!-- detect-ok: quoting the rule -->"])
    assert len(a["suppressed"]) == 1
    assert a["suppressed"][0][3].startswith("quoting the rule")


def test_a_marker_named_in_a_code_span_is_not_a_marker():
    # The table's own documentation of the syntax. Without the code-span strip
    # the paragraph explaining suppression reads as a stale suppression.
    line = "Put `detect-ok: <reason>` on the line, inside an HTML comment."
    a = detector_rules.audit_lines([line])
    assert a["stale"] == []
    assert a["suppressed"] == []
    assert a["unreasoned"] == []


def test_a_real_marker_beside_a_code_span_still_works():
    line = "the `retire` verb was 退役 <!-- detect-ok: quoting the old spelling -->"
    a = detector_rules.audit_lines([line])
    assert len(a["suppressed"]) == 1
    assert a["hits"] == []


def test_a_mid_line_marker_reason_stops_at_the_terminator():
    # A marker placed inside a sentence still suppresses the line, but the
    # reason recorded for it must not swallow the prose that follows.
    line = ("labels in bold put many **markers** in one document.  "
            "<!-- detect-ok: naming the marker, not using it --> "
            "Drop the emphasis and keep the label.")
    a = detector_rules.audit_lines([line])
    assert a["suppressed"][0][3] == "naming the marker, not using it"

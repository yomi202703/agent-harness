import hashlib
import json

import pytest

import catalog
import ledger
import verify


def V(name, root="/r"):
    return verify.Verdict(verdict=name, root=root, checked_at_rev="abc",
                          detail={}, ms=1)


def A(**fields):
    return dict(fields)


def _seats_with_toolless(seat_id):
    """The real catalogue with one seat swapped for a tool-less twin.

    Every catalogue seat is assertion-capable now (web reaches url_resolves),
    so the incapable case needs a seat the catalogue does not carry.
    """
    seats = {s.id: s for s in catalog.load()}
    base = seats[seat_id]
    seats[seat_id] = catalog.Seat(id=base.id, group=base.group,
                                  runtime=base.runtime,
                                  permission=base.permission,
                                  tools=("list",), withhold=base.withhold)
    return seats


def row(seat, assertions, ok=True):
    return {"seat": seat, "ok": ok, "permission": "read",
            "payload": {"findings": [
                {"assertion": x, "significance": "s",
                 "kind": "k"} for x in assertions]} if ok else None}


def test_subject_of_text_at_is_the_path_only():
    assert ledger.subject_of(
        A(type="text_at", path="a/b.py", line=9, text="x")) == "text_at:a/b.py"
    # Same file, different line and text -- deliberately the same subject.
    assert ledger.subject_of(A(type="text_at", path="a/b.py", line=40,
                               text="y")) == "text_at:a/b.py"


def test_subject_of_symbol_is_scope_plus_symbol():
    got = ledger.subject_of(
        A(type="symbol_present", scope="src/", symbol="compute"))
    assert got == "symbol:src/:compute"
    # present and absent about the same thing are ONE subject: they are two
    # claims about the same trial, and splitting them would let a seat share a
    # subject with nobody by choosing the mirror type.
    assert ledger.subject_of(
        A(type="symbol_absent", scope="src/", symbol="compute")) == got


def test_subject_of_count_relation_uses_the_pattern():
    assert ledger.subject_of(
        A(type="count_relation", scope="r/", pattern="group: x", relation="==",
          value=1)) == "symbol:r/:group: x"


def test_subject_of_command_result_is_the_first_two_argv_words():
    assert ledger.subject_of(
        A(type="command_result", argv=["git", "status", "--short"])
    ) == "command:git status"
    assert ledger.subject_of(
        A(type="command_result", argv=["ls"])) == "command:ls"


def test_subject_of_null_is_none():
    assert ledger.subject_of(None) is None


def test_assertion_capable_needs_a_tree_tool_or_web():
    web_only = catalog.Seat(id="external", group="corroboration",
                            runtime="grok", permission="read",
                            tools=("web",), withhold=("x",))
    reader = catalog.Seat(id="refuter", group="independence", runtime="opus",
                          permission="read", tools=("read", "grep", "list"),
                          withhold=("x",))
    toolless = catalog.Seat(id="analogy", group="breadth", runtime="grok",
                            permission="read", tools=("list",),
                            withhold=("x",))
    # web alone reaches url_resolves; list alone reaches nothing.
    assert ledger.assertion_capable(web_only) is True
    assert ledger.assertion_capable(reader) is True
    assert ledger.assertion_capable(toolless) is False


def test_assertion_capable_over_the_real_catalogue_holds_for_every_seat():
    # external (grok, web) and outside (chatgpt, web) assert url_resolves;
    # every other seat carries a tree-reaching tool.
    seats = catalog.load()
    incapable = sorted(s.id for s in seats if not ledger.assertion_capable(s))
    assert incapable == []


def test_subject_of_url_resolves_is_the_url():
    assert ledger.subject_of({"type": "url_resolves", "url": " https://x.y/z "}) == "url:https://x.y/z"
    assert ledger.subject_of({"type": "url_resolves", "url": ""}) is None
    assert ledger.subject_of({"type": "url_resolves"}) is None


def test_seat_metrics_counts_every_verdict_class():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
        None,
        A(type="text_at", path="c.py", line=1, text="z"),
    ])]
    verdicts = {
        ("refuter", 0): V("held"),
        ("refuter", 1): V("refuted"),
        ("refuter", 2): V("interpretive"),
        ("refuter", 3): V("malformed:text_too_short"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)["refuter"]
    assert m["findings"] == 4
    assert (m["held"], m["refuted"], m["interpretive"], m["malformed"]) == (
        1, 1, 1, 1)
    assert m["refuted_rate"] == 0.5           # 1 / (1 held + 1 refuted)
    assert m["decidable_rate"] == 0.5         # 2 / 4
    assert m["malformed_rate"] == 0.25


def test_seat_metrics_rates_are_none_when_the_denominator_is_zero():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [None, None])]
    verdicts = {("refuter", 0): V("interpretive"),
                ("refuter", 1): V("interpretive")}
    m = ledger.seat_metrics(rows, verdicts, seats)["refuter"]
    assert m["refuted_rate"] is None          # not 0.0: nothing was decidable
    assert m["decidable_rate"] == 0.0         # 0 of 2 findings, a real answer


def test_seat_metrics_marks_an_incapable_seat_na_across_the_board():
    seats = _seats_with_toolless("external")
    rows = [row("external", [None, None])]
    verdicts = {("external", 0): V("interpretive"),
                ("external", 1): V("interpretive")}
    m = ledger.seat_metrics(rows, verdicts, seats)["external"]
    assert m["assertion_capable"] is False
    for key in ("refuted_rate", "decidable_rate", "unique_subject_rate"):
        assert m[key] is None, key
    assert m["findings"] == 2                 # the count is still real


def test_unique_subject_rate_counts_subjects_no_other_seat_touched():
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter", [A(type="text_at", path="a.py", line=1, text="x"),
                        A(type="text_at", path="only.py", line=1, text="x")]),
        row("primary", [A(type="text_at", path="a.py", line=9, text="y")]),
    ]
    verdicts = {("refuter", 0): V("held"), ("refuter", 1): V("held"),
                ("primary", 0): V("held")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    assert m["refuter"]["subjects"] == {"text_at:a.py", "text_at:only.py"}
    assert m["refuter"]["unique_subject_rate"] == 0.5
    assert m["primary"]["unique_subject_rate"] == 0.0


def test_unique_subject_rate_zero_when_every_subject_is_named_by_another():
    """uniq is the share of a seat's subjects no other seat named.

    Every subject of every seat is shared with some other seat, so every
    unique_subject_rate is 0.0, while at least one pair's Jaccard is strictly
    between 0 and 1 because the sets are not identical.
    """
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("enumerate", [
            A(type="text_at", path="a.py", line=1, text="x"),
            A(type="text_at", path="b.py", line=1, text="x"),
        ]),
        row("attacker", [
            A(type="text_at", path="a.py", line=9, text="y"),
            A(type="text_at", path="b.py", line=9, text="y"),
        ]),
        row("execute", [
            A(type="text_at", path="a.py", line=2, text="z"),
        ]),
    ]
    verdicts = {(r["seat"], i): V("held")
                for r in rows for i, _ in enumerate(r["payload"]["findings"])}
    m = ledger.seat_metrics(rows, verdicts, seats)
    assert all(data["unique_subject_rate"] == 0.0 for data in m.values())
    pairs = ledger.pair_metrics(rows, verdicts, m)
    assert any(p["jaccard"] is not None and 0 < p["jaccard"] < 1
               for p in pairs.values())


def test_seat_metrics_reports_the_type_mix():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="x"),
        A(type="symbol_present", scope=".", symbol="abc"),
    ])]
    verdicts = {("refuter", i): V("held") for i in range(3)}
    m = ledger.seat_metrics(rows, verdicts, seats)["refuter"]
    assert m["types"] == {"text_at": 2, "symbol": 1, "count_relation": 0,
                          "command_result": 0, "url_resolves": 0}


def test_seat_metrics_ignores_holes_entirely():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [], ok=False)]
    assert ledger.seat_metrics(rows, {}, seats) == {}


# --- Task 9 fix: wire format is catalogue_id#dispatch_ordinal ---


def test_seat_metrics_looks_up_catalogue_under_instance_ids():
    """A. Rows carry external#0 / refuter#0; seats is keyed by bare ids.

    bare seats.get(seat_id) would miss, fall back to capable=True, and score
    external as if it could reach the tree. base_seat_id must strip the
    suffix before the lookup.
    """
    seats = _seats_with_toolless("external")
    rows = [
        row("external#0", [None, None]),
        row("refuter#0", [
            A(type="text_at", path="a.py", line=1, text="x"),
            A(type="text_at", path="b.py", line=1, text="y"),
        ]),
    ]
    verdicts = {
        ("external#0", 0): V("interpretive"),
        ("external#0", 1): V("interpretive"),
        ("refuter#0", 0): V("held"),
        ("refuter#0", 1): V("refuted"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)

    ext = m["external#0"]
    assert ext["assertion_capable"] is False
    for key in ("refuted_rate", "decidable_rate", "malformed_rate",
                "unique_subject_rate"):
        assert ext[key] is None, key

    ref = m["refuter#0"]
    assert ref["assertion_capable"] is True
    assert isinstance(ref["refuted_rate"], float)
    assert isinstance(ref["decidable_rate"], float)
    assert isinstance(ref["malformed_rate"], float)
    assert isinstance(ref["unique_subject_rate"], float)
    assert ref["refuted_rate"] == 0.5
    assert ref["decidable_rate"] == 1.0


def test_seat_metrics_unknown_base_id_is_treated_as_capable():
    """B. Base id absent from seats: capable fallback is True (today's answer).

    Do not change this. Pin it so a later flip is visible rather than silent.
    """
    seats = {s.id: s for s in catalog.load()}  # no "ghost" entry
    rows = [row("ghost#0", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
    ])]
    verdicts = {
        ("ghost#0", 0): V("held"),
        ("ghost#0", 1): V("refuted"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)["ghost#0"]
    assert m["assertion_capable"] is True
    assert m["refuted_rate"] == 0.5
    assert m["decidable_rate"] == 1.0
    assert m["malformed_rate"] == 0.0
    assert m["unique_subject_rate"] == 1.0


def test_panel_of_same_catalogue_seat_keeps_entrants_apart():
    """C. Three refuter#N rows stay three entries; uniqueness is per instance.

    Under bare ids these would collapse onto one raw key and two entrants
    would vanish. Subjects unique to one instance stay unique; shared ones
    are unique to neither.
    """
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter#0", [
            A(type="text_at", path="only0.py", line=1, text="x"),
            A(type="text_at", path="shared.py", line=1, text="x"),
        ]),
        row("refuter#1", [
            A(type="text_at", path="shared.py", line=9, text="y"),
            A(type="text_at", path="only1.py", line=1, text="x"),
        ]),
        row("refuter#2", [
            A(type="text_at", path="only2.py", line=1, text="x"),
        ]),
    ]
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#0", 1): V("held"),
        ("refuter#1", 0): V("held"),
        ("refuter#1", 1): V("held"),
        ("refuter#2", 0): V("held"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)

    assert set(m) == {"refuter#0", "refuter#1", "refuter#2"}

    # only0 is held by refuter#0 alone → unique to it
    assert "text_at:only0.py" in m["refuter#0"]["subjects"]
    assert "text_at:only0.py" not in m["refuter#1"]["subjects"]
    assert "text_at:only0.py" not in m["refuter#2"]["subjects"]
    # shared is on both #0 and #1 → unique to neither
    assert "text_at:shared.py" in m["refuter#0"]["subjects"]
    assert "text_at:shared.py" in m["refuter#1"]["subjects"]
    # rates: #0 has {only0, shared}, unique is only only0 → 0.5
    assert m["refuter#0"]["unique_subject_rate"] == 0.5
    # #1 has {shared, only1}, unique is only only1 → 0.5
    assert m["refuter#1"]["unique_subject_rate"] == 0.5
    # #2 has {only2}, unique → 1.0
    assert m["refuter#2"]["unique_subject_rate"] == 1.0


def test_seat_metrics_verdicts_keyed_by_instance_id():
    """D. Verdict map uses (\"refuter#0\", index); counts must still land."""
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter#0", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
        None,
        A(type="text_at", path="c.py", line=1, text="z"),
    ])]
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#0", 1): V("refuted"),
        ("refuter#0", 2): V("interpretive"),
        ("refuter#0", 3): V("malformed:text_too_short"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)["refuter#0"]
    assert m["findings"] == 4
    assert (m["held"], m["refuted"], m["interpretive"], m["malformed"]) == (
        1, 1, 1, 1)
    assert m["refuted_rate"] == 0.5
    assert m["decidable_rate"] == 0.5
    assert m["malformed_rate"] == 0.25


# --- Task 10: Jaccard and co-failure ---


def test_jaccard_of_identical_sets_is_one():
    assert ledger.jaccard({"a", "b"}, {"a", "b"}) == 1.0


def test_jaccard_of_disjoint_sets_is_zero():
    assert ledger.jaccard({"a"}, {"b"}) == 0.0


def test_jaccard_of_two_empty_sets_is_none_not_one():
    # Two seats that asserted nothing are not maximally similar; there is no
    # evidence either way, and 1.0 would read as "these seats are the same".
    assert ledger.jaccard(set(), set()) is None


def test_jaccard_is_symmetric_and_partial():
    assert ledger.jaccard({"a", "b"}, {"b", "c"}) == 1 / 3
    assert ledger.jaccard({"b", "c"}, {"a", "b"}) == 1 / 3


def test_co_failure_uses_the_shared_subject_denominator():
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter", [A(type="text_at", path="a.py", line=1, text="x"),
                        A(type="text_at", path="b.py", line=1, text="x")]),
        row("primary", [A(type="text_at", path="a.py", line=1, text="y"),
                        A(type="text_at", path="b.py", line=1, text="y")]),
    ]
    verdicts = {("refuter", 0): V("refuted"), ("refuter", 1): V("held"),
                ("primary", 0): V("refuted"), ("primary", 1): V("held")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    pairs = ledger.pair_metrics(rows, verdicts, m)
    p = pairs[("primary", "refuter")]
    assert p["shared"] == 2
    assert p["co_failure"] == 0.5      # a.py failed for both, b.py for neither


def test_co_failure_is_na_when_nothing_is_shared():
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter", [A(type="text_at", path="only-a.py", line=1, text="x")]),
        row("primary", [A(type="text_at", path="only-b.py", line=1, text="y")]),
    ]
    verdicts = {("refuter", 0): V("refuted"), ("primary", 0): V("refuted")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    p = ledger.pair_metrics(rows, verdicts, m)[("primary", "refuter")]
    assert p["shared"] == 0
    # 0.0 here would say "these two never fail together", which is exactly the
    # reading a non-overlapping pair must not get.
    assert p["co_failure"] is None


def test_one_refuted_finding_makes_the_subject_refuted_for_that_seat():
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter", [A(type="text_at", path="a.py", line=1, text="x"),
                        A(type="text_at", path="a.py", line=9, text="x2")]),
        row("primary", [A(type="text_at", path="a.py", line=3, text="y")]),
    ]
    # refuter says two things about a.py: one false, one true. held must not
    # rescue -- otherwise a seat lowers its own co-failure by adding a truth.
    verdicts = {("refuter", 0): V("refuted"), ("refuter", 1): V("held"),
                ("primary", 0): V("refuted")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    p = ledger.pair_metrics(rows, verdicts, m)[("primary", "refuter")]
    assert p["shared"] == 1
    assert p["co_failure"] == 1.0


def test_pair_keys_are_sorted_so_each_pair_appears_once():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [A(type="text_at", path="a.py", line=1, text="x")]),
            row("primary", [A(type="text_at", path="a.py", line=1, text="y")])]
    verdicts = {("refuter", 0): V("held"), ("primary", 0): V("held")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    pairs = ledger.pair_metrics(rows, verdicts, m)
    assert list(pairs) == [("primary", "refuter")]


def test_pair_metrics_panel_instances_are_a_legitimate_pair():
    """Instance-id wire format: refuter#0 and refuter#1 are one pair, not collapsed.

    Rows and verdicts carry catalogue_id#dispatch_ordinal. pair_metrics must
    key on those instance ids end-to-end; bare-id tests alone leave this path
    unexercised.
    """
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter#0", [
            A(type="text_at", path="a.py", line=1, text="x"),
            A(type="text_at", path="b.py", line=1, text="x"),
        ]),
        row("refuter#1", [
            A(type="text_at", path="a.py", line=1, text="y"),
            A(type="text_at", path="b.py", line=1, text="y"),
        ]),
    ]
    verdicts = {
        ("refuter#0", 0): V("refuted"),
        ("refuter#0", 1): V("held"),
        ("refuter#1", 0): V("refuted"),
        ("refuter#1", 1): V("held"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)
    pairs = ledger.pair_metrics(rows, verdicts, m)
    assert list(pairs) == [("refuter#0", "refuter#1")]
    p = pairs[("refuter#0", "refuter#1")]
    assert p["shared"] == 2
    assert p["co_failure"] == 0.5
    assert p["jaccard"] == 1.0


# --- Task 10 fix: partial overlap and only-refuted co-failure ---


def test_co_failure_partial_overlap_uses_shared_not_union_denominator():
    """A. Partial overlap separates shared-denominator from all-subjects.

    refuter#0 looks at a,b,c (refuted on c); primary#0 looks at c,d,e
    (refuted on c). shared=1, union=5. Correct co_failure is 1.0; an
    all-subjects denominator would print 0.2 and invert the reading.
    """
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter#0", [
            A(type="text_at", path="a.py", line=1, text="x"),
            A(type="text_at", path="b.py", line=1, text="x"),
            A(type="text_at", path="c.py", line=1, text="x"),
        ]),
        row("primary#0", [
            A(type="text_at", path="c.py", line=1, text="y"),
            A(type="text_at", path="d.py", line=1, text="y"),
            A(type="text_at", path="e.py", line=1, text="y"),
        ]),
    ]
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#0", 1): V("held"),
        ("refuter#0", 2): V("refuted"),
        ("primary#0", 0): V("refuted"),
        ("primary#0", 1): V("held"),
        ("primary#0", 2): V("held"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)
    p = ledger.pair_metrics(rows, verdicts, m)[("primary#0", "refuter#0")]
    # Intersection is {c.py} only — not the five-subject union.
    assert p["shared"] == 1
    assert p["shared"] != 5
    assert p["co_failure"] == 1.0


def test_only_refuted_counts_as_co_failure():
    """B. among decidable verdicts, only refuted is a failure.

    Two seats share one subject, and both sides got an answer about it. held
    beside refuted is 0.0 -- they did not fail together -- and refuted beside
    refuted is 1.0.

    This used to assert 0.0 for interpretive, malformed and unverifiable on the
    other side as well, which reads "the other seat did not fail" out of
    "the other seat was never checked". That is the error the denominator rule
    exists to prevent, one subject smaller: the pair can never enter the
    numerator, because that needs both sides refuted, so such a subject could
    only ever push co_failure toward zero. Those three families are pinned in
    the test below, where the correct answer is None.
    """
    seats = {s.id: s for s in catalog.load()}

    def pair_for(other_verdict):
        rows = [
            row("refuter#0", [
                A(type="text_at", path="shared.py", line=1, text="x"),
            ]),
            row("primary#0", [
                A(type="text_at", path="shared.py", line=1, text="y"),
            ]),
        ]
        verdicts = {
            ("refuter#0", 0): V("refuted"),
            ("primary#0", 0): V(other_verdict),
        }
        m = ledger.seat_metrics(rows, verdicts, seats)
        return ledger.pair_metrics(rows, verdicts, m)[("primary#0", "refuter#0")]

    p = pair_for("held")
    assert p["shared"] == 1 and p["decidable"] == 1
    assert p["co_failure"] == 0.0

    p = pair_for("refuted")
    assert p["shared"] == 1 and p["decidable"] == 1
    assert p["co_failure"] == 1.0


def test_a_shared_subject_nobody_could_check_is_unmeasurable_not_agreement():
    """An undecidable side leaves the denominator, so co_failure is None.

    Measured 2026-10-01 over every loop directory under ~/.claude/seats-rounds,
    n=20 loops and 2611 verdicts: 1232 unverifiable and 131 malformed, so 52%
    of the record cannot support a co-failure number. It used to supply one --
    `shared: 1, co_failure: 0.00`, which reads as a pair that overlapped and
    was right.
    """
    seats = {s.id: s for s in catalog.load()}

    def pair_for(left_verdict, right_verdict):
        rows = [
            row("refuter#0", [
                A(type="text_at", path="shared.py", line=1, text="x"),
            ]),
            row("primary#0", [
                A(type="text_at", path="shared.py", line=1, text="y"),
            ]),
        ]
        verdicts = {
            ("refuter#0", 0): V(left_verdict),
            ("primary#0", 0): V(right_verdict),
        }
        m = ledger.seat_metrics(rows, verdicts, seats)
        return ledger.pair_metrics(rows, verdicts, m)[("primary#0", "refuter#0")]

    undecidable = ("interpretive", "malformed:bad_type",
                   "unverifiable:out_of_scope")
    for name in undecidable:
        # one side undecidable
        p = pair_for("refuted", name)
        assert p["shared"] == 1, name
        assert p["decidable"] == 0, name
        assert p["co_failure"] is None, name
        # both sides undecidable: the case measured in the record
        p = pair_for(name, name)
        assert p["shared"] == 1 and p["decidable"] == 0, name
        assert p["co_failure"] is None, name


def test_jaccard_of_partially_overlapping_seat_pair():
    """C. Jaccard on the real subject sets of the partial-overlap pair in A.

    Closes the gap between 'jaccard works on sets' and 'jaccard works on seats'.
    """
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter#0", [
            A(type="text_at", path="a.py", line=1, text="x"),
            A(type="text_at", path="b.py", line=1, text="x"),
            A(type="text_at", path="c.py", line=1, text="x"),
        ]),
        row("primary#0", [
            A(type="text_at", path="c.py", line=1, text="y"),
            A(type="text_at", path="d.py", line=1, text="y"),
            A(type="text_at", path="e.py", line=1, text="y"),
        ]),
    ]
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#0", 1): V("held"),
        ("refuter#0", 2): V("refuted"),
        ("primary#0", 0): V("refuted"),
        ("primary#0", 1): V("held"),
        ("primary#0", 2): V("held"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)
    p = ledger.pair_metrics(rows, verdicts, m)[("primary#0", "refuter#0")]
    # |{c}| / |{a,b,c,d,e}| = 1/5
    assert p["jaccard"] == 1 / 5


# --- Task 11: Wilson intervals and verifiable mode ---


def test_wilson_interval_of_zero_trials_is_the_whole_range():
    assert ledger.wilson_interval(0, 0) == (0.0, 1.0)


def test_wilson_interval_does_not_collapse_at_the_extremes():
    low, high = ledger.wilson_interval(0, 10)
    assert low == 0.0 and 0.0 < high < 1.0
    low, high = ledger.wilson_interval(10, 10)
    assert 0.0 < low < 1.0 and high == 1.0


def test_wilson_interval_brackets_the_point_estimate():
    low, high = ledger.wilson_interval(7, 10)
    assert low < 0.7 < high


def test_wilson_interval_narrows_as_n_grows():
    small = ledger.wilson_interval(70, 100)
    large = ledger.wilson_interval(700, 1000)
    assert (large[1] - large[0]) < (small[1] - small[0])


def test_wilson_interval_width_matches_published_95_percent_values():
    """Pin the interval WIDTH, not only open ends / ordering / narrowing.

    Property tests alone let a 25% inflated margin survive: extremes stay open
    and low < p < high still holds. These golden values kill a too-wide
    interval on purpose.
    """
    low, high = ledger.wilson_interval(70, 100)
    assert low == pytest.approx(0.604151, abs=1e-6)
    assert high == pytest.approx(0.781051, abs=1e-6)
    low, high = ledger.wilson_interval(7, 10)
    assert low == pytest.approx(0.396778, abs=1e-6)
    assert high == pytest.approx(0.892209, abs=1e-6)


def test_wilson_verdict_pending_when_the_intervals_overlap():
    assert ledger.wilson_verdict((0.4, 0.8), (0.5, 0.9)) == "pending"
    # Touching at a point is still overlap: the conservative side is honest.
    # left's HIGH touches right's LOW
    assert ledger.wilson_verdict((0.4, 0.6), (0.6, 0.9)) == "pending"
    # left's LOW touches right's HIGH — the mirror orientation
    assert ledger.wilson_verdict((0.6, 0.9), (0.1, 0.6)) == "pending"


def test_wilson_verdict_passed_only_when_a_is_strictly_above_b():
    assert ledger.wilson_verdict((0.7, 0.9), (0.1, 0.5)) == "passed"


def test_wilson_verdict_failed_when_a_is_strictly_below_b():
    assert ledger.wilson_verdict((0.1, 0.5), (0.7, 0.9)) == "failed"


def _key(*assertions):
    """An answer key as `accuracy` now takes it: a set of loci, not subjects.

    Spelled through locus_of so a test says which assertion it keys on rather
    than hand-writing a tuple that would drift from the function.
    """
    return {ledger.locus_of(a) for a in assertions}


def test_load_answer_key_returns_loci_and_a_hash(tmp_path):
    key = [A(type="text_at", path="a.py", line=1, text="the target line"),
           A(type="symbol_present", scope="src/", symbol="compute")]
    path = tmp_path / "key.json"
    raw = json.dumps(key)
    path.write_text(raw, encoding="utf-8")
    loci, digest = ledger.load_answer_key(str(path))
    # The text_at keeps its line; the symbol has no range to keep.
    assert loci == {("text_at:a.py", 1, 1), ("symbol:src/:compute", None, None)}
    # Hash the file's bytes, not the in-memory string we just wrote. Hashing
    # `raw` would pass for an implementation that digests before writing.
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()


def test_load_answer_key_digest_is_of_the_file_bytes(tmp_path):
    """Digest must hash the file's exact bytes, not a decoded/stripped form.

    Same JSON content written with and without a trailing newline must produce
    different digests; each must equal sha256 of that file's binary contents.
    """
    key = [A(type="text_at", path="a.py", line=1, text="the target line")]
    body = json.dumps(key)
    with_nl = tmp_path / "with-nl.json"
    without_nl = tmp_path / "without-nl.json"
    with_nl.write_bytes((body + "\n").encode("utf-8"))
    without_nl.write_bytes(body.encode("utf-8"))

    _, digest_with = ledger.load_answer_key(str(with_nl))
    _, digest_without = ledger.load_answer_key(str(without_nl))

    bytes_with = with_nl.read_bytes()
    bytes_without = without_nl.read_bytes()
    assert digest_with == hashlib.sha256(bytes_with).hexdigest()
    assert digest_without == hashlib.sha256(bytes_without).hexdigest()
    assert digest_with != digest_without


def test_load_answer_key_refuses_a_non_list(tmp_path):
    path = tmp_path / "not-a-list.json"
    path.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
    try:
        ledger.load_answer_key(str(path))
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "list" in str(exc)


def test_load_answer_key_refuses_an_item_with_no_locus(tmp_path):
    key = [
        A(type="text_at", path="a.py", line=1, text="ok"),
        A(type="text_at", text="missing path"),  # no path → no subject
    ]
    path = tmp_path / "bad-key.json"
    path.write_text(json.dumps(key), encoding="utf-8")
    try:
        ledger.load_answer_key(str(path))
        assert False, "expected ValueError"
    except ValueError as exc:
        msg = str(exc)
        assert "1" in msg  # offending item's index
        assert "locus" in msg


def test_load_answer_key_refuses_a_text_at_with_no_line(tmp_path):
    """A text_at with a path and no line had a subject and has no locus. It
    is refused rather than widened to the whole file, because scoring recall
    at file resolution is the defect this relation exists to fix."""
    key = [A(type="text_at", path="a.py", text="no line")]
    path = tmp_path / "no-line.json"
    path.write_text(json.dumps(key), encoding="utf-8")
    try:
        ledger.load_answer_key(str(path))
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "line" in str(exc)


def test_accuracy_carries_a_key_item_only_on_a_held_assertion():
    # Wire format is catalogue_id#dispatch_ordinal (Task 8).
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x"),
                              A(type="text_at", path="b.py", line=1, text="y")])]
    verdicts = {("refuter#0", 0): V("held"), ("refuter#0", 1): V("refuted")}
    key = _key(A(type="text_at", path="a.py", line=1, text="x"),
               A(type="text_at", path="b.py", line=1, text="y"),
               A(type="text_at", path="c.py", line=1, text="z"))
    acc = ledger.accuracy(rows, verdicts, key)
    # b.py was asserted but refuted -- asserting is not carrying.
    assert acc["carried"] == 1
    assert acc["key_total"] == 3
    assert acc["recall"] == 1 / 3


def test_accuracy_counts_exclude_interpretive_and_unverifiable():
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x"),
                              A(type="text_at", path="z.py", line=1, text="y"),
                              None])]
    verdicts = {("refuter#0", 0): V("held"), ("refuter#0", 1): V("held"),
                ("refuter#0", 2): V("interpretive")}
    acc = ledger.accuracy(
        rows, verdicts, _key(A(type="text_at", path="a.py", line=1, text="x")))
    # 2 held; one is on the key. interpretive enters neither count.
    assert acc["held_total"] == 2
    assert acc["held_on_key"] == 1


def test_accuracy_of_an_empty_key_is_none_not_zero():
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("held")}
    acc = ledger.accuracy(rows, verdicts, set())
    assert acc["recall"] is None


def test_accuracy_counts_are_zero_when_nothing_was_held():
    """Zero held assertions → two zero counts, and no rate to misread.

    This test was written when the field was a rate and the hazard was
    reporting precision 0.00 -- "we were wrong about everything" -- where the
    truth was that nothing was held to be right or wrong about. Counts have
    no such reading: 0 of 0 is visibly 0 of 0.
    """
    rows = [row("refuter#0", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
    ])]
    verdicts = {
        ("refuter#0", 0): V("refuted"),
        ("refuter#0", 1): V("interpretive"),
    }
    key = _key(A(type="text_at", path="a.py", line=1, text="x"),
               A(type="text_at", path="b.py", line=1, text="y"))
    acc = ledger.accuracy(rows, verdicts, key)
    assert acc["held_total"] == 0
    assert acc["held_on_key"] == 0


def test_accuracy_dead_row_contributes_nothing_even_with_findings():
    """ok:False with a real payload must not inflate recall or the counts.

    The row() helper nulls payload when ok=False, which would hide a missing
    guard. Build the dead row explicitly so the guard is actually exercised.
    """
    dead = {
        "seat": "refuter#0",
        "ok": False,
        "permission": "read",
        "payload": {
            "findings": [
                {"assertion": A(type="text_at", path="a.py", line=1, text="x"),
                 "significance": "s", "kind": "k"},
                {"assertion": A(type="text_at", path="b.py", line=1, text="y"),
                 "significance": "s", "kind": "k"},
            ]
        },
    }
    live = row("primary#0", [A(type="text_at", path="a.py", line=1, text="x")])
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#0", 1): V("held"),
        ("primary#0", 0): V("held"),
    }
    key = _key(A(type="text_at", path="a.py", line=1, text="x"),
               A(type="text_at", path="b.py", line=1, text="y"))
    acc = ledger.accuracy([dead, live], verdicts, key)
    # Only primary#0's one held locus counts; dead findings contribute nothing.
    assert acc["carried"] == 1
    assert acc["held_total"] == 1
    assert acc["recall"] == 0.5
    assert acc["held_on_key"] == 1


def test_accuracy_counts_held_assertions_not_distinct_loci():
    """Two seats holding one key item: held_on_key is 2, not 1.

    held_on_key counts ASSERTIONS, so it stays comparable with held_total
    beside it. carried (for recall) counts key items met -- that is still 1 --
    and must not be reused here. Duplication across seats is already measured
    by unique_subject_rate and pair_metrics.

    The key item spans lines 1 to 9, which is how one defect holds two seats'
    quotes under the locus relation: the extent comes from the key, so a key
    that says one line means one line.
    """
    rows = [
        row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")]),
        row("refuter#1", [A(type="text_at", path="a.py", line=9, text="y")]),
    ]
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#1", 0): V("held"),
    }
    key = _key(A(type="text_at", path="a.py", line=1, line_end=9, text="x"))
    acc = ledger.accuracy(rows, verdicts, key)
    assert acc["carried"] == 1
    assert acc["held_total"] == 2
    assert acc["recall"] == 1.0
    assert acc["held_on_key"] == 2


def test_an_off_key_held_assertion_counts_in_held_total_only():
    """An off-key held assertion widens held_total and not held_on_key.

    Which is the whole reason the ratio of the two is not printed: the seat
    that found something true the key does not mention did not make a
    mistake.
    """
    rows = [
        row("refuter#0", [
            A(type="text_at", path="a.py", line=1, text="x"),
            A(type="text_at", path="off.py", line=1, text="y"),
        ]),
        row("refuter#1", [A(type="text_at", path="a.py", line=9, text="z")]),
    ]
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#0", 1): V("held"),
        ("refuter#1", 0): V("held"),
    }
    key = _key(A(type="text_at", path="a.py", line=1, line_end=9, text="x"))
    acc = ledger.accuracy(rows, verdicts, key)
    # 2 on-key held + 1 off-key held.
    assert acc["held_total"] == 3
    assert acc["carried"] == 1
    assert acc["held_on_key"] == 2


def test_a_hit_elsewhere_in_the_file_no_longer_carries_a_key_item():
    """The defect the locus relation was built for.

    `subject_of` returns `text_at:<path>` and throws the line away, so a key
    item at line 26 was carried by a held assertion anywhere in that file.
    Measured 2026-10-01 on the first verifiable-mode run, n=5 key items over
    16 files: the panel and the baseline both scored recall 1.00 while their
    held assertions touched 14 and 13 of those 16 files.
    """
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=400,
                                text="somewhere else entirely")])]
    verdicts = {("refuter#0", 0): V("held")}
    key = _key(A(type="text_at", path="a.py", line=26, text="the defect"))
    acc = ledger.accuracy(rows, verdicts, key)
    assert acc["carried"] == 0
    assert acc["recall"] == 0.0
    # The old relation would have scored this 1.00, and still says the two
    # assertions are about the same subject, which is its job.
    assert (ledger.subject_of(A(type="text_at", path="a.py", line=400, text="x"))
            == ledger.subject_of(A(type="text_at", path="a.py", line=26, text="y"))
            == "text_at:a.py")


def test_a_quote_inside_the_key_items_span_carries_it():
    """A seat that quotes line 27 of a defect the key spans from 26 to 30
    found that defect. The span is the key's, so nothing here is a band the
    code invented."""
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=27, text="q")])]
    verdicts = {("refuter#0", 0): V("held")}
    key = _key(A(type="text_at", path="a.py", line=26, line_end=30, text="d"))
    assert ledger.accuracy(rows, verdicts, key)["carried"] == 1


def test_the_agreement_relation_is_untouched_by_the_split():
    """Two relations, not one finer relation: `subject_of` is what
    `pair_metrics`, `unique_subject_rate` and co-failure read, and every
    number in the 343 ledgers on this machine was computed from it. If it
    changed, those numbers would change meaning after the fact.
    """
    one = A(type="text_at", path="a.py", line=26, text="x")
    two = A(type="text_at", path="a.py", line=400, text="y")
    assert ledger.subject_of(one) == ledger.subject_of(two)
    assert ledger.locus_of(one) != ledger.locus_of(two)


def test_a_locus_for_a_type_whose_subject_already_names_the_thing():
    """symbol and url carry no range: their subjects are specific, so the
    locus is the subject and matching is equality. command is the one left
    coarse on purpose -- its subject is the first two argv entries."""
    for assertion in (
        A(type="symbol_present", scope="src/", symbol="compute"),
        A(type="url_resolves", url="https://example.com/a"),
        A(type="command_result", argv=["pytest", "-q"], expect_exit=0),
    ):
        locus = ledger.locus_of(assertion)
        assert locus[1] is None and locus[2] is None
        assert locus[0] == ledger.subject_of(assertion)


def test_a_line_end_below_line_is_one_line_not_an_empty_range():
    """A worker that writes line_end 3 under line 9 described one line badly,
    not a range that matches nothing. Clamped rather than refused: verify.py
    already owns judging the assertion, and dropping the locus here would
    quietly exclude the finding from held_total."""
    locus = ledger.locus_of(A(type="text_at", path="a.py", line=9,
                              line_end=3, text="x"))
    assert locus == ("text_at:a.py", 9, 9)


def test_a_text_at_with_no_line_has_a_subject_and_no_locus():
    assertion = A(type="text_at", path="a.py", text="no line")
    assert ledger.subject_of(assertion) == "text_at:a.py"
    assert ledger.locus_of(assertion) is None


def test_an_assertion_with_no_locus_is_still_in_held_total():
    """A held assertion whose locus cannot be computed is a held assertion.
    Skipping it would shrink held_total by dropping the awkward cases, which
    is the one direction a count must never be free to move."""
    rows = [row("refuter#0", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", text="no line at all"),
    ])]
    verdicts = {("refuter#0", 0): V("held"), ("refuter#0", 1): V("held")}
    key = _key(A(type="text_at", path="a.py", line=1, text="x"))
    acc = ledger.accuracy(rows, verdicts, key)
    assert acc["held_total"] == 2
    assert acc["held_on_key"] == 1


def test_accuracy_reports_no_precision_at_all():
    """There is no precision key in the result, and that is the ruling.

    A key lists what MUST be found, not everything true in the paths in
    scope, so held_on_key / held_total measures the key's length. Measured
    2026-10-01 on the only verifiable run this machine has, n=5 key items
    against 115 held assertions: the ceiling was 0.04, the figure printed
    0.06, and it read as a panel that was 6 percent right. The quantity that
    does say whether an assertion was right is per seat and needs no key:
    refuted_rate.
    """
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("held")}
    acc = ledger.accuracy(
        rows, verdicts, _key(A(type="text_at", path="a.py", line=1, text="x")))
    assert "precision" not in acc
    assert set(acc) == {"carried", "key_total", "held_total",
                        "recall", "held_on_key"}


# --- a pending verdict says what would decide it ---


def test_key_size_for_separation_answers_the_run_that_measured_it():
    """0.60 against 0.20 over a 5-item key is pending; 24 items separates it.

    The row that opened this said "about n=30", which was an estimate made by
    hand against rounded counts. 24 is the figure the function returns and the
    one the next key is written to.
    """
    assert ledger.key_size_for_separation(0.60, 0.20) == 24


def test_the_size_it_returns_really_does_separate_and_one_less_does_not():
    """The number is checked by the same function that reported pending, so
    an off-by-one in the search is caught here rather than in a run."""
    size = ledger.key_size_for_separation(0.60, 0.20)
    for total, expected in ((size, True), (size - 1, False)):
        left = ledger.wilson_interval(0.60 * total, total)
        right = ledger.wilson_interval(0.20 * total, total)
        assert (ledger.wilson_verdict(left, right) != "pending") is expected


def test_every_key_longer_than_the_answer_also_separates():
    """A target that a longer key can fail is a trap. Rounding the counts to
    whole findings produces exactly that -- 0.60 against 0.20 separates at 21
    and 22, is pending again at 23 and 24, and separates from 25 on -- which
    is why the search holds the rates exact.
    """
    size = ledger.key_size_for_separation(0.60, 0.20)
    for total in range(size, size + 40):
        left = ledger.wilson_interval(0.60 * total, total)
        right = ledger.wilson_interval(0.20 * total, total)
        assert ledger.wilson_verdict(left, right) == "passed"


def test_equal_rates_separate_at_no_key_size():
    """No key length makes a tie into a win, and the honest answer is None
    rather than the search limit."""
    assert ledger.key_size_for_separation(0.5, 0.5) is None


def test_a_rate_that_is_none_has_no_separating_size():
    """An empty key leaves recall None. None in, None out: a missing rate is
    not a rate of zero."""
    assert ledger.key_size_for_separation(None, 0.2) is None
    assert ledger.key_size_for_separation(0.6, None) is None


def test_a_vast_gap_separates_at_a_key_a_person_could_write():
    """A panel at 1.00 against a baseline at 0.00 is the easiest case there
    is, and if even that needed a hundred items the figure would be useless
    as a target."""
    assert ledger.key_size_for_separation(1.0, 0.0) <= 12


# --- Task 12: the one screen ---


def _screen(rows, verdicts, mode="judgment", holes=(), seats=None, **kw):
    if seats is None:
        seats = {s.id: s for s in catalog.load()}
    m = ledger.seat_metrics(rows, verdicts, seats)
    p = ledger.pair_metrics(rows, verdicts, m)
    return ledger.render("run1", mode, rows, verdicts, m, p, holes, **kw)


def _seat_table_rows(text):
    """The rows of the seats table, to the next banner.

    The screen grows blocks keyed by the same instance ids -- uniq-by-type,
    unused capability -- so picking rows by an id prefix catches whatever
    block was added last. Delimit by the banners, the way the refuted
    helpers do, and the next block costs these tests nothing.
    """
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("─ seats"))
    end = next((i for i, ln in enumerate(lines[start + 1:], start + 1)
                if ln.startswith("─")), len(lines))
    # Drop the column header; rows are the indented lines after it.
    return [ln for ln in lines[start + 2:end] if ln.startswith("  ")]


def _refuted_rows(text):
    """The rows of the refuted block, to the next banner.

    Rows are the lines indented by two spaces; the banners themselves start
    with a box-drawing dash. Splitting on a substring of the banner would
    leave the banner's own tail in the block and count it as a row. The end
    is the NEXT banner, not the seats banner specifically: the screen grows
    blocks between the two, and a helper pinned to `─ seats` silently
    swallowed one of them into the refuted count.
    """
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("─ refuted"))
    end = next(i for i, ln in enumerate(lines[start + 1:], start + 1)
               if ln.startswith("─"))
    return [ln for ln in lines[start + 1:end] if ln.startswith("  ")]


def _refuted_block_lines(text):
    """Every line of the refuted block, to the next banner.

    Unlike _refuted_rows, does not filter on indent. A reason that spilled onto
    a second printed line is visible here even when that line has no leading
    spaces (the unindented-control-char case). The end is the next banner,
    for the reason _refuted_rows gives.
    """
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("─ refuted"))
    end = next(i for i, ln in enumerate(lines[start + 1:], start + 1)
               if ln.startswith("─"))
    return lines[start + 1:end]


def _header_refuted(text):
    """Integer after 'refuted ' on the subjects header line.

    Parses the full token so a header claiming 20 is 20, not a match for a
    substring assertion that looked for 'refuted 2'.
    """
    header = next(ln for ln in text.splitlines() if ln.startswith("subjects"))
    return int(header.split("refuted ", 1)[1].split()[0])


def _header_seats(text):
    """(landed, total) from the run header's 'seats L/T' token."""
    header = text.splitlines()[0]
    token = header.split("seats ", 1)[1].split()[0]
    landed, total = token.split("/")
    return int(landed), int(total)


def test_screen_header_refuted_count_equals_the_refuted_rows():
    # Instance-id wire format; panel of two refuters so bare-id tests cannot
    # represent the path (Task 8 / context §6).
    rows = [
        row("refuter#0", [
            A(type="text_at", path="f0.py", line=1, text="x"),
            A(type="text_at", path="f1.py", line=1, text="x"),
        ]),
        row("refuter#1", [
            A(type="text_at", path="g0.py", line=1, text="x"),
            A(type="text_at", path="g1.py", line=1, text="x"),
        ]),
    ]
    verdicts = {
        ("refuter#0", 0): V("refuted"),
        ("refuter#0", 1): V("held"),
        ("refuter#1", 0): V("refuted"),
        ("refuter#1", 1): V("interpretive"),
    }
    text = _screen(rows, verdicts)
    # Header integer equals body row count — not a substring of a larger claim.
    assert _header_refuted(text) == len(_refuted_rows(text))
    assert _header_refuted(text) == 2
    # Both panel entrants appear as distinct instance ids.
    body = "\n".join(_refuted_rows(text))
    assert "refuter#0" in body and "refuter#1" in body


def test_screen_prints_none_when_nothing_was_refuted():
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    text = _screen(rows, {("refuter#0", 0): V("held")})
    assert _refuted_rows(text) == ["  (none)"]


def test_screen_prints_every_refuted_finding_with_its_subject():
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=41,
                                text="the claimed line")])]
    verdicts = {("refuter#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"reason": "text not on line", "actual": "something else"},
        ms=3)}
    text = _screen(rows, verdicts)
    assert "refuter#0" in text and "a.py" in text and "something else" in text


def test_screen_prints_refuted_command_result_with_exit_detail():
    """command_result exit mismatch carries exit/stream/bytes, not actual/reason.

    verify.py:640 returns detail = {"exit", "stream", "bytes"} with no reason
    and no actual. The row must still print something a reader can act on.
    """
    rows = [row("execute#0", [
        A(type="command_result", argv=["pytest", "-q"], expect_exit=0),
    ])]
    verdicts = {("execute#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"exit": 1, "stream": "stdout", "bytes": 12},
        ms=3)}
    text = _screen(rows, verdicts)
    rows_out = _refuted_rows(text)
    assert len(rows_out) == 1
    line = rows_out[0]
    assert "execute#0" in line
    assert "command_result" in line
    assert "exit" in line and "1" in line
    # Not an empty arrow: the reason side must hold something.
    assert not line.rstrip().endswith("→")


def test_screen_refuted_row_is_exactly_one_line_even_with_control_chars():
    """actual may hold a lone \\r (text_at source line). Must not split the row.

    Assert against the raw block between banners: a multi-line reason with no
    indent on the continuation is invisible to _refuted_rows (which filters on
    leading spaces) and to splitlines-based helpers that already dropped \\r.
    """
    rows = [row("repro#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("repro#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"reason": "text not on line",
                "actual": "progress 10%\rprogress 90%"},
        ms=3)}
    text = _screen(rows, verdicts)
    # Content lines in the refuted section (drop the blank separator only).
    content = [ln for ln in _refuted_block_lines(text) if ln.strip()]
    assert len(content) == 1
    # The printed reason must not introduce a second logical line.
    assert "\r" not in content[0]
    assert content[0].count("\n") == 0


def test_screen_does_not_grow_with_panel_size_when_nothing_is_refuted():
    def build(n):
        rows = [row(f"seat{i}", [A(type="text_at", path="a.py", line=1,
                                   text="x")]) for i in range(n)]
        verdicts = {(f"seat{i}", 0): V("held") for i in range(n)}
        seats = {f"seat{i}": catalog.Seat(
            id=f"seat{i}", group="breadth", runtime="grok", permission="read",
            tools=("read",), withhold=("x",)) for i in range(n)}
        m = ledger.seat_metrics(rows, verdicts, seats)
        p = ledger.pair_metrics(rows, verdicts, m)
        return ledger.render("run1", "judgment", rows, verdicts, m, p, ())
    # Seat table grows by one line per seat; unique-by-type block (spec §3.2)
    # grows by one line per seat too. Refuted body and header stay fixed.
    delta = len(build(8).splitlines()) - len(build(4).splitlines())
    assert delta == 8  # 4 seat rows + 4 uniq-by-type rows


def test_screen_seat_table_uses_instance_ids():
    """Seat table rows are keyed by catalogue_id#dispatch_ordinal, not bare id."""
    rows = [
        row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")]),
        row("refuter#1", [A(type="text_at", path="b.py", line=1, text="y")]),
    ]
    for r in rows:
        r["runtime"] = "grok"
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#1", 0): V("held"),
    }
    text = _screen(rows, verdicts)
    # Seat table rows only (exclude the unique-by-type block, which also
    # starts with the instance id).
    seat_lines = _seat_table_rows(text)
    assert len(seat_lines) == 2
    assert any("refuter#0" in ln for ln in seat_lines)
    assert any("refuter#1" in ln for ln in seat_lines)


def test_screen_names_holes_rather_than_counting_them():
    text = _screen([], {}, holes=("primary", "coldread"))
    assert "primary" in text and "coldread" in text


def test_screen_refuses_to_print_accuracy_in_judgment_mode():
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("held")}
    text = _screen(rows, verdicts, mode="judgment",
                   accuracy={"recall": 0.9, "carried": 9, "key_total": 10,
                             "held_total": 10, "held_on_key": 9})
    assert "recall" not in text.lower()


def test_screen_prints_accuracy_in_verifiable_mode():
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("held")}
    text = _screen(rows, verdicts, mode="verifiable",
                   accuracy={"recall": 0.9, "carried": 9, "key_total": 10,
                             "held_total": 10, "held_on_key": 9})
    assert "recall" in text.lower()
    assert "precision" in text.lower()   # as the sentence saying there is none
    assert " 0.90 precision" not in text


def test_screen_marks_an_incapable_seat_na_rather_than_zero():
    rows = [row("external#0", [None])]
    verdicts = {("external#0", 0): V("interpretive")}
    seats = _seats_with_toolless("external")
    line = [ln for ln in _screen(rows, verdicts, seats=seats).splitlines()
            if "external#0" in ln][0]
    assert "n/a" in line and " 0.00" not in line


def test_screen_never_prints_cliff_yes():
    rows = [row("refuter#0", [])]
    rows[0]["tokens"] = {"input_tokens": 900_000, "cached_input_tokens": None,
                         "output_tokens": 10}
    text = _screen(rows, {})
    assert "cliff unknown" in text
    assert "cliff yes" not in text


def test_screen_says_cliff_no_when_every_seat_is_under_the_threshold():
    rows = [row("refuter#0", [])]
    rows[0]["tokens"] = {"input_tokens": 1000, "cached_input_tokens": None,
                         "output_tokens": 10}
    assert "cliff no" in _screen(rows, {})


def test_screen_reports_partial_cost_without_pretending_to_a_total():
    rows = [row("refuter#0", []), row("primary#0", [])]
    rows[0]["cost_usd"] = 1.5
    rows[1]["cost_usd"] = None
    text = _screen(rows, {})
    # Parse the instrumented fraction; '1/2' is also a prefix of '1/20'.
    cost_line = next(ln for ln in text.splitlines() if "cost" in ln)
    assert cost_line.startswith("cost partial:")
    assert "$1.50" in cost_line
    token = cost_line.split("cost partial:", 1)[1].split()[0]  # '1/2'
    assert tuple(int(x) for x in token.split("/")) == (1, 2)


def test_screen_reports_full_cost_without_labelling_it_partial():
    """Every seat instrumented is a total, not a partial (context §7)."""
    rows = [row("refuter#0", []), row("primary#0", [])]
    rows[0]["cost_usd"] = 1.0
    rows[1]["cost_usd"] = 2.5
    text = _screen(rows, {})
    cost_line = [ln for ln in text.splitlines() if ln.startswith("cost")][0]
    assert "cost partial:" not in cost_line
    assert cost_line.startswith("cost: $3.50")


def test_screen_cost_and_cliff_include_the_baseline_worker():
    """Baseline is a paid worker; its cost_usd and tokens enter both lines."""
    rows = [row("refuter#0", [])]
    rows[0]["cost_usd"] = 1.0
    rows[0]["tokens"] = {"input_tokens": 1000, "cached_input_tokens": None,
                         "output_tokens": 10}
    baseline = row("baseline#0", [])
    baseline["cost_usd"] = 2.5
    baseline["runtime"] = "grok"
    baseline["tokens"] = {"input_tokens": 50_000, "cached_input_tokens": None,
                          "output_tokens": 10}
    base_metrics = ledger.seat_metrics(
        [baseline], {},
        {"baseline": catalog.Seat(
            id="baseline", group="breadth", runtime="grok", permission="read",
            tools=("read", "grep", "list"), withhold=(), material=())})
    text = _screen(rows, {}, baseline=baseline, baseline_metrics=base_metrics)
    cost_line = next(ln for ln in text.splitlines() if "cost" in ln)
    # Both instrumented → total $3.50, not partial 1/1 hiding the baseline.
    assert "cost partial:" not in cost_line
    assert "$3.50" in cost_line
    assert "50k" in cost_line  # cliff line uses the baseline's larger tokens


def test_screen_baseline_row_has_the_same_columns_as_a_seat():
    """baseline is not a seat (seats N/M) but its row matches the table.

    unique_subject_rate is measured against the panel's subjects (spec §3.10),
    not against an empty others set. Panel holds a.py; baseline holds a.py and
    b.py; honest rate is 0.50 (only b.py is unique to the baseline).
    """
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    rows[0]["runtime"] = "opus"
    verdicts = {("refuter#0", 0): V("held")}
    baseline = row("baseline#0", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
    ])
    baseline["runtime"] = "grok"
    base_verdicts = {
        ("baseline#0", 0): V("held"),
        ("baseline#0", 1): V("held"),
    }
    panel_subjects = {"text_at:a.py"}
    base_metrics = ledger.seat_metrics(
        [baseline], base_verdicts,
        {"baseline": catalog.Seat(
            id="baseline", group="breadth", runtime="grok", permission="read",
            tools=("read", "grep", "list"), withhold=(), material=())},
        others_subjects=panel_subjects)
    assert base_metrics["baseline#0"]["unique_subject_rate"] == 0.5
    text = _screen(rows, verdicts, baseline=baseline,
                   baseline_metrics=base_metrics)
    assert "seats 1/1" in text  # baseline not counted
    base_line = next(ln for ln in _seat_table_rows(text)
                     if "baseline" in ln)
    # Same shape as a seat row: findings count present, runtime present.
    assert "2" in base_line
    assert "grok" in base_line
    # Rate column: 0.50 (not the 1.00 a one-row seat_metrics call fakes).
    assert "0.50" in base_line



def test_baseline_unique_subject_rate_against_panel_not_empty_others():
    """Baseline uniqueness is vs panel subjects; panel seats stay undiluted."""
    panel = row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])
    baseline = row("baseline#0", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
    ])
    seats = {
        "refuter": catalog.Seat(
            id="refuter", group="independence", runtime="opus",
            permission="read", tools=("read", "grep", "list"),
            withhold=(), material=()),
        "baseline": catalog.Seat(
            id="baseline", group="breadth", runtime="grok", permission="read",
            tools=("read", "grep", "list"), withhold=(), material=()),
    }
    panel_verdicts = {("refuter#0", 0): V("held")}
    base_verdicts = {("baseline#0", 0): V("held"), ("baseline#0", 1): V("held")}
    panel_m = ledger.seat_metrics([panel], panel_verdicts, seats)
    # Panel alone: only seat, unique rate 1.0; baseline must not enter others.
    assert panel_m["refuter#0"]["unique_subject_rate"] == 1.0
    panel_subjects = panel_m["refuter#0"]["subjects"]
    base_m = ledger.seat_metrics(
        [baseline], base_verdicts, seats, others_subjects=panel_subjects)
    assert base_m["baseline#0"]["unique_subject_rate"] == 0.5
    # Recompute panel with others_subjects unset: still 1.0 (baseline absent).
    assert panel_m["refuter#0"]["unique_subject_rate"] == 1.0


def test_screen_prints_wilson_comparison_only_in_verifiable_mode():
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("held")}
    acc = {"recall": 1.0, "carried": 1, "key_total": 1,
           "held_total": 1, "held_on_key": 1}
    text_v = _screen(rows, verdicts, mode="verifiable", accuracy=acc,
                     baseline_comparison="pending")
    assert "baseline comparison: pending" in text_v
    text_j = _screen(rows, verdicts, mode="judgment",
                     baseline_comparison="pending")
    assert "baseline comparison" not in text_j


def test_a_pending_comparison_names_the_key_size_that_would_decide_it():
    """The one line that turns pending from a dead end into an instruction."""
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("held")}
    acc = {"recall": 0.6, "carried": 3, "key_total": 5,
           "held_total": 115, "held_on_key": 7}
    text = _screen(rows, verdicts, mode="verifiable", accuracy=acc,
                   baseline_comparison="pending", baseline_resolves_at=30)
    assert "30-item key decides it" in text


def test_a_settled_comparison_carries_no_key_size_hint():
    """passed or failed needs no target, and printing one there would read as
    a doubt about a verdict that was reached."""
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("held")}
    acc = {"recall": 1.0, "carried": 1, "key_total": 1,
           "held_total": 1, "held_on_key": 1}
    text = _screen(rows, verdicts, mode="verifiable", accuracy=acc,
                   baseline_comparison="passed", baseline_resolves_at=30)
    assert "baseline comparison: passed" in text
    assert "30-item" not in text


def test_the_screen_says_there_is_no_precision_rather_than_omitting_it():
    """An absent line reads as a line someone forgot. The screen states the
    refusal, because the next person to want precision needs the reason."""
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("held")}
    acc = {"recall": 0.6, "carried": 3, "key_total": 5,
           "held_total": 115, "held_on_key": 7}
    text = _screen(rows, verdicts, mode="verifiable", accuracy=acc)
    assert "no precision" in text
    assert "on key 7 of 115 held assertions" in text


def test_screen_tolerates_unknown_verdict_prefix_like_seat_metrics():
    """seat_metrics guards unknown prefixes; render must not KeyError (context §5)."""
    rows = [row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter#0", 0): V("alien:something")}
    text = _screen(rows, verdicts)
    # Still produces a screen; unknown prefix is not counted as refuted.
    assert _header_refuted(text) == 0
    assert _refuted_rows(text) == ["  (none)"]


# --- Task 12 fix round 1: structural refuted count + eight untested guards ---


def test_screen_header_refuted_agrees_with_body_when_dead_row_has_verdict():
    """Header refuted and body rows are the same number by construction.

    A dead row that still carries a refuted verdict must not inflate the header
    while the body skips it (leaving an empty block under 'refuted 1').
    """
    dead = {
        "seat": "refuter#0",
        "ok": False,
        "permission": "read",
        "payload": {
            "findings": [
                {"assertion": A(type="text_at", path="a.py", line=1, text="x"),
                 "significance": "s", "kind": "k"},
            ]
        },
    }
    live = row("primary#0", [A(type="text_at", path="b.py", line=1, text="y")])
    verdicts = {
        ("refuter#0", 0): V("refuted"),
        ("primary#0", 0): V("held"),
    }
    text = _screen([dead, live], verdicts)
    # Full integer, not a substring: 'refuted 0' must not match 'refuted 10'.
    assert _header_refuted(text) == 0
    assert _refuted_rows(text) == ["  (none)"]


def test_screen_landed_count_excludes_dead_seats():
    """A hole is never counted as a seat that ran: seats landed/total."""
    dead = {
        "seat": "refuter#0",
        "ok": False,
        "permission": "read",
        "payload": {
            "findings": [
                {"assertion": A(type="text_at", path="a.py", line=1, text="x"),
                 "significance": "s", "kind": "k"},
            ]
        },
    }
    live = row("primary#0", [A(type="text_at", path="b.py", line=1, text="y")])
    text = _screen([dead, live], {("primary#0", 0): V("held")})
    # Parse landed/total; substring 'seats 1/2' also matches 'seats 1/20'.
    assert _header_seats(text) == (1, 2)


def test_screen_refuted_reason_only_detail_prints_the_reason():
    """command_result contains-mismatch carries reason, no actual."""
    rows = [row("execute#0", [
        A(type="command_result", argv=["pytest", "-q"], expect_exit=0,
          expect_contains="ok"),
    ])]
    verdicts = {("execute#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"exit": 0, "stream": "stdout", "bytes": 12,
                "reason": "expected text not in stream"},
        ms=3)}
    text = _screen(rows, verdicts)
    body = "\n".join(_refuted_rows(text))
    assert "expected text not in stream" in body


def test_screen_empty_string_actual_falls_back_to_reason():
    """actual == '' must not swallow a real reason (blank source line)."""
    rows = [row("repro#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("repro#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"actual": "", "reason": "text not on line"},
        ms=3)}
    text = _screen(rows, verdicts)
    rows_out = _refuted_rows(text)
    assert len(rows_out) == 1
    assert "text not on line" in rows_out[0]
    # Not an empty arrow: the reason side must hold something.
    assert not rows_out[0].rstrip().endswith("→")


def test_screen_refuted_row_collapses_cr_with_leading_spaces_on_continuation():
    """Lone \\r plus two-space continuation must not become a second body row."""
    rows = [row("repro#0", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("repro#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"reason": "text not on line",
                "actual": "progress 10%\r  progress 90%"},
        ms=3)}
    text = _screen(rows, verdicts)
    rows_out = _refuted_rows(text)
    assert len(rows_out) == 1
    assert "\r" not in rows_out[0]


def test_screen_cost_says_no_seat_was_instrumented_when_absent():
    """Absent cost is not a measured zero."""
    rows = [row("refuter#0", []), row("primary#0", [])]
    text = _screen(rows, {})
    cost_line = [ln for ln in text.splitlines() if "cost" in ln][0]
    assert "cost: no seat was instrumented" in cost_line
    assert "$0.00" not in cost_line


def test_screen_input_tokens_says_not_instrumented_when_absent():
    """Absent tokens is not a measurement of 0k with cliff no."""
    rows = [row("refuter#0", []), row("primary#0", [])]
    text = _screen(rows, {})
    assert "input_tokens: not instrumented" in text
    assert "0k" not in text
    assert "cliff no" not in text


def test_screen_bool_cost_is_treated_as_absent():
    """True is an int subclass; must not sum as cost 1.0."""
    rows = [row("refuter#0", [])]
    rows[0]["cost_usd"] = True
    text = _screen(rows, {})
    cost_line = [ln for ln in text.splitlines() if "cost" in ln][0]
    assert "cost: no seat was instrumented" in cost_line
    assert "$1.00" not in cost_line
    assert "$1" not in cost_line


def test_screen_bool_input_tokens_is_treated_as_absent():
    """True is an int subclass; must not read as 1 input token."""
    rows = [row("refuter#0", [])]
    rows[0]["tokens"] = {"input_tokens": True, "cached_input_tokens": None,
                         "output_tokens": 10}
    text = _screen(rows, {})
    assert "input_tokens: not instrumented" in text
    assert "0k" not in text  # and not 0k from True→1 either as "0k"
    # Must not print a measured cliff line from a bool.
    assert "cliff no" not in text
    assert "cliff unknown" not in text


def test_screen_cliff_at_exact_threshold_is_unknown():
    """Exactly CLIFF_TOKENS is not proven under the cliff."""
    rows = [row("refuter#0", [])]
    rows[0]["tokens"] = {"input_tokens": ledger.CLIFF_TOKENS,
                         "cached_input_tokens": None, "output_tokens": 10}
    text = _screen(rows, {})
    assert "cliff unknown" in text
    assert "cliff no" not in text


def test_panel_subjects_is_full_union_including_non_capable():
    """One rule: panel_subjects is the full union (findings 3+4)."""
    metrics = {
        "refuter#0": {
            "subjects": {"text_at:a.py", "text_at:b.py"},
            "assertion_capable": True,
        },
        "external#0": {
            "subjects": {"text_at:web.py"},
            "assertion_capable": False,
        },
    }
    assert ledger.panel_subjects(metrics) == {
        "text_at:a.py", "text_at:b.py", "text_at:web.py",
    }


# --- Wave 15: findings 2, 5, 6, seat-id width --------------------------------


def _parse_seat_row(line, header_line=None):
    """Split a seats-table body row into named fields by whitespace columns.

    Column order matches the header: seat findings decid refut uniq types runtime.
    """
    parts = line.split()
    # types is t/s/c/x; runtime is last.
    assert len(parts) >= 7, line
    return {
        "seat": parts[0],
        "findings": int(parts[1]),
        "decid": parts[2],
        "refut": parts[3],
        "uniq": parts[4],
        "types": parts[5],
        "runtime": parts[6],
    }


def test_screen_refuted_reason_names_match_count_for_symbol_present():
    rows = [row("refuter#0", [
        A(type="symbol_present", scope="a.py", symbol="compute_total")])]
    verdicts = {("refuter#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"match_count": 0, "hits": [], "symbol": "compute_total"},
        ms=3)}
    text = _screen(rows, verdicts)
    body = _refuted_rows(text)
    assert len(body) == 1
    # Assert against the reason segment (after the arrow), not the whole row.
    # The seat id is refuter#0 and the subject is symbol:a.py:compute_total,
    # so "0" and "compute_total" always appear left of the arrow and never
    # reach _refuted_reason. A stub that returns "placeholder" must fail here.
    assert "→" in body[0]
    reason = body[0].split("→", 1)[1]
    assert "0" in reason
    assert "compute_total" in reason
    assert "matches" in reason
    assert not body[0].rstrip().endswith("→")


def test_screen_refuted_reason_names_match_count_for_symbol_absent():
    rows = [row("refuter#0", [
        A(type="symbol_absent", scope="a.py", symbol="compute_total")])]
    verdicts = {("refuter#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"match_count": 2, "hits": ["a.py:1", "b.py:3"],
                "symbol": "compute_total"},
        ms=3)}
    text = _screen(rows, verdicts)
    body = _refuted_rows(text)
    assert len(body) == 1
    assert "→" in body[0]
    reason = body[0].split("→", 1)[1]
    assert "2" in reason
    assert "compute_total" in reason
    assert "matches" in reason


def test_screen_refuted_reason_names_count_for_count_relation():
    rows = [row("refuter#0", [
        A(type="count_relation", scope=".", pattern="group: x",
          relation=">", value=5)])]
    verdicts = {("refuter#0", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"match_count": 0, "hits": [], "relation": ">", "value": 5,
                "unit": "matching_lines"},
        ms=3)}
    text = _screen(rows, verdicts)
    body = _refuted_rows(text)
    assert len(body) == 1
    assert "→" in body[0]
    reason = body[0].split("→", 1)[1]
    # Observed count is 0; relation and value must appear in the reason only.
    assert "0" in reason
    assert ">" in reason
    assert "5" in reason


def test_unique_subject_rate_by_type_differs_when_mix_is_skewed():
    """Overall uniqueness cannot stand in for the by-type pair.

    Seat A: two unique symbol subjects, two fully-shared text_at subjects.
    Overall unique rate is 0.5; by type, symbol=1.0 and text_at=0.0.
    """
    seats = {
        "alpha": catalog.Seat(
            id="alpha", group="breadth", runtime="grok", permission="read",
            tools=("read", "grep", "list"), withhold=("x",), material=()),
        "beta": catalog.Seat(
            id="beta", group="breadth", runtime="grok", permission="read",
            tools=("read", "grep", "list"), withhold=("x",), material=()),
    }
    rows = [
        row("alpha#0", [
            A(type="symbol_present", scope="s/", symbol="only_alpha_1"),
            A(type="symbol_present", scope="s/", symbol="only_alpha_2"),
            A(type="text_at", path="shared_a.py", line=1, text="x"),
            A(type="text_at", path="shared_b.py", line=1, text="y"),
        ]),
        row("beta#0", [
            A(type="text_at", path="shared_a.py", line=9, text="x"),
            A(type="text_at", path="shared_b.py", line=9, text="y"),
        ]),
    ]
    verdicts = {(r["seat"], i): V("held")
                for r in rows for i, _ in enumerate(r["payload"]["findings"])}
    m = ledger.seat_metrics(rows, verdicts, seats)
    alpha = m["alpha#0"]
    assert alpha["unique_subject_rate"] == 0.5
    by = alpha["unique_subject_rate_by_type"]
    assert by["symbol"] == 1.0
    assert by["text_at"] == 0.0
    # A single overall number cannot substitute for the pair.
    assert by["symbol"] != alpha["unique_subject_rate"]
    assert by["text_at"] != alpha["unique_subject_rate"]


def test_screen_prints_unique_by_type_block():
    seats = {
        "refuter": catalog.Seat(
            id="refuter", group="independence", runtime="opus",
            permission="read", tools=("read", "grep", "list"),
            withhold=("x",), material=()),
    }
    rows = [row("refuter#0", [
        A(type="symbol_present", scope="s/", symbol="only_me"),
        A(type="text_at", path="a.py", line=1, text="x"),
    ])]
    verdicts = {("refuter#0", 0): V("held"), ("refuter#0", 1): V("held")}
    text = _screen(rows, verdicts)
    assert "unique by type" in text
    assert "uniq-by-type" in text
    assert "s=" in text and "t=" in text


def test_screen_findings_column_is_the_findings_count_not_a_substring():
    """Finding 6: the findings field must be the column, not '2' anywhere.

    A hardwire of findings to 0 used to leave the suite green because
    test_screen_baseline_row_has_the_same_columns_as_a_seat only checked
    `"2" in base_line`, which the types bucket 2/0/0/0 also satisfies.
    """
    rows = [row("refuter#0", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
    ])]
    rows[0]["runtime"] = "opus"
    verdicts = {("refuter#0", 0): V("held"), ("refuter#0", 1): V("held")}
    text = _screen(rows, verdicts)
    seat_line = next(ln for ln in _seat_table_rows(text)
                     if ln.startswith("  refuter#0"))
    parsed = _parse_seat_row(seat_line)
    assert parsed["findings"] == 2
    assert parsed["runtime"] == "opus"

    # Baseline with two findings: parse the column, do not substring-search.
    baseline = row("baseline#0", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
    ])
    baseline["runtime"] = "grok"
    base_verdicts = {
        ("baseline#0", 0): V("held"),
        ("baseline#0", 1): V("held"),
    }
    base_metrics = ledger.seat_metrics(
        [baseline], base_verdicts,
        {"baseline": catalog.Seat(
            id="baseline", group="breadth", runtime="grok", permission="read",
            tools=("read", "grep", "list"), withhold=(), material=())},
        others_subjects={"text_at:a.py"})
    text2 = _screen(rows, verdicts, baseline=baseline,
                    baseline_metrics=base_metrics)
    base_line = next(ln for ln in _seat_table_rows(text2)
                     if ln.startswith("  baseline"))
    parsed_b = _parse_seat_row(base_line)
    assert parsed_b["findings"] == 2
    assert parsed_b["runtime"] == "grok"


def test_seat_id_width_fits_completeness_eleven():
    """completeness#11 is 15 chars; width 12 used to shift every later column.

    Whitespace-split still parses a long id, so the pin is column alignment:
    a short instance id and completeness#11 must place the findings digits
    at the same character index.
    """
    sid = "completeness#11"
    assert len(sid) == 15
    assert ledger.SEAT_ID_WIDTH >= len(sid)

    def seat_line_for(seat_id):
        rows = [row(seat_id, [A(type="text_at", path="a.py", line=1,
                                text="x")])]
        rows[0]["runtime"] = "grok"
        text = _screen(rows, {(seat_id, 0): V("held")})
        return next(ln for ln in _seat_table_rows(text)
                    if ln.startswith(f"  {seat_id}"))

    short = seat_line_for("refuter#0")
    long = seat_line_for(sid)
    # Findings is the first integer field after the seat id; its start index
    # is what shifts when the width is too small.
    def findings_start(line):
        # Skip leading spaces + seat token + following spaces.
        rest = line.lstrip()
        seat_token, after = rest.split(None, 1)
        # Character index of the findings field in the original line.
        return line.index(after.split(None, 1)[0],
                          line.index(seat_token) + len(seat_token))

    assert findings_start(short) == findings_start(long), (
        f"findings column drifted: short@{findings_start(short)} "
        f"long@{findings_start(long)}\n{short!r}\n{long!r}"
    )
    parsed = _parse_seat_row(long)
    assert parsed["seat"] == sid
    assert parsed["findings"] == 1
    assert parsed["runtime"] == "grok"
    # Refuted row uses the same width.
    rows = [row(sid, [A(type="text_at", path="a.py", line=1, text="x")])]
    text_r = _screen(rows, {(sid, 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"reason": "text not on line", "actual": "other"},
        ms=1)})
    ref_line = _refuted_rows(text_r)[0]
    assert ref_line.startswith(f"  {sid}")
    assert "text_at" in ref_line


def test_screen_seat_table_prints_the_model_that_answered():
    """The receipt column: what replied, beside what the catalogue asked for."""
    rows = [
        row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")]),
        row("refuter#1", [A(type="text_at", path="b.py", line=1, text="y")]),
    ]
    for r in rows:
        r["runtime"] = "grok"
    rows[0]["resolved_model"] = "grok-4.7-build"
    # Second seat reports no receipt: a launcher that does not carry one must
    # print a mark, not a blank. A blank cannot be told from an unmeasured
    # value, which is the whole failure the column exists to prevent.
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#1", 0): V("held"),
    }
    text = _screen(rows, verdicts)
    seat_lines = _seat_table_rows(text)
    line0 = next(ln for ln in seat_lines if "refuter#0" in ln)
    line1 = next(ln for ln in seat_lines if "refuter#1" in ln)
    assert "grok-4.7-build" in line0
    assert line0.rstrip().endswith("grok-4.7-build")
    assert line1.rstrip().endswith("-")
    assert "grok" in line1


def test_screen_seat_table_shows_a_split_panel():
    """Two seats on different models is the finding, so both must print."""
    rows = [
        row("refuter#0", [A(type="text_at", path="a.py", line=1, text="x")]),
        row("refuter#1", [A(type="text_at", path="b.py", line=1, text="y")]),
    ]
    for r in rows:
        r["runtime"] = "grok"
    rows[0]["resolved_model"] = "grok-4.7-build"
    rows[1]["resolved_model"] = "grok-4.7-build-fast"
    verdicts = {
        ("refuter#0", 0): V("held"),
        ("refuter#1", 0): V("held"),
    }
    text = _screen(rows, verdicts)
    assert "grok-4.7-build" in text
    assert "grok-4.7-build-fast" in text


# --- the resolved permission environment on the screen ---


def _env(**over):
    base = {"cwd": "/w/repo", "error": None, "runtime": "grok",
            "version": "1.0.0",
            "channel": "stable", "project_root": "/w/repo/",
            "project_trusted": True, "permissions_loaded": 86,
            "permissions_sources": ["/w/repo/.claude/settings.local.json"],
            "permissions_skipped": [], "managed_settings_active": False,
            "compat_cells": {"claude.rules": True}}
    base.update(over)
    return base


def test_environment_line_reports_the_rule_count_and_trust():
    lines = ledger._environment_lines({"/w/repo": _env()})
    assert len(lines) == 1
    assert "repo" in lines[0]
    assert "86" in lines[0]
    assert "trusted" in lines[0]


def test_environment_line_names_the_runtime_that_reported():
    """The capture says which runtime it came from; the screen does not
    assume. A line hardcoding one CLI's name would mislabel the day a
    different row grows an inspector."""
    line = ledger._environment_lines({"/w/repo": _env(
        runtime="acme", version="9.9")})[0]
    assert "acme 9.9" in line


def test_the_sources_count_is_not_claimed_as_provenance():
    """inspect names one file while reporting 86 rules loaded, 40 of which
    come from two files it never names (measured 2026-08-13). 'from 1 file'
    would assert a provenance the field does not have."""
    line = ledger._environment_lines({"/w/repo": _env()})[0]
    assert "from 1 file" not in line
    assert "named" in line


def test_an_untrusted_root_is_spelled_out_not_abbreviated():
    """Untrusted is the failure that looks like success from every other
    angle: the launch command still shows the deny rules."""
    line = ledger._environment_lines(
        {"/w/repo": _env(project_trusted=False)})[0]
    assert "UNTRUSTED" in line
    assert "inert" in line


def test_unknown_trust_is_neither_trusted_nor_untrusted():
    line = ledger._environment_lines(
        {"/w/repo": _env(project_trusted=None)})[0]
    assert "unknown" in line
    assert "UNTRUSTED" not in line


def test_a_failed_capture_prints_rather_than_going_quiet():
    line = ledger._environment_lines(
        {"/w/repo": _env(error="exit 1: boom")})[0]
    assert "unobserved" in line
    assert "boom" in line


def test_one_line_per_root_so_two_worktrees_do_not_merge():
    lines = ledger._environment_lines({
        "/w/one": _env(permissions_loaded=86),
        "/w/two": _env(permissions_loaded=40),
    })
    assert len(lines) == 2
    assert any("86" in ln for ln in lines)
    assert any("40" in ln for ln in lines)


def test_no_grok_seat_prints_no_environment_line():
    """A codex-only run must not carry a line about grok's config."""
    assert ledger._environment_lines(None) == []
    assert ledger._environment_lines({}) == []


def test_the_screen_carries_the_environment_line():
    rows = [{"seat": "refuter#0", "runtime": "grok", "ok": True,
             "payload": {"findings": []}}]
    text = _screen(rows, {}, environment={"/w/repo": _env()})
    assert "env repo:" in text
    assert "86" in text


def test_the_screen_without_an_environment_is_unchanged():
    rows = [{"seat": "refuter#0", "runtime": "grok", "ok": True,
             "payload": {"findings": []}}]
    assert "env " not in _screen(rows, {})


# --- the cliff test must bound the whole prompt, cache included -------------


def test_a_resumed_seats_cached_prompt_counts_toward_the_cliff():
    """190k cached + 15k fresh is a 205k prompt, not a 15k one.

    Resuming is what puts most of a prompt in the cache, and the audit loop
    resumes every seat it can, so the seats whose prompts are largest were the
    ones whose figure was smallest. The line used to read `input_tokens max
    15k ... cliff no` for exactly this row.
    """
    rows = [row("refuter#0", [])]
    rows[0]["tokens"] = {"input_tokens": 15_000,
                         "cached_input_tokens": 190_000,
                         "output_tokens": 500}
    text = _screen(rows, {})
    assert "205k" in text
    assert "cliff unknown" in text
    assert "cliff no" not in text


def test_a_small_prompt_with_cache_is_still_under_the_cliff():
    rows = [row("refuter#0", [])]
    rows[0]["tokens"] = {"input_tokens": 10_000,
                         "cached_input_tokens": 20_000,
                         "output_tokens": 500}
    text = _screen(rows, {})
    assert "30k" in text
    assert "cliff no" in text


def test_a_row_with_no_cache_figure_says_the_bound_is_not_guaranteed():
    """Summing with 0 may understate, so the line must not claim an upper bound."""
    rows = [row("refuter#0", [])]
    rows[0]["tokens"] = {"input_tokens": 10_000,
                         "cached_input_tokens": None,
                         "output_tokens": 500}
    text = _screen(rows, {})
    assert "10k" in text
    assert "not an upper bound" in text


def test_the_biggest_prompt_wins_not_the_biggest_fresh_count():
    """A seat with more fresh tokens but no cache must not beat a cached one."""
    rows = [row("refuter#0", []), row("primary#0", [])]
    rows[0]["tokens"] = {"input_tokens": 40_000,
                         "cached_input_tokens": 0, "output_tokens": 1}
    rows[1]["tokens"] = {"input_tokens": 20_000,
                         "cached_input_tokens": 150_000, "output_tokens": 1}
    text = _screen(rows, {})
    assert "170k" in text
    assert "primary#0" in [ln for ln in text.splitlines()
                           if "prompt_tokens" in ln][0]


def test_a_seat_that_never_searched_with_its_grep_is_named():
    seat = catalog.Seat(id="attacker", group="breadth", runtime="default",
                        permission="read", tools=("read", "grep"),
                        withhold=("what the design intended",), material=())
    types = {"text_at": 1004, "symbol": 0, "count_relation": 0,
             "command_result": 0, "url_resolves": 0}
    assert ledger.unused_capability(seat, types) == ["symbol"]


def test_a_seat_that_used_its_capability_is_not_named():
    seat = catalog.Seat(id="outside", group="corroboration", runtime="chatgpt",
                        permission="read", tools=("web",),
                        withhold=("which seat produced which finding",),
                        material=("findings",))
    types = {"text_at": 2, "symbol": 0, "count_relation": 0,
             "command_result": 0, "url_resolves": 72}
    assert ledger.unused_capability(seat, types) == []


def test_text_at_is_never_reported_as_unused():
    # Every seat has it, so naming it would name every seat on every run.
    seat = catalog.Seat(id="coldread", group="breadth", runtime="default",
                        permission="read", tools=("read",),
                        withhold=("how this came about",), material=())
    assert ledger.unused_capability(seat, {"text_at": 0}) == []


def test_a_command_seat_that_ran_nothing_is_named():
    seat = catalog.Seat(id="execute", group="evidence", runtime="default",
                        permission="read", tools=("read", "shell"),
                        withhold=("the author's account",), material=())
    assert ledger.unused_capability(
        seat, {"text_at": 46, "command_result": 0}) == ["command_result"]


def test_count_relation_counts_as_using_grep():
    seat = catalog.Seat(id="reach", group="gap", runtime="default",
                        permission="read", tools=("read", "grep", "list"),
                        withhold=("the entry points already known",),
                        material=())
    assert ledger.unused_capability(
        seat, {"text_at": 3, "symbol": 0, "count_relation": 2}) == []


# --- the record carries what the run cost ------------------------------------
#
# Measured 2026-10-02: not one of the n=298 ledger.json files on this machine
# carries a cost key under any spelling, while the per-seat result files and
# rounds.json have recorded cost_usd all along.


def test_cost_record_prices_each_seat_and_totals_what_is_known():
    rows = [{"seat": "a#0", "ok": True, "cost_usd": 1.5},
            {"seat": "b#1", "ok": True, "cost_usd": None},
            {"seat": "c#2", "ok": True, "cost_usd": 2.25}]
    got = ledger.cost_record(rows)
    assert got["total_usd"] == 3.75
    assert got["instrumented"] == 2 and got["seats"] == 3
    assert got["by_seat"] == {"a#0": 1.5, "b#1": None, "c#2": 2.25}


def test_cost_record_counts_a_hole_because_a_dead_seat_still_cost_money():
    rows = [{"seat": "a#0", "ok": True, "cost_usd": 1.0},
            {"seat": "b#1", "ok": False, "cost_usd": 4.0}]
    got = ledger.cost_record(rows)
    assert got["total_usd"] == 5.0
    assert got["by_seat"]["b#1"] == 4.0


def test_cost_record_total_is_none_only_when_nothing_was_priced():
    got = ledger.cost_record([{"seat": "a#0", "ok": True, "cost_usd": None}])
    assert got["total_usd"] is None and got["instrumented"] == 0


def test_a_bool_is_not_a_cost_in_the_record():
    got = ledger.cost_record([{"seat": "a#0", "ok": True, "cost_usd": True}])
    assert got["by_seat"]["a#0"] is None and got["total_usd"] is None


def test_seat_metrics_carries_the_cost_onto_the_row():
    rows = [{"seat": "citation#0", "ok": True, "cost_usd": 1.25,
             "payload": {"findings": []}}]
    metrics = ledger.seat_metrics(rows, {}, {})
    assert metrics["citation#0"]["cost_usd"] == 1.25
    rows[0]["cost_usd"] = None
    assert ledger.seat_metrics(rows, {}, {})["citation#0"]["cost_usd"] is None


def test_each_seats_row_gets_its_own_cost_and_not_the_last_seats():
    """The defect a one-seat test cannot see.

    The metrics loop iterates the per-seat accumulator, not the rows, so a
    cost read from the row variable there is whatever the row loop left
    behind -- the last seat's, for every seat.
    """
    rows = [{"seat": "a#0", "ok": True, "cost_usd": 1.0,
             "payload": {"findings": []}},
            {"seat": "b#1", "ok": True, "cost_usd": 2.0,
             "payload": {"findings": []}},
            {"seat": "c#2", "ok": True, "cost_usd": None,
             "payload": {"findings": []}}]
    metrics = ledger.seat_metrics(rows, {}, {})
    assert [metrics[s]["cost_usd"] for s in ("a#0", "b#1", "c#2")] == [1.0, 2.0, None]

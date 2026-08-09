import catalog
import ledger
import verify


def V(name, root="/r"):
    return verify.Verdict(verdict=name, root=root, checked_at_rev="abc",
                          detail={}, ms=1)


def A(**fields):
    return dict(fields)


def row(seat, assertions, ok=True):
    return {"seat": seat, "ok": ok, "permission": "read",
            "payload": {"findings": [
                {"assertion": x, "significance": "s", "confidence": 3,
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


def test_assertion_capable_is_false_only_for_a_web_only_seat():
    web_only = catalog.Seat(id="external", group="corroboration",
                            runtime="grok", permission="read",
                            tools=("web",), withhold=("x",))
    reader = catalog.Seat(id="refuter", group="independence", runtime="opus",
                          permission="read", tools=("read", "grep", "list"),
                          withhold=("x",))
    assert ledger.assertion_capable(web_only) is False
    assert ledger.assertion_capable(reader) is True


def test_assertion_capable_over_the_real_catalogue_excludes_only_external():
    seats = catalog.load()
    incapable = sorted(s.id for s in seats if not ledger.assertion_capable(s))
    assert incapable == ["external"]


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
    seats = {s.id: s for s in catalog.load()}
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
                          "command_result": 0}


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
    seats = {s.id: s for s in catalog.load()}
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

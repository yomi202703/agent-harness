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

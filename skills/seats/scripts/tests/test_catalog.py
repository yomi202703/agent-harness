import pytest

import catalog
import runtimes

GOOD = """
### Enumerate

```seat
id: enumerate
group: breadth
runtime: grok
permission: read
tools: read, grep
withhold: other seats' existence and results, main's hit
```

Seat that enumerates every path.

### refuter

```seat
id: refuter
group: independence
runtime: opus
permission: read
tools: read, grep
withhold: the reasoning of the grok seats
```

Seat that places the default as refuted.
"""


def test_parse_returns_every_seat_in_order():
    seats = catalog.parse(GOOD)
    assert [s.id for s in seats] == ["enumerate", "refuter"]


def test_parse_splits_tools_and_withhold_into_tuples():
    seats = catalog.parse(GOOD)
    assert seats[0].tools == ("read", "grep")
    assert seats[0].withhold == (
        "other seats' existence and results", "main's hit",
    )


def test_parse_keeps_runtime_and_permission():
    seats = catalog.parse(GOOD)
    assert seats[1].runtime == "opus"
    assert seats[1].permission == "read"


def test_missing_withhold_is_rejected_by_seat_id():
    text = GOOD.replace("withhold: the reasoning of the grok seats\n", "")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)
    assert "withhold" in str(exc.value)


def test_empty_withhold_is_rejected():
    text = GOOD.replace("withhold: the reasoning of the grok seats", "withhold:")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)


def test_duplicate_id_is_rejected():
    with pytest.raises(ValueError) as exc:
        catalog.parse(GOOD + GOOD)
    assert "enumerate" in str(exc.value)


def test_unknown_group_is_rejected():
    text = GOOD.replace("group: breadth", "group: vibes")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "vibes" in str(exc.value)


def test_unknown_runtime_is_rejected():
    text = GOOD.replace("runtime: opus", "runtime: gemini")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "gemini" in str(exc.value)


def test_absent_runtime_means_the_default_role():
    # The catalogue's fifteen ordinary seats write no runtime line at all.
    # Absent has to mean `default`, not "unset", or dropping the line from a
    # seat silently changes which vendor runs it.
    text = GOOD.replace("runtime: grok\n", "")
    seats = catalog.parse(text)
    assert seats[0].runtime == runtimes.DEFAULT_ROLE


def test_empty_runtime_is_still_rejected():
    # Optional is not the same as blank: a key written with nothing after it
    # is a typo, and inheriting the default would hide it.
    text = GOOD.replace("runtime: grok", "runtime:")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "runtime" in str(exc.value)


def test_unknown_permission_is_rejected():
    # Target the refuter seat only (unique runtime: opus) so enumerate stays valid.
    text = GOOD.replace(
        "runtime: opus\npermission: read\ntools: read, grep\n"
        "withhold: the reasoning of the grok seats",
        "runtime: opus\npermission: sudo\ntools: read, grep\n"
        "withhold: the reasoning of the grok seats",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "sudo" in str(exc.value)


def test_prose_outside_fences_is_ignored():
    seats = catalog.parse("preface\n\n" + GOOD + "\n\nafterword\n")
    assert len(seats) == 2


def test_shipped_catalogue_parses_and_covers_every_group():
    seats = catalog.load(catalog.DEFAULT_PATH)
    assert len(seats) >= 16
    assert {s.group for s in seats} == set(catalog.GROUPS)
    # The shipped catalogue names roles, not vendors: fifteen `default`, one
    # `contrast` (refuter), and `chatgpt` for the one seat whose product is
    # the point. A vendor name reappearing here is a fifteen-place edit
    # waiting to happen the next time a plan changes.
    assert sum(1 for s in seats if s.runtime == "contrast") == 1
    assert not [s for s in seats if s.runtime in ("grok", "opus", "codex")]
    assert sum(1 for s in seats if s.permission == "write") == 1
    assert all(s.withhold for s in seats)
    assert all(s.tools for s in seats)
    assert len({s.id for s in seats}) == len(seats)


def test_withhold_of_only_commas_and_whitespace_is_rejected():
    text = GOOD.replace(
        "withhold: the reasoning of the grok seats", "withhold: , , ,",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)
    assert "withhold" in str(exc.value)


def test_tools_of_only_commas_is_rejected():
    text = GOOD.replace(
        "tools: read, grep\nwithhold: the reasoning of the grok seats",
        "tools: ,,,\nwithhold: the reasoning of the grok seats",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)
    assert "tools" in str(exc.value)


def test_unclosed_fence_is_rejected():
    # GOOD has two closed seats; the third ```seat is the unclosed orphan.
    text = GOOD + "\n```seat\nid: orphan\ngroup: breadth\nruntime: grok\n"
    orphan_line = [i for i, ln in enumerate(text.splitlines(), 1) if ln == "```seat"][-1]
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert f"line {orphan_line}" in str(exc.value)


def test_seat_opener_used_as_closer_is_rejected():
    text = """```seat
id: a
group: breadth
runtime: grok
permission: read
tools: read
withhold: w1
```seat
id: b
group: breadth
runtime: grok
permission: read
tools: read
withhold: w2
```
"""
    # The second ```seat is consumed as a closer, so seat b never opens.
    bad_line = [i for i, ln in enumerate(text.splitlines(), 1) if ln == "```seat"][1]
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert f"line {bad_line}" in str(exc.value)


def test_crlf_parses_like_lf():
    crlf = GOOD.replace("\n", "\r\n")
    assert [s.id for s in catalog.parse(crlf)] == [s.id for s in catalog.parse(GOOD)]


def test_leading_bom_does_not_prevent_parsing():
    seats = catalog.parse("\ufeff" + GOOD)
    assert [s.id for s in seats] == ["enumerate", "refuter"]


def test_repeated_key_in_one_fence_is_rejected():
    text = GOOD.replace(
        "withhold: the reasoning of the grok seats",
        "withhold: first-scope\nwithhold: second-scope",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "withhold" in str(exc.value)


def test_check_exits_1_when_catalogue_has_no_seats(tmp_path, capsys):
    path = tmp_path / "empty.md"
    path.write_text("just prose, no fences\n", encoding="utf-8")
    assert catalog.main(["check", "--path", str(path)]) == 1
    err = capsys.readouterr().err
    assert "no seats found" in err


# --- fix pass 2: near-miss openers (D1) ---


def test_opener_with_trailing_text_raises_with_line_number():
    text = GOOD + "\n```seat please\nid: ghost\ngroup: breadth\nruntime: grok\npermission: read\ntools: read\nwithhold: w\n```\n"
    bad_line = [i for i, ln in enumerate(text.splitlines(), 1) if "```seat please" in ln][0]
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert f"line {bad_line}" in str(exc.value)


def test_opener_prefixed_with_zero_width_space_raises():
    zwsp = "\u200b"
    text = GOOD + f"\n{zwsp}```seat\nid: ghost\ngroup: breadth\nruntime: grok\npermission: read\ntools: read\nwithhold: w\n```\n"
    bad_line = [i for i, ln in enumerate(text.splitlines(), 1) if "```seat" in ln and ln != "```seat"][-1]
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert f"line {bad_line}" in str(exc.value)


def test_indented_opener_raises():
    text = GOOD + "\n  ```seat\nid: ghost\ngroup: breadth\nruntime: grok\npermission: read\ntools: read\nwithhold: w\n```\n"
    bad_line = [i for i, ln in enumerate(text.splitlines(), 1) if ln.startswith("  ```seat")][0]
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert f"line {bad_line}" in str(exc.value)


# --- fix pass 2: format-only tokens (D2) ---


def test_withhold_of_only_zero_width_space_is_rejected():
    text = GOOD.replace(
        "withhold: the reasoning of the grok seats", "withhold: \u200b",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)
    assert "withhold" in str(exc.value)


def test_tools_of_only_zero_width_joiner_is_rejected():
    text = GOOD.replace(
        "tools: read, grep\nwithhold: the reasoning of the grok seats",
        "tools: \u200d\nwithhold: the reasoning of the grok seats",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)
    assert "tools" in str(exc.value)


# --- fix pass 2: zero-seat gate on load (D3) ---


def test_load_prose_only_file_raises(tmp_path):
    path = tmp_path / "prose.md"
    path.write_text("just prose, no fences\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        catalog.load(path)
    assert "no seats" in str(exc.value).lower()


def test_list_exits_1_when_catalogue_has_no_seats(tmp_path):
    path = tmp_path / "prose.md"
    path.write_text("just prose, no fences\n", encoding="utf-8")
    assert catalog.main(["list", "--path", str(path)]) == 1


# --- fix pass 2: duplicate key names seat (D4) ---


def test_duplicate_key_error_names_seat_id():
    text = GOOD.replace(
        "withhold: the reasoning of the grok seats",
        "withhold: first-scope\nwithhold: second-scope",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)
    assert "withhold" in str(exc.value)


# --- fix pass 2: CR and doubled BOM (D5) ---


def test_bare_cr_inside_value_is_kept():
    text = GOOD.replace(
        "withhold: the reasoning of the grok seats",
        "withhold: aa\rbb,cc",
    )
    seats = catalog.parse(text)
    assert seats[1].id == "refuter"
    assert seats[1].withhold == ("aa\rbb", "cc")


def test_doubled_leading_bom_still_parses():
    # Doubled BOM immediately before ```seat (stripping only one would hide it).
    one = (
        "```seat\n"
        "id: enumerate\n"
        "group: breadth\n"
        "runtime: grok\n"
        "permission: read\n"
        "tools: read, grep\n"
        "withhold: scope-a\n"
        "```\n"
    )
    seats = catalog.parse("\ufeff\ufeff" + one)
    assert [s.id for s in seats] == ["enumerate"]


# --- fix pass 1: D9 seat id must be a safe filename / CLI token ------------


def _one_seat(seat_id):
    return f"""```seat
id: {seat_id}
group: breadth
runtime: grok
permission: read
tools: read
withhold: scope
```
"""


def test_unsafe_seat_id_with_slash_is_rejected():
    with pytest.raises(ValueError) as exc:
        catalog.parse(_one_seat("foo/bar"))
    assert "foo/bar" in str(exc.value)


def test_unsafe_seat_id_hidden_is_rejected():
    with pytest.raises(ValueError) as exc:
        catalog.parse(_one_seat(".hidden"))
    assert ".hidden" in str(exc.value)


def test_unsafe_seat_id_with_space_is_rejected():
    with pytest.raises(ValueError) as exc:
        catalog.parse(_one_seat("has space"))
    assert "has space" in str(exc.value)


def test_unsafe_seat_id_with_null_byte_is_rejected():
    with pytest.raises(ValueError) as exc:
        catalog.parse(_one_seat("bad\x00id"))
    msg = str(exc.value)
    assert "bad" in msg or "\\x00" in msg or "\x00" in msg


def test_seat_id_starting_with_hyphen_is_rejected():
    with pytest.raises(ValueError) as exc:
        catalog.parse(_one_seat("-leading"))
    assert "-leading" in str(exc.value)


def test_safe_seat_ids_still_parse():
    text = _one_seat("enumerate") + "\n" + _one_seat("cold-read")
    # cold-read may not be in shipped catalogue but is a safe form
    seats = catalog.parse(text)
    assert [s.id for s in seats] == ["enumerate", "cold-read"]


# --- tools vocabulary + material field ---


def test_tools_token_outside_vocabulary_raises_naming_seat_and_token():
    text = GOOD.replace(
        "tools: read, grep\nwithhold: the reasoning of the grok seats",
        "tools: read, bash\nwithhold: the reasoning of the grok seats",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    msg = str(exc.value)
    assert "refuter" in msg
    assert "bash" in msg


def test_every_vocabulary_token_is_accepted():
    tokens = ",".join(catalog.TOOLS)
    text = f"""```seat
id: alltools
group: breadth
runtime: grok
permission: read
tools: {tokens}
withhold: scope
```
"""
    seats = catalog.parse(text)
    assert seats[0].tools == catalog.TOOLS


def test_material_is_optional_and_defaults_to_empty_tuple():
    seats = catalog.parse(GOOD)
    assert seats[0].material == ()
    assert seats[1].material == ()


def test_material_parses_to_tuple_and_rejects_empty_after_split():
    text = GOOD.replace(
        "tools: read, grep\nwithhold: the reasoning of the grok seats",
        "tools: read, grep\nmaterial: scar-dict, findings\n"
        "withhold: the reasoning of the grok seats",
    )
    seats = catalog.parse(text)
    assert seats[1].material == ("scar-dict", "findings")

    empty = GOOD.replace(
        "tools: read, grep\nwithhold: the reasoning of the grok seats",
        "tools: read, grep\nmaterial: , ,\n"
        "withhold: the reasoning of the grok seats",
    )
    with pytest.raises(ValueError) as exc:
        catalog.parse(empty)
    msg = str(exc.value)
    assert "refuter" in msg
    assert "material" in msg


def test_shipped_catalogue_has_seventeen_seats_with_valid_tools():
    seats = catalog.load(catalog.DEFAULT_PATH)
    assert len(seats) == 17
    for seat in seats:
        assert seat.tools, f"{seat.id} has empty tools"
        for token in seat.tools:
            assert token in catalog.TOOLS, (
                f"{seat.id}: tools token {token!r} not in vocabulary"
            )

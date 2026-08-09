import os

import pytest

import verify


def write(tmp_path, name, text):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def a(**fields):
    """A flat assertion with only the named fields set."""
    return dict(fields)


def test_text_at_held_on_an_exact_line(tmp_path):
    write(tmp_path, "plan.py", "x = 1\nMAX_INSPECT = 12\ny = 2\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=2, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 1
    assert v.detail["hits"] == ["plan.py:2"]


def test_text_at_held_on_a_substring_of_the_line(tmp_path):
    write(tmp_path, "plan.py", "    MAX_INSPECT = 12  # the cap\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=1, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "held"


def test_text_at_keeps_leading_indent_and_strips_trailing_space(tmp_path):
    write(tmp_path, "f.py", "    indented body   \n")
    held = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="    indented"),
        str(tmp_path))
    assert held.verdict == "held"
    trailing = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="indented body"),
        str(tmp_path))
    assert trailing.verdict == "held"


def test_text_at_refuted_when_the_line_says_something_else(tmp_path):
    write(tmp_path, "plan.py", "MAX_INSPECT = 99\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=1, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "refuted"
    assert v.detail["actual"] == "MAX_INSPECT = 99"


def test_text_at_refuted_when_the_file_is_missing(tmp_path):
    v = verify.verify_one(
        a(type="text_at", path="gone.py", line=1, text="anything at all"),
        str(tmp_path))
    assert v.verdict == "refuted"


def test_text_at_refuted_when_the_line_is_past_the_end(tmp_path):
    write(tmp_path, "f.py", "one line only\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=40, text="one line only"),
        str(tmp_path))
    assert v.verdict == "refuted"


def test_text_at_line_range_matches_any_line_in_it(tmp_path):
    write(tmp_path, "f.py", "a\nb\nNEEDLE HERE ok\nd\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=2, line_end=4,
          text="NEEDLE HERE ok"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["hits"] == ["f.py:3"]


def test_text_at_malformed_when_text_is_too_short(tmp_path):
    write(tmp_path, "f.py", "abc\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="abc"), str(tmp_path))
    assert v.verdict == "malformed:text_too_short"


def test_text_at_counts_non_space_characters_for_the_minimum(tmp_path):
    write(tmp_path, "f.py", "a b c d e f g h\n")
    # 8 non-space characters space over 15 -- long enough.
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="a b c d e f g h"),
        str(tmp_path))
    assert v.verdict == "held"


def test_text_at_malformed_without_a_path(tmp_path):
    v = verify.verify_one(
        a(type="text_at", line=1, text="something long"), str(tmp_path))
    assert v.verdict == "malformed:missing_field_for_type"


def test_unknown_type_is_malformed(tmp_path):
    v = verify.verify_one(a(type="teleport", path="f.py"), str(tmp_path))
    assert v.verdict == "malformed:unknown_type"


def test_null_assertion_is_interpretive(tmp_path):
    v = verify.verify_one(None, str(tmp_path))
    assert v.verdict == "interpretive"


def test_path_escaping_the_root_is_out_of_scope(tmp_path):
    for bad in ("../etc/passwd", "/etc/passwd", "sub/../../x"):
        v = verify.verify_one(
            a(type="text_at", path=bad, line=1, text="root:x:0:0:root"),
            str(tmp_path))
        assert v.verdict == "unverifiable:out_of_scope", bad


def test_symlink_escaping_the_root_is_out_of_scope(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret content here\n", encoding="utf-8")
    os.symlink(str(outside), str(tmp_path / "link.txt"))
    v = verify.verify_one(
        a(type="text_at", path="link.txt", line=1, text="secret content here"),
        str(tmp_path))
    assert v.verdict == "unverifiable:out_of_scope"


def test_file_over_the_size_budget_is_unverifiable(tmp_path):
    big = tmp_path / "big.bin"
    big.write_bytes(b"x" * (verify.MAX_FILE_BYTES + 1))
    v = verify.verify_one(
        a(type="text_at", path="big.bin", line=1, text="xxxxxxxxxx"),
        str(tmp_path))
    assert v.verdict == "unverifiable:file_too_large"


def test_verdict_carries_root_rev_and_timing(tmp_path):
    write(tmp_path, "f.py", "the needle line\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="the needle line"),
        str(tmp_path))
    assert v.root == str(tmp_path)
    assert isinstance(v.checked_at_rev, str) and v.checked_at_rev
    assert isinstance(v.ms, int) and v.ms >= 0

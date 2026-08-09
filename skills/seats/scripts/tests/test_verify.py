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


# --- Task 5 fix: Part A acceptance locks ------------------------------------


def test_path_with_embedded_nul_is_out_of_scope_not_a_crash(tmp_path):
    write(tmp_path, "f.py", "something long enough\n")
    v = verify.verify_one(
        a(type="text_at", path="a\x00b", line=1, text="something long enough"),
        str(tmp_path))
    assert v.verdict == "unverifiable:out_of_scope"
    assert v.detail["path"] == "a\x00b"


def test_non_string_type_is_malformed_unknown_type_not_a_crash(tmp_path):
    v = verify.verify_one(a(type=["text_at"]), str(tmp_path))
    assert v.verdict == "malformed:unknown_type"
    assert v.detail["type"] == ["text_at"]


def test_line_end_zero_is_bad_line_range_not_silent_fallback(tmp_path):
    write(tmp_path, "plan.py", "x = 1\nMAX_INSPECT = 12\ny = 2\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=2, line_end=0,
          text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "malformed:bad_line_range"
    assert v.detail["line"] == 2
    assert v.detail["line_end"] == 0


def test_absent_line_end_still_falls_back_to_start(tmp_path):
    write(tmp_path, "plan.py", "x = 1\nMAX_INSPECT = 12\ny = 2\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=2, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "held"


def test_null_line_end_still_falls_back_to_start(tmp_path):
    write(tmp_path, "plan.py", "x = 1\nMAX_INSPECT = 12\ny = 2\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=2, line_end=None,
          text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "held"


def test_bool_line_is_malformed_missing_field(tmp_path):
    write(tmp_path, "f.py", "x = 1\n")
    for bad in (True, False):
        v = verify.verify_one(
            a(type="text_at", path="f.py", line=bad, text="something long"),
            str(tmp_path))
        assert v.verdict == "malformed:missing_field_for_type", bad


def test_bool_line_end_is_malformed_missing_field(tmp_path):
    write(tmp_path, "f.py", "x = 1\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, line_end=True,
          text="something long"),
        str(tmp_path))
    assert v.verdict == "malformed:missing_field_for_type"


def test_path_naming_a_directory_is_refuted(tmp_path):
    (tmp_path / "adir").mkdir()
    v = verify.verify_one(
        a(type="text_at", path="adir", line=1, text="something long"),
        str(tmp_path))
    assert v.verdict == "refuted"
    assert "directory" in v.detail["reason"]
    assert v.detail["path"] == "adir"


# --- Task 5 fix: Part B guard locks -----------------------------------------


def test_text_padded_with_spaces_is_still_too_short(tmp_path):
    # Total length 8, non-space count 3. A plain len() check would pass this.
    write(tmp_path, "f.py", "abc     \n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="abc     "),
        str(tmp_path))
    assert v.verdict == "malformed:text_too_short"
    assert v.detail["nonspace"] == 3


def test_absolute_path_inside_root_is_still_out_of_scope(tmp_path):
    write(tmp_path, "plan.py", "MAX_INSPECT = 12\n")
    inside = str(tmp_path / "plan.py")
    assert os.path.isabs(inside)
    v = verify.verify_one(
        a(type="text_at", path=inside, line=1, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "unverifiable:out_of_scope"


def test_non_object_assertion_is_malformed_not_an_object(tmp_path):
    for bad in (["not", "an", "object"], "a string", 42):
        v = verify.verify_one(bad, str(tmp_path))
        assert v.verdict == "malformed:not_an_object", bad


def test_needle_trailing_whitespace_is_stripped_for_match(tmp_path):
    write(tmp_path, "f.py", "NEEDLE HERE ok\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="NEEDLE HERE ok   "),
        str(tmp_path))
    assert v.verdict == "held"


def test_file_line_trailing_whitespace_is_stripped_for_match(tmp_path):
    write(tmp_path, "f.py", "NEEDLE HERE ok   \n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="NEEDLE HERE ok"),
        str(tmp_path))
    assert v.verdict == "held"


def test_line_zero_is_bad_line_range(tmp_path):
    write(tmp_path, "f.py", "something long enough\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=0, text="something long enough"),
        str(tmp_path))
    assert v.verdict == "malformed:bad_line_range"
    assert v.detail["line"] == 0


# --- Task 6: rg-backed types ------------------------------------------------


def test_rg_argv_is_the_pinned_invocation():
    argv = verify.rg_argv("NEEDLE", "/abs/scope", word=True, unit="matches")
    assert argv[0] == "rg"
    for flag in ("--no-config", "--no-require-git", "--no-ignore", "--hidden",
                 "--no-binary", "--fixed-strings", "--word-regexp"):
        assert flag in argv, flag
    assert "--glob" in argv and "!.git/" in argv
    assert "--count-matches" in argv
    # The pattern must sit after the -- separator so a pattern that starts
    # with a dash is a pattern, not a flag.
    sep = argv.index("--")
    assert argv[sep + 1] == "NEEDLE"
    assert argv[sep + 2] == "/abs/scope"


def test_rg_argv_count_flag_follows_the_unit():
    for unit, flag in (("matches", "--count-matches"),
                       ("matching_lines", "--count"),
                       ("matching_files", "--files-with-matches")):
        assert flag in verify.rg_argv("p", "/s", word=False, unit=unit)


def test_rg_argv_omits_word_regexp_for_literal_match():
    assert "--word-regexp" not in verify.rg_argv(
        "p", "/s", word=False, unit="matches")


def test_symbol_present_held(tmp_path):
    write(tmp_path, "a.py", "value = compute_total()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 1


def test_symbol_present_refuted_when_absent(tmp_path):
    write(tmp_path, "a.py", "value = 1\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "refuted"


def test_symbol_absent_is_the_mirror(tmp_path):
    write(tmp_path, "a.py", "value = 1\n")
    held = verify.verify_one(
        a(type="symbol_absent", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert held.verdict == "held"
    write(tmp_path, "b.py", "compute_total()\n")
    refuted = verify.verify_one(
        a(type="symbol_absent", scope=".", symbol="compute_total"),
        str(tmp_path))
    assert refuted.verdict == "refuted"


def test_symbol_word_match_does_not_match_a_substring(tmp_path):
    write(tmp_path, "a.py", "compute_total_v2()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total",
          match="word"),
        str(tmp_path))
    assert v.verdict == "refuted"


def test_symbol_literal_match_does_match_a_substring(tmp_path):
    write(tmp_path, "a.py", "compute_total_v2()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total",
          match="literal"),
        str(tmp_path))
    assert v.verdict == "held"


def test_symbol_finds_hits_inside_comments_and_strings(tmp_path):
    # Stated limitation, not a bug: no parser, so a comment counts.
    write(tmp_path, "a.py", '# TODO: call compute_total\ns = "compute_total"\n')
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 2


def test_symbol_shorter_than_three_characters_is_malformed(tmp_path):
    write(tmp_path, "a.py", "xy\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="xy"), str(tmp_path))
    assert v.verdict == "malformed:symbol_too_short"


def test_search_finds_ignored_and_hidden_files(tmp_path):
    write(tmp_path, ".gitignore", "vendor/\n")
    write(tmp_path, "vendor/dep.py", "compute_total()\n")
    write(tmp_path, ".hidden.py", "compute_total()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope=".", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 2


def test_count_relation_held(tmp_path):
    write(tmp_path, "cat.md", "group: independence\ngroup: breadth\n")
    v = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: independence",
          match="literal", relation="==", value=1, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["count"] == 1


def test_count_relation_refuted_reports_the_real_count(tmp_path):
    write(tmp_path, "cat.md", "group: breadth\ngroup: breadth\n")
    v = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: breadth",
          match="literal", relation="==", value=1, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "refuted"
    assert v.detail["count"] == 2


def test_count_relation_zero_is_a_real_count_not_an_error(tmp_path):
    write(tmp_path, "cat.md", "nothing here\n")
    v = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: breadth",
          match="literal", relation="==", value=0, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["count"] == 0


def test_count_relation_all_six_operators(tmp_path):
    write(tmp_path, "f.md", "aaa\naaa\naaa\n")
    cases = [("==", 3, "held"), ("!=", 3, "refuted"), ("<", 4, "held"),
             ("<=", 3, "held"), (">", 2, "held"), (">=", 4, "refuted")]
    for relation, value, want in cases:
        v = verify.verify_one(
            a(type="count_relation", scope="f.md", pattern="aaa",
              match="literal", relation=relation, value=value,
              unit="matching_lines"),
            str(tmp_path))
        assert v.verdict == want, f"{relation} {value}"


def test_count_relation_rejects_an_unknown_operator(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="=~", value=1, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "malformed:bad_relation"


def test_count_relation_rejects_an_unknown_unit(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="==", value=1, unit="furlongs"),
        str(tmp_path))
    assert v.verdict == "malformed:bad_unit"


def test_scope_escaping_the_root_is_out_of_scope(tmp_path):
    v = verify.verify_one(
        a(type="symbol_present", scope="../", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "unverifiable:out_of_scope"

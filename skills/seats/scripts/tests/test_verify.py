import ast
import os
import pathlib
import urllib.request

import pytest

import catalog
import dispatch
import verify

SEATS = {s.id: s for s in catalog.load(catalog.DEFAULT_PATH)}


class _FakeResult:
    def __init__(self, ok, payload, error, label):
        self.ok = ok
        self.payload = payload
        self.error = error
        self.label = label
        self.resumes = 0
        self.cost_usd = None
        self.invocations = 1
        self.session_id = None
        self.tokens = None


def write(root, name, text):
    path = os.path.join(str(root), name)
    os.makedirs(os.path.dirname(path) or str(root), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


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


def test_absolute_path_inside_root_resolves(tmp_path):
    # An absolute path is judged by where it lands, not by its spelling. This
    # test used to assert the opposite (as
    # test_absolute_path_inside_root_is_still_out_of_scope, added 5f9cd1e0 as
    # one of five "untested guards"), which pinned the behaviour without
    # stating a reason for it. The reason to change it is measured: 1601 of
    # 3159 scored findings in the whole seats-rounds record were
    # unverifiable:out_of_scope, all 1601 named an absolute path, and 1552 of
    # those named a file inside the root the verdict itself recorded
    # (d-ah-20261001-135440).
    write(tmp_path, "plan.py", "MAX_INSPECT = 12\n")
    inside = str(tmp_path / "plan.py")
    assert os.path.isabs(inside)
    v = verify.verify_one(
        a(type="text_at", path=inside, line=1, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "held"


def test_absolute_path_outside_the_root_is_still_out_of_scope(tmp_path):
    outside = tmp_path.parent / "not-in-the-root.txt"
    outside.write_text("secret content here\n", encoding="utf-8")
    v = verify.verify_one(
        a(type="text_at", path=str(outside), line=1,
          text="secret content here"),
        str(tmp_path))
    assert v.verdict == "unverifiable:out_of_scope"


def test_absolute_path_that_is_a_symlink_out_of_the_root_is_out_of_scope(
        tmp_path):
    # The containment test is the boundary, and it runs on the realpath, so
    # accepting the spelling does not accept a link that leaves the tree.
    outside = tmp_path.parent / "linked-away.txt"
    outside.write_text("secret content here\n", encoding="utf-8")
    link = tmp_path / "link.txt"
    os.symlink(str(outside), str(link))
    v = verify.verify_one(
        a(type="text_at", path=str(link), line=1, text="secret content here"),
        str(tmp_path))
    assert v.verdict == "unverifiable:out_of_scope"


def test_tilde_path_is_out_of_scope_not_a_missing_file(tmp_path):
    # Nothing here expands ~, so `~/a/b` used to join into `<root>/~/a/b`,
    # which realpaths inside the root and then fails to open: a spelling
    # charged to the seat as `refuted: file not found`, the one verdict a
    # panel is read for.
    for bad in ("~/plan.py", "~", "~root/x"):
        v = verify.verify_one(
            a(type="text_at", path=bad, line=1, text="MAX_INSPECT = 12"),
            str(tmp_path))
        assert v.verdict == "unverifiable:out_of_scope", bad


def test_resolve_in_root_accepts_inside_and_refuses_outside(tmp_path):
    root = str(tmp_path)
    write(tmp_path, "f.py", "x\n")
    assert verify.resolve_in_root(root, "f.py")
    assert verify.resolve_in_root(root, str(tmp_path / "f.py"))
    assert verify.resolve_in_root(root, root) == os.path.realpath(root)
    assert verify.resolve_in_root(root, "/etc/passwd") is None
    assert verify.resolve_in_root(root, "~/f.py") is None
    assert verify.resolve_in_root(root, "") is None
    assert verify.resolve_in_root(root, None) is None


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
                 "--text", "--encoding=none", "--fixed-strings",
                 "--word-regexp", "--vimgrep", "--null"):
        assert flag in argv, flag
    assert "--glob" in argv and "!.git/" in argv
    # Exact order of the pin set before optional --word-regexp and --.
    # --null after --vimgrep is load-bearing: without it the parse is ambiguous.
    # --encoding=none after --text: default auto sniffs a BOM and transcodes.
    pin = [
        "rg", "--no-config", "--no-require-git", "--no-ignore", "--hidden",
        "--text", "--encoding=none", "--glob", "!.git/", "--fixed-strings",
        "--vimgrep", "--null",
        "--word-regexp", "--", "NEEDLE", "/abs/scope",
    ]
    assert argv == pin
    # Count-mode flags are gone: one vimgrep invocation yields count + hits.
    for flag in ("--count-matches", "--count", "--files-with-matches",
                 "--no-binary", "--json"):
        assert flag not in argv, flag
    # The pattern must sit after the -- separator so a pattern that starts
    # with a dash is a pattern, not a flag.
    sep = argv.index("--")
    assert argv[sep + 1] == "NEEDLE"
    assert argv[sep + 2] == "/abs/scope"


def test_rg_argv_unit_does_not_change_the_flags():
    # unit is applied when tallying vimgrep lines, not as an rg flag.
    base = verify.rg_argv("p", "/s", word=False, unit="matches")
    for unit in ("matches", "matching_lines", "matching_files"):
        assert verify.rg_argv("p", "/s", word=False, unit=unit) == base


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
    assert v.detail["match_count"] == 1


def test_count_relation_refuted_reports_the_real_count(tmp_path):
    write(tmp_path, "cat.md", "group: breadth\ngroup: breadth\n")
    v = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: breadth",
          match="literal", relation="==", value=1, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "refuted"
    assert v.detail["match_count"] == 2


def test_count_relation_zero_is_a_real_count_not_an_error(tmp_path):
    write(tmp_path, "cat.md", "nothing here\n")
    v = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: breadth",
          match="literal", relation="==", value=0, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 0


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


# --- Task 6 fix: Part A acceptance locks ------------------------------------


def test_missing_scope_is_refuted_for_all_three_rg_types(tmp_path):
    # A scope the seat named that is not on disk is the seat's error, same
    # charge text_at already makes for a missing path. symbol_absent must not
    # get held for inventing a filename that does not exist.
    write(tmp_path, "a.py", "compute_total()\n")
    for kind in ("symbol_present", "symbol_absent", "count_relation"):
        fields = dict(type=kind, scope="nope", symbol="compute_total")
        if kind == "count_relation":
            fields = dict(type=kind, scope="nope", pattern="compute_total",
                          match="literal", relation="==", value=0,
                          unit="matching_lines")
        v = verify.verify_one(a(**fields), str(tmp_path))
        assert v.verdict == "refuted", kind
        assert "scope" in v.detail.get("reason", "") or v.detail.get("scope") == "nope", kind


def test_oversized_single_file_scope_is_file_too_large(tmp_path, monkeypatch):
    # _scope_ok only walked directories; a single large file went straight to
    # rg and could return held. Cap the budget for the test instead of writing
    # 8 MiB.
    monkeypatch.setattr(verify, "MAX_FILE_BYTES", 64)
    write(tmp_path, "big.py", "x" * 200 + "\ncompute_total()\n")
    for kind, fields in (
        ("symbol_present",
         dict(type="symbol_present", scope="big.py", symbol="compute_total")),
        ("count_relation",
         dict(type="count_relation", scope="big.py", pattern="compute_total",
              match="literal", relation="==", value=1,
              unit="matching_lines")),
    ):
        v = verify.verify_one(a(**fields), str(tmp_path))
        assert v.verdict == "unverifiable:file_too_large", kind
        assert v.detail["bytes"] > 64, kind


def test_search_error_verdict_is_bounded_not_raw_stderr(tmp_path, monkeypatch):
    # The verdict vocabulary must stay groupable: unverifiable:search_error
    # only. Raw stderr (paths, colons, newlines) belongs in detail.
    write(tmp_path, "a.py", "compute_total()\n")
    # Warm the rev cache so monkeypatching subprocess.run cannot break git_rev.
    verify.git_rev(str(tmp_path))

    def boom(*_args, **_kwargs):
        raise OSError(
            "rg: /private/var/tmp/noperm: Permission denied (os error 13)")

    monkeypatch.setattr(verify.subprocess, "run", boom)
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "unverifiable:search_error"
    assert "Permission denied" in str(v.detail.get("error", ""))


def test_search_timeout_verdict_is_bounded(tmp_path, monkeypatch):
    write(tmp_path, "a.py", "compute_total()\n")
    verify.git_rev(str(tmp_path))

    def hang(*_args, **_kwargs):
        raise verify.subprocess.TimeoutExpired(cmd=["rg"], timeout=1)

    monkeypatch.setattr(verify.subprocess, "run", hang)
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "unverifiable:search_timeout"


def test_empty_unit_is_bad_unit_not_silent_default(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="==", value=1, unit=""),
        str(tmp_path))
    assert v.verdict == "malformed:bad_unit"
    assert v.detail["unit"] == ""


def test_non_string_unit_is_bad_unit(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="==", value=1, unit=1),
        str(tmp_path))
    assert v.verdict == "malformed:bad_unit"
    assert v.detail["unit"] == 1


def test_absent_unit_still_falls_back_to_default(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="==", value=1),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["unit"] == verify.DEFAULT_UNIT


def test_null_unit_still_falls_back_to_default(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="==", value=1, unit=None),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["unit"] == verify.DEFAULT_UNIT


# --- Task 6 fix: Part B guard locks -----------------------------------------


def _force_search_failure(monkeypatch):
    """Make _run_rg report that the search could not run.

    Returns the post-A3 shape (None, reason, detail). Call sites that still
    unpack two values will raise; that is itself a signal the A3 change is
    incomplete. After A3, a missing code-is-None guard is what these tests pin.
    """
    def fail(*_args, **_kwargs):
        return None, "search_error", {"error": "forced failure"}

    monkeypatch.setattr(verify, "_run_rg", fail)


def test_search_failure_is_unverifiable_for_symbol_present(tmp_path, monkeypatch):
    write(tmp_path, "a.py", "compute_total()\n")
    _force_search_failure(monkeypatch)
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "unverifiable:search_error"


def test_search_failure_is_unverifiable_for_symbol_absent(tmp_path, monkeypatch):
    # None is not 0. Without the code-is-None guard, present = (None == 0) is
    # False and symbol_absent returns held -- a false confidence row.
    write(tmp_path, "a.py", "value = 1\n")
    _force_search_failure(monkeypatch)
    v = verify.verify_one(
        a(type="symbol_absent", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "unverifiable:search_error"
    assert v.verdict != "held"


def test_search_failure_is_unverifiable_for_count_relation(tmp_path, monkeypatch):
    write(tmp_path, "f.md", "aaa\n")
    _force_search_failure(monkeypatch)
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="==", value=0, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "unverifiable:search_error"
    assert v.verdict != "held"


def test_rg_exit_status_two_is_search_error(tmp_path, monkeypatch):
    """rg exit >= 2 is search_error; capture is bytes and detail["error"] is str.

    Pins the capture layer (no text=True) and that the error detail is a
    decoded str, not raw bytes. Passes only when production captures bytes
    and decodes stderr into detail.
    """
    write(tmp_path, "a.py", "compute_total()\n")
    verify.git_rev(str(tmp_path))

    class FakeProc:
        returncode = 2
        stdout = b""
        stderr = b"rg: something went wrong: exit 2\n"

    calls = []

    def fake_run(*args, **kwargs):
        calls.append(kwargs)
        return FakeProc()

    monkeypatch.setattr(verify.subprocess, "run", fake_run)
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "unverifiable:search_error"
    assert calls, "expected subprocess.run to be called for rg"
    # Capture must be bytes: text=True would mean universal newlines +
    # strict UTF-8, which is the contract this layer rejected.
    assert calls[0].get("capture_output") is True
    assert calls[0].get("text") is not True
    assert "errors" not in calls[0] or calls[0].get("errors") is None
    err = v.detail.get("error")
    assert isinstance(err, str), type(err)
    assert "something went wrong" in err


def test_directory_scope_over_file_cap_is_scope_too_large(tmp_path, monkeypatch):
    monkeypatch.setattr(verify, "MAX_SCOPE_FILES", 2)
    write(tmp_path, "d/a.py", "compute_total()\n")
    write(tmp_path, "d/b.py", "compute_total()\n")
    write(tmp_path, "d/c.py", "compute_total()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="d", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "unverifiable:scope_too_large"
    assert v.detail["files"] > 2


def test_bool_value_is_malformed_missing_field(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="==", value=True, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "malformed:missing_field_for_type"


# --- Task 6 fix round 2: F1 unhashable keys, F2 EACCES vs ENOENT -------------


def test_unhashable_unit_is_malformed_bad_unit_not_a_crash(tmp_path):
    # Task 4's payload floor does not validate assertion contents. A list unit
    # is an expected arrival; `unit not in COUNT_UNITS` must not take the pass
    # down with TypeError.
    write(tmp_path, "f.md", "aaa\n")
    for unit in ([], {}, set()):
        v = verify.verify_one(
            a(type="count_relation", scope="f.md", pattern="aaa",
              match="literal", relation="==", value=1, unit=unit),
            str(tmp_path))
        assert v.verdict == "malformed:bad_unit", unit
        assert v.detail["unit"] == unit


def test_unhashable_relation_is_malformed_bad_relation_not_a_crash(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    for relation in ([], {}, set()):
        v = verify.verify_one(
            a(type="count_relation", scope="f.md", pattern="aaa",
              match="literal", relation=relation, value=1,
              unit="matching_lines"),
            str(tmp_path))
        assert v.verdict == "malformed:bad_relation", relation
        assert v.detail["relation"] == relation


def test_file_under_unreadable_dir_is_unverifiable_unreadable(tmp_path):
    # os.path.exists reports EACCES as absence; the seat must not be charged
    # refuted for a real file the environment will not let us open. Skip as
    # root: a root process can read a 000 directory and the test measures
    # nothing.
    if os.geteuid() == 0:
        pytest.skip("root can read mode-000 directories")
    noperm = tmp_path / "noperm"
    noperm.mkdir()
    write(tmp_path, "noperm/x.py", "compute_total()\n")
    noperm.chmod(0o000)
    try:
        cases = [
            ("symbol_present",
             dict(type="symbol_present", scope="noperm/x.py",
                  symbol="compute_total")),
            ("symbol_absent",
             dict(type="symbol_absent", scope="noperm/x.py",
                  symbol="compute_total")),
            ("count_relation",
             dict(type="count_relation", scope="noperm/x.py",
                  pattern="compute_total", match="literal", relation="==",
                  value=1, unit="matching_lines")),
            ("text_at",
             dict(type="text_at", path="noperm/x.py", line=1,
                  text="compute_total()")),
        ]
        for kind, fields in cases:
            v = verify.verify_one(a(**fields), str(tmp_path))
            assert v.verdict == "unverifiable:unreadable", kind
            assert "error" in v.detail, kind
    finally:
        noperm.chmod(0o700)


def test_genuinely_absent_path_stays_refuted_for_all_four(tmp_path):
    # Both halves of the errno split: only ENOENT/ENOTDIR charge the seat.
    # A test for only the EACCES half would pass on an implementation that
    # returned unverifiable:unreadable for everything.
    write(tmp_path, "a.py", "compute_total()\n")
    for kind in ("symbol_present", "symbol_absent", "count_relation"):
        fields = dict(type=kind, scope="nope", symbol="compute_total")
        if kind == "count_relation":
            fields = dict(type=kind, scope="nope", pattern="compute_total",
                          match="literal", relation="==", value=0,
                          unit="matching_lines")
        v = verify.verify_one(a(**fields), str(tmp_path))
        assert v.verdict == "refuted", kind
        assert "scope" in v.detail.get("reason", "") or v.detail.get(
            "scope") == "nope", kind
    v = verify.verify_one(
        a(type="text_at", path="gone.py", line=1, text="anything at all"),
        str(tmp_path))
    assert v.verdict == "refuted"
    assert v.detail.get("reason") == "file not found"


# --- Task 7: command_result + allow-list ------------------------------------

COMMAND_SEATS = ("execute", "repro")


def test_command_result_held_on_exit_and_contains(tmp_path):
    write(tmp_path, "hello.txt", "the expected content\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
          expect_stream="stdout", expect_contains="expected content"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_command_result_refuted_when_the_output_differs(tmp_path):
    write(tmp_path, "hello.txt", "something else\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
          expect_stream="stdout", expect_contains="expected content"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "refuted"


def test_command_result_refuted_on_the_wrong_exit_code(tmp_path):
    v = verify.verify_one(
        a(type="command_result", argv=["ls", "nope-not-here"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "refuted"
    assert v.detail["exit"] != 0


def test_command_result_from_any_other_seat_is_malformed(tmp_path):
    for seat in ("refuter", "citation", "implement", None):
        v = verify.verify_one(
            a(type="command_result", argv=["ls"], expect_exit=0),
            str(tmp_path), seat_id=seat)
        assert v.verdict == "malformed:command_not_permitted_for_seat", seat


def test_command_outside_the_allowlist_is_malformed(tmp_path):
    for argv in (["python3", "-c", "print(1)"], ["node", "-e", "1"],
                 ["curl", "https://example.com"], ["sh", "-c", "ls"]):
        v = verify.verify_one(
            a(type="command_result", argv=argv, expect_exit=0),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:command_not_allowed", argv


def test_git_write_subcommands_are_refused(tmp_path):
    for sub in ("commit", "push", "checkout", "reset", "clean", "worktree"):
        v = verify.verify_one(
            a(type="command_result", argv=["git", sub], expect_exit=0),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:command_not_allowed", sub


def test_git_worktree_list_is_allowed_but_bare_worktree_is_not(tmp_path):
    assert verify.command_permitted(
        ["git", "worktree", "list"], verify.DEFAULT_ALLOWLIST) is None
    assert verify.command_permitted(
        ["git", "worktree", "add", "x"], verify.DEFAULT_ALLOWLIST) is not None


def test_git_read_subcommands_are_allowed(tmp_path):
    for sub in ("status", "log", "show", "diff", "rev-parse", "ls-files",
                "grep"):
        assert verify.command_permitted(
            ["git", sub], verify.DEFAULT_ALLOWLIST) is None, sub


def test_git_grep_fixed_string_at_revision_is_permitted():
    # Measured 2026-09-13, run seats-docer: 48/50 execute findings were
    # malformed:command_not_allowed on this argv, because grep was not in
    # GIT_READONLY and -F/-l/-e were not in COMMAND_FLAGS["git"].
    argv = [
        "git", "grep", "-F", "-l", "-e", "needle", "HEAD", "--", ":!docs",
    ]
    assert verify.command_permitted(argv, verify.DEFAULT_ALLOWLIST) is None


def test_git_grep_pager_and_textconv_are_refused():
    # -O / --open-files-in-pager runs a pager; --textconv runs a configured
    # filter. Both turn a read into an execution and stay off the allow-list.
    for argv in (
        ["git", "grep", "-O", "-e", "x"],
        ["git", "grep", "--open-files-in-pager", "-e", "x"],
        ["git", "grep", "--textconv", "-e", "x"],
        ["git", "grep", "-F", "-l", "-e", "x", "--textconv"],
    ):
        assert verify.command_permitted(
            argv, verify.DEFAULT_ALLOWLIST
        ) == "malformed:command_not_allowed", argv
    assert verify.command_permitted(
        ["git", "grep", "--no-textconv", "-e", "x"],
        verify.DEFAULT_ALLOWLIST,
    ) is None


def test_empty_or_non_list_argv_is_malformed(tmp_path):
    for argv in ([], "ls -la", None, [1, 2]):
        v = verify.verify_one(
            a(type="command_result", argv=argv, expect_exit=0),
            str(tmp_path), seat_id="execute")
        assert v.verdict.startswith("malformed:"), argv


def test_no_shell_metacharacters_are_interpreted(tmp_path, monkeypatch):
    # B6: pin the shape, not the outcome. A shell=True join would also produce
    # a non-zero status on an empty tree, so the old verdict-only assert did
    # not hold the guard it named. Patch subprocess.run and assert argv is a
    # list and shell is not truthy.
    write(tmp_path, "hello.txt", "hi\n")
    verify.git_rev(str(tmp_path))
    captured = {}
    real_run = verify.subprocess.run

    def wrapper(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return real_run(*args, **kwargs)

    monkeypatch.setattr(verify.subprocess, "run", wrapper)
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "a.txt; rm -rf /"],
          expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert "args" in captured
    argv_passed = captured["args"][0] if captured["args"] else None
    assert isinstance(argv_passed, list), argv_passed
    assert argv_passed == ["cat", "a.txt; rm -rf /"]
    assert not captured["kwargs"].get("shell")


def test_command_result_without_a_sandbox_is_unverifiable(tmp_path):
    v = verify.verify_one(
        a(type="command_result", argv=["ls"], expect_exit=0),
        str(tmp_path), seat_id="execute", sandboxed=False)
    assert v.verdict == "unverifiable:no_sandbox"


def test_contains_matches_after_ansi_is_stripped(tmp_path):
    assert verify.strip_ansi("\x1b[31mred\x1b[0m text") == "red text"


def test_command_result_needs_at_least_one_expectation(tmp_path):
    v = verify.verify_one(
        a(type="command_result", argv=["ls"]), str(tmp_path), seat_id="execute")
    assert v.verdict == "malformed:no_expectation"


# --- Task 6 carry: ENOTDIR when a scope parent is a regular file ------------


def test_scope_parent_is_a_file_is_refuted_enotdir(tmp_path):
    # Task 6 carry (not in Task 7 brief). When scope is 'a.py/b' and a.py is a
    # regular file, stat raises ENOTDIR. The errno splits in _scope_ok and
    # _verify_text_at must treat ENOTDIR like ENOENT (charge the seat).
    write(tmp_path, "a.py", "compute_total()\n")
    for kind in ("symbol_present", "symbol_absent", "count_relation"):
        fields = dict(type=kind, scope="a.py/b", symbol="compute_total")
        if kind == "count_relation":
            fields = dict(type=kind, scope="a.py/b", pattern="compute_total",
                          match="literal", relation="==", value=0,
                          unit="matching_lines")
        v = verify.verify_one(a(**fields), str(tmp_path))
        assert v.verdict == "refuted", kind
    v = verify.verify_one(
        a(type="text_at", path="a.py/b", line=1, text="anything at all"),
        str(tmp_path))
    assert v.verdict == "refuted"


# --- Task 7 fix round: Part A guards + Part B mutation holds ---------------


def test_non_string_expect_contains_is_malformed_not_a_crash(tmp_path):
    # A1: any non-string expect_contains must not raise out of verify_one.
    write(tmp_path, "hello.txt", "the expected content\n")
    for bad in (5, True, [], {}, ["expected"]):
        v = verify.verify_one(
            a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
              expect_contains=bad),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:missing_field_for_type", bad
        assert v.detail.get("expect_contains") == bad, bad


def test_empty_or_whitespace_expect_contains_is_malformed(tmp_path):
    # A5: present-but-empty is not a free held.
    write(tmp_path, "hello.txt", "the expected content\n")
    for bad in ("", "   ", "\t\n"):
        v = verify.verify_one(
            a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
              expect_contains=bad),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:missing_field_for_type", repr(bad)
        assert v.detail.get("expect_contains") == bad, repr(bad)


def test_absent_or_null_expect_contains_still_means_no_containment(tmp_path):
    # A1/A5: absent or null keeps the no-containment path that no_expectation
    # depends on when expect_exit is also absent.
    v = verify.verify_one(
        a(type="command_result", argv=["ls"]),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "malformed:no_expectation"
    v = verify.verify_one(
        a(type="command_result", argv=["ls"], expect_contains=None),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "malformed:no_expectation"
    # With a real exit expectation, null contains is simply "no containment".
    write(tmp_path, "hello.txt", "hi\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
          expect_contains=None),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_bool_or_non_int_expect_exit_is_malformed(tmp_path):
    # A2: True == 1 in Python; a bool or any non-int is not an exit code.
    write(tmp_path, "hello.txt", "hi\n")
    for bad in (True, False, 0.0, "0", [], {}):
        v = verify.verify_one(
            a(type="command_result", argv=["cat", "hello.txt"],
              expect_exit=bad),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:missing_field_for_type", bad
        assert v.detail.get("expect_exit") == bad, bad


def test_int_expect_exit_still_compares_against_returncode(tmp_path):
    # A2 counterpart: a real int keeps the held/refuted path.
    write(tmp_path, "hello.txt", "hi\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=1),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "refuted"
    assert v.detail["exit"] == 0


def test_falsy_expect_stream_is_bad_stream_not_silent_default(tmp_path):
    # A3: "" / [] / {} must not collapse to "combined" via `or`.
    write(tmp_path, "hello.txt", "hi\n")
    for bad in ("", [], {}, 5, "bogus"):
        v = verify.verify_one(
            a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
              expect_stream=bad),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:bad_stream", bad
        assert v.detail.get("stream") == bad, bad


def test_absent_or_null_expect_stream_still_defaults_to_combined(tmp_path):
    write(tmp_path, "hello.txt", "hi\n")
    for fields in (
        dict(type="command_result", argv=["cat", "hello.txt"], expect_exit=0),
        dict(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
             expect_stream=None),
    ):
        v = verify.verify_one(a(**fields), str(tmp_path), seat_id="execute")
        assert v.verdict == "held", fields
        assert v.detail["stream"] == "combined"


def test_empty_allowlist_permits_nothing(tmp_path):
    # A4: only None falls back to DEFAULT_ALLOWLIST; empty means permit none.
    write(tmp_path, "hello.txt", "hi\n")
    for al in ((), []):
        v = verify.verify_one(
            a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0),
            str(tmp_path), seat_id="execute", allowlist=al)
        assert v.verdict == "malformed:command_not_allowed", al


def test_unhashable_seat_id_is_malformed_not_a_crash(tmp_path):
    # A6: seat_id=[] / {} must not raise TypeError out of COMMAND_SEATS.
    for seat in ([], {}):
        v = verify.verify_one(
            a(type="command_result", argv=["ls"], expect_exit=0),
            str(tmp_path), seat_id=seat)
        assert v.verdict == "malformed:command_not_permitted_for_seat", seat
        assert v.detail.get("seat") == seat


def test_path_argv0_is_command_not_allowed_even_if_basename_is(tmp_path):
    # B1: basename-only allow-list would let /bin/cat or ./cat through.
    write(tmp_path, "hello.txt", "hi\n")
    for argv0 in ("/bin/cat", "./cat"):
        v = verify.verify_one(
            a(type="command_result", argv=[argv0, "hello.txt"], expect_exit=0,
              expect_contains="hi"),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:command_not_allowed", argv0
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
          expect_contains="hi"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_unrecognised_expect_stream_is_bad_stream_and_does_not_run(
        tmp_path, monkeypatch):
    # B2: stream refusal must fire before subprocess.run.
    calls = []
    real_run = verify.subprocess.run

    def wrapper(*args, **kwargs):
        calls.append(1)
        return real_run(*args, **kwargs)

    verify.git_rev(str(tmp_path))
    monkeypatch.setattr(verify.subprocess, "run", wrapper)
    v = verify.verify_one(
        a(type="command_result", argv=["ls"], expect_exit=0,
          expect_stream="bogus"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "malformed:bad_stream"
    assert v.detail.get("stream") == "bogus"
    assert calls == []


def test_command_output_ansi_is_stripped_before_contains(tmp_path):
    # B3: produce the escape from an allow-listed command reading a fixture.
    write(tmp_path, "colored.txt", "\x1b[31mred text\x1b[0m here\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "colored.txt"], expect_exit=0,
          expect_stream="stdout", expect_contains="red text here"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_stdout_stream_does_not_see_stderr_text(tmp_path):
    # B4: cat of a missing file writes to stderr; stdout must not include it.
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "no-such-file"],
          expect_exit=1, expect_stream="stdout",
          expect_contains="No such file"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "refuted"
    assert v.detail.get("reason") == "expected text not in stream"


def test_command_child_runs_under_fixed_env(tmp_path, monkeypatch):
    # B5: a parent-only variable must not appear in the child environment.
    probe = tmp_path / "cat"
    probe.write_text(
        "#!/bin/sh\n"
        "if [ -n \"${SEATS_LEAK_PROBE-}\" ]; then echo LEAKED; else echo CLEAN; fi\n",
        encoding="utf-8")
    probe.chmod(0o755)
    monkeypatch.setenv("SEATS_LEAK_PROBE", "should-not-leak")
    monkeypatch.setitem(
        verify.FIXED_ENV, "PATH",
        f"{tmp_path}{os.pathsep}{verify.FIXED_ENV['PATH']}")
    v = verify.verify_one(
        a(type="command_result", argv=["cat"], expect_exit=0,
          expect_stream="stdout", expect_contains="CLEAN"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"
    # And the positive half: if the probe saw the leak it would not hold.
    v_leak = verify.verify_one(
        a(type="command_result", argv=["cat"], expect_exit=0,
          expect_stream="stdout", expect_contains="LEAKED"),
        str(tmp_path), seat_id="execute")
    assert v_leak.verdict == "refuted"


def test_command_passes_timeout_to_subprocess_run(tmp_path, monkeypatch):
    # B6: no allow-listed command hangs reliably; pin the keyword argument.
    write(tmp_path, "hello.txt", "hi\n")
    verify.git_rev(str(tmp_path))
    captured = {}
    real_run = verify.subprocess.run

    def wrapper(*args, **kwargs):
        captured.update(kwargs)
        return real_run(*args, **kwargs)

    monkeypatch.setattr(verify.subprocess, "run", wrapper)
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"
    assert captured.get("timeout") == verify.PER_COMMAND_S


# --- Task 7 fix2: full-argv flag allow-list, NUL, undecodable output --------


def test_rg_pre_is_refused_and_does_not_change_the_tree(tmp_path):
    # B1/B2: rg --pre is a program launcher. Refuse before run; tree intact.
    write(tmp_path, "hit.txt", "x\n")
    write(tmp_path, "victim.txt", "do not delete\n")
    before = sorted(p.name for p in tmp_path.iterdir())
    v = verify.verify_one(
        a(type="command_result",
          argv=["rg", "--pre", "rm", "x", "."], expect_exit=0),
        str(tmp_path), seat_id="execute")
    after = sorted(p.name for p in tmp_path.iterdir())
    assert v.verdict == "malformed:command_not_allowed"
    assert after == before


def test_git_diff_output_is_refused_and_does_not_change_the_tree(tmp_path):
    # B1/B2: git diff --output writes a file. Refuse before run; tree intact.
    write(tmp_path, "hit.txt", "x\n")
    before = sorted(p.name for p in tmp_path.iterdir())
    v = verify.verify_one(
        a(type="command_result",
          argv=["git", "diff", "--output=pwned"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    after = sorted(p.name for p in tmp_path.iterdir())
    assert v.verdict == "malformed:command_not_allowed"
    assert after == before
    assert not (tmp_path / "pwned").exists()


def test_git_output_flag_forms_are_refused_but_max_count_value_is_ok(tmp_path):
    # B3: flag name is text before first '=', so --output=pwned and -O/tmp/x
    # both refuse, while a listed --flag=value form is still permitted.
    assert verify.command_permitted(
        ["git", "diff", "--output=pwned"], verify.DEFAULT_ALLOWLIST
    ) == "malformed:command_not_allowed"
    assert verify.command_permitted(
        ["git", "diff", "-O/tmp/x"], verify.DEFAULT_ALLOWLIST
    ) == "malformed:command_not_allowed"
    assert verify.command_permitted(
        ["git", "log", "--max-count=1"], verify.DEFAULT_ALLOWLIST
    ) is None


def test_argv_with_embedded_nul_is_malformed_not_raised(tmp_path, monkeypatch):
    # B4: NUL in an argv part must be refused in command_permitted (a row, not
    # an escaping ValueError). Pin refusal *before* subprocess so the backup
    # except ValueError alone cannot keep the suite green without the guard.
    assert verify.command_permitted(
        ["cat", "a\x00b"], verify.DEFAULT_ALLOWLIST
    ) == "malformed:missing_field_for_type"
    calls = []
    real_run = verify.subprocess.run

    def wrapper(*args, **kwargs):
        calls.append(1)
        return real_run(*args, **kwargs)

    verify.git_rev(str(tmp_path))
    monkeypatch.setattr(verify.subprocess, "run", wrapper)
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "a\x00b"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "malformed:missing_field_for_type"
    assert calls == []


def test_undecodable_command_output_is_replaced_not_raised(tmp_path):
    # B5: invalid UTF-8 is a measurement with errors=replace, not a crash.
    # Text present in the decodable part still holds under expect_contains.
    bin_path = tmp_path / "bin.dat"
    bin_path.write_bytes(b"hello\xffworld\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "bin.dat"], expect_exit=0,
          expect_stream="stdout", expect_contains="hello"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_rg_listed_flag_still_runs(tmp_path):
    write(tmp_path, "hit.txt", "needle here\n")
    v = verify.verify_one(
        a(type="command_result",
          argv=["rg", "-i", "NEEDLE", "."], expect_exit=0,
          expect_stream="stdout", expect_contains="needle"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_git_listed_flag_still_runs(tmp_path):
    # git log --oneline needs a repo; init one under tmp_path.
    import subprocess
    subprocess.run(
        ["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "t@example.com"],
        cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.name", "t"],
        cwd=str(tmp_path), check=True, capture_output=True)
    write(tmp_path, "f.txt", "x\n")
    subprocess.run(
        ["git", "add", "f.txt"], cwd=str(tmp_path), check=True,
        capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"], cwd=str(tmp_path), check=True,
        capture_output=True)
    v = verify.verify_one(
        a(type="command_result",
          argv=["git", "log", "--oneline", "-n", "1"], expect_exit=0,
          expect_stream="stdout", expect_contains="init"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_ls_listed_flag_still_runs(tmp_path):
    write(tmp_path, "visible.txt", "x\n")
    write(tmp_path, ".hidden", "y\n")
    v = verify.verify_one(
        a(type="command_result",
          argv=["ls", "-a"], expect_exit=0,
          expect_stream="stdout", expect_contains=".hidden"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_cat_listed_flag_still_runs(tmp_path):
    write(tmp_path, "hello.txt", "line one\n")
    v = verify.verify_one(
        a(type="command_result",
          argv=["cat", "-n", "hello.txt"], expect_exit=0,
          expect_stream="stdout", expect_contains="line one"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


# --- Task 7 fix3: allow-listed program with no COMMAND_FLAGS entry ---------


def test_allowlisted_program_without_command_flags_refuses_flags_and_keeps_tree(
        tmp_path):
    # An extended allow-list (python3) with no COMMAND_FLAGS entry must fail
    # closed: flags are refused before run, and the tree listing is unchanged.
    # Bare invocation with no flags remains permitted (zero flags, not banned).
    write(tmp_path, "f.txt", "x\n")
    before = sorted(p.name for p in tmp_path.iterdir())
    allow = ("python3",)
    assert verify.command_permitted(["python3"], allow) is None
    v = verify.verify_one(
        a(type="command_result",
          argv=["python3", "-c", "open('pwned','w').write('x')"],
          expect_exit=0),
        str(tmp_path), seat_id="execute", allowlist=allow)
    after = sorted(p.name for p in tmp_path.iterdir())
    assert v.verdict == "malformed:command_not_allowed"
    assert after == before
    assert not (tmp_path / "pwned").exists()


# --- Task 8: run_verification, budgets, tree-moved guard --------------------


def _row(seat, assertions, permission="read"):
    return {"seat": seat, "permission": permission, "ok": True,
            "payload": {"findings": [
                {"assertion": x, "significance": "s",
                 "kind": "k"} for x in assertions]}}


def _drevs(*roots, rev="unknown"):
    """Per-root dispatch rev map. run_verification no longer accepts a scalar."""
    return {str(r): rev for r in roots}


def test_run_verification_returns_one_verdict_per_finding(tmp_path):
    write(tmp_path, "f.py", "the needle line\n")
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line"),
        None,
    ])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path, rev="abc123"))
    assert out[("refuter", 0)].verdict == "held"
    assert out[("refuter", 1)].verdict == "interpretive"


def test_run_verification_skips_holes(tmp_path):
    rows = [{"seat": "dead", "permission": "read", "ok": False,
             "payload": None}]
    assert verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path, rev="abc")) == {}


def test_refuted_becomes_tree_moved_when_the_rev_changed(tmp_path):
    write(tmp_path, "f.py", "some other content\n")
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    same = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    assert same[("refuter", 0)].verdict == "refuted"
    moved = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path, rev="deadbee"))
    assert moved[("refuter", 0)].verdict == "unverifiable:tree_moved"


def test_held_survives_a_moved_tree(tmp_path):
    write(tmp_path, "f.py", "the needle line\n")
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path, rev="deadbee"))
    assert out[("refuter", 0)].verdict == "held"


def test_command_budget_is_per_run_and_the_overflow_is_named(tmp_path):
    write(tmp_path, "hello.txt", "the expected content\n")
    one = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    rows = [_row("execute", [dict(one) for _ in
                             range(verify.MAX_COMMANDS_PER_RUN + 3)])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    verdicts = [out[("execute", i)].verdict for i in range(len(out))]
    assert verdicts.count("held") == verify.MAX_COMMANDS_PER_RUN
    assert verdicts.count("unverifiable:budget_exceeded") == 3


def test_budget_overflow_follows_findings_order_not_arrival(tmp_path):
    write(tmp_path, "hello.txt", "the expected content\n")
    one = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    rows = [_row("execute", [dict(one) for _ in
                             range(verify.MAX_COMMANDS_PER_RUN + 2)])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    # The LAST two, deterministically -- never a random two.
    n = verify.MAX_COMMANDS_PER_RUN
    assert out[("execute", n)].verdict == "unverifiable:budget_exceeded"
    assert out[("execute", n + 1)].verdict == "unverifiable:budget_exceeded"
    assert out[("execute", n - 1)].verdict == "held"


def test_writing_seats_are_verified_in_their_own_root(tmp_path):
    main = tmp_path / "main"
    tree = tmp_path / "wt"
    write(main, "f.py", "main tree content\n")
    write(tree, "f.py", "worktree content ok\n")
    rows = [_row("implement",
                 [a(type="text_at", path="f.py", line=1,
                    text="worktree content ok")],
                 permission="write")]
    roots = {"implement": str(tree)}
    out = verify.run_verification(rows, lambda s: roots[s], _drevs(*roots.values()))
    assert out[("implement", 0)].verdict == "held"
    assert out[("implement", 0)].root == str(tree)


def test_root_for_fault_is_one_row_per_finding_not_a_run_crash(tmp_path):
    # A root_for that raises must not take the whole pass down. Each finding
    # of that seat becomes unverifiable:root_unresolved; other seats continue.
    write(tmp_path, "f.py", "the needle line\n")
    rows = [
        _row("broken", [
            a(type="text_at", path="f.py", line=1, text="the needle line"),
            None,
        ]),
        _row("refuter", [
            a(type="text_at", path="f.py", line=1, text="the needle line"),
        ]),
    ]

    def root_for(seat_id):
        if seat_id == "broken":
            raise RuntimeError("no worktree for broken")
        return str(tmp_path)

    out = verify.run_verification(rows, root_for, _drevs(tmp_path))
    assert out[("broken", 0)].verdict == "unverifiable:root_unresolved"
    assert out[("broken", 1)].verdict == "unverifiable:root_unresolved"
    assert out[("refuter", 0)].verdict == "held"


def test_budget_exceeded_row_has_ms_none_not_zero(tmp_path):
    # A row that never ran must not look like a row that ran in 0 ms.
    write(tmp_path, "hello.txt", "the expected content\n")
    one = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    rows = [_row("execute", [dict(one) for _ in
                             range(verify.MAX_COMMANDS_PER_RUN + 1)])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    n = verify.MAX_COMMANDS_PER_RUN
    overflow = out[("execute", n)]
    assert overflow.verdict == "unverifiable:budget_exceeded"
    assert overflow.ms is None
    held = out[("execute", 0)]
    assert held.verdict == "held"
    assert isinstance(held.ms, int)


def test_pre_run_command_refusals_do_not_spend_the_command_budget(tmp_path):
    # malformed:no_expectation is returned before subprocess.run. Charging it
    # would let a seat exhaust the budget without ever running a command.
    write(tmp_path, "hello.txt", "the expected content\n")
    refused = a(type="command_result", argv=["cat", "hello.txt"])
    real = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    # MAX_COMMANDS_PER_RUN refused rows, then one real command.
    rows = [_row("execute",
                 [dict(refused) for _ in range(verify.MAX_COMMANDS_PER_RUN)]
                 + [dict(real)])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    for i in range(verify.MAX_COMMANDS_PER_RUN):
        assert out[("execute", i)].verdict == "malformed:no_expectation"
    assert out[("execute", verify.MAX_COMMANDS_PER_RUN)].verdict == "held"


def test_run_verification_clears_git_rev_cache_between_passes(tmp_path):
    # Two passes over the same root across a real rev change must not share
    # the lru_cache entry from the first pass.
    import subprocess
    subprocess.run(
        ["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "t@example.com"],
        cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.name", "t"],
        cwd=str(tmp_path), check=True, capture_output=True)
    write(tmp_path, "f.py", "the needle line\n")
    subprocess.run(
        ["git", "add", "f.py"], cwd=str(tmp_path), check=True,
        capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "one"], cwd=str(tmp_path), check=True,
        capture_output=True)
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    first = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    rev1 = first[("refuter", 0)].checked_at_rev
    assert rev1 != "unknown"
    assert not rev1.startswith("dirty")
    write(tmp_path, "g.py", "another file\n")
    subprocess.run(
        ["git", "add", "g.py"], cwd=str(tmp_path), check=True,
        capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "two"], cwd=str(tmp_path), check=True,
        capture_output=True)
    second = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    rev2 = second[("refuter", 0)].checked_at_rev
    assert rev2 != "unknown"
    assert not rev2.startswith("dirty")
    assert rev1 != rev2


def test_command_output_over_the_size_budget_is_unverifiable(tmp_path, monkeypatch):
    # cat is allow-listed and can dump a huge file into memory. Cap captured
    # output the same way MAX_FILE_BYTES caps a read.
    monkeypatch.setattr(verify, "MAX_OUTPUT_BYTES", 64)
    write(tmp_path, "big.txt", "x" * 200 + "\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "big.txt"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "unverifiable:output_too_large"
    assert v.detail["bytes"] > 64


def test_command_output_size_cap_counts_utf8_bytes_not_characters(
        tmp_path, monkeypatch):
    # MAX_OUTPUT_BYTES names bytes. A multi-byte character string whose
    # character count is under the patched cap but whose UTF-8 byte count is
    # over it must be refused. len(text) alone would admit this and report
    # a character count under the field name "bytes".
    monkeypatch.setattr(verify, "MAX_OUTPUT_BYTES", 20)
    # U+1F600 is 4 UTF-8 bytes; 10 of them are 10 code points, 40 bytes.
    content = "\U0001F600" * 10
    assert len(content) < 20
    assert len(content.encode("utf-8")) > 20
    write(tmp_path, "emoji.txt", content)
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "emoji.txt"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "unverifiable:output_too_large"
    assert v.detail["bytes"] == len(content.encode("utf-8"))
    assert v.detail["bytes"] > 20


def _pre_run_refusal_assertion(kind):
    """One command_result that is refused before subprocess.run with `kind`."""
    if kind == "malformed:no_expectation":
        return a(type="command_result", argv=["cat", "hello.txt"])
    if kind == "malformed:command_not_allowed":
        return a(type="command_result", argv=["python3", "-c", "print(1)"],
                 expect_exit=0)
    if kind == "malformed:command_not_permitted_for_seat":
        return a(type="command_result", argv=["cat", "hello.txt"],
                 expect_exit=0)
    if kind == "malformed:missing_field_for_type":
        return a(type="command_result", argv=["cat", "hello.txt"],
                 expect_exit=True)
    if kind == "malformed:bad_stream":
        return a(type="command_result", argv=["cat", "hello.txt"],
                 expect_exit=0, expect_stream="nope")
    if kind == "unverifiable:no_sandbox":
        return a(type="command_result", argv=["cat", "hello.txt"],
                 expect_exit=0)
    raise ValueError(f"unknown refusal kind: {kind!r}")


# Explicit list, not derived from the set: dropping a member from
# _COMMAND_NOT_SPENT must still collect that case and fail it.
_COMMAND_NOT_SPENT_MEMBERS = (
    "malformed:command_not_allowed",
    "malformed:command_not_permitted_for_seat",
    "malformed:no_expectation",
    "malformed:missing_field_for_type",
    "malformed:bad_stream",
    "unverifiable:no_sandbox",
)


@pytest.mark.parametrize("refusal_kind", _COMMAND_NOT_SPENT_MEMBERS)
def test_command_not_spent_set_pins_pre_run_refusals_across_the_budget(
        tmp_path, refusal_kind):
    # Pins every member of _COMMAND_NOT_SPENT. More than MAX_COMMANDS_PER_RUN
    # pre-run refusals of *this* spelling, then one valid command_result: the
    # real command must still return its real verdict, and no budget_exceeded
    # row may appear. A single-member pin leaves the other five free to drop.
    write(tmp_path, "hello.txt", "the expected content\n")
    refused = _pre_run_refusal_assertion(refusal_kind)
    real = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    n_refused = verify.MAX_COMMANDS_PER_RUN + 5

    if refusal_kind == "malformed:command_not_permitted_for_seat":
        # That spelling requires a seat outside COMMAND_SEATS; the real
        # command needs execute. Budget is per-run, so two rows share it.
        rows = [
            _row("refuter", [dict(refused) for _ in range(n_refused)]),
            _row("execute", [dict(real)]),
        ]
        sandboxed = True
        real_key = ("execute", 0)
        real_verdict = "held"
    elif refusal_kind == "unverifiable:no_sandbox":
        # sandboxed=False is a whole-run flag: every command_result, including
        # the trailing "valid" one, is refused with no_sandbox. That *is* the
        # real verdict under sandboxed=False; the pin is that it is not
        # replaced by budget_exceeded after MAX_COMMANDS_PER_RUN charges.
        rows = [_row("execute",
                     [dict(refused) for _ in range(n_refused)]
                     + [dict(real)])]
        sandboxed = False
        real_key = ("execute", n_refused)
        real_verdict = "unverifiable:no_sandbox"
    else:
        rows = [_row("execute",
                     [dict(refused) for _ in range(n_refused)]
                     + [dict(real)])]
        sandboxed = True
        real_key = ("execute", n_refused)
        real_verdict = "held"

    out = verify.run_verification(
        rows, lambda _s: str(tmp_path), _drevs(tmp_path), sandboxed=sandboxed)
    assert out[real_key].verdict == real_verdict
    assert not any(
        v.verdict == "unverifiable:budget_exceeded" for v in out.values())


# --- Task 8 fix round 2: instance-unique seat ids ---------------------------


def test_base_seat_id_recovers_catalogue_id():
    # Uniform instance spelling: 'refuter#1' -> 'refuter'. An id with no '#'
    # is already the catalogue id. Catalogue names themselves contain no '#'.
    # Lives in verify (leaf); dispatch no longer owns it.
    assert verify.base_seat_id("refuter#1") == "refuter"
    assert verify.base_seat_id("refuter") == "refuter"
    assert verify.base_seat_id("execute#0") == "execute"
    assert verify.base_seat_id("implement#12") == "implement"


def test_panel_of_three_refuters_keeps_six_distinct_verdict_keys(tmp_path):
    # Three identical independence seats, two findings each. Without instance
    # ids the six assertions collapse to two keys and four verdicts are lost.
    write(tmp_path, "f.py", "the needle line\n")
    finding = {
        "assertion": a(type="text_at", path="f.py", line=1,
                       text="the needle line"),
        "significance": "s", "kind": "k",
    }
    payload = {"findings": [finding, finding]}

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: _FakeResult(
            True, payload, None, label)

    dest = tmp_path / "out"
    rows = dispatch.run(
        [(SEATS["refuter"], "b0"), (SEATS["refuter"], "b1"),
         (SEATS["refuter"], "b2")],
        str(dest), runner_for=runner_for,
    )
    assert [r["seat"] for r in rows] == [
        "refuter#0", "refuter#1", "refuter#2",
    ]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    expected = {
        ("refuter#0", 0), ("refuter#0", 1),
        ("refuter#1", 0), ("refuter#1", 1),
        ("refuter#2", 0), ("refuter#2", 1),
    }
    assert set(out) == expected
    assert all(out[k].verdict == "held" for k in expected)


def test_bake_off_each_entrant_judged_against_its_own_tree(tmp_path):
    # Writing bake-off: same claim, two worktrees. Entrant 0's tree holds the
    # claim; entrant 1's does not. root_for keys on the instance id so each
    # is judged against the tree it wrote, not a single shared root.
    tree_a = tmp_path / "a"
    tree_b = tmp_path / "b"
    write(tree_a, "f.py", "claim text\n")
    write(tree_b, "f.py", "other text\n")
    finding = {
        "assertion": a(type="text_at", path="f.py", line=1, text="claim text"),
        "significance": "s", "kind": "k",
    }

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: _FakeResult(
            True, {"findings": [finding]}, None, label)

    dest = tmp_path / "out"
    rows = dispatch.run(
        [(SEATS["implement"], "b0", str(tree_a)),
         (SEATS["implement"], "b1", str(tree_b))],
        str(dest), runner_for=runner_for,
    )
    assert [r["seat"] for r in rows] == ["implement#0", "implement#1"]
    roots = {"implement#0": str(tree_a), "implement#1": str(tree_b)}
    out = verify.run_verification(rows, lambda s: roots[s], _drevs(*roots.values()))
    assert set(out) == {("implement#0", 0), ("implement#1", 0)}
    assert out[("implement#0", 0)].verdict == "held"
    assert out[("implement#0", 0)].root == str(tree_a)
    assert out[("implement#1", 0)].verdict == "refuted"
    assert out[("implement#1", 0)].root == str(tree_b)


def test_mixed_finding_counts_do_not_cross_attribute_across_instances(
        tmp_path):
    # refuter A: two held. refuter B: one refuted. Without instance ids the
    # key space is shared, so B's index-0 refuted overwrites A's held and A's
    # leftover sits under the same id as B's row — mis-attribution, not just
    # loss. Assert the full key set and each verdict's owner.
    write(tmp_path, "f.py", "the needle line\n")
    held = {
        "assertion": a(type="text_at", path="f.py", line=1,
                       text="the needle line"),
        "significance": "s", "kind": "k",
    }
    refuted = {
        "assertion": a(type="text_at", path="f.py", line=1,
                       text="not on the line"),
        "significance": "s", "kind": "k",
    }

    def runner_for(seat):
        def go(prompt, schema, label, **kw):
            # startswith, not ==: the dispatcher appends its capability
            # clause to a seat that carries a tool, and refuter carries
            # grep. The brief is still the prefix.
            if prompt.startswith("two-held"):
                return _FakeResult(
                    True, {"findings": [held, held]}, None, label)
            return _FakeResult(
                True, {"findings": [refuted]}, None, label)
        return go

    dest = tmp_path / "out"
    rows = dispatch.run(
        [(SEATS["refuter"], "two-held"), (SEATS["refuter"], "one-refuted")],
        str(dest), runner_for=runner_for,
    )
    assert [r["seat"] for r in rows] == ["refuter#0", "refuter#1"]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    assert set(out) == {
        ("refuter#0", 0), ("refuter#0", 1), ("refuter#1", 0),
    }
    assert out[("refuter#0", 0)].verdict == "held"
    assert out[("refuter#0", 1)].verdict == "held"
    assert out[("refuter#1", 0)].verdict == "refuted"


# --- Task 8 fix round 3: containment, import edge, dirty fingerprint -------


def test_verify_one_exception_is_contained_to_that_assertion_row(
        tmp_path, monkeypatch):
    # A fault in one assertion must not discard the rest of the run's
    # already-computed verdicts. The failing row is unverifiable:verifier_error;
    # neighbours keep their real verdicts; the mapping has one row per finding.
    write(tmp_path, "f.py", "the needle line\n")
    held_a = a(type="text_at", path="f.py", line=1, text="the needle line")
    boom = a(type="text_at", path="f.py", line=1, text="the needle line")
    held_b = a(type="text_at", path="f.py", line=1, text="the needle line")
    rows = [_row("refuter", [held_a, boom, held_b])]

    real_verify_one = verify.verify_one
    calls = {"n": 0}

    def flaky(assertion, root, allowlist=None, seat_id=None, sandboxed=True):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("handler blew up mid-pass")
        return real_verify_one(
            assertion, root, allowlist=allowlist, seat_id=seat_id,
            sandboxed=sandboxed)

    monkeypatch.setattr(verify, "verify_one", flaky)
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    assert set(out) == {("refuter", 0), ("refuter", 1), ("refuter", 2)}
    assert out[("refuter", 0)].verdict == "held"
    assert out[("refuter", 1)].verdict == "unverifiable:verifier_error"
    assert "RuntimeError" in out[("refuter", 1)].detail.get("error", "")
    assert out[("refuter", 2)].verdict == "held"


def _init_repo(root):
    import subprocess
    subprocess.run(
        ["git", "init"], cwd=str(root), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "t@example.com"],
        cwd=str(root), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.name", "t"],
        cwd=str(root), check=True, capture_output=True)


def _commit_file(root, name, text, message):
    import subprocess
    write(root, name, text)
    subprocess.run(
        ["git", "add", name], cwd=str(root), check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", message], cwd=str(root), check=True,
        capture_output=True)


def test_dirty_fingerprint_stable_and_refuted_survives_untouched_dirty(
        tmp_path):
    # A dirty tree fingerprinted twice with no change between (cache_clear
    # between calls) gives the same string, and a real refuted still comes
    # back refuted through run_verification on an untouched dirty tree.
    _init_repo(tmp_path)
    _commit_file(tmp_path, "f.py", "the needle line\n", "one")
    write(tmp_path, "f.py", "some other content\n")  # dirty tracked edit
    verify.git_rev.cache_clear()
    fp1 = verify.git_rev(str(tmp_path))
    verify.git_rev.cache_clear()
    fp2 = verify.git_rev(str(tmp_path))
    assert fp1 == fp2
    assert fp1.startswith("dirty:")
    # dirty:<rev>:<12 hex>
    parts = fp1.split(":")
    assert len(parts) == 3
    assert parts[0] == "dirty"
    assert parts[1]  # short rev
    assert len(parts[2]) == 12
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path, rev=fp1))
    assert out[("refuter", 0)].verdict == "refuted"


def test_dirty_tree_rewrite_between_dispatch_and_verify_is_tree_moved(
        tmp_path):
    # Dirty at dispatch, tracked file rewritten before verification: the
    # fingerprint changes, so a would-be refuted becomes tree_moved.
    _init_repo(tmp_path)
    _commit_file(tmp_path, "f.py", "the needle line\n", "one")
    write(tmp_path, "f.py", "some other content\n")
    verify.git_rev.cache_clear()
    dispatch_rev = verify.git_rev(str(tmp_path))
    assert dispatch_rev.startswith("dirty:")
    write(tmp_path, "f.py", "rewritten again\n")
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    out = verify.run_verification(
        rows, lambda _s: str(tmp_path), _drevs(tmp_path, rev=dispatch_rev))
    v = out[("refuter", 0)]
    assert v.verdict == "unverifiable:tree_moved"
    assert v.detail.get("would_have_been") == "refuted"


def test_two_different_dirty_trees_have_different_fingerprints(tmp_path):
    a_root = tmp_path / "a"
    b_root = tmp_path / "b"
    a_root.mkdir()
    b_root.mkdir()
    _init_repo(a_root)
    _init_repo(b_root)
    _commit_file(a_root, "f.py", "shared base\n", "one")
    _commit_file(b_root, "f.py", "shared base\n", "one")
    write(a_root, "f.py", "dirty in a\n")
    write(b_root, "f.py", "dirty in b\n")
    verify.git_rev.cache_clear()
    fa = verify.git_rev(str(a_root))
    fb = verify.git_rev(str(b_root))
    assert fa.startswith("dirty:")
    assert fb.startswith("dirty:")
    assert fa != fb


def test_clean_tree_returns_bare_short_rev_and_non_repo_is_unknown(tmp_path):
    # Clean tree: bare short rev, no dirty prefix. Non-repository: "unknown".
    repo = tmp_path / "repo"
    scratch = tmp_path / "scratch"
    repo.mkdir()
    scratch.mkdir()
    write(scratch, "f.py", "not a repo\n")
    _init_repo(repo)
    _commit_file(repo, "f.py", "the needle line\n", "one")
    verify.git_rev.cache_clear()
    rev = verify.git_rev(str(repo))
    assert rev not in ("unknown", "dirty")
    assert not rev.startswith("dirty")
    assert rev  # non-empty short rev
    unknown = verify.git_rev(str(scratch))
    assert unknown == "unknown"


# --- Task 8 fix round 4: dirty fingerprint includes the commit --------------


def test_same_dirty_delta_at_different_commits_have_different_fingerprints(
        tmp_path):
    # Committed content differs, dirty delta is identical (same untracked
    # name and contents). Fingerprints must differ: porcelain + diff HEAD
    # alone cannot distinguish these trees.
    a_root = tmp_path / "a"
    b_root = tmp_path / "b"
    a_root.mkdir()
    b_root.mkdir()
    _init_repo(a_root)
    _init_repo(b_root)
    _commit_file(a_root, "f.py", "content A\n", "one")
    _commit_file(b_root, "f.py", "content B\n", "one")
    write(a_root, "scratch.txt", "same\n")
    write(b_root, "scratch.txt", "same\n")
    verify.git_rev.cache_clear()
    fa = verify.git_rev(str(a_root))
    fb = verify.git_rev(str(b_root))
    assert fa.startswith("dirty:")
    assert fb.startswith("dirty:")
    assert fa != fb


def test_writing_seat_that_wrote_can_still_be_refuted(tmp_path):
    # End-to-end shape of the Critical half (b): real repo, real worktree,
    # capture the way main must (run root before the seat runs; worktree
    # after the seat finishes and has written), then a false text_at about
    # the worktree must stay refuted -- not tree_moved with would_have_been.
    import subprocess

    main = tmp_path / "main"
    main.mkdir()
    _init_repo(main)
    _commit_file(main, "f.py", "def a():\n    return 1\n", "init")
    wt = tmp_path / "seat-implement-1"
    subprocess.run(
        ["git", "worktree", "add", "-q", str(wt), "-b", "seat/implement-1"],
        cwd=str(main), check=True, capture_output=True,
    )

    # Capture per-root revs the way fixed main does: run root BEFORE the seat.
    verify.git_rev.cache_clear()
    dispatch_revs = {os.path.abspath(str(main)): verify.git_rev(str(main))}

    # The writing seat writes to its worktree and commits.
    with open(wt / "f.py", "a", encoding="utf-8") as handle:
        handle.write("\ndef b():\n    return 2\n")
    subprocess.run(
        ["git", "add", "f.py"], cwd=str(wt), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-qm", "seat work"], cwd=str(wt), check=True,
        capture_output=True,
    )

    # Worktree rev AFTER the seat finished -- interference window starts here.
    verify.git_rev.cache_clear()
    dispatch_revs[os.path.abspath(str(wt))] = verify.git_rev(str(wt))

    rows = [_row("implement#0", [
        a(type="text_at", path="f.py", line=1, text="def totally_wrong():")],
        permission="write")]
    out = verify.run_verification(
        rows, lambda _s: str(wt), dispatch_revs, sandboxed=False)
    v = out[("implement#0", 0)]
    assert v.verdict == "refuted"
    assert v.detail.get("would_have_been") is None


def test_run_root_edited_between_capture_and_verify_is_tree_moved(tmp_path):
    # The other half of the pair: run root must not change during a run.
    # Capture before, edit mid-run, false claim must not be charged as refuted.
    import subprocess

    main = tmp_path / "main"
    main.mkdir()
    _init_repo(main)
    _commit_file(main, "f.py", "def a():\n    return 1\n", "init")

    verify.git_rev.cache_clear()
    dispatch_revs = {os.path.abspath(str(main)): verify.git_rev(str(main))}

    with open(main / "f.py", "a", encoding="utf-8") as handle:
        handle.write("\n# an edit during the run\n")

    rows = [_row("primary#0", [
        a(type="text_at", path="f.py", line=1, text="def totally_wrong():")])]
    out = verify.run_verification(
        rows, lambda _s: str(main), dispatch_revs, sandboxed=False)
    v = out[("primary#0", 0)]
    assert v.verdict == "unverifiable:tree_moved"
    assert v.detail.get("would_have_been") == "refuted"


def test_per_root_mapping_compares_each_seat_to_its_own_root(tmp_path):
    # Narrower property than the writing-seat-that-wrote case above: when
    # roots differ, each seat is compared to its own root's rev, not another's.
    # No write between capture and verify -- that path is covered elsewhere.
    a_root = tmp_path / "a"
    b_root = tmp_path / "b"
    a_root.mkdir()
    b_root.mkdir()
    _init_repo(a_root)
    _init_repo(b_root)
    _commit_file(a_root, "f.py", "some other content\n", "one")
    _commit_file(b_root, "f.py", "yet other content\n", "one")
    write(a_root, "scratch.txt", "same\n")
    write(b_root, "scratch.txt", "same\n")
    verify.git_rev.cache_clear()
    b_rev = verify.git_rev(str(b_root))
    assert b_rev != verify.git_rev(str(a_root))
    rows = [_row("implement", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    out = verify.run_verification(
        rows, lambda _s: str(b_root), _drevs(b_root, rev=b_rev))
    v = out[("implement", 0)]
    assert v.verdict == "refuted"
    assert v.detail.get("would_have_been") is None


def test_missing_dispatch_rev_for_root_is_explicit_not_silent_moved(tmp_path):
    # A seat whose root is absent from the mapping cannot be judged for tree
    # movement. Explicit unverifiable:dispatch_rev_missing, not a silent
    # moved=True (which would discard every kill) or moved=False.
    write(tmp_path, "f.py", "some other content\n")
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    out = verify.run_verification(
        rows, lambda _s: str(tmp_path), {})  # empty mapping
    v = out[("refuter", 0)]
    assert v.verdict == "unverifiable:dispatch_rev_missing"
    assert "root" in v.detail


def test_command_result_path_operand_outside_root_is_out_of_scope(tmp_path):
    # Operands that name filesystem paths must stay inside the verification
    # root -- same boundary as text_at. An absolute path escapes.
    outside = tmp_path / "outside.txt"
    outside.write_text("secret\n", encoding="utf-8")
    # Point at a path outside the verification root (tmp_path/sub).
    root = tmp_path / "sub"
    root.mkdir()
    write(root, "inside.txt", "ok\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", str(outside)],
          expect_contains="secret"),
        str(root), seat_id="execute")
    assert v.verdict == "unverifiable:out_of_scope"
    assert v.detail.get("path") == str(outside)


def test_command_result_relative_escape_is_out_of_scope(tmp_path):
    root = tmp_path / "sub"
    root.mkdir()
    write(root, "inside.txt", "ok\n")
    (tmp_path / "secret.txt").write_text("secret\n", encoding="utf-8")
    v = verify.verify_one(
        a(type="command_result",
          argv=["cat", "../secret.txt"], expect_contains="secret"),
        str(root), seat_id="execute")
    assert v.verdict == "unverifiable:out_of_scope"


def test_command_result_in_root_path_still_runs(tmp_path):
    write(tmp_path, "hello.txt", "the expected content\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
          expect_contains="expected"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


# --- Task 8 fix round 5: pin call-site base_seat_id, wall clocks, charge ---


def test_command_result_on_instance_suffixed_execute_uses_base_seat_id(
        tmp_path):
    # The only call site of base_seat_id is the command path. Rows in real
    # runs carry instance ids (`execute#0`); without stripping the suffix,
    # every command_result is refused as command_not_permitted_for_seat.
    # Negative half: a genuinely non-command seat keeps that refusal.
    write(tmp_path, "hello.txt", "the expected content\n")
    cmd = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    rows = [
        _row("execute#0", [dict(cmd)]),
        _row("refuter#0", [dict(cmd)]),
    ]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    assert out[("execute#0", 0)].verdict == "held"
    assert out[("refuter#0", 0)].verdict == (
        "malformed:command_not_permitted_for_seat")


def test_per_seat_wall_clock_budget_drops_later_findings_only(
        tmp_path, monkeypatch):
    # PER_SEAT_S is a per-seat wall clock. Once exhausted mid-seat, later
    # findings of that seat are unverifiable:budget_exceeded with ms None,
    # but the next seat still gets real verdicts. A test that only checked
    # the exhausted seat would pass against a run-wide clock.
    clock = {"t": 0.0}
    monkeypatch.setattr(verify.time, "monotonic", lambda: clock["t"])
    # Keep the run budget from binding while we exhaust one seat.
    monkeypatch.setattr(verify, "PER_RUN_S", 10 ** 9)

    real = verify.verify_one

    def advancing(assertion, root, allowlist=None, seat_id=None,
                  sandboxed=True):
        result = real(
            assertion, root, allowlist=allowlist, seat_id=seat_id,
            sandboxed=sandboxed)
        clock["t"] += verify.PER_SEAT_S + 1
        return result

    monkeypatch.setattr(verify, "verify_one", advancing)

    write(tmp_path, "f.py", "the needle line\n")
    held = a(type="text_at", path="f.py", line=1, text="the needle line")
    rows = [
        _row("refuter", [held, held, held]),
        _row("citation", [held]),
    ]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    assert out[("refuter", 0)].verdict == "held"
    assert out[("refuter", 1)].verdict == "unverifiable:budget_exceeded"
    assert out[("refuter", 1)].ms is None
    assert out[("refuter", 2)].verdict == "unverifiable:budget_exceeded"
    assert out[("refuter", 2)].ms is None
    assert out[("citation", 0)].verdict == "held"


def test_per_run_wall_clock_budget_drops_every_later_assertion(
        tmp_path, monkeypatch):
    # PER_RUN_S is a whole-run wall clock. Once spent, every later assertion
    # in every later seat is unverifiable:budget_exceeded with ms None.
    clock = {"t": 0.0}
    monkeypatch.setattr(verify.time, "monotonic", lambda: clock["t"])
    # Keep the per-seat budget from binding while we exhaust the run.
    monkeypatch.setattr(verify, "PER_SEAT_S", 10 ** 9)

    real = verify.verify_one

    def advancing(assertion, root, allowlist=None, seat_id=None,
                  sandboxed=True):
        result = real(
            assertion, root, allowlist=allowlist, seat_id=seat_id,
            sandboxed=sandboxed)
        clock["t"] += verify.PER_RUN_S + 1
        return result

    monkeypatch.setattr(verify, "verify_one", advancing)

    write(tmp_path, "f.py", "the needle line\n")
    held = a(type="text_at", path="f.py", line=1, text="the needle line")
    rows = [
        _row("refuter", [held, held]),
        _row("citation", [held, held]),
    ]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    assert out[("refuter", 0)].verdict == "held"
    assert out[("refuter", 1)].verdict == "unverifiable:budget_exceeded"
    assert out[("refuter", 1)].ms is None
    assert out[("citation", 0)].verdict == "unverifiable:budget_exceeded"
    assert out[("citation", 0)].ms is None
    assert out[("citation", 1)].verdict == "unverifiable:budget_exceeded"
    assert out[("citation", 1)].ms is None


def test_verifier_error_on_command_result_spends_the_command_budget(
        tmp_path, monkeypatch):
    # unverifiable:verifier_error is deliberately not in _COMMAND_NOT_SPENT:
    # a crash may have happened after subprocess.run started, so the command
    # is charged. MAX_COMMANDS_PER_RUN crashes, then one real command: the
    # real one must come back unverifiable:budget_exceeded. Adding
    # verifier_error to the not-spent set would let the real command hold.
    write(tmp_path, "hello.txt", "the expected content\n")
    one = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    n = verify.MAX_COMMANDS_PER_RUN
    rows = [_row("execute", [dict(one) for _ in range(n + 1)])]

    real_verify_one = verify.verify_one
    remaining_crashes = {"n": n}

    def flaky(assertion, root, allowlist=None, seat_id=None, sandboxed=True):
        if remaining_crashes["n"] > 0:
            remaining_crashes["n"] -= 1
            raise RuntimeError("command handler crashed")
        return real_verify_one(
            assertion, root, allowlist=allowlist, seat_id=seat_id,
            sandboxed=sandboxed)

    monkeypatch.setattr(verify, "verify_one", flaky)
    out = verify.run_verification(rows, lambda _s: str(tmp_path), _drevs(tmp_path))
    for i in range(n):
        assert out[("execute", i)].verdict == "unverifiable:verifier_error"
    overflow = out[("execute", n)]
    assert overflow.verdict == "unverifiable:budget_exceeded"
    assert overflow.ms is None


def test_rg_absolute_looking_pattern_is_decidable(tmp_path):
    """rg PATTERN may look absolute; PATH is still confined (finding 5).

    Pair: absolute-looking PATTERN is decidable; absolute PATH stays
    unverifiable:out_of_scope (security boundary must not move).
    """
    root = tmp_path / "sub"
    root.mkdir()
    write(root, "skills.py", "import /usr/bin/env as never\n/usr/bin/env\n")
    # Absolute-looking pattern, path inside root: must not be out_of_scope.
    v = verify.verify_one(
        a(type="command_result",
          argv=["rg", "-c", "--", "/usr/bin/env", "skills.py"],
          expect_exit=0),
        str(root), seat_id="execute")
    assert v.verdict != "unverifiable:out_of_scope", v
    assert v.verdict in ("held", "refuted"), v.verdict

    # Absolute PATH is still the security boundary.
    outside = tmp_path / "outside.txt"
    outside.write_text("/usr/bin/env\n", encoding="utf-8")
    v2 = verify.verify_one(
        a(type="command_result",
          argv=["rg", "-c", "--", "env", str(outside)],
          expect_exit=0),
        str(root), seat_id="execute")
    assert v2.verdict == "unverifiable:out_of_scope"
    assert v2.detail.get("path") == str(outside)


def test_rg_dotdot_pattern_is_decidable_path_still_confined(tmp_path):
    root = tmp_path / "sub"
    root.mkdir()
    write(root, "skills.py", "see ../etc in a comment\n")
    v = verify.verify_one(
        a(type="command_result",
          argv=["rg", "-c", "--", "../etc", "skills.py"],
          expect_exit=0),
        str(root), seat_id="execute")
    assert v.verdict != "unverifiable:out_of_scope", v
    assert v.verdict in ("held", "refuted"), v.verdict


# --- Fix wave 4: rg pattern spellings (findings 1, 2, 7) ---


def _rg_outside_pair(tmp_path, argv_inside, argv_outside, outside_path):
    """Decidable inside root + out_of_scope for outside path, one spelling."""
    root = tmp_path / "sub"
    root.mkdir()
    write(root, "skills.py", "needle_token_xyz\n")
    v = verify.verify_one(
        a(type="command_result", argv=argv_inside, expect_exit=0),
        str(root), seat_id="execute")
    assert v.verdict != "unverifiable:out_of_scope", v
    assert v.verdict in ("held", "refuted"), v.verdict

    v2 = verify.verify_one(
        a(type="command_result", argv=argv_outside, expect_exit=0),
        str(root), seat_id="execute")
    assert v2.verdict == "unverifiable:out_of_scope", v2
    assert v2.detail.get("path") == str(outside_path)


def test_rg_attached_regexp_outside_path_is_out_of_scope(tmp_path):
    """--regexp=PAT must not drop the path operand (finding 1)."""
    outside = tmp_path / "outside.txt"
    outside.write_text("needle_token_xyz\n", encoding="utf-8")
    _rg_outside_pair(
        tmp_path,
        ["rg", "-c", "--regexp=needle_token_xyz", "skills.py"],
        ["rg", "-c", "--regexp=needle_token_xyz", str(outside)],
        outside,
    )


def test_rg_attached_e_outside_path_is_out_of_scope(tmp_path):
    """-e=PAT must not drop the path operand (finding 1)."""
    outside = tmp_path / "outside.txt"
    outside.write_text("needle_token_xyz\n", encoding="utf-8")
    _rg_outside_pair(
        tmp_path,
        ["rg", "-c", "-e=needle_token_xyz", "skills.py"],
        ["rg", "-c", "-e=needle_token_xyz", str(outside)],
        outside,
    )


def test_rg_empty_pattern_outside_path_is_out_of_scope(tmp_path):
    """Empty-string pattern occupies the pattern slot (finding 2)."""
    outside = tmp_path / "outside.txt"
    outside.write_text("anything\n", encoding="utf-8")
    _rg_outside_pair(
        tmp_path,
        ["rg", "-c", "", "skills.py"],
        ["rg", "-c", "", str(outside)],
        outside,
    )


def test_rg_attached_regexp_ddash_outside_path_is_out_of_scope(tmp_path):
    """--regexp=PAT -- PATH still confines PATH (finding 1)."""
    outside = tmp_path / "outside.txt"
    outside.write_text("needle_token_xyz\n", encoding="utf-8")
    _rg_outside_pair(
        tmp_path,
        ["rg", "-c", "--regexp=needle_token_xyz", "--", "skills.py"],
        ["rg", "-c", "--regexp=needle_token_xyz", "--", str(outside)],
        outside,
    )


def test_rg_path_operands_attached_and_empty_spellings():
    """Helper-level: spellings that used to exempt /etc/passwd now confine it."""
    for argv, expected in [
        (["rg", "-c", "--regexp=root", "/etc/passwd"], ["/etc/passwd"]),
        (["rg", "-c", "-e=root", "/etc/passwd"], ["/etc/passwd"]),
        (["rg", "-c", "--regexp=x", "--", "/etc/passwd"], ["/etc/passwd"]),
        (["rg", "-c", "", "/etc/passwd"], ["/etc/passwd"]),
        (["rg", "-c", "--", "root", "/etc/passwd"], ["/etc/passwd"]),
        (["rg", "-c", "--", "/usr/bin/env", "skills.py"], ["skills.py"]),
        (["rg", "-e", "pat", "skills.py"], ["skills.py"]),
        (["rg", "-c", "pat", "skills.py"], ["skills.py"]),
    ]:
        ops = verify._rg_path_operands(argv)
        assert ops == expected, (argv, ops, expected)


# --- Wave 14: git_rev raw bytes (non-UTF-8 dirty content) -------------------


def _write_bytes(root, name, data):
    path = os.path.join(str(root), name)
    os.makedirs(os.path.dirname(path) or str(root), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def test_git_rev_dirty_non_utf8_text_returns_dirty_not_raise(tmp_path):
    # Ordinary filename, latin-1 content: git does not treat it as binary
    # (no NUL in first 8000 bytes), so `git diff HEAD` emits raw worktree
    # bytes. text=True used to raise UnicodeDecodeError here.
    _init_repo(tmp_path)
    _commit_file(tmp_path, "a.txt", "hello\n", "a")
    _write_bytes(tmp_path, "a.txt", b"caf\xe9 latin1\n")
    verify.git_rev.cache_clear()
    rev = verify.git_rev(str(tmp_path))
    assert rev.startswith("dirty:")
    parts = rev.split(":")
    assert len(parts) == 3
    assert len(parts[2]) == 12


def test_run_verification_survives_dirty_non_utf8_worktree(tmp_path):
    # git_rev is called outside the per-assertion try; a decode crash would
    # take the whole panel. Pin that rows come back instead.
    _init_repo(tmp_path)
    _commit_file(tmp_path, "a.txt", "hello\n", "a")
    _write_bytes(tmp_path, "a.txt", b"caf\xe9 latin1\n")
    verify.git_rev.cache_clear()
    rev = verify.git_rev(str(tmp_path))
    rows = [_row("refuter", [
        a(type="text_at", path="a.txt", line=1, text="hello")])]
    out = verify.run_verification(
        rows, lambda _s: str(tmp_path), _drevs(tmp_path, rev=rev))
    assert ("refuter", 0) in out
    assert out[("refuter", 0)].verdict  # any verdict; panel survived


def test_git_rev_distinguishes_two_non_utf8_dirty_trees(tmp_path):
    # Two dirty trees whose modified content differs only in one non-UTF-8
    # byte must fingerprint differently.
    #
    # This does NOT demonstrate a collision in the old code, and an earlier
    # version of this comment claimed it did. errors="replace" on the encode
    # could never fire: a str obtained from a strict UTF-8 decode always
    # re-encodes to the original bytes (measured over 200k random inputs, 0
    # differ). The old path raised before it could hash anything, so under
    # the revert this test fails for the same reason as the other two.
    # What it pins is that raw-byte hashing keeps distinct trees distinct.
    a_root = tmp_path / "a"
    b_root = tmp_path / "b"
    a_root.mkdir()
    b_root.mkdir()
    _init_repo(a_root)
    _init_repo(b_root)
    _commit_file(a_root, "a.txt", "hello\n", "a")
    _commit_file(b_root, "a.txt", "hello\n", "a")
    _write_bytes(a_root, "a.txt", b"caf\xe9\n")
    _write_bytes(b_root, "a.txt", b"caf\xff\n")
    verify.git_rev.cache_clear()
    fa = verify.git_rev(str(a_root))
    fb = verify.git_rev(str(b_root))
    assert fa.startswith("dirty:")
    assert fb.startswith("dirty:")
    assert fa != fb


# --- Wave 15: findings 1, 3, 7 ----------------------------------------------


def _assert_hits_shape(detail, root, expect_count):
    """match_count is true; hits is min(count, 3) relative path:line entries."""
    assert detail["match_count"] == expect_count
    hits = detail["hits"]
    assert isinstance(hits, list)
    assert len(hits) == min(expect_count, 3)
    root = str(root)
    for hit in hits:
        assert ":" in hit
        path, line_s = hit.rsplit(":", 1)
        assert not os.path.isabs(path), hit
        assert os.path.isfile(os.path.join(root, path)), hit
        assert line_s.isdigit() and int(line_s) >= 1
        # Absolute path must not leak the operator layout.
        assert root not in hit


def test_symbol_present_held_carries_match_count_and_hits(tmp_path):
    write(tmp_path, "a.py", "compute_total()\n")
    write(tmp_path, "b.py", "x = compute_total()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope=".", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "held"
    _assert_hits_shape(v.detail, tmp_path, 2)
    assert v.detail["symbol"] == "compute_total"
    for hit in v.detail["hits"]:
        path, _ = hit.rsplit(":", 1)
        assert path in ("a.py", "b.py")


def test_symbol_present_refuted_carries_zero_hits(tmp_path):
    write(tmp_path, "a.py", "value = 1\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "refuted"
    _assert_hits_shape(v.detail, tmp_path, 0)
    assert v.detail["hits"] == []


def test_symbol_absent_held_and_refuted_carry_hits(tmp_path):
    write(tmp_path, "a.py", "value = 1\n")
    held = verify.verify_one(
        a(type="symbol_absent", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert held.verdict == "held"
    _assert_hits_shape(held.detail, tmp_path, 0)
    write(tmp_path, "b.py", "compute_total()\n")
    refuted = verify.verify_one(
        a(type="symbol_absent", scope=".", symbol="compute_total"),
        str(tmp_path))
    assert refuted.verdict == "refuted"
    _assert_hits_shape(refuted.detail, tmp_path, 1)
    assert refuted.detail["hits"] == ["b.py:1"]


def test_count_relation_held_and_refuted_carry_match_count_and_hits(tmp_path):
    write(tmp_path, "cat.md", "group: breadth\ngroup: breadth\ngroup: other\n")
    held = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: breadth",
          match="literal", relation="==", value=2, unit="matching_lines"),
        str(tmp_path))
    assert held.verdict == "held"
    _assert_hits_shape(held.detail, tmp_path, 2)
    assert held.detail["hits"] == ["cat.md:1", "cat.md:2"]
    refuted = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: breadth",
          match="literal", relation=">", value=5, unit="matching_lines"),
        str(tmp_path))
    assert refuted.verdict == "refuted"
    _assert_hits_shape(refuted.detail, tmp_path, 2)
    assert refuted.detail["match_count"] == 2


def test_rg_hits_paths_are_relative_not_absolute(tmp_path):
    write(tmp_path, "sub/a.py", "needle_token_here()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="sub", symbol="needle_token_here"),
        str(tmp_path))
    assert v.verdict == "held"
    # Must have hits: an empty loop would pass the relative-path property
    # without ever checking it (vacuous when _run_rg returns []).
    assert v.detail["hits"]
    _assert_hits_shape(v.detail, tmp_path, 1)
    for hit in v.detail["hits"]:
        assert not hit.startswith("/")
        assert str(tmp_path) not in hit
        assert hit.startswith("sub/")
        assert hit == "sub/a.py:1"


def test_binary_scope_file_and_dir_agree_for_symbol(tmp_path):
    """Finding 3: verdict must not depend on how the scope is spelled.

    Both spellings search binary content (--text): a true claim holds either
    way. No prior test reached a binary file.
    """
    blob = tmp_path / "sub" / "blob.bin"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(b"prefix\x00\x00NEEDLE_TOKEN\x00tail\n")
    cases = []
    for scope in ("sub/blob.bin", "sub"):
        for kind in ("symbol_present", "symbol_absent"):
            v = verify.verify_one(
                a(type=kind, scope=scope, symbol="NEEDLE_TOKEN"),
                str(tmp_path))
            cases.append((kind, scope, v.verdict, v.detail.get("match_count")))
    by_kind = {}
    for kind, scope, verdict, count in cases:
        by_kind.setdefault(kind, []).append((scope, verdict, count))
    # Pairwise agreement: file and dir spellings share verdict and count.
    for kind, pairs in by_kind.items():
        assert len(pairs) == 2
        (_s0, v0, c0), (_s1, v1, c1) = pairs
        assert v0 == v1, (kind, pairs)
        assert c0 == c1, (kind, pairs)
    # And the agreed answer is the truthful one under --text search.
    present = by_kind["symbol_present"][0]
    absent = by_kind["symbol_absent"][0]
    assert present[1] == "held" and present[2] >= 1
    assert absent[1] == "refuted" and absent[2] >= 1


def test_command_timeout_is_unverifiable_and_run_survives(tmp_path, monkeypatch):
    write(tmp_path, "hello.txt", "hi\n")
    verify.git_rev(str(tmp_path))

    def hang(*_a, **_k):
        raise verify.subprocess.TimeoutExpired(cmd=["cat"], timeout=1)

    monkeypatch.setattr(verify.subprocess, "run", hang)
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "unverifiable:command_timeout"
    # A second assertion still runs: timeout is not a panel-killing exception.
    v2 = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v2.verdict == "unverifiable:command_timeout"


def test_command_error_is_unverifiable_and_run_survives(tmp_path, monkeypatch):
    write(tmp_path, "hello.txt", "hi\n")
    verify.git_rev(str(tmp_path))

    def boom(*_a, **_k):
        raise OSError(13, "Permission denied")

    monkeypatch.setattr(verify.subprocess, "run", boom)
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "unverifiable:command_error"
    assert "Permission denied" in str(v.detail.get("error", ""))
    v2 = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v2.verdict == "unverifiable:command_error"


# --- Wave 16: --null vimgrep parse, out-of-root hits, known limits -----------


def test_match_text_with_colon_digits_does_not_false_refute(tmp_path):
    """Match text shaped like path:line:col must not break the parser.

    Without --null the greedy path group swallows `doc2.md:1:1:NEEDLE see a.py`
    as the path and fabricates two files from one. matching_files == 1 is true
    and would be refuted. This test fails if --null is removed from rg_argv.
    """
    write(tmp_path, "doc2.md",
          "NEEDLE see a.py:1:1:x\nNEEDLE see b.py:2:1:y\n")
    for unit, want in (("matches", 2), ("matching_lines", 2),
                       ("matching_files", 1)):
        v = verify.verify_one(
            a(type="count_relation", scope="doc2.md", pattern="NEEDLE",
              match="literal", relation="==", value=want, unit=unit),
            str(tmp_path))
        assert v.verdict == "held", (unit, v.verdict, v.detail)
        assert v.detail["match_count"] == want, unit
        for hit in v.detail["hits"]:
            path, line_s = hit.rsplit(":", 1)
            assert path == "doc2.md", hit
            assert line_s.isdigit()
    # The assertion that was false-killed at HEAD.
    v = verify.verify_one(
        a(type="count_relation", scope="doc2.md", pattern="NEEDLE",
          match="literal", relation="==", value=1, unit="matching_files"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 1
    assert v.detail["hits"] == ["doc2.md:1"]


def test_match_text_with_colon_digits_fails_without_null(tmp_path, monkeypatch):
    """--null is required; records without NUL are ignored by the parser.

    Pins two properties that the colon-in-match held verdict depends on:
    (1) rg_argv includes --null, and (2) _count_from_vimgrep ignores a record
    with no NUL even when the line looks like path:line:col:text. Without both
    pins, the rejected pre-wave-16 greedy regex can return as a no-NUL fallback
    while --null stays and every end-to-end count still comes out right.
    """
    # Property 1: the production argv carries --null.
    argv = verify.rg_argv("NEEDLE", "doc2.md", False, "matching_files")
    assert "--null" in argv, argv

    # Property 2: a colon-form record with no NUL is ignored, not counted.
    # Shape that the old greedy parser would accept as path:line:col:text.
    no_nul_lines = [
        "doc2.md:1:1:NEEDLE see a.py:1:1:x",
        "doc2.md:2:1:NEEDLE see b.py:2:1:y",
        "",
    ]
    total, hits = verify._count_from_vimgrep(
        no_nul_lines, "matching_files", str(tmp_path))
    assert total == 0, (total, hits)
    assert hits == [], hits
    # Same lines with a NUL after the path must still count (parser works).
    with_nul = [
        "doc2.md\x001:1:NEEDLE see a.py:1:1:x",
        "doc2.md\x002:1:NEEDLE see b.py:2:1:y",
        "",
    ]
    total_n, hits_n = verify._count_from_vimgrep(
        with_nul, "matching_files", str(tmp_path))
    assert total_n == 1, (total_n, hits_n)
    assert hits_n == ["doc2.md:1"]

    write(tmp_path, "doc2.md",
          "NEEDLE see a.py:1:1:x\nNEEDLE see b.py:2:1:y\n")
    orig = verify.rg_argv

    def without_null(pattern, scope, word, unit=None):
        argv = orig(pattern, scope, word, unit)
        return [x for x in argv if x != "--null"]

    monkeypatch.setattr(verify, "rg_argv", without_null)
    # Parser requires NUL records: without --null every line is skipped, so
    # match_count is 0 and matching_files == 1 is refuted. Either way the
    # true claim does not hold when --null is gone.
    v = verify.verify_one(
        a(type="count_relation", scope="doc2.md", pattern="NEEDLE",
          match="literal", relation="==", value=1, unit="matching_files"),
        str(tmp_path))
    assert v.verdict == "refuted", (v.verdict, v.detail)


def test_colon_in_filename_keeps_working(tmp_path):
    """A file named a:b.txt must still parse correctly with --null.

    The old greedy regex handled this; a naive non-greedy rewrite would not.
    """
    write(tmp_path, "a:b.txt", "NEEDLE here\n")
    for unit, want in (("matches", 1), ("matching_lines", 1),
                       ("matching_files", 1)):
        v = verify.verify_one(
            a(type="count_relation", scope=".", pattern="NEEDLE",
              match="literal", relation="==", value=want, unit=unit),
            str(tmp_path))
        assert v.verdict == "held", (unit, v.verdict, v.detail)
        assert v.detail["match_count"] == want
        assert v.detail["hits"] == ["a:b.txt:1"]


def test_match_text_exactly_x_1_1_y(tmp_path):
    """Matched text that is exactly the ambiguous shape x:1:1:y at EOL."""
    write(tmp_path, "edge.md", "prefix x:1:1:y\n")
    # Search for the whole token so the match text is the ambiguous shape.
    v = verify.verify_one(
        a(type="count_relation", scope="edge.md", pattern="x:1:1:y",
          match="literal", relation="==", value=1, unit="matches"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 1
    assert v.detail["hits"] == ["edge.md:1"]
    v_files = verify.verify_one(
        a(type="count_relation", scope="edge.md", pattern="x:1:1:y",
          match="literal", relation="==", value=1, unit="matching_files"),
        str(tmp_path))
    assert v_files.verdict == "held"
    assert v_files.detail["match_count"] == 1


def test_newline_in_filename_is_a_known_limit(tmp_path):
    """Filename containing a newline splits the stdout record (known limit).

    Both HEAD's colon regex and --null give the right *counts* (1/1/1) with a
    truncated hit path. Pin that as current behaviour so the next person does
    not read the truncated path as correct. Not fixed here.
    """
    # Create a file whose name embeds a newline. APFS and the CS volume both
    # allow it; skip if the filesystem refuses.
    name = "nl\nname.txt"
    try:
        write(tmp_path, name, "NEEDLE only\n")
    except OSError:
        pytest.skip("filesystem refuses newline in filename")
    assert (tmp_path / name).is_file()
    for unit in ("matches", "matching_lines", "matching_files"):
        v = verify.verify_one(
            a(type="count_relation", scope=".", pattern="NEEDLE",
              match="literal", relation="==", value=1, unit=unit),
            str(tmp_path))
        assert v.verdict == "held", (unit, v.verdict, v.detail)
        assert v.detail["match_count"] == 1
    # The hit path is truncated at the newline: the second segment of the
    # name is what survives as a "path". Documented limit, not a bug to fix.
    v = verify.verify_one(
        a(type="count_relation", scope=".", pattern="NEEDLE",
          match="literal", relation="==", value=1, unit="matches"),
        str(tmp_path))
    assert v.detail["hits"]
    # Whatever path fragment we got, it is not the full newline-bearing name
    # joined as a single path:line token (that would require multi-line records).
    for hit in v.detail["hits"]:
        assert "\n" not in hit


# --- Wave 17: rg stdout split on LF only (not str.splitlines) ---------------


def test_match_text_with_nel_does_not_false_refute(tmp_path):
    """U+0085 (NEL) inside match text must not fabricate a second hit.

    rg separates records with \\n only. str.splitlines() also breaks on NEL,
    so one record becomes two and the tail half parses as path fake:1 when it
    holds NUL + digits:digits:. True matching_files == 1 is then refuted.
    Fails if the LF-only split in _run_rg is reverted to splitlines().
    """
    # UTF-8 of U+0085 is C2 85; with text=True subprocess that becomes NEL.
    _write_bytes(tmp_path, "b.bin", b"NEEDLE\xc2\x85fake\x001:1:x\n")
    for unit, want in (("matches", 1), ("matching_lines", 1),
                       ("matching_files", 1)):
        v = verify.verify_one(
            a(type="count_relation", scope=".", pattern="NEEDLE",
              match="literal", relation="==", value=want, unit=unit),
            str(tmp_path))
        assert v.verdict == "held", (unit, v.verdict, v.detail)
        assert v.detail["match_count"] == want, unit
        assert v.detail["hits"] == ["b.bin:1"], (unit, v.detail["hits"])
    v = verify.verify_one(
        a(type="count_relation", scope=".", pattern="NEEDLE",
          match="literal", relation="==", value=1, unit="matching_files"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 1
    assert v.detail["hits"] == ["b.bin:1"]
    assert "fake" not in "".join(v.detail["hits"])


def test_match_text_with_bare_cr_stays_one_record(tmp_path, monkeypatch):
    """Bare CR in match text stays inside one record on a live rg run.

    splitlines() treats CR as a boundary and would fabricate fake:1 the same
    way as NEL. The capture layer must decode bytes without universal newlines
    so the CR survives into the parser; text=True rewrites CR to LF and the
    true matching_files == 1 claim is refuted.

    Live: write the bytes, run real verify_one (real rg). Captures the records
    handed to the parser from that run — not a fake process. Fails if
    text=True is restored on the capture and if the LF-only split reverts to
    splitlines().
    """
    _write_bytes(tmp_path, "b.bin", b"NEEDLE\rfake\x001:1:x\n")
    captured = []
    orig = verify._count_from_vimgrep

    def wrap(lines, unit, root):
        captured.append(list(lines))
        return orig(lines, unit, root)

    monkeypatch.setattr(verify, "_count_from_vimgrep", wrap)
    v = verify.verify_one(
        a(type="count_relation", scope=".", pattern="NEEDLE",
          match="literal", relation="==", value=1, unit="matching_files"),
        str(tmp_path))
    assert v.verdict == "held", (v.verdict, v.detail)
    assert v.detail["match_count"] == 1
    assert v.detail["hits"] == ["b.bin:1"]
    assert "fake" not in "".join(v.detail["hits"])
    assert captured, "expected _count_from_vimgrep to run"
    records = [ln for ln in captured[0] if ln]
    assert len(records) == 1, records
    assert "\r" in records[0], repr(records[0])


def test_match_text_with_vertical_tab_stays_one_record(tmp_path):
    """VT (U+000B) is in the same separator class as NEL for splitlines().

    Names the class, not the single character: one more splitlines boundary
    that must not inflate the hit count.
    """
    _write_bytes(tmp_path, "b.bin", b"NEEDLE\x0bfake\x001:1:x\n")
    for unit, want in (("matches", 1), ("matching_lines", 1),
                       ("matching_files", 1)):
        v = verify.verify_one(
            a(type="count_relation", scope=".", pattern="NEEDLE",
              match="literal", relation="==", value=want, unit=unit),
            str(tmp_path))
        assert v.verdict == "held", (unit, v.verdict, v.detail)
        assert v.detail["match_count"] == want
        assert v.detail["hits"] == ["b.bin:1"]


def test_out_of_root_hit_is_dropped_not_passed_through():
    """_rel_path refuses paths outside root; _count_from_vimgrep drops them.

    Chosen: drop the hit (not raise). verify_one already blocks out-of-root
    scopes, so this is the last line of defence for the rule that a verdict
    never carries the operator's layout. Raising would need a new
    unverifiable path on a channel that is not currently reachable from a
    live seat; dropping keeps the count honest and the hits free of abs paths.
    """
    # Synthesise a --null record pointing outside root.
    line = "/other/place/y.py\x003:1:needle"
    total, hits = verify._count_from_vimgrep([line], "matches", "/tmp/root")
    assert total == 0
    assert hits == []
    # Relative out-of-root via .. also drops.
    line2 = "/tmp/root/../outside.py\x001:1:x"
    # realpath of /tmp/root/../outside.py is /tmp/outside.py -- not under root.
    total2, hits2 = verify._count_from_vimgrep(
        [line2], "matches", "/tmp/root")
    assert total2 == 0
    assert hits2 == []


# --- Wave 19: --encoding=none, decode pin, command_result bytes, error scrub -


def test_utf16_bom_file_literal_symbol_present_holds(tmp_path):
    """UTF-16 LE/BE BOM files: raw ASCII NEEDLE is found under --encoding=none.

    Default --encoding=auto sniffs the BOM, transcodes, and the ASCII needle
    no longer matches as bytes. Fails if --encoding=none is removed from
    rg_argv (match:literal so --word-regexp is off; the word residual is a
    separate known limit).
    """
    _write_bytes(tmp_path, "le.bin", b"\xff\xfeNEEDLE\n")
    _write_bytes(tmp_path, "be.bin", b"\xfe\xffNEEDLE\n")
    for name in ("le.bin", "be.bin"):
        v = verify.verify_one(
            a(type="symbol_present", scope=name, symbol="NEEDLE",
              match="literal"),
            str(tmp_path))
        assert v.verdict == "held", (name, v.verdict, v.detail)
        assert v.detail["match_count"] == 1
        assert v.detail["hits"] == [f"{name}:1"]
        cr = verify.verify_one(
            a(type="count_relation", scope=name, pattern="NEEDLE",
              match="literal", relation="==", value=1, unit="matches"),
            str(tmp_path))
        assert cr.verdict == "held", (name, cr.verdict, cr.detail)
        assert cr.detail["match_count"] == 1
        assert cr.detail["hits"] == [f"{name}:1"]


def test_plain_ascii_and_utf8_bom_files_are_a_non_regression(tmp_path):
    """Plain ASCII and UTF-8 BOM files still match under symbol_present.

    Non-regression for ordinary files: plain ASCII and a real UTF-8 BOM file
    hold under every encoding setting, so this test does not pin
    --encoding=none. The pin is held by test_rg_argv_is_the_pinned_invocation
    (argv shape), test_utf16_bom_file_literal_symbol_present_holds (UTF-16
    BOM holds only with none), and
    test_utf16_bom_word_match_against_invalid_byte_is_a_known_limit (word
    residual under the production argv).
    """
    _write_bytes(tmp_path, "plain.bin", b"NEEDLE\n")
    _write_bytes(tmp_path, "utf8bom.bin", b"\xef\xbb\xbfNEEDLE\n")
    for name in ("plain.bin", "utf8bom.bin"):
        v = verify.verify_one(
            a(type="symbol_present", scope=name, symbol="NEEDLE",
              match="literal"),
            str(tmp_path))
        assert v.verdict == "held", (name, v.verdict, v.detail)
        assert v.detail["match_count"] == 1
        assert v.detail["hits"] == [f"{name}:1"]


def test_utf16_bom_word_match_against_invalid_byte_is_a_known_limit(tmp_path):
    """Invalid or incomplete UTF-8 adjacent on either side defeats --word-regexp.

    Measured residual under the production argv (ripgrep 15.2.0, --word-regexp):
    an invalid byte or incomplete multi-byte sequence immediately before OR
    after the needle yields rc=1; a space / NBSP / ZWSP separator holds.
    The UTF-16 BOM case is one instance (BOM bytes are invalid UTF-8 before
    the needle). Not "a BOM byte before" alone — that wording was narrower
    than the measured shape. Not fixed here; record the residual the way
    newline-in-filename is recorded. --encoding=none still fixes the
    auto-transcode false refute for match:literal on the same files.
    """
    _write_bytes(tmp_path, "le.bin", b"\xff\xfeNEEDLE\n")
    _write_bytes(tmp_path, "after.bin", b"NEEDLE\xff\n")
    _write_bytes(tmp_path, "sp.bin", b"\xff\xfe NEEDLE \n")
    # Default match is word (--word-regexp).
    le = verify.verify_one(
        a(type="symbol_present", scope="le.bin", symbol="NEEDLE"),
        str(tmp_path))
    assert le.verdict == "refuted", (le.verdict, le.detail)
    assert le.detail["match_count"] == 0
    # Explicit word spelling of the same residual.
    le_word = verify.verify_one(
        a(type="symbol_present", scope="le.bin", symbol="NEEDLE",
          match="word"),
        str(tmp_path))
    assert le_word.verdict == "refuted"
    # Invalid byte AFTER the needle is the same residual (either side).
    after = verify.verify_one(
        a(type="symbol_present", scope="after.bin", symbol="NEEDLE",
          match="word"),
        str(tmp_path))
    assert after.verdict == "refuted", (after.verdict, after.detail)
    assert after.detail["match_count"] == 0
    # Ordinary separator before the needle restores the word boundary.
    sp = verify.verify_one(
        a(type="symbol_present", scope="sp.bin", symbol="NEEDLE",
          match="word"),
        str(tmp_path))
    assert sp.verdict == "held", (sp.verdict, sp.detail)
    assert sp.detail["match_count"] == 1


def test_non_utf8_match_text_returns_verdict_not_exception(tmp_path):
    """Undecodable byte on the matching line must not raise out of verify_one.

    Wave 18 fixed capture to bytes + errors=replace. Only the universal-
    newlines half was pinned. Mutating the decode alone to errors=\"strict\"
    while keeping bytes capture leaves the suite green otherwise; this live
    run fails under strict and holds under replace.
    """
    _write_bytes(tmp_path, "bad.bin", b"NEEDLE_TOKEN \xff\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="bad.bin", symbol="NEEDLE_TOKEN",
          match="literal"),
        str(tmp_path))
    assert v.verdict == "held", (v.verdict, v.detail)
    assert v.detail["match_count"] == 1
    assert v.detail["hits"] == ["bad.bin:1"]


def test_search_error_detail_does_not_carry_absolute_root(tmp_path):
    """search_error detail[\"error\"] must not leak the verification root path.

    Hits already go through _rel_path; rg's stderr named the file absolutely
    and detail passed it through. Same rule: the operator layout is not a
    finding.
    """
    bad = tmp_path / "bad.txt"
    bad.write_text("NEEDLE\n")
    os.chmod(bad, 0)
    try:
        v = verify.verify_one(
            a(type="symbol_present", scope="bad.txt", symbol="NEEDLE",
              match="literal"),
            str(tmp_path))
    finally:
        os.chmod(bad, 0o644)
    assert v.verdict == "unverifiable:search_error"
    err = v.detail.get("error", "")
    assert isinstance(err, str)
    assert err, "expected non-empty error detail from rg stderr"
    root = str(tmp_path)
    assert root not in err, err
    assert os.path.realpath(root) not in err, err
    # Relative name may remain; absolute layout must not.
    assert not any(
        part.startswith("/") and "bad.txt" in part
        for part in err.replace(":", " ").split()
    ), err


def test_search_error_when_root_unreadable_does_not_carry_absolute_root(tmp_path):
    """When the erroring path is the root itself, detail must not leak it.

    rg writes ``rg: <path>: <message>``. Wave 20's boundary rule only
    scrubbed on sep/EOS, so root followed by ``:`` survived into
    detail[\"error\"]. This fixture makes the root unreadable (scope \".\"),
    which is the case the function exists for and the sibling-only fixture
    never reaches.

    Mutation that kills this: drop the ``:`` branch in
    _remove_rooted_prefix (revert to sep/EOS only). Survives pre-wave-20
    boundary-free str.replace (which does scrub root+:).
    """
    # Something under root so the tree is not empty; root mode is what
    # makes rg fail on the directory itself.
    (tmp_path / "x.txt").write_text("NEEDLE\n")
    root = str(tmp_path)
    mode = os.stat(root).st_mode
    try:
        os.chmod(root, 0o000)
        v = verify.verify_one(
            a(type="symbol_present", scope=".", symbol="NEEDLE",
              match="literal"),
            root)
    finally:
        os.chmod(root, mode)
    assert v.verdict == "unverifiable:search_error", (v.verdict, v.detail)
    err = v.detail.get("error", "")
    assert isinstance(err, str)
    assert err, "expected non-empty error detail from rg stderr"
    assert root not in err, err
    assert os.path.realpath(root) not in err, err
    # Absolute layout must not appear; a residual ``rg: : ...`` form is fine.
    assert not any(
        part.startswith("/") for part in err.replace(":", " ").split()
    ), err


def test_command_result_preserves_bare_cr_and_normalises_only_crlf(tmp_path):
    """Live cat: bare CR survives; only CRLF is normalised to LF.

    Four-row capture contract for command_result (bytes capture, UTF-8
    decode with errors=replace, explicit .replace("\\r\\n", "\\n")):

      file bytes              expect_contains     verdict
      b"hello\\rworld\\n"      "hello\\rworld"      held
      b"hello\\rworld\\n"      "hello\\nworld"      refuted
      b"hello\\r\\nworld\\n"    "hello\\nworld"      held
      b"hello\\r\\nworld\\n"    "hello\\r\\nworld"    refuted

    Mutation that restores text=True (universal newlines) inverts the bare-CR
    rows and leaves the rest of the suite green. Mutation that drops only
    .replace("\\r\\n", "\\n") while keeping bytes capture inverts the CRLF
    rows. Both must fail this test.

    Passes only under the production capture: bytes + decode(errors=replace)
    + explicit CRLF→LF. Fails under text=True capture and under bytes capture
    without the .replace.
    """
    bare = tmp_path / "bare_cr.txt"
    bare.write_bytes(b"hello\rworld\n")
    crlf = tmp_path / "crlf.txt"
    crlf.write_bytes(b"hello\r\nworld\n")
    root = str(tmp_path)

    def cat(name, expect):
        return verify.verify_one(
            a(type="command_result", argv=["cat", name], expect_exit=0,
              expect_stream="stdout", expect_contains=expect),
            root, seat_id="execute")

    held_bare = cat("bare_cr.txt", "hello\rworld")
    assert held_bare.verdict == "held", (held_bare.verdict, held_bare.detail)
    refuted_bare = cat("bare_cr.txt", "hello\nworld")
    assert refuted_bare.verdict == "refuted", (
        refuted_bare.verdict, refuted_bare.detail)

    held_crlf = cat("crlf.txt", "hello\nworld")
    assert held_crlf.verdict == "held", (held_crlf.verdict, held_crlf.detail)
    refuted_crlf = cat("crlf.txt", "hello\r\nworld")
    assert refuted_crlf.verdict == "refuted", (
        refuted_crlf.verdict, refuted_crlf.detail)


def test_scrub_root_leaves_sibling_paths_that_start_with_root():
    """Root scrub must not mangle a path that merely starts with the root.

    ``/tmp/foo`` is a prefix of ``/tmp/foo2`` and ``/tmp/foobar``. A bare
    replace(prefix, \"\") turns those into relative-looking fragments that
    are not paths under root. Only a path-boundary match (prefix followed by
    separator or end of string) is removed; the real under-root case still
    scrubs to a relative name.

    Mutation that kills this: pre-wave-20 boundary-free str.replace of the
    root prefix. Survives a revert of only the ``:`` boundary branch.
    """
    root = "/tmp/foo"
    # Collisions: sibling absolute paths that share a string prefix.
    assert verify._scrub_root_from_text(
        "rg: /tmp/foo2/x: Permission denied", root) == (
        "rg: /tmp/foo2/x: Permission denied")
    assert verify._scrub_root_from_text(
        "rg: /tmp/foobar: err", root) == "rg: /tmp/foobar: err"
    # Real case the function exists for: path under root becomes relative.
    assert verify._scrub_root_from_text(
        "rg: /tmp/foo/x: Permission denied", root) == (
        "rg: x: Permission denied")
    # Exact root at end of the message is still scrubbed.
    assert verify._scrub_root_from_text("at /tmp/foo", root) == "at "
    # Trailing-slash spelling of a path under root.
    assert verify._scrub_root_from_text(
        "rg: /tmp/foo/: Permission denied", root) == (
        "rg: : Permission denied")


def test_scrub_root_removes_prefix_before_rg_field_separator():
    """Root followed by rg's ``:`` field separator is a path boundary.

    When the failing path is the root itself, stderr is
    ``rg: <root>: <message>`` — prefix then ``:``, not sep/EOS. That must
    scrub; sibling-collision rows remain the wave-20 test's job.

    Mutation that kills this: drop the ``:`` branch in
    _remove_rooted_prefix. Survives pre-wave-20 boundary-free replace
    (which also scrubs root+:, while killing the sibling test).
    """
    root = "/tmp/foo"
    assert verify._scrub_root_from_text(
        "rg: /tmp/foo: Permission denied (os error 13)", root) == (
        "rg: : Permission denied (os error 13)")
    # Root is gone; the message field remains.
    out = verify._scrub_root_from_text(
        "rg: /tmp/foo: Permission denied", root)
    assert root not in out
    assert "Permission denied" in out
    assert out == "rg: : Permission denied"


# --- Wave 22: structural error scrub (unreadable + realpath pin) -------------


def test_unreadable_detail_does_not_carry_absolute_root(tmp_path):
    """unverifiable:unreadable detail must not leak the verification root.

    text_at getsize/open and _scope_ok stat/getsize all put str(OSError)
    into detail[\"error\"]; Python's OSError ends with the absolute filename.
    Wave 21 scrubbed search_error's stderr; these four sites still published
    the layout until free-text error details shared one scrubbing path.

    Live chmod, no monkeypatch. Mutation that kills this: any of the four
    unreadable sites returning {\"error\": str(exc)} instead of
    _error_detail(exc, root). Passes only when every unreadable site routes
    through _error_detail (or an equivalent scrub-then-truncate of the root).
    Fails under the pre-wave-22 str(exc) form, and under a helper that
    truncates before scrubbing when the path sits past the cap.
    """
    if os.geteuid() == 0:
        pytest.skip("root can read mode-000 directories")
    noperm = tmp_path / "sub"
    noperm.mkdir()
    write(tmp_path, "sub/g.txt", "hello world enough\n")
    root = str(tmp_path)
    real = os.path.realpath(root)
    abs_root = os.path.abspath(root)
    noperm.chmod(0o000)
    try:
        cases = [
            ("text_at",
             dict(type="text_at", path="sub/g.txt", line=1,
                  text="hello world enough")),
            ("symbol_present",
             dict(type="symbol_present", scope="sub/g.txt",
                  symbol="hello")),
            ("count_relation",
             dict(type="count_relation", scope="sub/g.txt",
                  pattern="hello", match="literal", relation=">=",
                  value=1, unit="matching_lines")),
        ]
        for kind, fields in cases:
            v = verify.verify_one(a(**fields), root)
            assert v.verdict == "unverifiable:unreadable", (kind, v.verdict)
            err = v.detail.get("error", "")
            assert isinstance(err, str) and err, kind
            assert root not in err, (kind, err)
            assert real not in err, (kind, err)
            assert abs_root not in err, (kind, err)
            # Absolute path tokens that name the file under root must not
            # remain; residual relative ``sub/g.txt`` is fine.
            assert not any(
                part.startswith("/") and "g.txt" in part
                for part in err.replace(":", " ").replace("'", " ").split()
            ), (kind, err)
    finally:
        noperm.chmod(0o700)


def test_scrub_root_includes_realpath_when_spelling_differs():
    """Root spelled via /tmp must still scrub the /private/tmp realpath form.

    On macOS, /tmp is a symlink to /private/tmp. rg names the realpath in
    stderr. Without realpath in _scrub_root_from_text's candidate list, the
    spelling alone leaves an absolute fragment (``/private``).

    Live: directory under /tmp, mode 000, scope \".\". Skips when realpath
    equals the spelling (Linux, no symlink). Mutation that kills this: drop
    the two realpath() entries from the candidate list. Passes only when
    realpath is among the scrub prefixes (or an equivalent that expands
    the symlink). Survives a spelling-only candidate list only when the
    platform already has realpath == spelling — which is why this fixture
    requires them to differ.
    """
    if os.geteuid() == 0:
        pytest.skip("root can read mode-000 directories")
    import tempfile
    import shutil

    root = tempfile.mkdtemp(prefix="seats-scrub-rp-", dir="/tmp")
    real = os.path.realpath(root)
    # Need a realpath that differs from the spelling we pass to verify;
    # otherwise this cannot pin the realpath candidate list.
    if real == os.path.abspath(root):
        shutil.rmtree(root)
        pytest.skip("realpath equals root spelling on this platform")
    try:
        with open(os.path.join(root, "x.txt"), "w", encoding="utf-8") as handle:
            handle.write("NEEDLE\n")
        mode = os.stat(root).st_mode
        try:
            os.chmod(root, 0o000)
            v = verify.verify_one(
                a(type="symbol_present", scope=".", symbol="NEEDLE",
                  match="literal"),
                root)
        finally:
            os.chmod(root, mode)
        assert v.verdict == "unverifiable:search_error", (v.verdict, v.detail)
        err = v.detail.get("error", "")
        assert isinstance(err, str) and err
        assert root not in err, err
        assert real not in err, err
        assert os.path.abspath(root) not in err, err
        # Mutation without realpath leaves ``/private`` as an absolute token.
        assert not any(
            part.startswith("/") for part in err.replace(":", " ").split()
        ), err
    finally:
        try:
            os.chmod(root, 0o755)
        except OSError:
            pass
        shutil.rmtree(root, ignore_errors=True)


# --- Wave 23: pin _error_detail's three docstring contracts -----------------


def test_error_detail_scrubs_before_truncate_on_long_unreadable_root(tmp_path):
    """Scrub-before-truncate must hold when the root itself exceeds the cap.

    Live chmod, no monkeypatch. Nest directories under tmp_path until the
    absolute realpath is longer than ERROR_DETAIL_MAX (derived from the
    constant — not a hardcoded length), make that root mode 000, scope \".\".
    rg then emits ``rg: <realpath>: Permission denied``; the realpath spans
    the truncation boundary.

    Under scrub-then-truncate the detail is short and absolute-free. Under
    truncate-then-scrub the cut mid-path leaves a head fragment of the
    operator layout (measured: ~200 absolute characters published) and
    every prior test stayed green. This test must fail that swap.

    Also pins ERROR_DETAIL_MAX itself: a free-text message longer than the
    constant is cut to exactly that length. Raising the constant alone is
    not what this asserts; removing the cut is.

    Mutations that kill this:
      - swap the scrub and truncate lines in _error_detail (absolute leak)
      - drop the ``text = text[:ERROR_DETAIL_MAX]`` cut (bound fails)
    Passes only under scrub-then-truncate with the live bound applied.
    Fails under truncate-first on the long unreadable root, and under a
    helper that never truncates on the oversized free-text pin.
    """
    if os.geteuid() == 0:
        pytest.skip("root can read mode-000 directories")

    # Nest until realpath exceeds ERROR_DETAIL_MAX so truncate-first cannot
    # match the full prefix. Length is derived from the constant.
    cur = tmp_path
    seg = "d" * 24
    for _ in range(64):
        if len(os.path.realpath(str(cur))) > verify.ERROR_DETAIL_MAX:
            break
        nxt = cur / seg
        nxt.mkdir(exist_ok=True)
        cur = nxt
    else:
        pytest.fail(
            "could not nest a root longer than ERROR_DETAIL_MAX="
            f"{verify.ERROR_DETAIL_MAX}")
    root = str(cur)
    real = os.path.realpath(root)
    abs_root = os.path.abspath(root)
    assert len(real) > verify.ERROR_DETAIL_MAX, (len(real), real)

    (cur / "x.txt").write_text("NEEDLE\n", encoding="utf-8")
    mode = os.stat(root).st_mode
    try:
        os.chmod(root, 0o000)
        v = verify.verify_one(
            a(type="symbol_present", scope=".", symbol="NEEDLE",
              match="literal"),
            root)
    finally:
        os.chmod(root, mode)

    assert v.verdict == "unverifiable:search_error", (v.verdict, v.detail)
    err = v.detail.get("error", "")
    assert isinstance(err, str) and err, v.detail
    # Finding 1: no absolute layout fragment survives.
    assert root not in err, err
    assert real not in err, err
    assert abs_root not in err, err
    assert not any(
        part.startswith("/") for part in err.replace(":", " ").split()
    ), err
    # Finding 2 (live half): detail is never longer than the bound.
    assert len(err) <= verify.ERROR_DETAIL_MAX, (len(err), err)
    # Finding 2 (bound pin): a long free-text message is cut to the constant.
    # The live fixture above scrubs the path away so the message is short;
    # this oversized payload is what actually forces the cut.
    oversized = "n" * (verify.ERROR_DETAIL_MAX + 50)
    bounded = verify._error_detail(oversized, root)
    assert bounded == {"error": "n" * verify.ERROR_DETAIL_MAX}
    assert len(bounded["error"]) == verify.ERROR_DETAIL_MAX


def test_error_detail_omits_error_key_when_message_empty():
    """Empty free-text yields {} not {\"error\": \"\"}.

    _run_rg's exit-code path used to build {\"error\": text} if text else {}
    deliberately so a silent rg failure yields a detail with no error key
    rather than an empty string. The helper keeps that contract.

    Mutation that kills this: always ``return {\"error\": text}``.
    Passes only when empty or None message drops the key. Non-empty still
    carries it.
    """
    root = "/tmp/seats-error-detail-empty"
    assert verify._error_detail("", root) == {}
    assert verify._error_detail(None, root) == {}
    # Non-empty still publishes the key (positive control).
    assert verify._error_detail("boom", root) == {"error": "boom"}
    # Scrubbing the entire message away is also empty.
    assert verify._error_detail(root, root) == {}


# --- Wave 24: source-level guard — no ninth unscrubbed {"error": ...} site --


def _enclosing_function_names(stack):
    """Innermost-first names of FunctionDef/AsyncFunctionDef nodes on stack."""
    names = []
    for node in reversed(stack):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.append(node.name)
    return names


def _iter_error_key_dict_literals(tree):
    """Yield (lineno, enclosing_funcs, value_node) for dicts with key \"error\".

    Only constant string keys count. Dynamic keys, dict() calls, and
    **unpacking are outside this instrument (see the guard's docstring).
    """
    stack = []

    def visit(node):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "error":
                    yield (
                        getattr(node, "lineno", None),
                        _enclosing_function_names(stack),
                        value,
                    )
        stack.append(node)
        for child in ast.iter_child_nodes(node):
            yield from visit(child)
        stack.pop()

    yield from visit(tree)


def _error_dict_literal_is_allowed(enclosing_funcs, value):
    """Return True when this {\"error\": ...} site is an approved shape.

    Production builds free-text error details by returning the whole dict from
    `_error_detail`, not by writing {\"error\": _error_detail(...)}. So the
    allowed sites are:

    1. Any dict literal inside `_error_detail` itself (the helper constructs
       the scrubbed dict).
    2. The one exemption in `run_verification` whose value is the bare name
       `root_error` — root_for raised, so there is no root to scrub against.
    """
    if not enclosing_funcs:
        return False
    innermost = enclosing_funcs[0]
    if innermost == "_error_detail":
        return True
    if (
        innermost == "run_verification"
        and isinstance(value, ast.Name)
        and value.id == "root_error"
    ):
        return True
    return False


def test_error_dict_literals_route_through_error_detail():
    """Source-level guard: {\"error\": ...} literals must use the scrub path.

    Instrument: parse verify.py with ``ast``. Every dict literal whose key is
    the constant string ``\"error\"`` must sit either inside ``_error_detail``
    (the helper that builds the scrubbed dict) or at the single exemption in
    ``run_verification`` whose value is the name ``root_error`` (root_for
    itself failed; there is no root to scrub against). Failure tells the
    author to route the site through ``_error_detail``, or to add an
    exemption with a comment saying why there is no root.

    Why not ``{\"error\": _error_detail(...)}`` as the required value shape:
    production call sites pass the *whole* detail as the return value of
    ``_error_detail`` (e.g. ``return ..., _error_detail(exc, root)``). The
    helper itself owns the only scrubbed ``{\"error\": text}`` literal. A
    check that demanded the brief's first sketch would reject the helper and
    fail every current call site.

    This is a source-level check. It catches a new ``{\"error\": ...}``
    literal that skips the helper. It does **not** catch:

      - a new detail key with a different name (``message``, ``stderr``, …)
      - a value built in a variable two lines earlier and then stored under a
        non-literal construction
      - a path reaching a verdict through ``path``, ``scope``, or ``argv``
      - dynamic keys (``ast.Name``, f-string, concatenation) instead of a
        constant ``\"error\"``
      - ``dict(error=...)`` calls or ``{**other, \"error\": ...}`` forms that
        this walk does not treat as a plain constant-key dict
      - changing ``_error_detail``'s body so it no longer scrubs (this guard
        checks where the literal sits, not what the helper does)

    Worth having because the specific failure it catches has now happened
    eight times, not because it makes the class safe.

    Mutation that kills this: add ``{\"error\": str(exc)}`` to any except
    branch outside the two allowed sites. Passes at HEAD unmodified, and when
    ``_error_detail``'s body is changed (checks the literal's site, not the
    helper implementation).
    """
    source_path = os.path.abspath(verify.__file__)
    source = open(source_path, encoding="utf-8").read()
    tree = ast.parse(source, filename=source_path)

    offenders = []
    for lineno, enclosing, value in _iter_error_key_dict_literals(tree):
        if _error_dict_literal_is_allowed(enclosing, value):
            continue
        where = enclosing[0] if enclosing else "<module>"
        offenders.append(
            f"{source_path}:{lineno}: dict literal key 'error' in {where} "
            f"must go through _error_detail, or be the run_verification "
            f"root_error exemption (no root to scrub against). "
            f"Value shape: {ast.dump(value)}"
        )

    assert not offenders, (
        "Free-text detail[\"error\"] must be built by _error_detail "
        "(scrub-then-truncate), except the root_error site in "
        "run_verification where root_for itself failed. Route the new site "
        "through _error_detail, or extend the exemption in this test with a "
        "comment saying why there is no root.\n" + "\n".join(offenders)
    )


# --- the three assertion-language defects the first real panel found ---------
# d-ah-20260812-002. Each is an expressiveness limit that used to surface as a
# verdict about the seat, two of them as `refuted`, which is the only kill the
# product has. Corpus and before-state:
# _dev/measure/2026-08-12-seats-first-real-panel/


def test_text_at_refuses_a_multi_line_needle(tmp_path):
    # 60 of 61 refutations in the 2026-08-10 panel were this shape. The match
    # unit is one line, so a multi-line quote cannot hold at any line, and
    # `refuted` was saying the seat lied about a location it had right.
    write(tmp_path, "a.py", "def run(payload):\n    return 0\n")
    v = verify.verify_one(
        a(type="text_at", path="a.py", line=1, line_end=2,
          text="def run(payload):\n    return 0"),
        str(tmp_path))
    assert v.verdict == "malformed:text_multiline"
    assert v.detail["lines"] == 2


def test_text_at_still_accepts_a_trailing_newline(tmp_path):
    # The needle is rstripped before matching, so a trailing newline never
    # meant a multi-line quote and must keep working.
    write(tmp_path, "a.py", "MAX_INSPECT = 12\n")
    v = verify.verify_one(
        a(type="text_at", path="a.py", line=1, text="MAX_INSPECT = 12\n"),
        str(tmp_path))
    assert v.verdict == "held"


def test_missing_scope_names_the_field_and_the_type(tmp_path):
    # The refusal used to carry an empty detail, so 50 of the 53 malformed
    # rows in the panel named neither what was wanted nor which type wanted it.
    write(tmp_path, "a.py", "x = 1\n")
    v = verify.verify_one(
        a(type="symbol_present", path="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "malformed:missing_field_for_type"
    assert v.detail["field"] == "scope"
    assert v.detail["type"] == "symbol_present"


def test_count_relation_refuses_an_unstated_regex_pattern(tmp_path):
    # rg_argv passes --fixed-strings unconditionally, so this pattern is a
    # literal and matches nothing. 17 of the 22 checked refutations in the
    # panel were true counts killed this way.
    write(tmp_path, "a.py", "re.compile(r'x')\nre.compile(r'y')\n")
    v = verify.verify_one(
        a(type="count_relation", scope="a.py", pattern=r"re\.compile\(",
          relation="==", value=2, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "malformed:pattern_looks_like_regex"
    assert v.detail["pattern"] == r"re\.compile\("


def test_an_anchored_pattern_is_also_regex_shaped(tmp_path):
    # The second signal. Measured at 0 false positives against the panel's
    # patterns that held, and it catches 3 of the refutations the escape
    # signal alone leaves behind.
    write(tmp_path, "a.py", "import os\nimport sys\n")
    v = verify.verify_one(
        a(type="count_relation", scope="a.py", pattern="^import ",
          relation="==", value=2, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "malformed:pattern_looks_like_regex"


def test_regex_shaped_pattern_no_longer_holds_vacuously(tmp_path):
    # The mirror of the kill, and the worse half: a regex pattern with
    # `== 0` finds nothing as a literal and holds whatever the file says.
    # Three of the panel's 91 held rows were this.
    write(tmp_path, "a.py", "def run(payload):\n")
    v = verify.verify_one(
        a(type="count_relation", scope="a.py", pattern=r"\bdef\s+run",
          relation="==", value=0, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "malformed:pattern_looks_like_regex"


def test_an_explicit_match_mode_still_takes_a_regex_shaped_literal(tmp_path):
    # A seat searching source that itself contains regexes means the
    # backslashes. Stating the mode is how it says so; the refusal is only
    # for the unstated default.
    write(tmp_path, "a.py", "p = r'\\bdef\\s+run'\n")
    v = verify.verify_one(
        a(type="count_relation", scope="a.py", pattern=r"\bdef\s+run",
          relation="==", value=1, unit="matching_lines", match="substring"),
        str(tmp_path))
    assert v.verdict == "held"


def test_substring_is_a_synonym_for_the_old_literal_mode(tmp_path):
    write(tmp_path, "a.py", "compute_total_v2()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total",
          match="substring"),
        str(tmp_path))
    assert v.verdict == "held"


def test_an_unknown_match_mode_is_malformed(tmp_path):
    # It used to mean word-boundary silently, so `match: "regex"` read as the
    # opposite of what a seat writing it would mean.
    write(tmp_path, "a.py", "compute_total()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total",
          match="regex"),
        str(tmp_path))
    assert v.verdict == "malformed:bad_match"
    assert v.detail["match"] == "regex"


def test_verify_one_pathlib_path_root_is_root_unresolved(tmp_path):
    # A Path root used to raise TypeError out of _scrub_root_from_text on the
    # rg-error path. The gate must fire before git_rev or any handler.
    write(tmp_path, "f.py", "MAX_INSPECT = 12\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="MAX_INSPECT = 12"),
        pathlib.Path(tmp_path))
    assert v.verdict == "unverifiable:root_unresolved"
    assert v.root == ""
    assert v.checked_at_rev == "unknown"
    assert v.detail["root"] == repr(pathlib.Path(tmp_path))


def test_verify_one_none_and_empty_root_are_root_unresolved():
    assertion = a(type="text_at", path="f.py", line=1, text="MAX_INSPECT = 12")
    for root in (None, ""):
        v = verify.verify_one(assertion, root)
        assert v.verdict == "unverifiable:root_unresolved", root
        assert v.root == ""
        assert v.checked_at_rev == "unknown"
        assert v.detail["root"] == repr(root)


def test_verify_one_str_root_still_holds(tmp_path):
    write(tmp_path, "plan.py", "x = 1\nMAX_INSPECT = 12\ny = 2\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=2, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "held"


# ── url_resolves ─────────────────────────────────────────────────────────────
# Every test injects a fetcher. The real one is never called from here, and
# _no_network below makes that a failure rather than a slow, flaky pass.


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def boom(url, timeout=None):
        raise AssertionError(f"test reached the network: {url}")
    monkeypatch.setattr(verify, "_http_fetch", boom)


def _fetch(status=200, body="release rust-v0.154.0", final=None):
    calls = []

    def fetcher(url, timeout):
        calls.append((url, timeout))
        return status, final or url, body.encode()
    fetcher.calls = calls
    return fetcher


URL = "https://github.com/openai/codex/releases/latest"


def test_url_resolves_held_on_2xx_by_default(tmp_path):
    f = _fetch()
    v = verify.verify_one(a(type="url_resolves", url=URL), str(tmp_path),
                          seat_id="outside", fetcher=f)
    assert v.verdict == "held"
    assert v.detail["status"] == 200 and v.detail["expected"] == "2xx"
    assert f.calls == [(URL, verify.PER_URL_S)]


def test_url_resolves_held_with_status_and_text(tmp_path):
    v = verify.verify_one(
        a(type="url_resolves", url=URL, expect_status=200,
          text="rust-v0.154.0"),
        str(tmp_path), seat_id="external", fetcher=_fetch())
    assert v.verdict == "held"


def test_url_resolves_refuted_on_404(tmp_path):
    v = verify.verify_one(a(type="url_resolves", url=URL), str(tmp_path),
                          seat_id="outside", fetcher=_fetch(status=404))
    assert v.verdict == "refuted"
    assert v.detail["reason"] == "status 404"


def test_url_resolves_refuted_when_the_text_is_absent(tmp_path):
    v = verify.verify_one(
        a(type="url_resolves", url=URL, text="rust-v9.9.9"),
        str(tmp_path), seat_id="outside", fetcher=_fetch())
    assert v.verdict == "refuted"
    assert v.detail["reason"] == "expected text not in body"


def test_url_resolves_refuted_when_expect_status_differs(tmp_path):
    v = verify.verify_one(
        a(type="url_resolves", url=URL, expect_status=301),
        str(tmp_path), seat_id="outside", fetcher=_fetch(status=200))
    assert v.verdict == "refuted"


def test_url_resolves_from_a_tree_reading_seat_is_malformed(tmp_path):
    # primary carries read+web: a URL it writes could carry what it read.
    for seat in ("primary", "refuter", "execute", None, ["outside"]):
        v = verify.verify_one(a(type="url_resolves", url=URL), str(tmp_path),
                              seat_id=seat, fetcher=_fetch())
        assert v.verdict == "malformed:url_not_permitted_for_seat", seat


def test_url_resolves_on_instance_suffixed_seat_uses_base_id(tmp_path):
    v = verify.verify_one(a(type="url_resolves", url=URL), str(tmp_path),
                          seat_id="outside#1", fetcher=_fetch())
    assert v.verdict == "held"


@pytest.mark.parametrize("bad", [
    None, "", "   ", "ftp://example.org/x", "example.org/path",
    "file:///etc/hosts", 42,
])
def test_url_resolves_without_a_usable_url_is_malformed(tmp_path, bad):
    f = _fetch()
    v = verify.verify_one(a(type="url_resolves", url=bad), str(tmp_path),
                          seat_id="outside", fetcher=f)
    assert v.verdict == "malformed:missing_field_for_type"
    assert f.calls == []


@pytest.mark.parametrize("field, value", [
    ("expect_status", True), ("expect_status", "200"), ("expect_status", 99),
    ("expect_status", 600), ("text", ""), ("text", "  "), ("text", 7),
])
def test_url_resolves_with_a_bad_expectation_is_malformed(tmp_path, field,
                                                          value):
    f = _fetch()
    v = verify.verify_one(a(type="url_resolves", url=URL, **{field: value}),
                          str(tmp_path), seat_id="outside", fetcher=f)
    assert v.verdict == "malformed:missing_field_for_type"
    assert f.calls == []


@pytest.mark.parametrize("url", [
    "http://localhost:9334/json/list", "http://127.0.0.1/",
    "http://[::1]/", "http://10.0.0.7/", "http://192.168.1.1/",
    "http://172.16.0.1/", "http://169.254.169.254/latest/meta-data",
    "http://printer.local/", "https://vault.internal/",
])
def test_url_resolves_never_fetches_a_private_host(tmp_path, url):
    f = _fetch()
    v = verify.verify_one(a(type="url_resolves", url=url), str(tmp_path),
                          seat_id="outside", fetcher=f)
    assert v.verdict == "unverifiable:out_of_scope"
    assert f.calls == []


def test_url_resolves_network_failure_is_the_environments(tmp_path):
    def down(url, timeout):
        raise verify._FetchError("Name or service not known")
    v = verify.verify_one(a(type="url_resolves", url=URL), str(tmp_path),
                          seat_id="outside", fetcher=down)
    assert v.verdict == "unverifiable:network_error"
    assert "url" in v.detail and "error" in v.detail


def test_url_resolves_timeout_is_the_environments(tmp_path):
    def slow(url, timeout):
        raise TimeoutError("timed out")
    v = verify.verify_one(a(type="url_resolves", url=URL), str(tmp_path),
                          seat_id="outside", fetcher=slow)
    assert v.verdict == "unverifiable:url_timeout"


def test_url_resolves_oversized_body_is_refused_not_judged(tmp_path):
    big = _fetch(body="x" * (verify.MAX_OUTPUT_BYTES + 1))
    v = verify.verify_one(a(type="url_resolves", url=URL, text="x"),
                          str(tmp_path), seat_id="outside", fetcher=big)
    assert v.verdict == "unverifiable:output_too_large"


def test_url_resolves_detail_carries_no_root(tmp_path):
    v = verify.verify_one(a(type="url_resolves", url=URL), str(tmp_path),
                          seat_id="outside", fetcher=_fetch(status=500))
    assert str(tmp_path) not in repr(v.detail)


def test_url_resolves_is_not_downgraded_when_the_tree_moved(tmp_path):
    # A moved tree says nothing about the outside world, but the downgrade is
    # one-sided on the verdict name, so a refuted URL becomes tree_moved like
    # any other refuted. Pin the current behaviour so a change is a choice.
    row = {"seat": "outside", "ok": True, "payload": {"findings": [
        {"assertion": {"type": "url_resolves", "url": URL}}]}}
    out = verify.run_verification(
        [row], lambda s: str(tmp_path), {str(tmp_path): "not-this-rev"},
        fetcher=_fetch(status=404))
    assert out[("outside", 0)].verdict == "unverifiable:tree_moved"


def test_url_resolves_budget_counts_only_fetches(tmp_path, monkeypatch):
    monkeypatch.setattr(verify, "MAX_URLS_PER_RUN", 2)
    findings = [
        {"assertion": {"type": "url_resolves", "url": "not-a-url"}},
        {"assertion": {"type": "url_resolves", "url": URL}},
        {"assertion": {"type": "url_resolves", "url": URL + "?2"}},
        {"assertion": {"type": "url_resolves", "url": URL + "?3"}},
    ]
    row = {"seat": "outside", "ok": True, "payload": {"findings": findings}}
    rev = verify.git_rev(str(tmp_path))
    out = verify.run_verification(
        [row], lambda s: str(tmp_path), {str(tmp_path): rev},
        fetcher=_fetch())
    names = [out[("outside", i)].verdict for i in range(4)]
    assert names == ["malformed:missing_field_for_type", "held", "held",
                     "unverifiable:budget_exceeded"]
    assert out[("outside", 3)].detail["over"] == "urls"
    assert out[("outside", 3)].detail["urls_used"] == 2


def test_url_resolves_is_in_the_live_vocabulary():
    assert "url_resolves" in verify.TYPES
    assert "url" in dispatch.ASSERTION_FIELDS
    assert "expect_status" in dispatch.ASSERTION_FIELDS


def test_host_is_public_judges_the_literal_host_only():
    assert verify._host_is_public("github.com")
    assert verify._host_is_public("8.8.8.8")
    assert not verify._host_is_public("")
    assert not verify._host_is_public("LOCALHOST")
    assert not verify._host_is_public("fe80::1")


def test_url_needle_held_across_a_line_break_in_the_needle():
    # A seat whose only tool is `web` can assert nothing but url_resolves, so
    # the one form it has must not fail on a line break. Measured 2026-10-01:
    # the outside seat's first recorded run returned 8 url_resolves and all 8
    # scored refuted -- "expected text not in body" -- because every needle
    # carried the newline the seat's own output wrapped at, and all 8 matched
    # once both sides were collapsed.
    body = "The 200 (OK) status code indicates that the request has succeeded."
    needle = "The\n 200 (OK) status code indicates that the request has"
    assert verify._url_needle_found(needle, body) == "whitespace"
    assert verify._url_needle_found("The 200 (OK)", body) == "literal"
    assert verify._url_needle_found("the 200 (OK)", body) is None


def test_url_needle_held_across_a_line_break_in_the_body(tmp_path):
    # The same wrap in the other direction: the page breaks the sentence, the
    # seat quotes it whole.
    body = "Show\n  changes between commits, commit and working tree"
    v = verify.verify_one(
        a(type="url_resolves", url=URL,
          text="Show changes between commits, commit and working tree"),
        str(tmp_path), seat_id="outside", fetcher=_fetch(body=body))
    assert v.verdict == "held"
    assert v.detail["needle_match"] == "whitespace"


def test_url_needle_match_is_recorded_on_a_literal_hit(tmp_path):
    v = verify.verify_one(
        a(type="url_resolves", url=URL, text="rust-v0.154.0"),
        str(tmp_path), seat_id="outside", fetcher=_fetch())
    assert v.verdict == "held"
    assert v.detail["needle_match"] == "literal"


def test_url_needle_collapsing_does_not_hold_on_absent_text(tmp_path):
    # Collapsing whitespace must not turn a wrong quote into a right one.
    v = verify.verify_one(
        a(type="url_resolves", url=URL, text="release\n rust-v9.9.9"),
        str(tmp_path), seat_id="outside", fetcher=_fetch())
    assert v.verdict == "refuted"
    assert v.detail["reason"] == "expected text not in body"


def test_redirect_to_a_private_host_is_refused_before_the_request():
    # _host_is_public judges the URL the seat wrote, once, before the GET. A
    # redirect is a second destination the seat did not write.
    handler = verify._GuardedRedirectHandler()
    for bad in ("http://127.0.0.1:8080/", "http://localhost/x",
                "http://[::1]/x", "http://thing.internal/x"):
        with pytest.raises(verify._PrivateRedirect):
            handler.redirect_request(None, None, 302, "Found", {}, bad)


def test_redirect_to_a_public_host_is_followed(monkeypatch):
    seen = {}

    def fake_super(self, req, fp, code, msg, headers, newurl):
        seen["url"] = newurl
        return "a request"

    monkeypatch.setattr(urllib.request.HTTPRedirectHandler,
                        "redirect_request", fake_super)
    handler = verify._GuardedRedirectHandler()
    out = handler.redirect_request(None, None, 302, "Found", {},
                                   "https://example.com/moved")
    assert out == "a request"
    assert seen["url"] == "https://example.com/moved"


def test_a_refused_redirect_is_out_of_scope_not_a_refutation(tmp_path):
    def fetcher(url, timeout):
        raise verify._PrivateRedirect("http://127.0.0.1:8080/")

    v = verify.verify_one(
        a(type="url_resolves", url=URL, text="anything"),
        str(tmp_path), seat_id="outside", fetcher=fetcher)
    assert v.verdict == "unverifiable:out_of_scope"
    assert v.detail["redirect_to"] == "http://127.0.0.1:8080/"
    assert v.detail["reason"] == "private redirect"


def test_the_redirect_ceiling_is_named_in_this_file():
    # primary#9/#8, 2026-10-01: the documented per-run URL ceiling bounded
    # assertions, not requests, because every followed redirect is another
    # request and the limit was urllib's default rather than one this file
    # states.
    assert verify.URL_MAX_REDIRECTS == 5
    assert verify._GuardedRedirectHandler.max_redirections == 5


def test_a_pdf_body_makes_a_needle_undecidable_not_false(tmp_path):
    # A `text` needle is matched against the bytes the GET returned, so a
    # correct quote from a PDF can never match. Measured 2026-10-01: 6 of the
    # external seat's 9 refutations named a PDF.
    pdf = b"%PDF-1.7\n1 0 obj\n<< /Length 9 >>\nstream\n\x00\x01\x02"
    def fetcher(url, timeout):
        return 200, url, pdf
    v = verify.verify_one(
        a(type="url_resolves", url=URL, text="Contextual Information Management"),
        str(tmp_path), seat_id="external", fetcher=fetcher)
    assert v.verdict == "unverifiable:url_body_not_text"
    assert v.detail["body"] == "pdf"


def test_a_binary_body_makes_a_needle_undecidable(tmp_path):
    def fetcher(url, timeout):
        return 200, url, b"GIF89a\x00\x00\x01\x00binary payload"
    v = verify.verify_one(
        a(type="url_resolves", url=URL, text="binary payload"),
        str(tmp_path), seat_id="external", fetcher=fetcher)
    assert v.verdict == "unverifiable:url_body_not_text"
    assert v.detail["body"] == "binary"


def test_a_pdf_with_no_needle_still_holds(tmp_path):
    # url_resolves with no text asserts only that the URL resolves, and a PDF
    # resolving is exactly that.
    def fetcher(url, timeout):
        return 200, url, b"%PDF-1.7\nstream\n\x00"
    v = verify.verify_one(a(type="url_resolves", url=URL), str(tmp_path),
                          seat_id="external", fetcher=fetcher)
    assert v.verdict == "held"


def test_access_denied_with_a_needle_is_unverifiable(tmp_path):
    for code in (401, 403, 407, 429):
        v = verify.verify_one(
            a(type="url_resolves", url=URL, text="Inquiry of company personnel"),
            str(tmp_path), seat_id="external",
            fetcher=_fetch(status=code, body=""))
        assert v.verdict == "unverifiable:url_access_denied", code
        assert v.detail["reason"] == "access denied to the verifier"


def test_access_denied_is_still_refuted_when_the_seat_named_the_status(
        tmp_path):
    v = verify.verify_one(
        a(type="url_resolves", url=URL, expect_status=200, text="anything"),
        str(tmp_path), seat_id="external", fetcher=_fetch(status=403, body=""))
    assert v.verdict == "refuted"
    assert v.detail["reason"] == "status 403"


def test_a_404_with_a_needle_is_still_refuted(tmp_path):
    # Only a denial is the verifier's problem. A page that is not there is the
    # seat's claim being wrong.
    v = verify.verify_one(
        a(type="url_resolves", url=URL, text="anything"),
        str(tmp_path), seat_id="external", fetcher=_fetch(status=404, body=""))
    assert v.verdict == "refuted"
    assert v.detail["reason"] == "status 404"


# --- a root nothing resolved in is not the seat's error ----------------------


def test_a_missing_path_is_the_seats_error_when_another_path_resolved(tmp_path):
    """The kill stays where the root has shown it can be read.

    n=192 of the 421 rounds in the record resolved at least one path, so this
    is the shape the downgrade must not touch.
    """
    write(tmp_path, "real.py", "the needle line\n")
    rows = [_row("refuter", [
        a(type="text_at", path="real.py", line=1, text="the needle line"),
        a(type="text_at", path="invented.py", line=1, text="whatever"),
    ])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path),
                                  _drevs(tmp_path))
    assert out[("refuter", 0)].verdict == "held"
    assert out[("refuter", 1)].verdict == "refuted"
    assert out[("refuter", 1)].detail["reason"] == "file not found"


def test_a_root_where_nothing_resolved_withholds_every_kill(tmp_path):
    """The doc-roles-3 shape: every path named resolves from somewhere else.

    Measured over the whole record, all n=84 `file not found` verdicts were
    this, and none of them was a seat asserting anything false.
    """
    rows = [_row("coldread", [
        a(type="text_at", path="_dev/plan/topic.md", line=7,
          text="the first claimed line"),
        a(type="text_at", path="_dev/plan/topic.md", line=9,
          text="the second claimed line"),
    ])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path),
                                  _drevs(tmp_path))
    for index in (0, 1):
        v = out[("coldread", index)]
        assert v.verdict == "unverifiable:file_missing", index
        assert v.detail["would_have_been"] == "refuted"
        assert v.detail["paths_missing"] == 2
        assert v.detail["paths_asserted"] == 2


def test_one_seats_resolving_path_vindicates_the_root_for_every_seat(tmp_path):
    """Per root, not per seat: a working root is a fact about the directory."""
    write(tmp_path, "real.py", "the needle line\n")
    rows = [
        _row("coldread", [
            a(type="text_at", path="real.py", line=1, text="the needle line")]),
        _row("refuter", [
            a(type="text_at", path="absent.py", line=1,
              text="the needle line")]),
    ]
    out = verify.run_verification(rows, lambda _s: str(tmp_path),
                                  _drevs(tmp_path))
    assert out[("coldread", 0)].verdict == "held"
    assert out[("refuter", 0)].verdict == "refuted"


def test_a_writing_seats_own_worktree_is_judged_on_its_own(tmp_path):
    """Two roots, one usable: the downgrade must not leak across them."""
    main, lane = tmp_path / "main", tmp_path / "lane"
    main.mkdir()
    lane.mkdir()
    write(main, "real.py", "the needle line\n")
    rows = [
        _row("coldread", [
            a(type="text_at", path="real.py", line=1, text="the needle line")]),
        _row("implement", [
            a(type="text_at", path="real.py", line=1, text="the needle line")],
            permission="write"),
    ]
    roots = {"coldread": str(main), "implement": str(lane)}
    out = verify.run_verification(rows, roots.__getitem__,
                                  _drevs(main, lane))
    assert out[("coldread", 0)].verdict == "held"
    assert out[("implement", 0)].verdict == "unverifiable:file_missing"


def test_a_missing_scope_is_downgraded_too(tmp_path):
    """symbol and count name their path in `scope`, and it is the same fault."""
    rows = [_row("enumerate", [
        a(type="symbol_present", scope="src", symbol="handler"),
        a(type="count_relation", scope="src", pattern="def ",
          relation="==", value=3),
    ])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path),
                                  _drevs(tmp_path))
    assert out[("enumerate", 0)].verdict == "unverifiable:file_missing"
    assert out[("enumerate", 1)].verdict == "unverifiable:file_missing"


def test_a_refuted_url_is_untouched_by_an_unusable_root(tmp_path):
    """n=68 `expected text not in body` rows in the record say nothing about
    the tree, and a bad root must not excuse any of them."""
    rows = [_row("outside", [
        a(type="url_resolves", url="https://example.com/x",
          text="a needle in the body"),
        a(type="text_at", path="absent.py", line=1,
          text="the needle line"),
    ])]

    def fetcher(url, timeout):
        return 200, url, b"nothing of the sort"

    out = verify.run_verification(rows, lambda _s: str(tmp_path),
                                  _drevs(tmp_path), fetcher=fetcher)
    assert out[("outside", 0)].verdict == "refuted"
    assert out[("outside", 1)].verdict == "unverifiable:file_missing"


def test_a_resolving_path_that_is_a_directory_still_vindicates_the_root(tmp_path):
    """`path is a directory` is a seat error AND proof the root was readable."""
    (tmp_path / "pkg").mkdir()
    rows = [_row("refuter", [
        a(type="text_at", path="pkg", line=1, text="the needle line"),
        a(type="text_at", path="absent.py", line=1,
          text="the needle line"),
    ])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path),
                                  _drevs(tmp_path))
    assert out[("refuter", 0)].detail["reason"] == "path is a directory"
    assert out[("refuter", 1)].verdict == "refuted"


def test_a_moved_tree_keeps_its_own_verdict_and_is_not_re_downgraded(tmp_path):
    """tree_moved is the more specific fact and is decided first."""
    rows = [_row("refuter", [
        a(type="text_at", path="absent.py", line=1,
          text="the needle line")])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path),
                                  _drevs(tmp_path, rev="deadbee"))
    assert out[("refuter", 0)].verdict == "unverifiable:tree_moved"


def test_an_out_of_scope_path_does_not_vouch_for_the_root(tmp_path):
    """A path that escaped the root never proved the root readable."""
    write(tmp_path, "real.py", "x\n")
    rows = [_row("refuter", [
        a(type="text_at", path="../../etc/passwd", line=1,
          text="root:x:0:0:root"),
        a(type="text_at", path="absent.py", line=1,
          text="the needle line"),
    ])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path),
                                  _drevs(tmp_path))
    assert out[("refuter", 0)].verdict == "unverifiable:out_of_scope"
    assert out[("refuter", 1)].verdict == "unverifiable:file_missing"


def test_path_claim_reads_the_field_each_type_uses():
    assert verify.path_claim(
        a(type="text_at", path="f.py", line=1, text="x")) == "f.py"
    assert verify.path_claim(
        a(type="symbol_absent", scope="src", symbol="handler")) == "src"
    assert verify.path_claim(
        a(type="command_result", argv=["true"], expect_exit=0)) is None
    assert verify.path_claim(
        a(type="url_resolves", url="https://example.com/")) is None
    assert verify.path_claim(None) is None
    assert verify.path_claim({"type": ["text_at"], "path": "f.py"}) is None
    assert verify.path_claim({"type": "text_at"}) is None
    assert verify.path_claim({"type": "text_at", "path": ""}) is None

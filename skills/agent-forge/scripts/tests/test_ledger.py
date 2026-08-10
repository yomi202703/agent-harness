import os
import subprocess
import sys
from pathlib import Path

import pytest

import ledger

HEADER = """# Build ledger

One row per build. No utterances, no transcripts.

| date | artifact | form | trigger | completion | dict_used |
|---|---|---|---|---|---|
"""


def a_build(**kwargs) -> ledger.Build:
    base = dict(
        date="2026-08-10",
        artifact="pdf-router",
        form="agent",
        trigger="pass",
        completion="pass",
        dict_used=1,
    )
    base.update(kwargs)
    return ledger.Build(**base)


def test_append_creates_the_file_with_a_header(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    text = path.read_text()
    assert text.startswith("# Build ledger")
    assert "| date | artifact | form | trigger | completion | dict_used |" in text
    assert "| 2026-08-10 | pdf-router | agent | pass | pass | 1 |" in text


def test_append_adds_one_row_and_keeps_the_others(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build(artifact="first"))
    ledger.append(path, a_build(artifact="second"))
    assert len(ledger.read(path)) == 2
    assert [b.artifact for b in ledger.read(path)] == ["first", "second"]


def test_read_raises_for_a_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="no ledger here"):
        ledger.read(tmp_path / "nothing.md")


def test_a_missing_ledger_does_not_read_as_an_empty_one(tmp_path):
    """The distinction the raise exists for, stated as the two answers.

    An empty ledger says the dictionary has no evidence yet. A missing one says
    the question was never asked. Before this, both printed `0 build(s)` and
    exited 0.
    """
    present = tmp_path / "builds.md"
    present.write_text(HEADER)
    assert ledger.read(present) == []
    with pytest.raises(FileNotFoundError):
        ledger.read(tmp_path / "absent.md")


def test_read_parses_dict_used_as_an_integer(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build(dict_used=3))
    assert ledger.read(path)[0].dict_used == 3


def test_read_ignores_the_separator_row(tmp_path):
    path = tmp_path / "builds.md"
    path.write_text(HEADER)
    assert ledger.read(path) == []


def test_falsified_is_false_below_the_threshold(tmp_path):
    builds = [a_build(dict_used=0) for _ in range(5)]
    assert ledger.falsified(builds) is False


def test_falsified_is_true_past_five_builds_with_no_dictionary_use(tmp_path):
    builds = [a_build(dict_used=0) for _ in range(6)]
    assert ledger.falsified(builds) is True


def test_one_dictionary_use_clears_the_condition(tmp_path):
    builds = [a_build(dict_used=0) for _ in range(6)]
    builds[2] = a_build(dict_used=1)
    assert ledger.falsified(builds) is False


def test_a_row_with_a_pipe_in_the_artifact_name_is_rejected(tmp_path):
    path = tmp_path / "builds.md"
    try:
        ledger.append(path, a_build(artifact="bad|name"))
    except ValueError as error:
        assert "pipe" in str(error)
    else:
        raise AssertionError("expected ValueError")


def test_append_rejects_a_newline_in_a_field(tmp_path):
    with pytest.raises(ValueError, match="line break"):
        ledger.append(tmp_path / "builds.md", a_build(artifact="pdf\nrouter"))


def test_append_rejects_the_line_breaks_that_are_not_newlines(tmp_path):
    for char in ("\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
        with pytest.raises(ValueError, match="line break"):
            ledger.append(tmp_path / "builds.md", a_build(artifact=f"pdf{char}router"))


def test_append_rejects_a_pipe_in_a_field_that_is_not_the_artifact(tmp_path):
    with pytest.raises(ValueError, match="pipe"):
        ledger.append(tmp_path / "builds.md", a_build(form="agent|skill"))


def test_append_rejects_surrounding_whitespace(tmp_path):
    with pytest.raises(ValueError, match="whitespace"):
        ledger.append(tmp_path / "builds.md", a_build(artifact="  padded  "))


def test_append_creates_missing_parent_directories(tmp_path):
    path = tmp_path / "nested" / "deeper" / "builds.md"
    ledger.append(path, a_build())
    assert len(ledger.read(path)) == 1


def test_read_raises_naming_the_line_of_a_row_with_the_wrong_cell_count(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    path.write_text(path.read_text().replace(" | agent | pass | pass | 1 |",
                                             " | agent | pass | 1 |"))
    with pytest.raises(ValueError, match=r"builds\.md:7: expected 6 cells, found 5"):
        ledger.read(path)


def test_read_raises_naming_the_line_of_a_non_integer_dict_used(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build(artifact="first"))
    ledger.append(path, a_build(artifact="second"))
    path.write_text(path.read_text().replace("| second | agent | pass | pass | 1 |",
                                             "| second | agent | pass | pass | yes |"))
    with pytest.raises(ValueError, match=r"builds\.md:8: dict_used is not a whole number"):
        ledger.read(path)


def test_a_date_cell_that_reads_like_the_header_still_round_trips(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build(date="date"))
    assert [b.date for b in ledger.read(path)] == ["date"]


def test_a_blank_line_inside_the_table_does_not_end_it(tmp_path):
    path = tmp_path / "builds.md"
    for index in range(6):
        ledger.append(path, a_build(artifact=f"a{index}", dict_used=0))
    lines = path.read_text().splitlines()
    lines.insert(11, "")
    path.write_text("\n".join(lines) + "\n")
    assert len(ledger.read(path)) == 6
    assert ledger.falsified(ledger.read(path)) is True


def test_content_below_the_table_is_an_error_not_a_stopping_point(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    path.write_text(path.read_text() + "\n| legend | meaning |\n")
    with pytest.raises(ValueError, match="expected 6 cells, found 2"):
        ledger.read(path)


def test_read_raises_when_the_separator_row_is_missing(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    lines = [line for line in path.read_text().splitlines()
             if not (set(line) <= set("|- ") and "-" in line) and not line.startswith("| 2026")]
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError, match="no separator row"):
        ledger.read(path)


def test_a_build_row_above_the_separator_is_an_error(tmp_path):
    path = tmp_path / "builds.md"
    for index in range(6):
        ledger.append(path, a_build(artifact=f"a{index}", dict_used=0))
    assert ledger.falsified(ledger.read(path)) is True
    lines = path.read_text().splitlines()
    lines.insert(4, lines.pop(11))
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError, match="table row above the separator"):
        ledger.read(path)


def test_a_row_above_the_separator_without_its_outer_pipes_is_still_an_error(tmp_path):
    path = tmp_path / "builds.md"
    for index in range(6):
        ledger.append(path, a_build(artifact=f"a{index}", dict_used=0))
    assert ledger.falsified(ledger.read(path)) is True
    lines = path.read_text().splitlines()
    lines.insert(4, lines.pop(11).strip().strip("|").strip())
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError, match="table row above the separator"):
        ledger.read(path)


def test_a_second_table_above_the_ledger_is_an_error(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    lines = path.read_text().splitlines()
    lines[3:3] = ["| legend | meaning |", "|---|---|", "| pass | finished |"]
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError, match="table row above the separator"):
        ledger.read(path)


def test_a_note_above_the_table_is_not_mistaken_for_a_row(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    lines = path.read_text().splitlines()
    lines.insert(3, "See the design spec for what dict_used counts.")
    lines.insert(4, "Columns: date, artifact, form.")
    path.write_text("\n".join(lines) + "\n")
    assert len(ledger.read(path)) == 1


def test_an_aligned_table_still_reads(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    path.write_text(path.read_text()
                    .replace("| date | artifact | form | trigger | completion | dict_used |",
                             "| date       | artifact   | form  | trigger | completion | dict_used |")
                    .replace("|---|---|---|---|---|---|",
                             "|:-----------|:-----------|:------|:--------|:-----------|----------:|"))
    assert len(ledger.read(path)) == 1


def test_the_separator_must_follow_the_column_row(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    path.write_text(path.read_text().replace(
        "| date | artifact | form | trigger | completion | dict_used |\n", ""))
    with pytest.raises(ValueError, match="the separator must follow"):
        ledger.read(path)


def test_a_markdown_alignment_separator_is_still_a_separator(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    path.write_text(path.read_text().replace("|---|---|---|---|---|---|",
                                             "|:---|:---|:---|:---|:---|---:|"))
    assert len(ledger.read(path)) == 1


def test_a_row_of_empty_cells_is_not_mistaken_for_the_separator(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    path.write_text(path.read_text().replace("|---|---|---|---|---|---|",
                                             "|   |   |   |   |   |   |"))
    with pytest.raises(ValueError, match="table row above the separator"):
        ledger.read(path)


def test_a_row_whose_cell_count_is_wrong_is_never_silently_dropped(tmp_path):
    path = tmp_path / "builds.md"
    for index in range(6):
        ledger.append(path, a_build(artifact=f"a{index}", dict_used=0))
    assert ledger.falsified(ledger.read(path)) is True
    path.write_text(path.read_text().replace("| a5 | agent | pass | pass | 0 |",
                                             "| a5 | agent | pass | 0 |"))
    with pytest.raises(ValueError):
        ledger.read(path)


def test_append_refuses_a_build_that_is_already_recorded(tmp_path):
    path = tmp_path / "builds.md"
    builds = [a_build(artifact=f"a{index}", dict_used=0) for index in range(3)]
    for build in builds:
        ledger.append(path, build)
    with pytest.raises(ValueError, match="already recorded"):
        ledger.append(path, builds[0])
    assert len(ledger.read(path)) == 3
    assert ledger.falsified(ledger.read(path)) is False


def test_allow_repeat_cannot_be_passed_positionally(tmp_path):
    """The flag's whole justification is that it is legible at the call site."""
    path = tmp_path / "builds.md"
    build = a_build()
    ledger.append(path, build)
    with pytest.raises(TypeError):
        ledger.append(path, build, True)


def test_the_docstrings_that_name_line_breaks_do_not_contain_them():
    """The paragraph explaining the rule had two of them embedded as data.

    Both docstrings quote control characters, so both must be raw strings; a
    non-raw one compiles `\\r` into a carriage return and then names neither.
    """
    for doc in (ledger._check.__doc__,
                test_every_build_that_append_accepts_survives_read.__doc__):
        for line in doc.split("\n"):
            assert line.splitlines() in ([], [line]), repr(line)


def test_append_rejects_text_the_ledger_cannot_encode(tmp_path):
    with pytest.raises(ValueError, match="not encodable as UTF-8"):
        ledger.append(tmp_path / "builds.md", a_build(artifact="a\ud800b"))


JAPANESE = "\u4f1a\u8b70\u9332"  # an artifact name that is not ASCII


def _as_source(value: str) -> str:
    """A source literal for `value` that is ASCII whatever `value` holds.

    Every path below is interpolated into code handed to another interpreter,
    whose argv and stdout are decoded by the locale under test. `repr` keeps
    non-ASCII text as itself, so a checkout or a TMPDIR containing any would
    make that code undecodable there -- a harness that cannot survive the
    filesystem it runs on proves nothing about the module it is testing.
    """
    return ascii(value)


def _where_the_locale_is_not_utf8(code: str) -> subprocess.CompletedProcess:
    """Run `code` in a fresh interpreter whose default encoding is not UTF-8.

    This is the second machine: the ledger is committed, so the interpreter
    that reads it is rarely the one that wrote it, and `read_text` and `open`
    take the running locale unless they are told otherwise.

    `PYTHONCOERCECLOCALE=0` is set because glibc's C locale is otherwise
    coerced to C.UTF-8, which would leave the two round trips below passing
    for the wrong reason. I could not measure that here; the precondition test
    is what makes it visible rather than silent.
    """
    assert code.isascii(), code
    preamble = "import sys; sys.path.insert(0, %s)\n" % _as_source(
        str(Path(ledger.__file__).parent)
    )
    return subprocess.run(
        [sys.executable, "-X", "utf8=0", "-c", preamble + code],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "LC_ALL": "C",
            "LANG": "C",
            "PYTHONUTF8": "0",
            "PYTHONCOERCECLOCALE": "0",
        },
    )


def test_the_second_machine_cannot_carry_this_text_by_default():
    """Both cross-locale tests are vacuous if this is not true.

    Asked as a property rather than by matching a locale's name. The C locale's
    preferred encoding is spelled `US-ASCII` here, `ANSI_X3.4-1968` under glibc
    and `646` elsewhere; all three are the same codec, and a test that greps
    the spelling fails on a machine where nothing is wrong.
    """
    elsewhere = _where_the_locale_is_not_utf8(
        "import locale\n"
        "try:\n"
        "    %s.encode(locale.getpreferredencoding(False))\n"
        "except (UnicodeEncodeError, LookupError):\n"
        "    print('CANNOT')\n"
        "else:\n"
        "    print('CAN')\n" % _as_source(JAPANESE)
    )
    assert elsewhere.returncode == 0, elsewhere.stderr
    assert elsewhere.stdout.strip() == "CANNOT", elsewhere.stdout


def test_the_harness_carries_a_path_that_is_not_ascii(tmp_path):
    """A checkout or a TMPDIR may contain non-ASCII, and must not break this.

    The child only echoes the path back. Whether it can *open* such a path is a
    filesystem-encoding question, which is a different one and not this
    module's.
    """
    path = tmp_path / JAPANESE / "builds.md"
    result = _where_the_locale_is_not_utf8(
        "print(%s == %s)\n" % (_as_source(str(path)), _as_source(str(path)))
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"


def test_a_ledger_written_here_reads_where_the_locale_is_not_utf8(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build(artifact=JAPANESE))
    result = _where_the_locale_is_not_utf8(
        "import ledger, pathlib\n"
        "rows = ledger.read(pathlib.Path(%s))\n"
        "print([b.artifact for b in rows] == [%s])\n"
        % (_as_source(str(path)), _as_source(JAPANESE))
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"


def test_a_ledger_written_where_the_locale_is_not_utf8_reads_here(tmp_path):
    path = tmp_path / "builds.md"
    build = a_build(artifact=JAPANESE)
    # Spelled from the build itself rather than retyped, so the two sides of
    # the round trip cannot drift apart and quietly stop comparing anything.
    args = ", ".join(
        _as_source(value)
        for value in (build.date, build.artifact, build.form,
                      build.trigger, build.completion)
    )
    result = _where_the_locale_is_not_utf8(
        "import ledger, pathlib\n"
        "ledger.append(pathlib.Path(%s), ledger.Build(%s, %d))\n"
        % (_as_source(str(path)), args, build.dict_used)
    )
    assert result.returncode == 0, result.stderr
    assert ledger.read(path) == [build]


def test_allow_repeat_records_the_second_one(tmp_path):
    path = tmp_path / "builds.md"
    build = a_build(dict_used=0)
    ledger.append(path, build)
    ledger.append(path, build, allow_repeat=True)
    assert ledger.read(path) == [build, build]


def test_append_rejects_a_dict_used_that_is_not_a_whole_number(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build(artifact="first"))
    with pytest.raises(ValueError, match="dict_used is not a whole number"):
        ledger.append(path, a_build(artifact="second", dict_used="yes"))
    assert [b.artifact for b in ledger.read(path)] == ["first"]


def test_append_rejects_a_boolean_dict_used(tmp_path):
    with pytest.raises(ValueError, match="dict_used is not a whole number"):
        ledger.append(tmp_path / "builds.md", a_build(dict_used=False))


def test_append_rejects_a_field_that_is_not_text(tmp_path):
    with pytest.raises(ValueError, match="date is not text"):
        ledger.append(tmp_path / "builds.md", a_build(date=20260810))


# One entry per way a cell has been able to lie about its own shape: the
# characters that end a cell or a row, the ones `str.strip` eats, and the text
# that reads like part of the table's own scaffolding.
SUSPECT = (
    "", " ", "\t", "\u00a0", "\u2003",
    "|", "\n", "\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029",
    "-", ":", "---", "|---|", "#", "`", "*", "\\", "0", "-1",
    "date", "dict_used", "a b",
    "\ud800",
)


def test_every_build_that_append_accepts_survives_read(tmp_path):
    r"""The property the five example rounds were each approximating.

    Whatever `append` accepts, `read` must give back unchanged. Every defect
    those rounds found was a violation of exactly this, and each was found by
    naming one more case; this names the rule instead. It caught `\v` and seven
    other line breaks that the hand-listed character table had missed.

    Both floors below are load-bearing, and neither may be spelled in terms of
    `SUSPECT`: `tried == len(SUSPECT) * 4 * 5` is an identity that holds for an
    empty corpus too. 600 is written out so deleting a row of the corpus is a
    failure, and `accepted` is counted because the body's `except ValueError`
    means the whole loop can run without ever reaching the assertion.
    """
    tried = 0
    accepted = 0
    for piece in SUSPECT:
        for shape in (piece, f"a{piece}b", f"{piece}z", f"z{piece}"):
            for column in ("date", "artifact", "form", "trigger", "completion"):
                tried += 1
                path = tmp_path / f"builds{tried}.md"
                build = a_build(**{column: shape})
                try:
                    ledger.append(path, build)
                except ValueError:
                    continue
                accepted += 1
                assert ledger.read(path) == [build], (column, repr(shape))
    assert tried == 600, tried
    assert accepted > 0


def test_cli_append_then_read_round_trips(tmp_path, capsys):
    path = tmp_path / "builds.md"
    path.write_text(ledger.HEADER, encoding="utf-8")
    assert ledger.main(["append", str(path), "--date", "2026-08-09", "--artifact", "x",
                        "--form", "skill", "--trigger", "pass", "--completion", "pass",
                        "--dict-used", "1"]) == 0
    capsys.readouterr()
    assert ledger.main(["read", str(path)]) == 0
    assert "2026-08-09 | x | skill | pass | pass | 1" in capsys.readouterr().out


def test_cli_append_refuses_a_duplicate_and_says_so(tmp_path, capsys):
    path = tmp_path / "builds.md"
    path.write_text(ledger.HEADER, encoding="utf-8")
    args = ["append", str(path), "--date", "2026-08-09", "--artifact", "x", "--form",
            "skill", "--trigger", "pass", "--completion", "pass", "--dict-used", "0"]
    assert ledger.main(args) == 0
    assert ledger.main(args) == 1
    assert capsys.readouterr().err.strip() != ""


def test_cli_falsified_exits_nonzero_when_the_dictionary_is_not_earning_its_keep(tmp_path, capsys):
    """The predicate has to be runnable, or it is decoration."""
    path = tmp_path / "builds.md"
    path.write_text(ledger.HEADER, encoding="utf-8")
    for n in range(6):
        ledger.main(["append", str(path), "--date", f"2026-08-0{n + 1}", "--artifact", f"a{n}",
                     "--form", "skill", "--trigger", "pass", "--completion", "pass",
                     "--dict-used", "0"])
    capsys.readouterr()
    assert ledger.main(["falsified", str(path)]) == 1
    assert "falsified: True" in capsys.readouterr().out


def test_cli_falsified_is_false_once_the_dictionary_changed_a_decision(tmp_path, capsys):
    path = tmp_path / "builds.md"
    path.write_text(ledger.HEADER, encoding="utf-8")
    for n in range(6):
        ledger.main(["append", str(path), "--date", f"2026-08-0{n + 1}", "--artifact", f"a{n}",
                     "--form", "skill", "--trigger", "pass", "--completion", "pass",
                     "--dict-used", "1" if n == 0 else "0"])
    capsys.readouterr()
    assert ledger.main(["falsified", str(path)]) == 0


def test_cli_names_a_non_numeric_dict_used_instead_of_tracebacking(tmp_path, capsys):
    path = tmp_path / "builds.md"
    path.write_text(ledger.HEADER, encoding="utf-8")
    assert ledger.main(["append", str(path), "--date", "2026-08-09", "--artifact", "x",
                        "--form", "skill", "--trigger", "pass", "--completion", "pass",
                        "--dict-used", "many"]) == 1
    assert capsys.readouterr().err.strip() != ""


def test_cli_falsified_exits_two_when_the_ledger_cannot_be_read(tmp_path, capsys):
    """Exit 2, not 1: an unreadable ledger must not read as a True verdict."""
    path = tmp_path / "builds.md"
    path.write_text("| not | a | ledger |\n", encoding="utf-8")
    assert ledger.main(["falsified", str(path)]) == 2
    assert capsys.readouterr().err.strip() != ""


def test_cli_falsified_exits_two_when_there_is_no_ledger_at_the_path(tmp_path, capsys):
    """The wrong working directory, which is how this was found.

    Exit 0 with `0 build(s)` is the answer a real empty ledger gives, so the
    run that never found one has to be told apart by its exit code.
    """
    assert ledger.main(["falsified", str(tmp_path / "absent.md")]) == 2
    captured = capsys.readouterr()
    assert "no ledger here" in captured.err
    assert "build(s)" not in captured.out


def test_cli_read_exits_two_when_there_is_no_ledger_at_the_path(tmp_path, capsys):
    """`read` shares the failure, so it shares the exit code."""
    assert ledger.main(["read", str(tmp_path / "absent.md")]) == 2
    assert capsys.readouterr().out == ""

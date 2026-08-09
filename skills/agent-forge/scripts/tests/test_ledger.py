from pathlib import Path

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


def test_read_returns_an_empty_list_for_a_missing_file(tmp_path):
    assert ledger.read(tmp_path / "nothing.md") == []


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

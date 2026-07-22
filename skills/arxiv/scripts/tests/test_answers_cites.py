import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(__file__)
ANSWERS = os.path.join(HERE, "..", "answers.py")

GOOD = "2607.14256"
BAD = "2607.14396"
MD = "The agent writes a note after each failure and reuses it later.\n"


def _card(i, quote):
    return {"id": i, "fit": "answers", "mechanism": "m", "refute": "r",
            "fit_why": "w", "evidence": [{"quote": quote, "about": "mechanism"}]}


def _vault(tmp_path, synth=None):
    """A vault with one verifiable card (GOOD) and one whose span is not in the
    md, so it comes out rejected (BAD). `synth` maps a filename to its text."""
    v = tmp_path / "vault"
    (v / "cards").mkdir(parents=True)
    (v / "raw" / "arxiv").mkdir(parents=True)
    (v / "pilot.json").write_text(json.dumps([GOOD, BAD]), encoding="utf-8")
    (v / "recs.json").write_text(json.dumps(
        [{"id": GOOD, "title": "A paper"}, {"id": BAD, "title": "B paper"}]),
        encoding="utf-8")
    for i, quote in ((GOOD, "The agent writes a note after each failure and reuses it later"), (BAD, "The agent discards every note it writes and never consults them")):
        (v / "cards" / (i + ".json")).write_text(json.dumps(_card(i, quote)), encoding="utf-8")
        (v / "raw" / "arxiv" / (i + ".md")).write_text(MD, encoding="utf-8")
    if synth is not None:
        (v / "synth").mkdir()
        for name, text in synth.items():
            (v / "synth" / name).write_text(text, encoding="utf-8")
    return v


def _check(v, *extra):
    return subprocess.run([sys.executable, ANSWERS, str(v), "--ids", "pilot.json",
                           "--check", *extra], capture_output=True, text=True, cwd=str(v))


def _bake(v, *extra):
    p = subprocess.run([sys.executable, ANSWERS, str(v), "--ids", "pilot.json",
                        "--out", "answers.html", *extra],
                       capture_output=True, text=True, cwd=str(v), check=True)
    return p, (v / "answers.html").read_text(encoding="utf-8")


def _bake_expecting_failure(v, *extra):
    return subprocess.run([sys.executable, ANSWERS, str(v), "--ids", "pilot.json",
                           "--out", "answers.html", *extra],
                          capture_output=True, text=True, cwd=str(v))


def test_a_citation_to_a_rejected_card_fails_the_check(tmp_path):
    v = _vault(tmp_path, synth={"memory-write.md": "The shape is [[%s]] plus [[%s]].\n"
                                % (GOOD, BAD)})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1  # also failed by BAD's own card; see the no_card test
    # Naming the pair is the whole point: a bare non-zero exit does not say which
    # sentence to fix.
    assert "memory-write.md" in p.stdout
    assert BAD in p.stdout.split("memory-write.md")[1]
    assert "rejected_card" in p.stdout
    # The verified citation in the same file is not reported.
    assert "%s: no_card" % GOOD not in p.stdout
    assert p.stdout.count("cites") == 1


def test_a_citation_to_an_unknown_id_fails_as_no_card(tmp_path):
    """Every card here verifies, so the exit code can only come from the citation
    -- the rejected-card case cannot show that, since a rejected card fails the
    check on its own."""
    v = _vault(tmp_path, synth={"_top.md": "Also [[2607.99999]].\n"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert "%s ok" % GOOD in p.stdout
    assert "REJECTED" not in p.stdout
    assert p.returncode == 1
    assert "_top.md cites [[2607.99999]]: no_card" in p.stdout


def test_clean_citations_do_not_fail_a_clean_vault(tmp_path):
    v = _vault(tmp_path, synth={"_top.md": "Only [[%s]].\n" % GOOD})
    # BAD is rejected on its own, so drop it from the id list to isolate cites.
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert '{"synth_files": 1}' in p.stdout
    assert "cites" not in p.stdout


def test_a_citation_to_an_id_whose_card_file_is_gone_is_no_card(tmp_path):
    """An id on the list with no card on disk reads as `missing`, not `rejected`,
    so it needs its own branch to be caught."""
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % BAD})
    (v / "cards" / (BAD + ".json")).unlink()
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "%s MISSING" % BAD in p.stdout
    assert "_top.md cites [[%s]]: no_card" % BAD in p.stdout


# Ruling P. Every earlier positive fixture put whitespace on both sides of the
# id, which is the one separator `\b` could handle, so four rounds of mutation
# testing could only probe over-detection. These are the separators a writer
# actually produces, and the file is written in Japanese, where a particle
# follows the id with no space at all.
# `shown` lists the exact texts the report must name, so that a detector which
# finds `2607.99999` inside `2607.99999v1` cannot pass on a prefix match.
# Ruling T adds the English sentence shapes: the content layer is written in
# English now, where the commonest way to touch an id is to end a sentence with
# it. That form was missing here, which is why ruling S's hole survived.
SEPARATORS = [
    ("2607.99999は memory-write の中心。", ["2607.99999"], "a Japanese particle straight after"),
    ("次点の2607.99999も同じ機構。", ["2607.99999"], "a Japanese noun straight before"),
    ("論文2607.99999", ["2607.99999"], "no separator at all on the left"),
    ("2607.99999v1 を見よ", ["2607.99999v1"], "a version suffix"),
    ("arXiv:2607.99999v3 参照", ["2607.99999v3"], "an arXiv: prefix and a suffix"),
    ("2607.99999 が起点", ["2607.99999"], "start of line"),
    ("最後は 2607.99999", ["2607.99999"], "end of line"),
    ("(2607.99999)", ["2607.99999"], "inside parentheses"),
    ("最有力 2607.99999 (Ghost)", ["2607.99999"], "space-separated, the one form that always worked"),
    ("See 2607.99999.", ["2607.99999"], "a sentence-final period straight after"),
    ("Both 2607.99998 and 2607.99999.", ["2607.99998", "2607.99999"],
     "a list whose last element ends the sentence"),
    ("See (2607.99999), which converges.", ["2607.99999"], "a closing paren then a comma"),
    ("The strongest is 2607.99999", ["2607.99999"], "the end of the line, nothing after it"),
    ("Strongest: 2607.99999 by far", ["2607.99999"], "straight after a colon"),
    ("Ends the file: 2607.99999v2.", ["2607.99999v2"], "a version suffix then a period"),
]


@pytest.mark.parametrize("text,shown,why", SEPARATORS)
def test_an_id_outside_brackets_is_reported_whatever_borders_it(tmp_path, text, shown, why):
    """Rulings K, O and S. A bare id is a citation that went around the check, and
    which characters happen to touch it must not decide whether the gate sees it.
    `\\b` decided exactly that, and Python's `\\w` is Unicode, so every
    Japanese-punctuated mention passed; a right anchor refusing any dot then let
    every English sentence-final one pass. %s""" % why
    # The fixture owns its line, so "end of line" means end of line.
    v = _vault(tmp_path, synth={"_top.md": text + "\nSee [[%s]].\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    for one in shown:
        assert "_top.md mentions %s: unbracketed" % one in p.stdout
    # The bracketed one beside it is fine, and is not double-reported.
    assert GOOD not in p.stdout.split("_top.md")[1]


@pytest.mark.parametrize("text,shown,why", SEPARATORS)
def test_a_bake_is_refused_whatever_borders_the_bare_id(tmp_path, text, shown, why):
    """Rulings K, O, S and C together: the page is the route that matters, so the
    separator sweep runs there too. %s""" % why
    v = _vault(tmp_path, synth={"_top.md": text + "\n"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "answers.html").exists()
    for one in shown:
        assert "_top.md mentions %s: unbracketed" % one in p.stderr


def test_a_bare_id_touching_a_citation_is_still_seen(tmp_path):
    """Ruling V and X. Every other fixture separates the bare id from the closed
    pair by a space or a newline, so nothing walked the seam the removal left.
    Striking citations out with "" joined the characters on either side:
    `2607.14396[[ok]]5` read as `2607.143965`, one long number, and a mention of
    a REJECTED card reached the page with nothing said."""
    v = _vault(tmp_path, synth={"_top.md": "The rejected paper %s[[%s]]5 is central.\n"
                                % (BAD, GOOD)})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "_top.md mentions %s: unbracketed" % BAD in p.stdout
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "answers.html").exists()
    assert "_top.md mentions %s: unbracketed" % BAD in p.stderr


def test_a_citation_between_two_numbers_does_not_invent_an_id(tmp_path):
    """The other direction out of the same seam: joining `1234` to `.5678` around
    a removed citation manufactured an `unbracketed` id the file never wrote."""
    v = _vault(tmp_path, synth={"_top.md": "ratios 1234[[%s]].5678 hold.\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert "unbracketed" not in p.stdout


def test_the_english_sentence_paragraph_is_caught_on_both_routes(tmp_path):
    """Ruling S, the measured case. Now that the content layer is English, an id
    at the end of a sentence is the ordinary shape, and all three of these used
    to reach the page: the first two by the old right anchor's luck, the third
    because a closing period sat against it."""
    text = ("Both 2607.99999 and 2607.99998 converge. See 2607.99997.\n"
            "See [[%s]].\n" % GOOD)
    v = _vault(tmp_path, synth={"_top.md": text})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    for i in ("2607.99997", "2607.99998", "2607.99999"):
        assert "_top.md mentions %s: unbracketed" % i in p.stdout
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "answers.html").exists()
    for i in ("2607.99997", "2607.99998", "2607.99999"):
        assert "_top.md mentions %s: unbracketed" % i in p.stderr


def test_the_reviewers_japanese_paragraph_is_caught_on_both_routes(tmp_path):
    """Ruling O, the measured case: two nonexistent papers cited in ordinary
    Japanese beside one good bracketed citation used to bake a page at exit 0."""
    text = ("最有力 2607.99999は memory-write の中心。次点の2607.99998も同じ機構を持つ。"
            "see [[%s]].\n" % GOOD)
    v = _vault(tmp_path, synth={"_top.md": text})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "_top.md mentions 2607.99998: unbracketed" in p.stdout
    assert "_top.md mentions 2607.99999: unbracketed" in p.stdout
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "answers.html").exists()
    assert "2607.99998" in p.stderr and "2607.99999" in p.stderr


PROSE_NUMBERS = ("45% faster in 2026, 0.87 accuracy, 12.5x speedup, 1.2345 loss, 15535/15257.\n"
                 # 12345.6789 holds a substring of the id shape (2345.6789). Only
                 # digits and dots may border an id precisely so that a longer
                 # number cannot be sliced into a citation.
                 "throughput 12345.6789 and a step count of 987654.3210.\n"
                 # And nothing may be cut off the right either: reporting
                 # `2607.99999` here would name an id the file never wrote.
                 "seed 2607.999999 was used.\n"
                 # Ruling S lets a sentence's period sit against an id, so the
                 # right anchor now refuses only a dot with a digit behind it.
                 # A longer decimal must still not be sliced into a citation.
                 "the ratio 1234.5678.9 held.\n")


def test_prose_numbers_are_not_read_as_ids(tmp_path):
    """Ruling K must not cost the property the bracket rule bought. Percentages,
    years, and ordinary decimals do not have the id shape: four digits, a dot,
    four or five digits. The truncated suffixes in the last clause do not either,
    which is why a synthesis that writes `残り(15535/15257/...)` cannot be
    resolved and the old --synthesis route stays outside the gate (ruling I)."""
    v = _vault(tmp_path, synth={"_top.md": PROSE_NUMBERS + "See [[%s]].\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert "unbracketed" not in p.stdout


def test_an_unclosed_bracket_is_reported(tmp_path):
    """Ruling J. `[[ ]]` is reserved for citations in these files -- any closed
    pair is judged as one -- so a `[[` that never closes is a broken citation,
    not prose. It used to pass both the check and the bake, putting a nonexistent
    paper's id on the page."""
    v = _vault(tmp_path, synth={"a.md": "根拠は [[2607.14256 で示された通り。\n"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "a.md: unclosed_citation" in p.stdout


def test_a_bake_is_refused_for_an_unclosed_bracket(tmp_path):
    v = _vault(tmp_path, synth={"a.md": "根拠は [[2607.99999 で示された通り。\n"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "answers.html").exists()
    assert "a.md: unclosed_citation" in p.stderr


def test_a_closed_citation_does_not_look_unclosed(tmp_path):
    """The check strikes out closed pairs first, so an ordinary file with two
    good citations reports nothing. Without that, every citation would look like
    an unclosed one and the problem would be noise."""
    v = _vault(tmp_path, synth={"_top.md": "See [[%s]] and again [[%s]].\n" % (GOOD, GOOD)})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert "unclosed" not in p.stdout


def test_an_empty_synthesis_dir_is_skipped_not_failed(tmp_path):
    v = _vault(tmp_path, synth={})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert '{"synth_files": 0}' in p.stdout


def test_without_the_flag_the_check_ignores_synthesis_entirely(tmp_path):
    """Frozen vaults carry a synthesis written before this gate existed. Not
    passing --synthesis-dir must leave the old exit code untouched."""
    v = _vault(tmp_path, synth={"_top.md": "Cites [[2607.99999]] and [[%s]].\n" % BAD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v)
    assert p.returncode == 0
    assert "synth_files" not in p.stdout
    assert "no_card" not in p.stdout


def test_a_misspelled_synthesis_dir_fails_instead_of_reading_as_empty(tmp_path):
    """Ruling A. `--synthesis-dir synht` used to print {"synth_files": 0} and exit
    0 while the real synth/ cited a card that does not exist: green, having read
    nothing. An unused layer is said by omitting the flag, not by a typo."""
    v = _vault(tmp_path, synth={"_top.md": "Cites [[2607.99999]].\n"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synht")
    assert p.returncode != 0
    # Named, and named before anything is read: a traceback out of os.listdir
    # would also be non-zero, so a bare `returncode != 0` proves nothing about
    # the guard.
    assert "no synthesis dir at" in p.stderr
    assert "synht" in p.stderr
    assert "Traceback" not in p.stderr
    assert "synth_files" not in p.stdout
    # And the same on the bake path, where no page may be written either.
    p = _bake_expecting_failure(v, "--synthesis-dir", "synht")
    assert p.returncode != 0
    assert "no synthesis dir at" in p.stderr
    assert "Traceback" not in p.stderr
    assert not (v / "answers.html").exists()


def test_a_file_that_is_not_a_directory_is_also_refused(tmp_path):
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    (v / "notes.md").write_text("not a dir\n", encoding="utf-8")
    p = _check(v, "--synthesis-dir", "notes.md")
    assert p.returncode != 0
    assert "no synthesis dir at" in p.stderr
    assert "notes.md" in p.stderr
    assert "Traceback" not in p.stderr


@pytest.mark.skipif(os.getuid() == 0, reason="root reads a mode-000 directory anyway")
def test_a_synthesis_dir_that_cannot_be_listed_fails_like_a_missing_one(tmp_path):
    """Ruling H. A raw PermissionError out of os.listdir failed closed but read
    nothing like ruling A's message, which is the inconsistency ruling E named,
    one level up."""
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    (v / "synth").chmod(0o000)
    try:
        p = _check(v, "--synthesis-dir", "synth")
    finally:
        (v / "synth").chmod(0o755)
    assert p.returncode != 0
    assert "cannot read synthesis dir" in p.stderr
    assert "synth" in p.stderr
    assert "Traceback" not in p.stderr


MALFORMED = [
    ("2607.99999v2", "a version suffix"),
    (" 2607.99999 ", "padding inside the brackets"),
    ("2607.99999|MSCE", "an obsidian display alias"),
    ("2607.999999", "one digit too many"),
]


@pytest.mark.parametrize("raw,why", MALFORMED)
def test_a_malformed_citation_is_reported_not_dropped(tmp_path, raw, why):
    """Ruling B. Text written as a citation that the pattern cannot parse used to
    vanish silently -- the exact failure this layer exists to prevent, and the
    observed house style (bare and truncated ids) makes it likely, not
    hypothetical. %s""" % why
    v = _vault(tmp_path, synth={"_top.md": "See [[%s]].\n" % raw})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "bad_citation" in p.stdout
    assert raw in p.stdout


# Ruling G: the forms the earlier bounded pattern let through without a word.
# `shown` is what the report must print; a citation broken across lines is
# collapsed so that one problem stays one line.
UNBOUNDED = [
    ("2607.\n14256", "2607. 14256", "a citation broken across lines"),
    ("", "", "empty brackets"),
    ("x" * 45, "x" * 45, "content past the old 40-char ceiling"),
]


@pytest.mark.parametrize("raw,shown,why", UNBOUNDED)
def test_an_unbounded_bracket_pair_is_still_judged(tmp_path, raw, shown, why):
    """Ruling G. The pattern has no length ceiling and does not stop at a
    newline, so every `[[...]]` is caught and then judged. Bounding it put back
    the very hole ruling B closed: text written as a citation, dropped silently.
    %s""" % why
    v = _vault(tmp_path, synth={"_top.md": "See [[%s]] here.\n" % raw})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "_top.md cites [[%s]]: bad_citation" % shown in p.stdout


def test_the_dotall_pattern_still_tells_a_citation_from_a_mention(tmp_path):
    """Ruling G with ruling K on top. A DOTALL pattern must not start treating
    text between two unrelated lines as one bracket pair: bare ids report as
    `unbracketed` (ruling K), never as a malformed or dangling citation."""
    v = _vault(tmp_path, synth={"_top.md": "It ran 2607.99999 steps over 2 lines,\n"
                                           "then 2607.99998 more. See [[%s]].\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "_top.md mentions 2607.99999: unbracketed" in p.stdout
    assert "_top.md mentions 2607.99998: unbracketed" in p.stdout
    assert "bad_citation" not in p.stdout
    assert "unclosed" not in p.stdout


def test_a_malformed_citation_to_a_rejected_card_is_not_a_free_pass(tmp_path):
    v = _vault(tmp_path, synth={"_top.md": "See [[%sv1]].\n" % BAD})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "_top.md cites [[%sv1]]: bad_citation" % BAD in p.stdout


def test_the_bake_refuses_a_page_whose_synthesis_cites_a_rejected_card(tmp_path):
    """Ruling C. The owner reads the page, not the check, so a gate that only
    runs under --check is not a gate. Unlike a card, a synthesis paragraph rests
    its whole argument on its citations, so it is stopped rather than shipped."""
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % BAD})
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "answers.html").exists()
    assert "_top.md cites [[%s]]: rejected_card" % BAD in p.stderr


def test_the_bake_refuses_a_page_whose_synthesis_cites_a_missing_paper(tmp_path):
    v = _vault(tmp_path, synth={"_top.md": "Cites [[2607.99999]].\n"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "answers.html").exists()
    assert "_top.md cites [[2607.99999]]: no_card" in p.stderr


@pytest.mark.parametrize("name", ["_TOP.MD", "x.markdown", "notes.txt"])
def test_a_file_the_scan_does_not_take_is_reported(tmp_path, name):
    """Ruling D. The scan is flat and matches `.md` case-sensitively; anything
    else under synth/ would otherwise be dropped from the page with no error,
    which is a section the author wrote disappearing. (`_top.md` is not created
    alongside `_TOP.MD` here: this filesystem is case-insensitive, so the two
    names are one file, while the extension test in the scan is not.)"""
    v = _vault(tmp_path, synth={"memory-write.md": "Cites [[%s]].\n" % GOOD,
                                name: "Per aspect.\n"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "%s: not_scanned" % name in p.stdout


def test_a_subdirectory_under_synth_is_reported(tmp_path):
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    (v / "synth" / "aspects").mkdir()
    (v / "synth" / "aspects" / "memory-write.md").write_text("Nested.\n", encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "aspects: not_scanned" in p.stdout


def test_dotfiles_under_synth_are_the_one_silent_exclusion(tmp_path):
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % GOOD, ".DS_Store": "junk"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert '{"synth_files": 1}' in p.stdout


def test_an_unreadable_md_is_reported_not_raised(tmp_path):
    """Ruling E. A non-UTF-8 md used to come out as a raw traceback."""
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    (v / "synth" / "broken.md").write_bytes(b"\xff\xfe not utf-8 \xff")
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "broken.md: unreadable" in p.stdout
    assert "Traceback" not in p.stderr


def test_a_directory_named_like_an_md_is_reported_not_raised(tmp_path):
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    (v / "synth" / "trap.md").mkdir()
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "trap.md: not_scanned" in p.stdout
    assert "Traceback" not in p.stderr


def test_both_synthesis_routes_look_like_interpretation(tmp_path):
    """Ruling F. If only one of the two wears the panel background, a reader who
    has learned "panel = interpretation" reads the other as a verified layer."""
    v = _vault(tmp_path, synth={"_top.md": "From the dir.\n"})
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    (v / "synthesis.md").write_text("From the old flag.\n", encoding="utf-8")
    _, html = _bake(v, "--synthesis", "synthesis.md", "--synthesis-dir", "synth")
    assert "From the old flag." in html and "From the dir." in html
    assert html.count('class="synth interp"') == 2
    assert 'class="synth"' not in html


def test_the_old_synthesis_flag_is_deliberately_not_checked(tmp_path):
    """Ruling I. `--synthesis` renders its file verbatim and checks nothing in
    it. Frozen vaults cite in prose and truncate ids to a suffix, which no
    pattern resolves back to a paper, so gating that route would break the very
    vaults it exists to keep baking. This half pins the behaviour; the next test
    pins the sentence in vault-schema.md that declares it."""
    v = _vault(tmp_path)
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    (v / "synthesis.md").write_text(
        "最有力 2607.99999 (Nonexistent): see [[2607.99999]] and 残り(15535/15257/...).\n",
        encoding="utf-8")
    p, html = _bake(v, "--synthesis", "synthesis.md")
    assert p.returncode == 0
    assert "2607.99999" in html
    assert "no_card" not in p.stdout and "no_card" not in p.stderr


# Ruling R: pinned verbatim against reference/vault-schema.md.
DECLARATION = ("renders its file verbatim and no citation in it is checked "
               "-- not the ids, not the brackets, nothing.")


def test_the_unchecked_old_route_is_declared_in_the_schema_doc():
    """Ruling L. An unchecked route is only acceptable because it is written
    down, so the writing-down is part of the deliverable, not commentary. This
    test reads vault-schema.md; deleting that subsection turns it red. (The
    earlier claim that a docstring 'pinned' the doc was false: nothing read the
    file.)

    Ruling R: the declaring sentence is pinned verbatim, so the test fails when
    the subsection is deleted AND when its meaning is reversed. `assert "synth/"
    in body` used to be the second half, which almost any prose satisfies."""
    doc = os.path.join(HERE, "..", "..", "reference", "vault-schema.md")
    text = open(doc, encoding="utf-8").read()
    heading = "### The older `--synthesis` file is NOT checked"
    assert heading in text
    body = text.split(heading, 1)[1].split("\n## ", 1)[0]
    assert DECLARATION in body
    # And nothing in the subsection may take it back. A later editor adding
    # "(this is now checked)" leaves the sentence above intact, so the sentence
    # alone does not pin the meaning.
    rest = body.replace(DECLARATION, "")
    for retraction in ("now checked", "is checked", "also checked", "under the check"):
        assert retraction not in rest, "the subsection contradicts itself: %r" % retraction


def test_a_named_synthesis_file_that_is_absent_fails_the_bake(tmp_path):
    """Ruling N. A missing --synthesis file used to drop the whole synthesis
    section silently, producing a page indistinguishable from a run that declared
    none -- the species ruling A closed for --synthesis-dir."""
    v = _vault(tmp_path)
    (v / "pilot.json").write_text(json.dumps([GOOD]), encoding="utf-8")
    p = _bake_expecting_failure(v, "--synthesis", "synthesys.md")
    assert p.returncode != 0
    assert "no synthesis file at" in p.stderr
    assert "synthesys.md" in p.stderr
    assert "Traceback" not in p.stderr
    assert not (v / "answers.html").exists()


def test_rejected_cards_still_reach_the_page(tmp_path):
    """A card's failed span is loud, not fatal: BAD stays on the page as REJECTED
    beside the verified ones, as long as no synthesis leans on it."""
    v = _vault(tmp_path, synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    p, html = _bake(v, "--synthesis-dir", "synth")
    assert "検証却下" in html
    assert BAD in html
    assert json.loads(p.stdout)["rejected_or_missing"] == 1


def test_the_page_splits_interpretation_from_the_cards(tmp_path):
    v = _vault(tmp_path, synth={"_top.md": "Overall.\n", "memory-write.md": "Per aspect.\n"})
    _, html = _bake(v, "--synthesis-dir", "synth")
    assert "<h2>統合所見 · 全体</h2>" in html
    assert "<h2>統合所見 · memory-write</h2>" in html
    assert html.count("解釈。根拠は下のカードの検証済み引用のみ。") == 2
    # A background of its own is how the eye tells interpretation from verified
    # card bodies; sharing .synth with the card colour would say nothing.
    assert ".synth.interp{background:var(--panel)}" in html
    assert html.count('class="synth interp"') == 2
    # _top first, then the aspects, so the page reads general-to-specific.
    assert html.index("Overall.") < html.index("Per aspect.")

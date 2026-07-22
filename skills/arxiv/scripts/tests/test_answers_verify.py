"""What span verification does and does not establish.

The check used to be `quote in md_text` and nothing else, so a span lifted from
related work, from a bibliography entry, or from a sentence negating the claim
verified exactly like a true one -- and the card said `10/10 span-verified`.
Attribution is not decidable by substring, so the fix is split: reject what IS
decidable (absent, trivially short), and SHOW the rest (where it matched).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from answers import REFS_LINE, SPAN_MIN, fail_note, span_note, verify

BODY = ("We propose AgentBrew, a failure-triggered teacher loop that writes "
        "environment-validated notes into a persistent external memory.\n\n"
        "Prior work such as Reflexion stores verbal self-reflections in an "
        "episodic buffer, which our method deliberately does not do.\n\n")
REFS = "References\n\nY. Jiang. Lifelong knowledge brewing for weak agents. 2026.\n"
MD = BODY + REFS


def _card(*quotes):
    return {"evidence": [{"quote": q, "about": "mechanism"} for q in quotes]}


def test_a_present_span_verifies_and_carries_where_it_matched():
    good, bad = verify(_card("a failure-triggered teacher loop that writes "
                             "environment-validated notes"), MD)
    assert bad == []
    assert good[0]["match"] == "exact"
    # Position is the whole point of the addition: a reader must be able to see
    # WHERE the span came from without opening the pdf.
    assert 0.0 < good[0]["at"] < 0.5 and good[0]["tail"] is False


def test_a_span_from_the_bibliography_is_flagged_but_not_rejected():
    """It is really in the document, so rejecting it would be a lie in the other
    direction. An appendix follows the bibliography in real papers, so `tail`
    cannot mean `citation` -- it means look here first."""
    good, bad = verify(_card("Lifelong knowledge brewing for weak agents. 2026."), MD)
    assert bad == []
    assert good[0]["tail"] is True
    assert "References以降" in span_note(good[0])


def test_a_document_with_no_references_line_flags_nothing():
    """2 of the pilot's 10 documents have no detectable marker. Absent one, the
    check must go quiet rather than guess a boundary."""
    good, bad = verify(_card("a failure-triggered teacher loop that writes "
                             "environment-validated notes"), BODY)
    assert bad == [] and good[0]["tail"] is False


def test_a_trivially_short_span_is_rejected():
    """`we propose` is in every paper. Passing it proved the check ran, not that
    the card was right."""
    good, bad = verify(_card("We propose AgentBrew"), MD)
    assert good == []
    assert bad == [{"quote": "We propose AgentBrew", "why": "too_short"}]
    assert "短すぎ" in fail_note(bad[0])


def test_the_floor_sits_below_every_span_a_judge_has_written():
    """Calibration, not taste: the shortest of the 42 pilot spans is 60 chars."""
    assert SPAN_MIN < 60


def test_an_absent_span_is_rejected_and_says_so_differently():
    """Two accusations, not one. A card that says only REJECTED sends its reader
    hunting the pdf for a quote that may well be there, just too short."""
    good, bad = verify(_card("AgentBrew trains the student with reinforcement "
                             "learning on ground-truth labels"), MD)
    assert good == []
    assert bad[0]["why"] == "not_found"
    assert "本文に不在" in fail_note(bad[0])


def test_the_whitespace_fallback_still_works_and_is_located_too():
    """A span the pdf broke across a line still verifies, and must still report a
    position -- computed in the collapsed text, where every offset has shifted."""
    q = "environment-validated\n   notes into a persistent external memory"
    good, bad = verify(_card(q), MD)
    assert bad == [] and good[0]["match"] == "loose"
    assert 0.0 < good[0]["at"] < 0.5


def test_a_negating_sentence_still_verifies_and_the_docstring_says_so():
    """The limit stated out loud. This span is real and its sentence says the
    method does NOT do this; no substring check can see that, and pretending
    otherwise is how `verified` came to mean more than it does."""
    good, bad = verify(_card("stores verbal self-reflections in an episodic buffer"), MD)
    assert bad == [] and good[0]["match"] == "exact"
    assert "no substring check can" in (verify.__doc__ or "")


def test_a_legacy_string_failure_still_renders():
    """Card files written before failures became objects must not crash the page
    that exists to warn about them."""
    assert '検証失敗(本文に不在): "old shape"' == fail_note("old shape")


def test_the_marker_is_found_through_a_page_break():
    """Measured on the corpus: pdf text puts a form feed in front of the word, so
    a `[ \\t]`-only prefix missed half the documents. The class must admit the
    form feed and refuse the newline -- written `\\s`, the optional section number
    ate the page number two lines above and moved the boundary."""
    md = "body text here\n\n9\n\n\x0cReferences\n\n[1] Someone. A paper. 2026.\n"
    m = REFS_LINE.search(md)
    assert m and m.group(0) == "\x0cReferences"


def test_a_numbered_references_heading_is_found_too():
    md = "body\n\n7. References\n\n[1] Someone. A paper. 2026.\n"
    m = REFS_LINE.search(md)
    assert m and m.group(0) == "7. References"

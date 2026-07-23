import io
import json
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

import attention
import crosscheck


# =========================================================================
# crosscheck.py: pure parts
# =========================================================================

def test_norm_id_strips_url_and_version():
    assert crosscheck.norm_id("http://arxiv.org/abs/2607.00334v2") == "2607.00334"
    assert crosscheck.norm_id("2607.00334") == "2607.00334"


def test_window_clause_binds_both_ends():
    c = crosscheck.window_clause("2026-07-01", "2026-07-20")
    assert c == "submittedDate:[202607010000 TO 202607202359]"


ATOM_FIXTURE = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2607.11111v1</id>
    <title>A
      wrapped   title</title>
    <summary>An abstract.</summary>
    <published>2026-07-02T00:00:00Z</published>
    <category term="cs.AI"/><category term="cs.CL"/>
    <arxiv:comment>10 pages</arxiv:comment>
  </entry>
</feed>"""


def test_parse_atom_emits_recs_row_shape():
    rows = crosscheck.parse_atom(io.StringIO(ATOM_FIXTURE))
    assert len(rows) == 1
    r = rows[0]
    assert r["id"] == "2607.11111"
    assert r["title"] == "A wrapped title"
    assert r["categories"] == ["cs.AI", "cs.CL"]
    assert r["comment"] == "10 pages"
    assert r["via"] == "crosscheck:relevance"
    # exactly the keys triage's recs rows carry (plus via marks the source)
    assert set(r) == {"id", "title", "abstract", "published", "categories",
                      "comment", "via"}


def test_diff_against_pool_splits_without_losing_rows():
    rows = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
    inside, outside = crosscheck.diff_against_pool(rows, {"b"})
    assert [r["id"] for r in inside] == ["b"]
    assert [r["id"] for r in outside] == ["a", "c"]


# =========================================================================
# attention.py: pure parts + fetch merging with fake openers
# =========================================================================

def test_day_range_inclusive_both_ends():
    days = list(attention.day_range("2026-07-01", "2026-07-03"))
    assert days == ["2026-07-01", "2026-07-02", "2026-07-03"]


def _fake_opener(payloads):
    """payloads: list of JSON-serializable bodies, one per successive call."""
    calls = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout=None):
        calls.append(req)
        return Resp(json.dumps(payloads[len(calls) - 1]).encode())

    opener.calls = calls
    return opener


def test_fetch_s2_maps_ids_and_skips_null_rows():
    opener = _fake_opener([[
        {"citationCount": 5, "influentialCitationCount": 2},
        None,
    ]])
    out = attention.fetch_s2(["2607.1", "2607.2"], opener=opener,
                             sleep=lambda s: None)
    assert out == {"2607.1": {"citations": 5, "influential": 2}}


def test_fetch_hf_daily_collects_picks_and_survives_a_failed_day(capsys):
    good_day = [{"paper": {"id": "2607.9", "upvotes": 7,
                           "githubRepo": "o/r", "githubStars": 12}}]

    calls = {"n": 0}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("boom")
        return Resp(json.dumps(good_day).encode())

    out = attention.fetch_hf_daily("2026-07-01", "2026-07-02", opener=opener,
                                   sleep=lambda s: None)
    assert out == {"2607.9": {"hf_upvotes": 7, "github_repo": "o/r",
                              "github_stars": 12}}
    assert "fetch failed" in capsys.readouterr().err


def test_annotate_keeps_every_survivor_even_all_zeros():
    rows = attention.annotate(
        ["2607.1", "2607.2"],
        s2={"2607.1": {"citations": 3, "influential": 1}},
        hf={"2607.1": {"hf_upvotes": 9, "github_repo": None,
                       "github_stars": None}},
        orv={"2607.1": "ICLR 2026 Conference Submission"})
    assert len(rows) == 2
    hot, cold = rows
    assert hot["hf_daily"] is True and hot["citations"] == 3
    assert hot["or_venue"] == "ICLR 2026 Conference Submission"
    assert cold == {"id": "2607.2", "citations": 0, "influential": 0,
                    "hf_daily": False, "hf_upvotes": 0,
                    "github_repo": None, "github_stars": None,
                    "or_venue": None}


def test_fetch_s2_sends_api_key_header_when_exported(monkeypatch):
    monkeypatch.setenv("S2_API_KEY", "sk-test")
    opener = _fake_opener([[{"citationCount": 1, "influentialCitationCount": 0}]])
    attention.fetch_s2(["2607.1"], opener=opener, sleep=lambda s: None)
    req = opener.calls[0]
    assert req.get_header("X-api-key") == "sk-test"


def test_fetch_s2_omits_api_key_header_without_env(monkeypatch):
    monkeypatch.delenv("S2_API_KEY", raising=False)
    opener = _fake_opener([[{"citationCount": 1, "influentialCitationCount": 0}]])
    attention.fetch_s2(["2607.1"], opener=opener, sleep=lambda s: None)
    assert opener.calls[0].get_header("X-api-key") is None


def _or_note(title, venue):
    return {"content": {"title": {"value": title}, "venue": {"value": venue}}}


def test_openreview_venue_exact_normalized_match_only():
    opener = _fake_opener([{"notes": [
        _or_note("A Great  Paper!", "ICLR 2026 Oral"),
        _or_note("A Great Paper: Extended", "Workshop X"),
    ]}])
    v = attention.openreview_venue("A Great Paper", opener=opener)
    assert v == "ICLR 2026 Oral"


def test_openreview_venue_ambiguous_or_missing_is_none():
    # two exact-title hits with DIFFERENT venues -> ambiguity -> None
    opener = _fake_opener([{"notes": [
        _or_note("Same Title", "ICLR 2026"),
        _or_note("Same Title", "NeurIPS 2026"),
    ]}])
    assert attention.openreview_venue("Same Title", opener=opener) is None
    opener2 = _fake_opener([{"notes": []}])
    assert attention.openreview_venue("Nothing Here", opener=opener2) is None


def test_openreview_venue_survives_a_failed_request(capsys):
    def opener(req, timeout=None):
        raise OSError("down")
    assert attention.openreview_venue("Any Title", opener=opener) is None
    assert "search failed" in capsys.readouterr().err


def test_fetch_s2_retries_then_degrades_instead_of_crashing(capsys):
    calls = {"n": 0}

    def opener(req, timeout=None):
        calls["n"] += 1
        raise OSError("429")

    slept = []
    out = attention.fetch_s2(["2607.1"], opener=opener, sleep=slept.append)
    assert out == {}
    assert calls["n"] == attention.S2_RETRIES + 1
    assert slept == [2, 4, 8, 16]
    assert "gave up" in capsys.readouterr().err


def test_fetch_s2_recovers_on_a_retry():
    calls = {"n": 0}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("429")
        return Resp(json.dumps(
            [{"citationCount": 2, "influentialCitationCount": 1}]).encode())

    out = attention.fetch_s2(["2607.1"], opener=opener, sleep=lambda s: None)
    assert out == {"2607.1": {"citations": 2, "influential": 1}}

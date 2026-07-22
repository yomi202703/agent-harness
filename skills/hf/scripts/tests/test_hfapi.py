import json
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

import hfapi


class _FakeResponse:
    """Stands in for the object urllib.request.urlopen's context manager
    yields: readable JSON body plus a headers mapping, no network involved."""

    def __init__(self, payload, headers):
        self._body = json.dumps(payload).encode("utf-8")
        self.headers = headers

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


def test_next_from_headers_is_case_insensitive():
    # HTTP/2 lowercases header names, HTTP/1.1 does not. A case-sensitive
    # lookup sees "no next page" and truncates the walk at page 1.
    link = '<https://huggingface.co/api/models?cursor=abc>; rel="next"'
    assert hfapi.next_from_headers({"link": link}) == \
        "https://huggingface.co/api/models?cursor=abc"
    assert hfapi.next_from_headers({"Link": link}) == \
        "https://huggingface.co/api/models?cursor=abc"
    assert hfapi.next_from_headers({"LINK": link}) == \
        "https://huggingface.co/api/models?cursor=abc"


def test_next_from_headers_none_when_absent_or_not_next():
    assert hfapi.next_from_headers({}) is None
    assert hfapi.next_from_headers({"link": '<https://x/>; rel="prev"'}) is None


def test_parse_ratelimit():
    assert hfapi.parse_ratelimit('"api";r=466;t=84') == (466, 84)
    assert hfapi.parse_ratelimit("") == (None, None)
    assert hfapi.parse_ratelimit(None) == (None, None)


def test_parse_ratelimit_malformed_numeric_field_yields_none_not_raise():
    # An empty r= or t= field must come back as None, per the docstring,
    # not raise ValueError out of int("").
    assert hfapi.parse_ratelimit('"api";r=;t=2') == (None, 2)


def test_models_url_repeats_filter_and_never_joins_with_comma():
    # A comma-separated filter list returns HTTP 200 with an empty array.
    # It looks like "no model has both tags" and is silently wrong.
    url = hfapi.models_url(filters=["eagle3", "dflash"], expand=["likes"])
    assert "filter=eagle3" in url
    assert "filter=dflash" in url
    assert "eagle3%2Cdflash" not in url and "eagle3,dflash" not in url


def test_models_url_defaults_to_created_at_descending():
    # The default trendingScore sort keys the cursor on a mutable value, so
    # records can be skipped or repeated mid-walk.
    url = hfapi.models_url(filters=["eagle3"])
    assert "sort=createdAt" in url
    assert "direction=-1" in url


def test_models_url_escapes_tag_values():
    url = hfapi.models_url(filters=["arxiv:2401.15077"])
    assert "filter=arxiv%3A2401.15077" in url


def test_walk_follows_cursor_until_link_disappears():
    pages = {
        "u1": ([{"id": "a"}, {"id": "b"}], {"link": '<u2>; rel="next"'}),
        "u2": ([{"id": "c"}], {}),
    }
    calls = []

    def fake(url):
        calls.append(url)
        return pages[url]

    got = hfapi.walk("u1", fetch=fake)
    assert [m["id"] for m in got] == ["a", "b", "c"]
    assert calls == ["u1", "u2"]


def test_walk_raises_when_page_cap_is_hit_rather_than_returning_short():
    # A silent truncation is indistinguishable from a small arm. Fail loudly.
    def fake(url):
        return ([{"id": url}], {"link": '<%s+>; rel="next"' % url})

    try:
        hfapi.walk("u", fetch=fake, page_cap=3)
    except hfapi.WalkTooLong as exc:
        assert "3" in str(exc)
    else:
        raise AssertionError("expected WalkTooLong")


def test_fetch_page_sleeps_out_the_window_when_remaining_below_reserve(monkeypatch):
    # remaining=10 is below RESERVE (50): fetch_page must wait out the window
    # rather than let the next request draw a live 429.
    sleeps = []
    monkeypatch.setattr(hfapi.time, "sleep", lambda seconds: sleeps.append(seconds))

    def fake_urlopen(req, timeout=60):
        return _FakeResponse({"hits": []}, {"ratelimit": '"api";r=10;t=42'})

    monkeypatch.setattr(hfapi.urllib.request, "urlopen", fake_urlopen)

    hfapi.fetch_page("https://huggingface.co/api/models")

    assert sleeps == [43]


def test_fetch_page_does_not_sleep_when_remaining_is_comfortable(monkeypatch):
    sleeps = []
    monkeypatch.setattr(hfapi.time, "sleep", lambda seconds: sleeps.append(seconds))

    def fake_urlopen(req, timeout=60):
        return _FakeResponse({"hits": []}, {"ratelimit": '"api";r=400;t=42'})

    monkeypatch.setattr(hfapi.urllib.request, "urlopen", fake_urlopen)

    hfapi.fetch_page("https://huggingface.co/api/models")

    assert sleeps == []


def test_fetch_page_no_ratelimit_header_does_not_sleep_or_raise(monkeypatch):
    sleeps = []
    monkeypatch.setattr(hfapi.time, "sleep", lambda seconds: sleeps.append(seconds))

    def fake_urlopen(req, timeout=60):
        return _FakeResponse({"hits": []}, {})

    monkeypatch.setattr(hfapi.urllib.request, "urlopen", fake_urlopen)

    hfapi.fetch_page("https://huggingface.co/api/models")

    assert sleeps == []

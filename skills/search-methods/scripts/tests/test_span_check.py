from span_check import check, normalise, strip_html


def test_normalise_collapses_whitespace_and_newlines():
    assert normalise("we  walk\n the\twindow ") == "we walk the window"


def test_strip_html_removes_tags_but_keeps_text():
    assert "we walk the window" in normalise(strip_html("<p>we <b>walk</b> the window</p>"))


def test_present_span_verifies():
    body = "<html><body><p>we  walk the\nwindow</p></body></html>"
    assert check("we walk the window", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


def test_absent_span_mismatches():
    assert check("we rank the window", "https://example.org/p", "paper",
                 fetcher=lambda url: "<p>we walk the window</p>") == "mismatch"


def test_fetch_failure_is_unfetchable_not_mismatch():
    def boom(url):
        raise OSError("network down")
    assert check("anything", "https://example.org/p", "paper", fetcher=boom) == "unfetchable"


def test_x_surface_is_unfetchable_by_construction():
    def never_called(url):
        raise AssertionError("the x surface must not be fetched")
    assert check("anything", "https://x.com/a/status/1", "x",
                 fetcher=never_called) == "unfetchable"


def test_empty_body_is_unfetchable_not_mismatch():
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=lambda url: "") == "unfetchable"

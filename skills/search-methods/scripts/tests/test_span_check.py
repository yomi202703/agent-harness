import pytest

from span_check import check, normalise, strip_html


def test_normalise_collapses_whitespace_and_newlines():
    assert normalise("we  walk\n the\twindow ") == "we walk the window"


def test_strip_html_removes_tags_but_keeps_text():
    assert "we walk the window" in normalise(strip_html("<p>we <b>walk</b> the window</p>"))


def test_present_span_verifies():
    # Tags sit inside the quoted phrase so the strip path is exercised on check.
    body = "<html><body><p>we  <em>walk</em> the\nwindow</p></body></html>"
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


# X1: body is only tags and whitespace -> unfetchable, not mismatch
def test_tags_and_whitespace_only_body_is_unfetchable():
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=lambda url: "<div>  </div>\n<p></p>") == "unfetchable"


# X2: whitespace-only span -> mismatch, not verified
def test_whitespace_only_span_is_mismatch():
    assert check("   \n\t  ", "https://example.org/p", "paper",
                 fetcher=lambda url: "<p>we walk the window</p>") == "mismatch"


# X3: span only inside script -> mismatch
def test_span_only_in_script_is_mismatch():
    body = '<html><body><script>var s = "secret quote here";</script><p>other text</p></body></html>'
    assert check("secret quote here", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# X4: span only inside style -> mismatch
def test_span_only_in_style_is_mismatch():
    body = '<html><body><style>.x::before { content: "hidden span text"; }</style><p>visible</p></body></html>'
    assert check("hidden span text", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "mismatch"


# X5: span split by a tag inside a word is verified
def test_span_split_inside_word_is_verified():
    body = "<p>hel<b>lo</b> world</p>"
    assert check("hello world", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# X6: span whose two words are separated by a tag is verified
def test_span_words_separated_by_tag_is_verified():
    body = "<p>hello</p><p>world</p>"
    assert check("hello world", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# X7: body with &amp; verifies a span containing the literal ampersand
def test_html_entity_ampersand_verifies_literal():
    body = "<p>cats &amp; dogs</p>"
    assert check("cats & dogs", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


# X8: fetcher returning an integer returns unfetchable
def test_non_string_fetcher_result_is_unfetchable():
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=lambda url: 42) == "unfetchable"


# X9: OSError -> unfetchable; RuntimeError propagates
def test_oserror_is_unfetchable_runtimeerror_propagates():
    def os_boom(url):
        raise OSError("network down")
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=os_boom) == "unfetchable"

    def rt_boom(url):
        raise RuntimeError("programmer error")
    with pytest.raises(RuntimeError, match="programmer error"):
        check("anything", "https://example.org/p", "paper", fetcher=rt_boom)


# X10: non-string span/url/surface each raise ValueError naming the argument
def test_non_string_args_raise_valueerror_naming_argument():
    with pytest.raises(ValueError, match="span"):
        check(123, "https://example.org/p", "paper", fetcher=lambda url: "")
    with pytest.raises(ValueError, match="url"):
        check("span", 123, "paper", fetcher=lambda url: "")
    with pytest.raises(ValueError, match="surface"):
        check("span", "https://example.org/p", 123, fetcher=lambda url: "")


# X11: x surface unfetchable without calling fetcher (AssertionError if called)
def test_x_surface_never_calls_fetcher():
    def must_not_run(url):
        raise AssertionError("fetcher must not be called for x surface")
    assert check("anything", "https://x.com/a/status/1", "x",
                 fetcher=must_not_run) == "unfetchable"
